"""Dependency-free local web app; use TLS reverse proxy for a hosted pilot."""
import hmac
import json
import os
import re
import sys
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import scanner
from store import Store

ROOT=Path(__file__).resolve().parent
MAX_BODY=16384
ID=re.compile(r"[a-f0-9]{32}\Z")
LIST_TYPES={"maintenance","acquisition","ownership-transfer","license"}
STATIC={"/":("index.html","text/html; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8")}

class ApiError(Exception):
    def __init__(self,status,message): self.status=status; self.message=message

def string(data,key,maxlen,required=True):
    val=data.get(key,"")
    if not isinstance(val,str) or len(val)>maxlen or (required and not val.strip()):
        raise ValueError("Invalid "+key)
    return val.strip()

def link(data,key):
    value=string(data,key,500)
    u=urlsplit(value)
    if u.scheme!="https" or not u.hostname or u.username or u.password:
        raise ValueError("Use an HTTPS link for "+key)
    return value

class Application:
    def __init__(self,db,scan_fn=scanner.enriched_scan,preview_fn=scanner.preview,native_fn=scanner.native_read,admin_token=None):
        self.store=Store(db)
        self.scan_fn=scan_fn
        self.preview_fn=preview_fn
        self.native_fn=native_fn
        self.admin_token=admin_token
        self.limiter=threading.Lock()
        self.request_times=defaultdict(deque)
        self.scan_slots=threading.BoundedSemaphore(4)
        self.monitor_lock=threading.Lock()
    def permit(self,ip,kind,limit,window=60):
        current=time.monotonic()
        with self.limiter:
            if len(self.request_times)>5000:
                expired=[k for k,v in self.request_times.items() if not v or v[-1]<current-60]
                for k in expired: del self.request_times[k]
                if len(self.request_times)>5000: raise ApiError(503,"Too many active clients")
            bucket=self.request_times[(ip,kind)]
            while bucket and bucket[0]<current-window: bucket.popleft()
            if len(bucket)>=limit: raise ApiError(429,"Rate limit reached; try later")
            bucket.append(current)
    def workspace(self,token):
        wid=self.store.workspace(token)
        if not wid: raise ApiError(401,"Create or restore a workspace first")
        return wid
    def admin(self,token):
        if not self.admin_token or not token or not hmac.compare_digest(token,self.admin_token):
            raise ApiError(403,"Admin authorization required")
    def scan(self,chain,raw,cached=True):
        addr=scanner.address(chain,raw)
        previous=self.store.latest(chain,addr,max_age=120) if cached else None
        if previous:return previous
        if not self.scan_slots.acquire(blocking=False): raise ApiError(503,"Scan capacity is busy; retry soon")
        try:
            report=self.scan_fn(chain,addr)
            return self.store.save_report(report)
        finally: self.scan_slots.release()
    def refresh(self,watch):
        try:
            report=self.scan(watch["chain"],watch["address"])
            return {"report":report,"changes":self.store.update_watch(watch,report=report)}
        except (scanner.RpcError,ApiError,ValueError):
            self.store.update_watch(watch,error="Provider unavailable; no risk claim updated")
            raise
    def monitor_once(self,age):
        if not self.monitor_lock.acquire(blocking=False):return 0
        try:
            count=0
            for watch in self.store.due(age,limit=10):
                try:self.refresh(watch)
                except (scanner.RpcError,ApiError,ValueError):pass
                count+=1
            return count
        finally:self.monitor_lock.release()

    def api(self,method,path,query,data,token,ip):
        self.permit(ip,"api",90)
        if method=="GET" and path=="/api/config":
            return {"chains":[{"id":k,"name":v["name"]} for k,v in scanner.CHAINS.items()],
                    "network":"public-chain security reads; native coin remains isolated",
                    "monitor_seconds":int(os.environ.get("MONITOR_SECONDS","300"))}
        if method=="POST" and path=="/api/workspaces":
            self.permit(ip,"workspace",4)
            return self.store.create_workspace()
        if method=="POST" and path=="/api/scan":
            self.permit(ip,"scan",8)
            return self.scan(string(data,"chain",20),string(data,"address",100))
        if method=="GET" and path.startswith("/api/reports/"):
            rid=path.rsplit("/",1)[1]
            result=self.store.report(rid) if ID.fullmatch(rid) else None
            if not result:raise ApiError(404,"Report not found")
            return result
        if method=="POST" and path=="/api/preview":
            self.permit(ip,"preview",6)
            if not self.scan_slots.acquire(blocking=False):raise ApiError(503,"Preview capacity is busy; retry soon")
            try:
                return self.preview_fn(string(data,"chain",20),string(data,"sender",100),string(data,"recipient",100),string(data,"amount",78),string(data,"token",100,False) or None)
            finally:self.scan_slots.release()
        if method=="GET" and path=="/api/native":
            self.permit(ip,"native",15)
            if not self.scan_slots.acquire(blocking=False):raise ApiError(503,"Explorer busy")
            try:return self.native_fn(query.get("action",["status"])[0],query.get("q",[None])[0])
            finally:self.scan_slots.release()
        if method=="GET" and path=="/api/projects":
            return {"projects":self.store.listings()}
        if path=="/api/workspace" and method=="GET":
            wid=self.workspace(token)
            return {"watches":self.store.watches(wid),"alerts":self.store.alerts(wid),"listings":self.store.listings(workspace=wid)}
        if path=="/api/watch" and method=="POST":
            wid=self.workspace(token)
            self.permit(ip,"scan",8)
            chain=string(data,"chain",20)
            addr=scanner.address(chain,string(data,"address",100))
            report=self.scan(chain,addr)
            return self.store.add_watch(wid,chain,addr,report["id"])
        if path.startswith("/api/watch/"):
            tail=path[len("/api/watch/"):].split("/")
            wid=self.workspace(token)
            if not ID.fullmatch(tail[0]):raise ApiError(404,"Watch not found")
            watch=self.store.watch(wid,tail[0])
            if not watch:raise ApiError(404,"Watch not found")
            if method=="DELETE" and len(tail)==1:
                return {"removed":self.store.remove_watch(wid,tail[0])}
            if method=="POST" and tail[1:]==["refresh"]:
                if time.time()-watch["checked"]<120:raise ApiError(429,"Wait two minutes between manual refreshes")
                self.permit(ip,"scan",8)
                return self.refresh(watch)
        if method=="POST" and path=="/api/projects":
            wid=self.workspace(token)
            chain=string(data,"chain",20)
            kind=string(data,"kind",30)
            if kind not in LIST_TYPES:raise ValueError("Invalid listing type")
            if data.get("authorized") is not True:raise ValueError("Confirm that you are authorized to submit this project")
            item={"chain":chain,"address":scanner.address(chain,string(data,"address",100)),
                  "name":string(data,"name",80),"kind":kind,"website":link(data,"website"),"proof":link(data,"proof"),
                  "description":string(data,"description",1000)}
            return self.store.submit_listing(wid,item)
        if method=="GET" and path=="/api/admin/listings":
            self.admin(token)
            return {"projects":self.store.listings(admin=True)}
        if method=="POST" and path.startswith("/api/admin/listings/"):
            self.admin(token)
            rid=path.rsplit("/",1)[1]
            if not ID.fullmatch(rid) or not self.store.moderate(rid,string(data,"status",20)):
                raise ApiError(404,"Listing not found")
            return {"updated":True}
        raise ApiError(404,"Endpoint not found")

class Handler(BaseHTTPRequestHandler):
    server_version="ChainObservatory/0.1"
    def setup(self):
        super().setup()
        self.connection.settimeout(25)
    def end_headers(self):
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy","default-src 'self';script-src 'self';style-src 'self';img-src 'self' data:;connect-src 'self';object-src 'none';base-uri 'none';frame-ancestors 'none';form-action 'self'")
        self.send_header("Cache-Control","no-store")
        super().end_headers()
    def send_json(self,status,body):
        payload=json.dumps(body,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
    def do_GET(self):self.dispatch("GET")
    def do_POST(self):self.dispatch("POST")
    def do_DELETE(self):self.dispatch("DELETE")
    def dispatch(self,method):
        parts=urlsplit(self.path)
        path=parts.path
        if method=="GET" and path in STATIC:
            filename,mime=STATIC[path]
            raw=(ROOT/"static"/filename).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if not path.startswith("/api/"):
            self.send_json(404,{"error":"Not found"});return
        try:
            data={}
            if method=="POST":
                if self.headers.get("Content-Type","").split(";")[0].lower()!="application/json":
                    raise ApiError(415,"Use application/json")
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=MAX_BODY:raise ApiError(413,"Request too large or empty")
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict):raise ValueError("Provide a JSON object")
            header=self.headers.get("Authorization","")
            token=header[7:] if header.startswith("Bearer ") else None
            body=self.server.app.api(method,path,parse_qs(parts.query,max_num_fields=10),data,token,self.client_address[0])
            self.send_json(200,body)
        except ApiError as e:self.send_json(e.status,{"error":e.message})
        except scanner.RpcError:self.send_json(502,{"error":"Chain provider unavailable or inconsistent; no scan result was fabricated."})
        except (ValueError,TypeError,KeyError):self.send_json(400,{"error":"Invalid request or input"})
        except Exception:
            self.send_json(500,{"error":"Unexpected server failure"})
    def log_message(self,format,*args):
        # Do not log tokens, addresses or user-submitted links.
        sys.stderr.write("HTTP request processed\n")

def serve():
    admin=os.environ.get("ADMIN_TOKEN")
    if admin and len(admin)<32:raise ValueError("ADMIN_TOKEN must be at least 32 characters")
    app=Application(os.environ.get("DB_PATH",str(ROOT/"data"/"observatory.sqlite")),admin_token=admin)
    host=os.environ.get("HOST","127.0.0.1")
    port=int(os.environ.get("PORT","8080"))
    interval=int(os.environ.get("MONITOR_SECONDS","300"))
    if interval and interval<120:raise ValueError("MONITOR_SECONDS must be zero or at least 120")
    if interval:
        def loop():
            while True:
                time.sleep(min(interval,60))
                try:app.monitor_once(interval)
                except Exception:sys.stderr.write("Monitoring cycle failed\n")
        threading.Thread(target=loop,daemon=True,name="watch-monitor").start()
    with ThreadingHTTPServer((host,port),Handler) as server:
        server.app=app
        print(f"Chain Observatory listening on {host}:{port}",flush=True)
        server.serve_forever()

if __name__=="__main__":serve()
