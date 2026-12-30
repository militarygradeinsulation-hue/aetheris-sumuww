"""Persistent public reports, private watchlists, change alerts and moderated listings."""
import contextlib
import hashlib
import json
import secrets
import sqlite3
import time
from pathlib import Path

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False)

def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()

def changes_between(before,after):
    def observations(report):
        data={f["key"]:f for f in report["findings"]}
        security=report.get("security_index",{})
        if security.get("status")=="available":
            for f in security.get("fields",[]):
                data["goplus:"+f["key"]]={**f,"title":"GoPlus: "+f["title"]}
        return data
    old,new=observations(before),observations(after)
    changes=[]
    for key in sorted(old.keys()|new.keys()):
        a,b=old.get(key),new.get(key)
        if not a or not b or a["state"]=="unknown" or b["state"]=="unknown":
            if bool(a and a["state"]!="unknown") != bool(b and b["state"]!="unknown"):
                changes.append({"key":key,"title":(b or a)["title"],"type":"visibility_changed",
                                "before":a["state"] if a else "absent","after":b["state"] if b else "absent"})
        elif a["value"]!=b["value"]:
            changes.append({"key":key,"title":b["title"],"type":"value_changed","before":a["value"],"after":b["value"]})
    return changes

class Store:
    def __init__(self,path):
        self.path=str(path)
        Path(path).parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,chain TEXT NOT NULL,address TEXT NOT NULL,created INTEGER NOT NULL,body TEXT NOT NULL,digest TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS report_lookup ON reports(chain,address,created DESC);
            CREATE TABLE IF NOT EXISTS workspaces(id TEXT PRIMARY KEY,token_hash TEXT UNIQUE NOT NULL,created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS watches(id TEXT PRIMARY KEY,workspace TEXT NOT NULL REFERENCES workspaces(id),chain TEXT NOT NULL,address TEXT NOT NULL,last_report TEXT REFERENCES reports(id),checked INTEGER NOT NULL DEFAULT 0,error TEXT,UNIQUE(workspace,chain,address));
            CREATE TABLE IF NOT EXISTS alerts(id TEXT PRIMARY KEY,workspace TEXT NOT NULL REFERENCES workspaces(id),watch TEXT NOT NULL REFERENCES watches(id) ON DELETE CASCADE,created INTEGER NOT NULL,body TEXT NOT NULL,report TEXT REFERENCES reports(id));
            CREATE TABLE IF NOT EXISTS listings(id TEXT PRIMARY KEY,workspace TEXT NOT NULL REFERENCES workspaces(id),created INTEGER NOT NULL,chain TEXT NOT NULL,address TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,website TEXT NOT NULL,proof TEXT NOT NULL,description TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending');
            """)
    @contextlib.contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=10)
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db: yield db
        finally:
            db.close()
    def create_workspace(self):
        token=secrets.token_urlsafe(32)
        id=secrets.token_hex(16)
        with self.db() as db:
            db.execute("INSERT INTO workspaces VALUES(?,?,?)",(id,hashlib.sha256(token.encode()).hexdigest(),int(time.time())))
        return {"id":id,"token":token}
    def workspace(self,token):
        if not isinstance(token,str) or len(token)>100:return None
        with self.db() as db:
            row=db.execute("SELECT id FROM workspaces WHERE token_hash=?",(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        return row["id"] if row else None
    def save_report(self,report):
        rid=secrets.token_hex(16)
        fp=digest(report)
        with self.db() as db:
            db.execute("INSERT INTO reports VALUES(?,?,?,?,?,?)",(rid,report["chain"],report["address"],int(time.time()),canonical(report),fp))
        return {**report,"id":rid,"digest":fp}
    def report(self,rid):
        with self.db() as db: row=db.execute("SELECT body,digest FROM reports WHERE id=?",(rid,)).fetchone()
        if not row:return None
        return {**json.loads(row["body"]),"id":rid,"digest":row["digest"]}
    def latest(self,chain,addr,max_age=None):
        with self.db() as db:
            row=db.execute("SELECT id,created FROM reports WHERE chain=? AND address=? ORDER BY created DESC,rowid DESC LIMIT 1",(chain,addr)).fetchone()
        if not row or (max_age is not None and time.time()-row["created"]>max_age): return None
        return self.report(row["id"])
    def add_watch(self,workspace,chain,addr,rid):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM watches WHERE workspace=?",(workspace,)).fetchone()[0]>=20:
                raise ValueError("Workspace watch limit reached (20)")
            id=secrets.token_hex(16)
            db.execute("INSERT OR IGNORE INTO watches(id,workspace,chain,address,last_report,checked) VALUES(?,?,?,?,?,?)",(id,workspace,chain,addr,rid,int(time.time())))
            row=db.execute("SELECT * FROM watches WHERE workspace=? AND chain=? AND address=?",(workspace,chain,addr)).fetchone()
        return dict(row)
    def watches(self,workspace):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT id,chain,address,last_report,checked,error FROM watches WHERE workspace=? ORDER BY checked DESC",(workspace,))]
    def watch(self,workspace,wid):
        with self.db() as db: row=db.execute("SELECT * FROM watches WHERE workspace=? AND id=?",(workspace,wid)).fetchone()
        return dict(row) if row else None
    def remove_watch(self,workspace,wid):
        with self.db() as db: return db.execute("DELETE FROM watches WHERE workspace=? AND id=?",(workspace,wid)).rowcount==1
    def due(self,age,limit=10):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM watches WHERE checked<=? ORDER BY checked LIMIT ?",(int(time.time())-age,limit))]
    def update_watch(self,watch,report=None,error=None):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current=db.execute("SELECT * FROM watches WHERE id=?",(watch["id"],)).fetchone()
            if not current or current["last_report"]!=watch["last_report"] or current["checked"]!=watch["checked"]:
                return []
            now=int(time.time())
            if error:
                db.execute("UPDATE watches SET checked=?,error=? WHERE id=?",(now,error,watch["id"]))
                return []
            row=db.execute("SELECT body FROM reports WHERE id=?",(current["last_report"],)).fetchone()
            diffs=changes_between(json.loads(row["body"]),report) if row else []
            if diffs:
                db.execute("INSERT INTO alerts VALUES(?,?,?,?,?,?)",(secrets.token_hex(16),watch["workspace"],watch["id"],now,canonical(diffs),report["id"]))
            db.execute("UPDATE watches SET last_report=?,checked=?,error=NULL WHERE id=?",(report["id"],now,watch["id"]))
            return diffs
    def alerts(self,workspace):
        with self.db() as db:
            return [{**dict(r),"body":json.loads(r["body"])} for r in db.execute("SELECT id,watch,created,body,report FROM alerts WHERE workspace=? ORDER BY created DESC LIMIT 100",(workspace,))]
    def submit_listing(self,workspace,data):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM listings WHERE workspace=?",(workspace,)).fetchone()[0]>=10:
                raise ValueError("Workspace listing limit reached (10)")
            rid=secrets.token_hex(16)
            db.execute("INSERT INTO listings(id,workspace,created,chain,address,name,kind,website,proof,description) VALUES(?,?,?,?,?,?,?,?,?,?)",(rid,workspace,int(time.time()),*(data[k] for k in ("chain","address","name","kind","website","proof","description"))))
        return {"id":rid,"status":"pending"}
    def listings(self,workspace=None,admin=False):
        columns="id,created,chain,address,name,kind,website,proof,description,status"
        with self.db() as db:
            if admin: rows=db.execute("SELECT "+columns+" FROM listings ORDER BY created DESC LIMIT 100")
            elif workspace: rows=db.execute("SELECT "+columns+" FROM listings WHERE workspace=? ORDER BY created DESC LIMIT 100",(workspace,))
            else: rows=db.execute("SELECT "+columns+" FROM listings WHERE status='published' ORDER BY created DESC LIMIT 100")
            return [dict(r) for r in rows]
    def moderate(self,rid,status):
        if status not in ("published","rejected"): raise ValueError("Choose published or rejected")
        with self.db() as db:
            return db.execute("UPDATE listings SET status=? WHERE id=?",(status,rid)).rowcount==1
