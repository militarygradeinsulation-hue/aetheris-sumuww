"""Unit and local HTTP integration tests with explicit synthetic RPC fixtures."""
import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer

from scanner import scan,preview,native_read,address,RpcError,IMPL_SLOT,ADMIN_SLOT,SOL_GENESIS,NATIVE_PROFILE,NATIVE_GENESIS,TOKEN_PROGRAMS,indexed_market,indexed_security,enriched_scan
from store import Store,canonical,digest,changes_between
from server import Application,Handler,ApiError

ADDR="0x"+"a"*40
OWNER="0x"+"1"*40
OTHER="0x"+"2"*40
SOLANA="11111111111111111111111111111111"
def word(n):return "0x"+f"{n:064x}"
def fixture(method,params):
    if method=="eth_chainId":return "0x1"
    if method=="eth_getBlockByNumber":return {"number":"0x123","hash":"0x"+"b"*64}
    if method=="eth_getCode":return "0x6001"
    if method=="eth_getStorageAt":return word(0 if params[1]==ADMIN_SLOT else int(OTHER,16))
    if method=="eth_call":
        return {"0x8da5cb5b":word(int(OWNER,16)),"0x18160ddd":word(1000000),
                "0x313ce567":word(6),"0x5c975abb":word(0)}[params[0]["data"]]
    raise AssertionError(method)

class ScannerTests(unittest.TestCase):
    def test_evm_scanner_and_pinning(self):
        calls=[]
        def transport(m,p):
            calls.append((m,p))
            return fixture(m,p)
        r=scan("ethereum",ADDR,transport)
        self.assertEqual(r["block"]["height"],291)
        self.assertEqual(r["summary"],{"observed":7,"attention":2,"unknown":0})
        self.assertEqual(r["findings"][0]["value"],hashlib.sha256(bytes.fromhex("6001")).hexdigest())
        self.assertTrue(all(p[-1]=="0x123" for m,p in calls if m in ("eth_getCode","eth_getStorageAt","eth_call")))
    def test_empty_and_unknown_are_not_safe(self):
        def no_code(m,p):return "0x" if m=="eth_getCode" else fixture(m,p)
        self.assertEqual(scan("ethereum",ADDR,no_code)["kind"],"no-runtime-code")
        def bad_call(m,p):
            if m=="eth_call":raise RpcError("not available")
            return fixture(m,p)
        self.assertEqual(scan("ethereum",ADDR,bad_call)["summary"]["unknown"],4)
    def test_wrong_chain_rejected(self):
        with self.assertRaises(RpcError):scan("base",ADDR,fixture)
    def test_address_validation(self):
        self.assertEqual(address("ethereum",ADDR.upper().replace("0X","0x")),ADDR)
        self.assertEqual(address("solana",SOLANA),SOLANA)
        for chain,bad in [("ethereum","0x123"),("nope",ADDR),("solana","0"*32),("solana","1"*33)]:
            with self.assertRaises(ValueError):address(chain,bad)
    def test_solana_mint(self):
        def sol(m,p):
            if m=="getGenesisHash":return SOL_GENESIS
            return {"context":{"slot":100},"value":{"owner":next(iter(TOKEN_PROGRAMS)),"data":{"parsed":{"type":"mint","info":{"mintAuthority":SOLANA,"freezeAuthority":None,"supply":"300","decimals":6}}}}}
        r=scan("solana",SOLANA,sol)
        self.assertEqual(r["kind"],"token-mint")
        self.assertEqual(r["summary"]["attention"],1)
        self.assertEqual(r["block"]["height"],100)
    def test_preview_is_unsigned(self):
        calls=[]
        def rpc(m,p):
            calls.append(m)
            return {"eth_chainId":"0x1","eth_getCode":"0x6001","eth_call":word(1),"eth_estimateGas":"0x5208"}[m]
        r=preview("ethereum",OWNER,OTHER,"123",ADDR,rpc)
        self.assertTrue(r["unsigned"]);self.assertEqual(r["call_outcome"],"call_completed")
        self.assertEqual(r["estimated_gas_units"],"21000")
        self.assertEqual(calls,["eth_chainId","eth_getCode","eth_call","eth_estimateGas"])
        with self.assertRaises(ValueError):preview("ethereum",OWNER,OTHER,str(1<<256),None,rpc)
    def test_market_index_filters_chain_and_token(self):
        good={"chainId":"ethereum","baseToken":{"address":ADDR},"quoteToken":{"address":OTHER},"dexId":"fixture","pairAddress":"0xpair","liquidity":{"usd":12},"volume":{"h24":4},"txns":{"h24":{"buys":2,"sells":1}}}
        r=indexed_market("ethereum",ADDR,lambda url:[good,{**good,"chainId":"base"},{**good,"baseToken":{"address":OTHER}}])
        self.assertEqual(r["indexed_pairs"],1)
        self.assertEqual(r["pairs"][0]["liquidity_usd"],12)
        self.assertEqual(indexed_market("ethereum",ADDR,lambda u:[])["indexed_pairs"],0)
    def test_security_index_retains_unknowns(self):
        r=indexed_security("ethereum",ADDR,lambda *x:{"result":{ADDR:{"is_mintable":"1","is_honeypot":"0"}}})
        states={f["key"]:f["state"] for f in r["fields"]}
        self.assertEqual(states["is_mintable"],"attention")
        self.assertEqual(states["is_honeypot"],"observed")
        self.assertEqual(states["is_open_source"],"unknown")
        self.assertEqual(indexed_security("solana",SOLANA)["status"],"not_supported")
    def test_enrichment_sources_separate(self):
        r=enriched_scan("ethereum",ADDR,fixture,lambda c,a:{"status":"unavailable"},lambda c,a:{"status":"available","fields":[]})
        self.assertEqual(r["summary"]["observed"],7)
        self.assertEqual(r["market_index"]["status"],"unavailable")
    def test_evm_reorganization_rejected(self):
        count=0
        def rpc(m,p):
            nonlocal count
            if m=="eth_getBlockByNumber":
                count+=1
                if count==2:return {"number":"0x123","hash":"0x"+"c"*64}
            return fixture(m,p)
        with self.assertRaises(RpcError):scan("ethereum",ADDR,rpc)
    def test_native_profile_and_genesis_gate(self):
        def native(m,p):return {"getblockchaininfo":{"profile":NATIVE_PROFILE,"height":7},"getblockhash":NATIVE_GENESIS,"getblock":{"hash":"example"}}[m]
        self.assertTrue(native_read("block","0",native)["connected"])
        with self.assertRaises(RpcError):native_read("status",transport=lambda m,p:{"profile":"dora"})
        with self.assertRaises(RpcError):native_read("status",transport=lambda m,p:{"profile":NATIVE_PROFILE} if m=="getblockchaininfo" else "wrong")

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/"data.sqlite")
    def tearDown(self):self.tmp.cleanup()
    def test_report_digest_and_unknown_transition(self):
        report=scan("ethereum",ADDR,fixture)
        saved=self.store.save_report(report)
        self.assertEqual(saved["digest"],digest(report))
        self.assertEqual(saved,self.store.report(saved["id"]))
        after=json.loads(canonical(report));after["findings"][1]["state"]="unknown";after["findings"][1]["value"]=None
        self.assertEqual(changes_between(report,after)[0]["type"],"visibility_changed")
    def test_workspace_and_acl(self):
        a,b=self.store.create_workspace(),self.store.create_workspace()
        self.assertEqual(self.store.workspace(a["token"]),a["id"])
        self.assertIsNone(self.store.workspace("fake"))
        r=self.store.save_report(scan("ethereum",ADDR,fixture))
        w=self.store.add_watch(a["id"],"ethereum",ADDR,r["id"])
        self.assertIsNone(self.store.watch(b["id"],w["id"]))
        self.assertFalse(self.store.remove_watch(b["id"],w["id"]))
        self.assertEqual(len(self.store.watches(a["id"])),1)
    def test_watch_diff_persistence(self):
        ws=self.store.create_workspace();r=scan("ethereum",ADDR,fixture)
        a=self.store.save_report(r);w=self.store.add_watch(ws["id"],"ethereum",ADDR,a["id"])
        r["findings"][1]["value"]=OTHER;b=self.store.save_report(r)
        self.assertEqual(len(self.store.update_watch(w,b)),1)
        self.assertEqual(len(self.store.alerts(ws["id"])),1)
        self.assertEqual(self.store.update_watch(w,b),[])
        self.assertTrue(self.store.remove_watch(ws["id"],w["id"]))
        self.assertEqual(self.store.alerts(ws["id"]),[])
    def test_moderation(self):
        ws=self.store.create_workspace()
        item={"chain":"ethereum","address":ADDR,"name":"Fixture","kind":"maintenance","website":"https://example.com","proof":"https://example.com/authorization","description":"Volunteer maintenance"}
        created=self.store.submit_listing(ws["id"],item)
        self.assertEqual(self.store.listings(),[])
        self.assertEqual(self.store.listings(ws["id"])[0]["status"],"pending")
        self.assertTrue(self.store.moderate(created["id"],"published"))
        self.assertEqual(self.store.listings()[0]["id"],created["id"])

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.app=Application(Path(cls.tmp.name)/"db.sqlite",scan_fn=lambda c,a:scan(c,a,fixture),admin_token="test-admin")
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler);cls.server.app=cls.app
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url="http://127.0.0.1:"+str(cls.server.server_port)
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()
    def req(self,path,method="GET",data=None,token=None):
        headers={}
        if data is not None:headers["Content-Type"]="application/json"
        if token:headers["Authorization"]="Bearer "+token
        try:
            with urlopen(Request(self.url+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers=headers),timeout=5) as r:return r.status,json.load(r)
        except HTTPError as e:return e.code,json.load(e)
    def test_http_end_to_end(self):
        status,ws=self.req("/api/workspaces","POST",{});self.assertEqual(status,200)
        token=ws["token"]
        status,report=self.req("/api/scan","POST",{"chain":"ethereum","address":ADDR});self.assertEqual(status,200)
        self.assertEqual(self.req("/api/reports/"+report["id"])[1],report)
        self.assertEqual(self.req("/api/watch","POST",{"chain":"ethereum","address":ADDR},token)[0],200)
        self.assertEqual(self.req("/api/workspace")[0],401)
        self.assertEqual(len(self.req("/api/workspace",token=token)[1]["watches"]),1)
        self.assertEqual(self.req("/api/projects","POST",{"chain":"ethereum","address":ADDR},token)[0],400)
        item={"chain":"ethereum","address":ADDR,"name":"Fixture","kind":"maintenance","website":"https://example.com","proof":"https://example.com/proof","description":"Test only","authorized":True}
        status,p=self.req("/api/projects","POST",item,token);self.assertEqual(status,200)
        self.assertEqual(self.req("/api/projects")[1]["projects"],[])
        self.assertEqual(self.req("/api/admin/listings/"+p["id"],"POST",{"status":"published"},token)[0],403)
        self.assertEqual(self.req("/api/admin/listings/"+p["id"],"POST",{"status":"published"},"test-admin")[0],200)
        self.assertEqual(len(self.req("/api/projects")[1]["projects"]),1)
    def test_provider_failure_and_input(self):
        status,data=self.req("/api/scan","POST",{"chain":"base","address":ADDR});self.assertEqual(status,502)
        self.assertNotIn("findings",data)
        self.assertEqual(self.req("/api/scan","POST",{"chain":"ethereum","address":"invalid"})[0],400)
    def test_static_security_headers(self):
        with urlopen(self.url+"/") as r:
            self.assertEqual(r.status,200)
            self.assertIn("frame-ancestors 'none'",r.headers["Content-Security-Policy"])
            self.assertIn(b"Chain Observatory",r.read())

if __name__=="__main__":unittest.main()
