"""Read-only chain observations. Never signs or broadcasts transactions."""
import hashlib
import json
import math
import os
import re
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlencode
from concurrent.futures import ThreadPoolExecutor

CHAINS = {
    "ethereum": {"name":"Ethereum","id":1,"url":"https://ethereum-rpc.publicnode.com","explorer":"https://etherscan.io/address/","symbol":"ETH"},
    "base": {"name":"Base","id":8453,"url":"https://mainnet.base.org","explorer":"https://basescan.org/address/","symbol":"ETH"},
    "bnb": {"name":"BNB Smart Chain","id":56,"url":"https://bsc-dataseed.bnbchain.org","explorer":"https://bscscan.com/address/","symbol":"BNB"},
    "solana": {"name":"Solana","id":None,"url":"https://api.mainnet.solana.com","explorer":"https://explorer.solana.com/address/","symbol":"SOL"},
}
METHODS = frozenset(("eth_chainId","eth_getBlockByNumber","eth_getCode","eth_call","eth_getStorageAt","eth_estimateGas",
                     "getGenesisHash","getAccountInfo",
                     "getblockchaininfo","getblockhash","getblock","gettransactionstatus","getaddressbalance"))
IMPL_SLOT = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
ADMIN_SLOT = "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"
ZERO = "0x" + "0"*40
BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
SOL_GENESIS = "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA","TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
NATIVE_PROFILE = "observatory-isolated-lab-v1"
NATIVE_GENESIS = "493b5706109845b43dfb76db44152a436898c511c8d7be178acceeea7d3334be"

class RpcError(RuntimeError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def valid_url(url, local=False):
    u=urlsplit(url)
    if not u.hostname or u.username or u.password or u.fragment:
        raise ValueError("Invalid configured RPC URL")
    if u.scheme != "https" and not (local and u.scheme=="http" and u.hostname=="127.0.0.1"):
        raise ValueError("RPC requires HTTPS (or explicitly local node HTTP)")
    return url

def rpc_call(url, method, params, token=None):
    if method not in METHODS:
        raise RpcError("RPC method not allowed")
    valid_url(url, local=method.startswith("get") and method in {"getblockchaininfo","getblockhash","getblock","gettransactionstatus","getaddressbalance"})
    headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"ChainObservatory/0.1"}
    if token:
        headers["Authorization"]="Bearer "+token
    data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params},separators=(",",":")).encode()
    try:
        with build_opener(NoRedirect()).open(Request(url,data=data,headers=headers),timeout=6) as response:
            raw=response.read(2_000_001)
        if len(raw)>2_000_000:
            raise RpcError("Provider response too large")
        value=json.loads(raw)
        if not isinstance(value,dict) or value.get("id")!=1 or "error" in value or "result" not in value:
            raise RpcError("Provider rejected the read or returned an invalid response")
        return value["result"]
    except RpcError:
        raise
    except (HTTPError, URLError, OSError, ValueError, TypeError) as exc:
        raise RpcError("RPC unavailable or malformed response") from exc

def endpoint(chain):
    return valid_url(os.environ.get("RPC_"+chain.upper(), CHAINS[chain]["url"]))

def address(chain,value):
    if chain not in CHAINS or not isinstance(value,str):
        raise ValueError("Select a supported chain and enter its address")
    value=value.strip()
    if chain!="solana":
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}",value):
            raise ValueError("Enter a 20-byte hexadecimal address beginning with 0x")
        return value.lower()
    if not 32<=len(value)<=44 or any(c not in BASE58 for c in value):
        raise ValueError("Enter a valid base58 Solana address")
    number=0
    for c in value: number=number*58+BASE58.index(c)
    size=(number.bit_length()+7)//8 + len(value)-len(value.lstrip("1"))
    if size!=32:
        raise ValueError("Solana public key must decode to 32 bytes")
    return value

def word(value):
    if not isinstance(value,str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}",value):
        raise RpcError("Unexpected ABI response")
    return int(value[2:],16)

def abi_address(value):
    n=word(value)
    if n >= 1<<160: raise RpcError("Unexpected address response")
    return "0x"+f"{n:040x}"

def abi_bool(value):
    n=word(value)
    if n not in (0,1): raise RpcError("Unexpected boolean response")
    return bool(n)

def hex_bytes(value):
    if not isinstance(value,str) or not re.fullmatch(r"0x(?:[0-9a-fA-F]{2})*",value):
        raise RpcError("Invalid bytecode")
    return bytes.fromhex(value[2:])

def finding(key,title,state,value,detail,method):
    return {"key":key,"title":title,"state":state,"value":value,"detail":detail,"method":method}

def unknown(key,title,method):
    return finding(key,title,"unknown",None,"Not confirmed by this read. Absence of a result does not establish safety.",method)

def timestamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())

def base_report(chain,addr,block,findings,kind):
    return {"chain":chain,"chain_name":CHAINS[chain]["name"],"address":addr,
            "observed_at":timestamp(),"block":block,"kind":kind,
            "explorer":CHAINS[chain]["explorer"]+addr,"findings":findings,
            "limitations":["Read-only snapshot, not an audit or safety guarantee.",
                          "Unobserved features, custom roles, transfer restrictions, fees, liquidity, beneficial holders and off-chain activity require additional evidence.",
                          "Provider data can be stale, incomplete or incorrect. Proxy/ABI probes do not prove implementation behavior."],
            "summary":{"observed":sum(x["state"]!="unknown" for x in findings),
                       "attention":sum(x["state"]=="attention" for x in findings),
                       "unknown":sum(x["state"]=="unknown" for x in findings)}}

def check_evm(call,chain):
    try: actual=int(call("eth_chainId",[]),16)
    except (ValueError,TypeError): raise RpcError("Invalid RPC chain identity")
    if actual!=CHAINS[chain]["id"]: raise RpcError("RPC chain identity mismatch")

def scan(chain, raw_address, transport=None):
    addr=address(chain,raw_address)
    call=transport or (lambda m,p:rpc_call(endpoint(chain),m,p))
    if chain=="solana":
        return scan_solana(addr,call)
    check_evm(call,chain)
    block=call("eth_getBlockByNumber",["latest",False])
    if not isinstance(block,dict) or not re.fullmatch(r"0x[0-9a-f]+", str(block.get("number"))):
        raise RpcError("Block snapshot unavailable")
    number=block["number"]
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}",str(block.get("hash"))):
        raise RpcError("Block hash unavailable")
    data=hex_bytes(call("eth_getCode",[addr,number]))
    context={"height":int(number,16),"hash":block.get("hash"),"finality":"latest (not final)"}
    if not data:
        return base_report(chain,addr,context,[finding("code","Runtime code","observed","none",
         "No runtime bytecode at this block. This may be an externally owned or undeployed address; not a safety verdict.","eth_getCode")],"no-runtime-code")
    checks=[("owner","Owner()","0x8da5cb5b",abi_address),
            ("supply","Total supply (base units)","0x18160ddd",word),
            ("decimals","Decimals","0x313ce567",word),
            ("paused","Paused()","0x5c975abb",abi_bool),
            ("implementation","EIP-1967 implementation",IMPL_SLOT,abi_address),
            ("proxy_admin","EIP-1967 admin",ADMIN_SLOT,abi_address)]
    out=[finding("code","Runtime code fingerprint","observed",hashlib.sha256(data).hexdigest(),
                 "SHA-256 of runtime bytecode returned by this provider (not source verification).","eth_getCode")]
    def probe(check):
        key,title,selector,decode=check
        storage=key in ("implementation","proxy_admin")
        method="eth_getStorageAt" if storage else "eth_call"
        try:
            raw=call(method,[addr,selector,number] if storage else [{"to":addr,"data":selector,"gas":"0x30d40"},number])
            val=decode(raw)
            if key=="decimals" and not 0<=val<=255: raise RpcError("Invalid decimals")
            state="observed"
            if key in ("owner","implementation","proxy_admin") and val!=ZERO:
                state="attention"
                detail="Nonzero value observed. Review actual permissions, proxy implementation and governance."
            elif key in ("owner","implementation","proxy_admin"):
                detail="Zero value observed; other owners, proxy patterns and roles may still exist."
            elif key=="paused":
                state="attention" if val else "observed"
                detail="Reported paused state; does not prove all transfer rules."
            else:
                detail="Value returned by a conventional ERC-20 method; not a maximum supply or proof of behavior."
            return finding(key,title,state,str(val) if type(val)==int else val,detail,method)
        except (RpcError, ValueError, TypeError, KeyError):
            return unknown(key,title,method)
    with ThreadPoolExecutor(max_workers=3) as pool:
        out.extend(pool.map(probe,checks))
    # Heights can reorganize between queries. Refuse an inconsistent snapshot.
    recheck=call("eth_getBlockByNumber",[number,False])
    if not isinstance(recheck,dict) or recheck.get("hash")!=block["hash"]:
        raise RpcError("Block reorganized during scan; retry")
    return base_report(chain,addr,context,out,"contract")

def scan_solana(addr,call):
    if call("getGenesisHash",[])!=SOL_GENESIS:
        raise RpcError("RPC cluster identity mismatch")
    res=call("getAccountInfo",[addr,{"encoding":"jsonParsed","commitment":"finalized"}])
    if not isinstance(res,dict) or not isinstance(res.get("context"),dict) or "value" not in res:
        raise RpcError("Invalid Solana account response")
    block={"height":res["context"].get("slot"),"hash":None,"finality":"finalized slot"}
    v=res["value"]
    if v is None:
        return base_report("solana",addr,block,[finding("account","Account existence","observed",False,"No account at the queried slot.","getAccountInfo")],"missing-account")
    if not isinstance(v,dict): raise RpcError("Invalid account")
    out=[finding("program","Account owner program","observed",v.get("owner"),"Program that owns this account; not a person's identity.","getAccountInfo")]
    data=v.get("data")
    parsed=data.get("parsed",{}) if isinstance(data,dict) else {}
    if not isinstance(parsed,dict):parsed={}
    if v.get("owner") not in TOKEN_PROGRAMS or parsed.get("type")!="mint" or not isinstance(parsed.get("info"),dict):
        out.append(unknown("mint","Parsed token mint","getAccountInfo"))
        return base_report("solana",addr,block,out,"account")
    info=parsed["info"]
    for key,title,field in (("mint_authority","Mint authority","mintAuthority"),("freeze_authority","Freeze authority","freezeAuthority"),("supply","Supply (base units)","supply"),("decimals","Decimals","decimals")):
        if field not in info:
            out.append(unknown(key,title,"getAccountInfo"))
            continue
        val=info[field]
        state="attention" if field.endswith("Authority") and val is not None else "observed"
        out.append(finding(key,title,state,val,"Current parsed mint field; token extensions and other program permissions are not assessed.","getAccountInfo"))
    extensions=info.get("extensions")
    if isinstance(extensions,list):
        names=[str(e.get("extension","unknown"))[:100] for e in extensions if isinstance(e,dict)]
        out.append(finding("extensions","Parsed token extensions","attention" if names else "observed",names,"Review transfer hooks, fees and authorities in detail.","getAccountInfo"))
    return base_report("solana",addr,block,out,"token-mint")

def preview(chain,sender,recipient,amount,token=None,transport=None):
    if chain not in CHAINS or chain=="solana": raise ValueError("Transaction preview supports EVM chains only")
    sender,recipient=address(chain,sender),address(chain,recipient)
    if not isinstance(amount,str) or not re.fullmatch(r"[0-9]{1,78}",amount) or not 0<int(amount)<1<<256:
        raise ValueError("Amount must be a positive integer in smallest units")
    value=int(amount)
    call=transport or (lambda m,p:rpc_call(endpoint(chain),m,p))
    check_evm(call,chain)
    if token:
        token=address(chain,token)
        if not hex_bytes(call("eth_getCode",[token,"latest"])):
            raise ValueError("Token address has no runtime code")
        tx={"from":sender,"to":token,"data":"0xa9059cbb"+recipient[2:].rjust(64,"0")+f"{value:064x}","value":"0x0"}
    else:
        tx={"from":sender,"to":recipient,"value":hex(value),"data":"0x"}
    outcome="unconfirmed"
    gas=None
    try:
        result=call("eth_call",[{**tx,"gas":"0x7a120"},"latest"])
        if token and result!="0x" and not abi_bool(result):
            outcome="returned_false"
        else:
            outcome="call_completed"
    except (RpcError,ValueError,TypeError):
        outcome="reverted_or_unavailable"
    try: gas=str(int(call("eth_estimateGas",[tx]),16))
    except (RpcError,ValueError,TypeError): pass
    return {"chain":chain,"from":sender,"recipient":recipient,"token":token,"amount_base_units":amount,
            "call_outcome":outcome,"estimated_gas_units":gas,"unsigned":True,
            "warning":"Simulation is not approval, signing or broadcast. Results may change and malicious behavior may be missed. Never enter a seed phrase or private key."}

def native_read(action,query=None,transport=None):
    url=os.environ.get("NATIVE_RPC_URL")
    token=os.environ.get("NATIVE_RPC_TOKEN")
    if not transport and (not url or not token):
        return {"connected":False,"network":"local development only","message":"Configure a verified isolated node to enable the native explorer."}
    call=transport or (lambda m,p:rpc_call(valid_url(url,local=True),m,p,token))
    info=call("getblockchaininfo",[])
    if not isinstance(info,dict) or info.get("profile")!=NATIVE_PROFILE or call("getblockhash",[0])!=NATIVE_GENESIS:
        raise RpcError("Refusing a node outside the approved isolated development profile")
    safe_info={k:info.get(k) for k in ("height","tip","bits","mempool","utxos")}
    result={"connected":True,"network":"local development only","info":safe_info}
    if action=="block":
        if not isinstance(query,str) or not re.fullmatch(r"[0-9]{1,10}|[0-9a-fA-F]{64}",query):
            raise ValueError("Enter block height or 64-character hash")
        digest=call("getblockhash",[int(query)]) if len(query)<11 and query.isdigit() else query
        result["block"]=call("getblock",[digest,True])
    elif action=="tx":
        if not isinstance(query,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",query): raise ValueError("Enter a transaction hash")
        result["transaction"]=call("gettransactionstatus",[query])
    elif action!="status": raise ValueError("Unknown explorer query")
    return result

# Independent enrichment from public indexing providers. These are not on-chain
# attestations, and missing values are never reported as a pass.
def external_json(url,token=None):
    valid_url(url)
    headers={"Accept":"application/json","User-Agent":"ChainObservatory/0.1"}
    if token:headers["Authorization"]="Bearer "+token
    try:
        with build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=6) as response:
            raw=response.read(2_000_001)
        if len(raw)>2_000_000:raise RpcError("Provider response too large")
        return json.loads(raw)
    except (HTTPError,URLError,OSError,ValueError,TypeError) as exc:
        raise RpcError("External index unavailable") from exc

def nonnegative(value):
    return value if type(value) in (int,float) and math.isfinite(value) and value>=0 else None

def indexed_market(chain,addr,get=external_json):
    slug="bsc" if chain=="bnb" else chain
    try:
        raw=get("https://api.dexscreener.com/token-pairs/v1/"+slug+"/"+addr)
        if not isinstance(raw,list):raise RpcError("Unexpected market index result")
        pairs=[]
        for p in raw:
            if not isinstance(p,dict) or p.get("chainId")!=slug:continue
            tokens=[p.get("baseToken"),p.get("quoteToken")]
            if not any(isinstance(t,dict) and isinstance(t.get("address"),str) and
                       (t["address"]==addr if chain=="solana" else t["address"].lower()==addr) for t in tokens):continue
            liq=p.get("liquidity");vol=p.get("volume");tx=p.get("txns")
            volume=nonnegative(vol.get("h24")) if isinstance(vol,dict) else None
            h24=tx.get("h24") if isinstance(tx,dict) else None
            pairs.append({"dex":str(p.get("dexId",""))[:80],"pair":str(p.get("pairAddress",""))[:100],
                          "liquidity_usd":nonnegative(liq.get("usd")) if isinstance(liq,dict) else None,
                          "pair_volume_24h_usd":volume,
                          "buys_24h":nonnegative(h24.get("buys")) if isinstance(h24,dict) else None,
                          "sells_24h":nonnegative(h24.get("sells")) if isinstance(h24,dict) else None})
        pairs.sort(key=lambda p:p["liquidity_usd"] or 0,reverse=True)
        return {"provider":"DEX Screener","status":"available","indexed_pairs":len(pairs),
                "pairs":pairs[:10],"observed_at":timestamp(),
                "limitation":"Indexed subset of pairs; no result does not mean no liquidity. Pair activity is provider-reported, not token-wide volume or owner verification."}
    except (RpcError,ValueError,TypeError):
        return {"provider":"DEX Screener","status":"unavailable","limitation":"No market claim made."}

def indexed_security(chain,addr,get=external_json):
    if chain=="solana":
        return {"provider":"GoPlus","status":"not_supported","limitation":"This integration currently supports EVM tokens only."}
    try:
        url="https://api.gopluslabs.io/api/v1/token_security/"+str(CHAINS[chain]["id"])+"?"+urlencode({"contract_addresses":addr})
        raw=get(url,os.environ.get("GOPLUS_TOKEN"))
        result=raw.get("result") if isinstance(raw,dict) else None
        item=result.get(addr) if isinstance(result,dict) else None
        if not isinstance(item,dict):raise RpcError("No indexed security result")
        fields=[]
        for key,title,risk in (("is_open_source","Source visibility","0"),("is_mintable","Mint capability","1"),
                               ("is_honeypot","Honeypot indicator","1"),("is_blacklisted","Blacklist capability","1"),
                               ("transfer_pausable","Transfer pause capability","1"),("owner_change_balance","Owner balance change capability","1"),
                               ("can_take_back_ownership","Ownership recovery capability","1")):
            value=item.get(key)
            state="unknown" if value not in ("0","1") else "attention" if value==risk else "observed"
            fields.append({"key":key,"title":title,"state":state,"value":value if value in ("0","1") else None})
        holders=item.get("holders")
        top=[]
        if isinstance(holders,list):
            for h in holders[:10]:
                if isinstance(h,dict) and isinstance(h.get("address"),str):
                    top.append({"address":h["address"][:100],"percent":str(h.get("percent",""))[:50],
                                "is_contract":str(h.get("is_contract",""))[:10]})
        return {"provider":"GoPlus","status":"available","fields":fields,"top_reported_holders":top,
                "observed_at":timestamp(),"limitation":"Third-party heuristic indicators, not a security audit. A negative flag is not a guarantee. Holder addresses do not establish beneficial ownership."}
    except (RpcError,ValueError,TypeError):
        return {"provider":"GoPlus","status":"unavailable","limitation":"No risk claim made."}

def enriched_scan(chain,raw_address,transport=None,market_fn=indexed_market,security_fn=indexed_security):
    report=scan(chain,raw_address,transport)
    if report["kind"] in ("contract","token-mint"):
        with ThreadPoolExecutor(max_workers=2) as pool:
            market=pool.submit(market_fn,chain,report["address"])
            security=pool.submit(security_fn,chain,report["address"])
            report["market_index"]=market.result()
            report["security_index"]=security.result()
    return report
