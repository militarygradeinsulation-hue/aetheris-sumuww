/* Standalone hosted implementation. No custody, signing or transaction broadcast. */
const C={
 ethereum:{name:"Ethereum",id:1,url:"https://ethereum-rpc.publicnode.com",explorer:"https://etherscan.io/address/"},
 base:{name:"Base",id:8453,url:"https://mainnet.base.org",explorer:"https://basescan.org/address/"},
 bnb:{name:"BNB Smart Chain",id:56,url:"https://bsc-dataseed.bnbchain.org",explorer:"https://bscscan.com/address/"},
 solana:{name:"Solana",url:"https://api.mainnet.solana.com",explorer:"https://explorer.solana.com/address/"}
};
const ZERO="0x"+"0".repeat(40),BASE58="123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const id=()=>crypto.randomUUID().replaceAll("-",""),now=()=>Math.floor(Date.now()/1000),stamp=()=>new Date().toISOString();
const canonical=x=>Array.isArray(x)?"["+x.map(canonical).join(",")+"]":x&&typeof x==="object"?"{"+Object.keys(x).sort().map(k=>JSON.stringify(k)+":"+canonical(x[k])).join(",")+"}":JSON.stringify(x);
async function sha(value){return [...new Uint8Array(await crypto.subtle.digest("SHA-256",typeof value==="string"?new TextEncoder().encode(value):value))].map(x=>x.toString(16).padStart(2,"0")).join("");}
class ApiError extends Error{constructor(status,message){super(message);this.status=status;}}
const err=(status,message)=>{throw new ApiError(status,message);};
const check=(condition,message="Invalid request")=>{if(!condition)err(400,message);};
const validId=x=>/^[a-f0-9]{32}$/.test(x);
function field(data,key,max,required=true){const v=data[key]??"";check(typeof v==="string"&&v.length<=max&&(!required||v.trim()),"Invalid "+key);return v.trim();}
function address(chain,a){
 check(Object.hasOwn(C,chain)&&typeof a==="string","Select supported chain");a=a.trim();
 if(chain!=="solana"){check(/^0x[0-9a-fA-F]{40}$/.test(a),"Enter a 20-byte address");return a.toLowerCase();}
 check(a.length>=32&&a.length<=44&&[...a].every(c=>BASE58.includes(c)),"Invalid Solana address");
 let n=0n;for(const c of a)n=n*58n+BigInt(BASE58.indexOf(c));
 const length=n===0n?0:Math.ceil(n.toString(2).length/8);check(length+(a.match(/^1*/)[0].length)===32,"Invalid Solana public key");return a;
}
function https(a){let u;try{u=new URL(a);}catch{err(400,"Invalid URL");}check(u.protocol==="https:"&&!u.username&&!u.password,"HTTPS URL required");return u.href;}
class ProviderError extends Error{}
async function getJson(url,options={}){
 const res=await fetch(url,{...options,redirect:"error",signal:AbortSignal.timeout(6500)});
 if(!res.ok)throw new ProviderError();
 const reader=res.body.getReader();let bytes=0,chunks=[];try{while(true){const r=await reader.read();if(r.done)break;bytes+=r.value.byteLength;if(bytes>2000000)throw new ProviderError();chunks.push(r.value);}}finally{await reader.cancel().catch(()=>{});}
 return JSON.parse(await new Blob(chunks).text());
}
function rpc(env,chain){return async(method,params)=>{
 try{const endpoint=new URL(env["RPC_"+chain.toUpperCase()]||C[chain].url);if(endpoint.protocol!=="https:"||endpoint.username||endpoint.password)throw new ProviderError();const out=await getJson(endpoint.href,{method:"POST",headers:{"Content-Type":"application/json","Accept":"application/json"},body:JSON.stringify({jsonrpc:"2.0",id:1,method,params})});if(out.id!==1||out.error||!("result" in out))throw new ProviderError();return out.result;}catch{throw new ProviderError();}
};}
function word(x){if(typeof x!=="string"||!/^0x[0-9a-fA-F]{64}$/.test(x))throw new ProviderError();return BigInt(x);}
function addrWord(x){let n=word(x);if(n>=1n<<160n)throw new ProviderError();return "0x"+n.toString(16).padStart(40,"0");}
function boolWord(x){let n=word(x);if(n!==0n&&n!==1n)throw new ProviderError();return n===1n;}
function bytes(x){if(typeof x!=="string"||!/^0x(?:[a-fA-F0-9]{2})*$/.test(x))throw new ProviderError();return Uint8Array.from(x.slice(2).match(/../g)||[],v=>parseInt(v,16));}
const finding=(key,title,state,value,detail,method)=>({key,title,state,value,detail,method});
const unknown=(key,title,method)=>finding(key,title,"unknown",null,"Not confirmed by this read. Absence of a result does not establish safety.",method);
const report=(chain,a,block,findings,kind)=>({chain,chain_name:C[chain].name,address:a,observed_at:stamp(),block,kind,explorer:C[chain].explorer+a,findings,limitations:["Read-only snapshot, not an audit or safety guarantee.","Unobserved features, custom roles, transfer restrictions, fees, beneficial owners and off-chain activity require additional evidence.","Provider data may be incomplete or incorrect. Proxy or ABI probes do not establish implementation behavior."],summary:{observed:findings.filter(f=>f.state!=="unknown").length,attention:findings.filter(f=>f.state==="attention").length,unknown:findings.filter(f=>f.state==="unknown").length}});
async function evmIdentity(call,chain){if(Number(await call("eth_chainId",[]))!==C[chain].id)throw new ProviderError();}
async function directScan(env,chain,a){
 const call=rpc(env,chain);
 if(chain==="solana"){
  if(await call("getGenesisHash",[])!=="5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d")throw new ProviderError();
  const r=await call("getAccountInfo",[a,{encoding:"jsonParsed",commitment:"finalized"}]);if(!Number.isInteger(r?.context?.slot)||!("value" in r))throw new ProviderError();
  const block={height:r.context.slot,hash:null,finality:"finalized slot"},v=r.value;
  if(v===null)return report(chain,a,block,[finding("account","Account existence","observed",false,"No account at queried slot.","getAccountInfo")],"missing-account");
  if(typeof v?.owner!=="string")throw new ProviderError();
  const f=[finding("program","Account owner program","observed",v.owner,"Program owner, not a person's identity.","getAccountInfo")],p=v.data?.parsed;
  if(!["TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA","TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"].includes(v.owner)||p?.type!=="mint"||!p.info){f.push(unknown("mint","Parsed token mint","getAccountInfo"));return report(chain,a,block,f,"account");}
  for(const [k,t,x] of [["mint_authority","Mint authority","mintAuthority"],["freeze_authority","Freeze authority","freezeAuthority"],["supply","Supply (base units)","supply"],["decimals","Decimals","decimals"]]){
   if(!(x in p.info))f.push(unknown(k,t,"getAccountInfo"));else f.push(finding(k,t,x.endsWith("Authority")&&p.info[x]!==null?"attention":"observed",p.info[x],"Current parsed mint field; other program permissions are not assessed.","getAccountInfo"));
  }
  if(Array.isArray(p.info.extensions)){const names=p.info.extensions.slice(0,100).map(e=>String(e.extension||"unknown").slice(0,100));f.push(finding("extensions","Parsed token extensions",names.length?"attention":"observed",names,"Review transfer fees, hooks and authorities.","getAccountInfo"));}
  return report(chain,a,block,f,"token-mint");
 }
 await evmIdentity(call,chain);
 const b=await call("eth_getBlockByNumber",["latest",false]);if(!/^0x[0-9a-f]+$/.test(b?.number)||!/^0x[a-fA-F0-9]{64}$/.test(b?.hash)||!Number.isSafeInteger(Number(b.number)))throw new ProviderError();
 const raw=bytes(await call("eth_getCode",[a,b.number])),block={height:Number(b.number),hash:b.hash,finality:"latest (not final)"};
 let f=[];
 if(!raw.length)f=[finding("code","Runtime code","observed","none","No runtime bytecode at this block; not a safety verdict.","eth_getCode")];
 else{
  f=[finding("code","Runtime code fingerprint","observed",await sha(raw),"SHA-256 of returned bytecode, not source verification.","eth_getCode")];
  const checks=[["owner","Owner()","0x8da5cb5b",addrWord],["supply","Total supply (base units)","0x18160ddd",word],["decimals","Decimals","0x313ce567",word],["paused","Paused()","0x5c975abb",boolWord],["implementation","EIP-1967 implementation","0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc",addrWord],["proxy_admin","EIP-1967 admin","0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103",addrWord]];
  f.push(...await Promise.all(checks.map(async([key,title,selector,decode])=>{
   const storage=["implementation","proxy_admin"].includes(key),method=storage?"eth_getStorageAt":"eth_call";
   try{let v=decode(await call(method,storage?[a,selector,b.number]:[{to:a,data:selector,gas:"0x30d40"},b.number]));if(key==="decimals"&&v>255n)throw new ProviderError();const authority=["owner","implementation","proxy_admin"].includes(key),state=(authority&&v!==ZERO||key==="paused"&&v===true)?"attention":"observed";return finding(key,title,state,typeof v==="bigint"?String(v):v,authority?"Conventional slot or method only; review actual roles and governance.":key==="paused"?"Reported paused state; not all transfer rules.":"Conventional method; not a maximum supply or proof of behavior.",method);}catch{return unknown(key,title,method);}
  })));
 }
 if((await call("eth_getBlockByNumber",[b.number,false]))?.hash!==b.hash)throw new ProviderError();
 return report(chain,a,block,f,raw.length?"contract":"no-runtime-code");
}
const num=x=>typeof x==="number"&&Number.isFinite(x)&&x>=0?x:null;
async function market(chain,a){
 try{let slug=chain==="bnb"?"bsc":chain;let raw=await getJson("https://api.dexscreener.com/token-pairs/v1/"+slug+"/"+a);if(!Array.isArray(raw))throw new ProviderError();let pairs=raw.filter(p=>p?.chainId===slug&&[p.baseToken,p.quoteToken].some(t=>typeof t?.address==="string"&&(chain==="solana"?t.address:t.address.toLowerCase())===a)).map(p=>({dex:String(p.dexId??"").slice(0,80),pair:String(p.pairAddress??"").slice(0,100),liquidity_usd:num(p.liquidity?.usd),pair_volume_24h_usd:num(p.volume?.h24),buys_24h:num(p.txns?.h24?.buys),sells_24h:num(p.txns?.h24?.sells)}));pairs.sort((a,b)=>(b.liquidity_usd??0)-(a.liquidity_usd??0));return {provider:"DEX Screener",status:"available",indexed_pairs:pairs.length,pairs:pairs.slice(0,10),observed_at:stamp(),limitation:"Indexed subset; no result does not establish absent liquidity. Pair activity is not token-wide."};}catch{return {provider:"DEX Screener",status:"unavailable",limitation:"No market claim made."};}
}
async function security(env,chain,a){
 if(chain==="solana")return{provider:"GoPlus",status:"not_supported",limitation:"EVM integration only."};
 try{const raw=await getJson("https://api.gopluslabs.io/api/v1/token_security/"+C[chain].id+"?contract_addresses="+a,{headers:env.GOPLUS_TOKEN?{Authorization:"Bearer "+env.GOPLUS_TOKEN}:{}}),it=raw?.result?.[a];if(!it||typeof it!=="object")throw new ProviderError();
 const fields=[["is_open_source","Source visibility","0"],["is_mintable","Mint capability","1"],["is_honeypot","Honeypot indicator","1"],["is_blacklisted","Blacklist capability","1"],["transfer_pausable","Transfer pause capability","1"],["owner_change_balance","Owner balance change capability","1"],["can_take_back_ownership","Ownership recovery capability","1"]].map(([key,title,risk])=>{const value=["0","1"].includes(it[key])?it[key]:null;return{key,title,value,state:value===null?"unknown":value===risk?"attention":"observed"};});
 return {provider:"GoPlus",status:"available",fields,top_reported_holders:Array.isArray(it.holders)?it.holders.slice(0,10).filter(h=>typeof h?.address==="string").map(h=>({address:h.address.slice(0,100),percent:String(h.percent??"").slice(0,50),is_contract:String(h.is_contract??"").slice(0,10)})):[],observed_at:stamp(),limitation:"Third-party heuristics, not an audit; holders are addresses, not verified beneficial owners."};
 }catch{return{provider:"GoPlus",status:"unavailable",limitation:"No risk claim made."};}
}
async function preview(env,data){
 const chain=field(data,"chain",20),sender=address(chain,field(data,"sender",100)),recipient=address(chain,field(data,"recipient",100)),amount=field(data,"amount",78),tokenRaw=field(data,"token",100,false);check(chain!=="solana"&&/^[0-9]{1,78}$/.test(amount),"EVM only; positive integer amount");const value=BigInt(amount);check(value>0n&&value<1n<<256n,"Amount out of range");
 const call=rpc(env,chain);await evmIdentity(call,chain);const token=tokenRaw?address(chain,tokenRaw):null;
 if(token)check(bytes(await call("eth_getCode",[token,"latest"])).length>0,"Token has no runtime code");
 const tx=token?{from:sender,to:token,data:"0xa9059cbb"+recipient.slice(2).padStart(64,"0")+value.toString(16).padStart(64,"0"),value:"0x0"}:{from:sender,to:recipient,data:"0x",value:"0x"+value.toString(16)};
 let outcome="reverted_or_unavailable",gas=null;
 try{let r=await call("eth_call",[{...tx,gas:"0x7a120"},"latest"]);outcome=token&&r!=="0x"&&!boolWord(r)?"returned_false":"call_completed";}catch{}
 try{gas=BigInt(await call("eth_estimateGas",[tx])).toString();}catch{}
 return{chain,from:sender,recipient,token,amount_base_units:amount,call_outcome:outcome,estimated_gas_units:gas,unsigned:true,warning:"Simulation only. No signing, approval or broadcast. Results may change; never enter private keys or seed phrases."};
}
function diffs(before,after){
 const get=r=>new Map([...r.findings,...(r.security_index?.status==="available"?r.security_index.fields.map(f=>({...f,key:"goplus:"+f.key,title:"GoPlus: "+f.title})):[])].map(f=>[f.key,f]));
 const a=get(before),b=get(after),out=[];for(const key of new Set([...a.keys(),...b.keys()])){const f=a.get(key),g=b.get(key),x=!!f&&f.state!=="unknown",y=!!g&&g.state!=="unknown";if(x!==y)out.push({key,title:(g||f).title,type:"visibility_changed",before:f?.state||"absent",after:g?.state||"absent"});else if(x&&y&&canonical(f.value)!==canonical(g.value))out.push({key,title:g.title,type:"value_changed",before:f.value,after:g.value});}return out;
}
const stmt=(db,s,...p)=>db.prepare(s).bind(...p),one=(db,s,...p)=>stmt(db,s,...p).first(),all=async(db,s,...p)=>(await stmt(db,s,...p).all()).results,run=(db,s,...p)=>stmt(db,s,...p).run();
async function quota(db,scope,key,limit,seconds){const t=now(),bucket=scope+":"+key+":"+Math.floor(t/seconds),r=await one(db,"INSERT INTO quota(bucket,count,expires) VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 RETURNING count",bucket,t+seconds*2);if(r.count>limit)err(429,"Beta rate limit reached; try again later");}
const unpack=r=>r?{...JSON.parse(r.body),id:r.id,digest:r.digest}:null;
async function scan(env,chain,a,ip){const db=env.DB;a=address(chain,a);const cached=await one(db,"SELECT id,body,digest FROM reports WHERE chain=? AND address=? AND created>=? ORDER BY created DESC LIMIT 1",chain,a,now()-120);if(cached)return unpack(cached);
 await quota(db,"scan","global",500,86400);await quota(db,"scan",ip,12,3600);
 let r=await directScan(env,chain,a);if(["contract","token-mint"].includes(r.kind)){[r.market_index,r.security_index]=await Promise.all([market(chain,a),security(env,chain,a)]);}
 const rid=id(),body=canonical(r),digest=await sha(body);await run(db,"INSERT INTO reports VALUES(?,?,?,?,?,?)",rid,chain,a,now(),body,digest);return{...r,id:rid,digest};
}
const listingCols="id,created,chain,address,name,kind,website,proof,description,status";
async function api(request,env,url){
 const db=env.DB,path=url.pathname,m=request.method;let data={},token=request.headers.get("Authorization")?.match(/^Bearer ([A-Za-z0-9_-]{20,100})$/)?.[1];
 if(m==="POST"){if(!request.headers.get("Content-Type")?.toLowerCase().startsWith("application/json"))err(415,"Use JSON");if(Number(request.headers.get("content-length"))>16384)err(413,"Body too large");const reader=request.body?.getReader();let size=0,chunks=[];if(reader){try{while(true){const r=await reader.read();if(r.done)break;size+=r.value.length;if(size>16384)err(413,"Body too large");chunks.push(r.value);}}finally{await reader.cancel().catch(()=>{});}}try{data=JSON.parse(await new Blob(chunks).text());}catch{err(400,"Invalid JSON");}check(data&&typeof data==="object"&&!Array.isArray(data),"JSON object required");}
 if(m==="GET"&&path==="/api/config")return{chains:Object.entries(C).map(([id,c])=>({id,name:c.name})),monitor_seconds:0,network:"Hosted read-only beta; manual watch refresh"};
 if(m==="GET"&&path==="/api/native")return{connected:false,network:"local development only",message:"Native development nodes are intentionally not connected to the public website."};
 if(!db)err(503,"Database not configured");
 const ip=(await sha(request.headers.get("CF-Connecting-IP")||"shared")).slice(0,32);
 // Fixed-window global and per-IP limits; bounded persistence. No raw IP stored.
 await quota(db,"api","global",10000,86400);await quota(db,"api",ip,120,60);
 if(Math.random()<.04)await run(db,"DELETE FROM quota WHERE expires<?",now());
 if(m==="POST"&&path==="/api/workspaces"){
  await quota(db,"workspace","global",200,86400);await quota(db,"workspace",ip,5,86400);
  const wid=id(),t=[...crypto.getRandomValues(new Uint8Array(32))].map(x=>x.toString(16).padStart(2,"0")).join("");await run(db,"INSERT INTO workspaces VALUES(?,?,?)",wid,await sha(t),now());return{id:wid,token:t};
 }
 if(m==="POST"&&path==="/api/scan")return scan(env,field(data,"chain",20),field(data,"address",100),ip);
 if(m==="GET"&&path.startsWith("/api/reports/")){const rid=path.split("/").at(-1),r=validId(rid)&&await one(db,"SELECT id,body,digest FROM reports WHERE id=?",rid);if(!r)err(404,"Report not found");return unpack(r);}
 if(m==="POST"&&path==="/api/preview"){await quota(db,"preview","global",300,86400);await quota(db,"preview",ip,8,3600);return preview(env,data);}
 if(m==="GET"&&path==="/api/projects")return{projects:await all(db,"SELECT "+listingCols+" FROM listings WHERE status='published' ORDER BY created DESC LIMIT 100")};
 if(path.startsWith("/api/admin/listings")){
  if(!env.ADMIN_TOKEN||env.ADMIN_TOKEN.length<32||!token||await sha(token)!==await sha(env.ADMIN_TOKEN))err(403,"Admin authorization required");
  if(m==="GET"&&path==="/api/admin/listings")return{projects:await all(db,"SELECT "+listingCols+" FROM listings ORDER BY created DESC LIMIT 100")};
  const rid=path.split("/").at(-1);if(m==="POST"&&validId(rid)){let status=field(data,"status",20);check(["published","rejected"].includes(status),"Invalid status");let r=await run(db,"UPDATE listings SET status=? WHERE id=?",status,rid);if(!r.meta.changes)err(404,"Listing not found");return{updated:true};}
  err(404,"Endpoint not found");
 }
 const workspace=token&&await one(db,"SELECT id FROM workspaces WHERE token_hash=?",await sha(token));if(!workspace)err(401,"Create or restore a workspace first");const wid=workspace.id;
 if(m==="GET"&&path==="/api/workspace"){const [watches,alerts,listings]=await Promise.all([all(db,"SELECT id,chain,address,last_report,checked,error FROM watches WHERE workspace=? ORDER BY checked DESC",wid),all(db,"SELECT id,watch,created,body,report FROM alerts WHERE workspace=? ORDER BY created DESC LIMIT 100",wid),all(db,"SELECT "+listingCols+" FROM listings WHERE workspace=? ORDER BY created DESC LIMIT 100",wid)]);return{watches,alerts:alerts.map(r=>({...r,body:JSON.parse(r.body)})),listings};}
 if(m==="POST"&&path==="/api/watch"){
  const chain=field(data,"chain",20),a=address(chain,field(data,"address",100)),existing=await one(db,"SELECT * FROM watches WHERE workspace=? AND chain=? AND address=?",wid,chain,a);if(existing)return existing;
  const r=await scan(env,chain,a,ip);await run(db,"INSERT OR IGNORE INTO watches(id,workspace,chain,address,last_report,checked) SELECT ?,?,?,?,?,? WHERE (SELECT COUNT(*) FROM watches WHERE workspace=?)<20",id(),wid,chain,a,r.id,now(),wid);
  const w=await one(db,"SELECT * FROM watches WHERE workspace=? AND chain=? AND address=?",wid,chain,a);if(!w)err(400,"Watch limit reached (20)");return w;
 }
 if(path.startsWith("/api/watch/")){
  const [, , , rid,action]=path.split("/");if(!validId(rid))err(404,"Watch not found");const w=await one(db,"SELECT * FROM watches WHERE id=? AND workspace=?",rid,wid);if(!w)err(404,"Watch not found");
  if(m==="DELETE"&&!action){await db.batch([stmt(db,"DELETE FROM alerts WHERE watch=? AND workspace=?",rid,wid),stmt(db,"DELETE FROM watches WHERE id=? AND workspace=?",rid,wid)]);return{removed:true};}
  if(m==="POST"&&action==="refresh"){
   if(now()-w.checked<120)err(429,"Wait two minutes between checks");const t=now(),claim=await run(db,"UPDATE watches SET checked=? WHERE id=? AND workspace=? AND checked=?",t,rid,wid,w.checked);if(!claim.meta.changes)err(429,"Check already running");
   try{const r=await scan(env,w.chain,w.address,ip),old=unpack(await one(db,"SELECT id,body,digest FROM reports WHERE id=?",w.last_report)),changes=old?diffs(old,r):[],batch=[];
    if(changes.length)batch.push(stmt(db,"INSERT INTO alerts SELECT ?,?,?,?,?,? WHERE EXISTS(SELECT 1 FROM watches WHERE id=? AND workspace=? AND checked=?)",id(),wid,rid,t,canonical(changes),r.id,rid,wid,t));
    batch.push(stmt(db,"UPDATE watches SET last_report=?,error=NULL WHERE id=? AND workspace=? AND checked=?",r.id,rid,wid,t));await db.batch(batch);return{report:r,changes};
   }catch(e){await run(db,"UPDATE watches SET error=? WHERE id=? AND workspace=? AND checked=?","Provider unavailable; no risk claim updated",rid,wid,t);throw e;}
  }
 }
 if(m==="POST"&&path==="/api/projects"){
  const chain=field(data,"chain",20),kind=field(data,"kind",30);check(["maintenance","acquisition","ownership-transfer","license"].includes(kind)&&data.authorized===true,"Authorization confirmation required");
  const rid=id(),r=await run(db,"INSERT INTO listings(id,workspace,created,chain,address,name,kind,website,proof,description) SELECT ?,?,?,?,?,?,?,?,?,? WHERE (SELECT COUNT(*) FROM listings WHERE workspace=?)<10",rid,wid,now(),chain,address(chain,field(data,"address",100)),field(data,"name",80),kind,https(field(data,"website",500)),https(field(data,"proof",500)),field(data,"description",1000),wid);
  if(!r.meta.changes)err(400,"Listing limit reached (10)");return{id:rid,status:"pending"};
 }
 err(404,"Endpoint not found");
}
const headers={"X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY","Permissions-Policy":"camera=(), microphone=(), geolocation=()","Content-Security-Policy":"default-src 'self';script-src 'self';style-src 'self';img-src 'self' data:;connect-src 'self';object-src 'none';base-uri 'none';frame-ancestors 'none';form-action 'self'","Cache-Control":"no-store"};
const json=(v,status=200)=>new Response(JSON.stringify(v),{status,headers:{...headers,"Content-Type":"application/json; charset=utf-8"}});
export default {async fetch(request,env){
 try{const url=new URL(request.url);if(request.method==="GET"&&Object.hasOwn(ASSETS,url.pathname)){const [type,body]=ASSETS[url.pathname];return new Response(body,{headers:{...headers,"Content-Type":type}});}if(!url.pathname.startsWith("/api/"))return json({error:"Not found"},404);return json(await api(request,env,url));}
 catch(e){return json({error:e instanceof ApiError?e.message:e instanceof ProviderError?"Chain provider unavailable or inconsistent; no scan result fabricated.":"Unexpected server failure"},e instanceof ApiError?e.status:e instanceof ProviderError?502:500);}
}};
