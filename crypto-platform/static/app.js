"use strict";
const $=id=>document.getElementById(id);
const mk=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined&&text!==null)e.textContent=String(text);if(cls)e.className=cls;return e;};
const add=(p,...children)=>{p.append(...children);return p;};
const btn=(text,fn,cls="secondary small")=>{const el=mk("button",text,"btn "+cls);el.type="button";el.addEventListener("click",()=>run(el,fn));return el;};
const link=(text,url)=>{const a=mk("a",text);const u=new URL(url,location.origin);if(u.protocol!=="https:"&&u.origin!==location.origin)return mk("span","Link unavailable");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";return a;};
const getform=form=>Object.fromEntries(new FormData(form).entries());
let workspaceToken=localStorage.getItem("observatory_workspace")||"";
let workingChains=[{id:"ethereum",name:"Ethereum"},{id:"base",name:"Base"},{id:"bnb",name:"BNB Smart Chain"},{id:"solana",name:"Solana"}];
let currentReport=null;
function notice(message,error=false){$("notice").replaceChildren(message?mk("div",message,error?"error":"success"):document.createTextNode(""));if(message)window.scrollTo({top:0,behavior:"smooth"});}
async function api(path,{method="GET",data,auth=false,token}={}){
 const headers={Accept:"application/json"};if(data!==undefined)headers["Content-Type"]="application/json";
 const credential=token??(auth?workspaceToken:"");if(credential)headers.Authorization="Bearer "+credential;
 const res=await fetch(path,{method,headers,body:data===undefined?undefined:JSON.stringify(data)});
 const val=await res.json();if(!res.ok)throw new Error(val.error||"Request failed");return val;
}
async function run(button,fn){
 const old=button.textContent;button.disabled=true;button.textContent="Working…";
 try{await fn();}catch(e){notice(e.message||"Request failed",true);}
 finally{button.disabled=false;button.textContent=old;}
}
function onForm(id,fn){const form=$(id);form.addEventListener("submit",e=>{e.preventDefault();const button=form.querySelector("button[type=submit]");const data=getform(form);run(button,()=>fn(data,form));});}
function empty(target,text){target.replaceChildren(mk("div",text,"empty"));}
function useToken(token){workspaceToken=token;if(token)localStorage.setItem("observatory_workspace",token);else localStorage.removeItem("observatory_workspace");$("workspace-button").textContent=token?"Workspace":"Create workspace";}
async function ensureWorkspace(){if(workspaceToken)return;const data=await api("/api/workspaces",{method:"POST",data:{}});useToken(data.token);notice("Workspace created. Save your access token in Workspace.");}
async function copy(text){if(!navigator.clipboard)throw new Error("Clipboard requires a secure connection. Select and copy manually.");await navigator.clipboard.writeText(text);notice("Copied.");}
function showWorkspace(){
 const state=$("workspace-state");state.replaceChildren();
 if(workspaceToken){
   add(state,mk("p","Your access token","muted"),mk("pre",workspaceToken),add(mk("div",null,"action-row"),btn("Copy token",()=>copy(workspaceToken)),btn("Disconnect this device",async()=>{useToken("");showWorkspace();await refreshWorkspace();notice("Workspace disconnected.");})));
 }else add(state,btn("Create new workspace",async()=>{await ensureWorkspace();showWorkspace();await refreshWorkspace();},"primary"));
}
$("workspace-button").addEventListener("click",()=>{showWorkspace();$("workspace-dialog").showModal();});
onForm("restore-workspace",async(data,form)=>{await api("/api/workspace",{token:data.token.trim()});useToken(data.token.trim());form.reset();showWorkspace();await refreshWorkspace();notice("Workspace restored.");});
function setPage(name){
 for(const section of document.querySelectorAll(".page"))section.hidden=section.id!=="page-"+name;
 for(const item of document.querySelectorAll(".nav")){const active=item.dataset.page===name;item.classList.toggle("active",active);if(active)item.setAttribute("aria-current","page");else item.removeAttribute("aria-current");}
 if(name==="watch")refreshWorkspace().catch(e=>notice(e.message,true));
 if(name==="market")Promise.all([loadMarket(),refreshWorkspace()]).catch(e=>notice(e.message,true));
 if(name==="native")loadNative().catch(e=>notice(e.message,true));
 window.scrollTo({top:0,behavior:"instant"});
}
for(const item of document.querySelectorAll(".nav"))item.addEventListener("click",()=>setPage(item.dataset.page));
function fillChains(){for(const sel of document.querySelectorAll(".chain-select,.evm-select")){const prev=sel.value;sel.replaceChildren(...workingChains.filter(c=>!sel.classList.contains("evm-select")||c.id!=="solana").map(c=>{const o=mk("option",c.name);o.value=c.id;return o;}));if(prev)sel.value=prev;}}
function labelFor(chain){return workingChains.find(c=>c.id===chain)?.name||chain;}
const valueText=v=>v===null||v===undefined?"Not available":typeof v==="object"?JSON.stringify(v):String(v);
function renderReport(report){
 currentReport=report;const results=$("scan-result");results.replaceChildren();
 const header=mk("div",null,"panel");
 const heading=add(mk("div",null,"report-head"),add(mk("div"),mk("h2","Project Trust Passport"),mk("p",report.chain_name+" · "+report.kind,"muted"),mk("p",report.address,"break")),link("View on-chain ↗",report.explorer));
 const metrics=mk("div",null,"metric-grid");
 for(const [key,label] of [["observed","Observed fields"],["attention","Review flags"],["unknown","Unknown checks"]])add(metrics,add(mk("div",null,"metric "+key),mk("strong",report.summary[key]),mk("span",label)));
 add(header,heading,mk("p","Snapshot "+report.block.height+" · "+report.block.finality+" · "+report.observed_at,"muted"),metrics,mk("p","Report SHA-256: "+report.digest,"break"),mk("p","The digest identifies this saved report; it is not a blockchain timestamp or audit certification.","muted"));
 add(header,add(mk("div",null,"action-row"),btn("Copy report link",()=>copy(location.origin+"/?report="+report.id)),btn("Watch this project",async()=>{await ensureWorkspace();await api("/api/watch",{method:"POST",auth:true,data:{chain:report.chain,address:report.address}});notice("Project added to watchlist.");await refreshWorkspace();}),btn("Export JSON",async()=>{const blob=new Blob([JSON.stringify(report,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="report-"+report.id+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);})));
 const rows=add(mk("div",null,"panel"),mk("h2","Observed evidence"));
 for(const f of report.findings)add(rows,add(mk("div",null,"summary-item"),add(mk("div"),mk("span",f.state==="attention"?"Review":f.state,"status "+f.state)),add(mk("div"),mk("h3",f.title),mk("p",valueText(f.value),"break"),mk("p",f.detail,"muted"),mk("p","Source method: "+f.method,"muted"))));
 const limitations=add(mk("div",null,"caution"),mk("strong","Limits of this report"));const ul=mk("ul");for(const l of report.limitations)add(ul,mk("li",l));add(limitations,ul);
 add(results,header,rows);
 if(report.market_index){
  const m=report.market_index, market=add(mk("div",null,"panel"),mk("h2","Indexed liquidity & activity"),mk("p",m.provider+" · "+m.status,"muted"));
  if(m.status==="available"){
    add(market,mk("p",m.indexed_pairs+" indexed pair(s). Showing up to 10 ranked by provider-reported liquidity.","muted"));
    for(const p of m.pairs){add(market,add(mk("div",null,"summary-item"),add(mk("div"),mk("h3",p.dex),mk("span","Indexed pair","status observed")),add(mk("div"),mk("p",p.pair,"break"),mk("p","Liquidity USD: "+valueText(p.liquidity_usd)+" · Pair volume 24h USD: "+valueText(p.pair_volume_24h_usd)),mk("p","Buys: "+valueText(p.buys_24h)+" · Sells: "+valueText(p.sells_24h),"muted"))));}
  }add(market,mk("p",m.limitation,"muted"));add(results,market);
 }
 if(report.security_index){
  const s=report.security_index, sec=add(mk("div",null,"panel"),mk("h2","Third-party risk indicators"),mk("p",s.provider+" · "+s.status,"muted"));
  if(s.status==="available"){
   for(const f of s.fields)add(sec,add(mk("div",null,"summary-item"),add(mk("div"),mk("span",f.state==="attention"?"Review":f.state,"status "+f.state)),add(mk("div"),mk("h3",f.title),mk("p",f.value==="1"?"Provider reports yes":f.value==="0"?"Provider reports no":"Unknown","muted"))));
   if(s.top_reported_holders.length){add(sec,mk("h3","Reported holder addresses"));for(const h of s.top_reported_holders)add(sec,mk("p",h.address+" · share: "+h.percent+" (provider fraction)","break"));}
  }add(sec,mk("p",s.limitation,"muted"));add(results,sec);
 }
 add(results,limitations);
}
async function loadReport(id){setPage("scan");const report=await api("/api/reports/"+encodeURIComponent(id));renderReport(report);}
onForm("scan-form",async data=>{notice("");const report=await api("/api/scan",{method:"POST",data});renderReport(report);});
onForm("watch-form",async(data,form)=>{await ensureWorkspace();await api("/api/watch",{method:"POST",auth:true,data});form.reset();notice("Address added to your watchlist.");await refreshWorkspace();});
async function refreshWorkspace(){
 if(!workspaceToken){empty($("watches"),"Create a workspace to monitor projects.");empty($("alerts"),"No alerts yet.");empty($("submissions"),"Create a workspace to manage your submitted listings.");$("watch-count").textContent="";return;}
 const data=await api("/api/workspace",{auth:true});$("watch-count").textContent=data.watches.length;const watches=$("watches");watches.replaceChildren();
 for(const w of data.watches){
  const content=add(mk("div"),mk("h3",labelFor(w.chain)),mk("p",w.address,"break"),mk("p","Last checked: "+new Date(w.checked*1000).toLocaleString(),"muted"));
  if(w.error)add(content,mk("p",w.error,"muted"));
  const buttons=add(mk("div",null,"action-row"),btn("Report",()=>loadReport(w.last_report)),btn("Check now",async()=>{const result=await api("/api/watch/"+w.id+"/refresh",{method:"POST",auth:true,data:{}});notice(result.changes.length+" observed change(s).");await refreshWorkspace();}),btn("Remove",async()=>{if(confirm("Remove this watch and its alerts?")){await api("/api/watch/"+w.id,{method:"DELETE",auth:true});await refreshWorkspace();}}));
  add(watches,add(mk("div",null,"panel list-card"),content,buttons));
 }
 if(!data.watches.length)empty(watches,"No tracked projects yet.");
 const alerts=$("alerts");alerts.replaceChildren();
 for(const a of data.alerts){const card=add(mk("div",null,"panel"),mk("h3",new Date(a.created*1000).toLocaleString()),...a.body.map(c=>add(mk("div"),mk("strong",c.title+" · "+c.type.replaceAll("_"," ")),mk("p",valueText(c.before)+" → "+valueText(c.after),"break"))),btn("Open evidence",()=>loadReport(a.report)));add(alerts,card);}
 if(!data.alerts.length)empty(alerts,"No observed changes yet.");
 const subs=$("submissions");subs.replaceChildren();for(const p of data.listings)add(subs,add(mk("div",null,"panel list-card"),add(mk("div"),mk("h3",p.name),mk("p",labelFor(p.chain)+" · "+p.kind,"muted")),mk("span",p.status,"status "+p.status)));if(!data.listings.length)empty(subs,"No submitted projects yet.");
}
$("reload-watch").addEventListener("click",()=>run($("reload-watch"),refreshWorkspace));
$("toggle-listing").addEventListener("click",()=>{$("listing-panel").hidden=!$("listing-panel").hidden;$("toggle-listing").setAttribute("aria-expanded",String(!$("listing-panel").hidden));});
onForm("listing-form",async(data,form)=>{await ensureWorkspace();data.authorized=form.elements.authorized.checked;await api("/api/projects",{method:"POST",data,auth:true});form.reset();$("listing-panel").hidden=true;notice("Submission received. It will remain private until reviewed.");await refreshWorkspace();});
async function loadMarket(){
 const result=await api("/api/projects");const target=$("projects");target.replaceChildren();for(const p of result.projects){
   const card=add(mk("article",null,"panel"),add(mk("div",null,"report-head"),mk("h3",p.name),mk("span",p.kind,"status published")),mk("p",labelFor(p.chain)+" · "+p.address,"break"),mk("p",p.description),mk("p","Listing moderated; authority and claims require independent verification.","muted"),add(mk("div",null,"action-row"),link("Official website ↗",p.website),link("Authorization evidence ↗",p.proof),btn("Scan address",async()=>{setPage("scan");const form=$("scan-form");form.elements.chain.value=p.chain;form.elements.address.value=p.address;renderReport(await api("/api/scan",{method:"POST",data:{chain:p.chain,address:p.address}}));})));add(target,card);
 }if(!result.projects.length)empty(target,"No published listings. Authorized project owners can submit for review.");
}
$("reload-market").addEventListener("click",()=>run($("reload-market"),loadMarket));
onForm("preview-form",async data=>{const val=await api("/api/preview",{method:"POST",data});const target=$("preview-result");target.replaceChildren(add(mk("div",null,"panel"),mk("h2","Unsigned result"),mk("p","Call result: "+val.call_outcome.replaceAll("_"," ")),mk("p","Estimated gas units: "+valueText(val.estimated_gas_units)),mk("p",val.warning,"muted"),mk("pre",JSON.stringify(val,null,2))));});
async function loadNative(){const val=await api("/api/native");const target=$("native-status");target.replaceChildren(mk("h2",val.connected?"Local node connected":"Native node not connected"),mk("p",val.message||"Isolated development chain. No monetary value.","muted"));if(val.connected)add(target,mk("pre",JSON.stringify(val.info,null,2)));}
onForm("native-form",async data=>{const val=await api("/api/native?action="+encodeURIComponent(data.action)+"&q="+encodeURIComponent(data.q));$("native-result").replaceChildren(add(mk("div",null,"panel"),mk("h2",val.connected?"Node response":"Node unavailable"),mk("pre",JSON.stringify(val,null,2))));});
async function init(){
 fillChains();useToken(workspaceToken);$("toggle-listing").setAttribute("aria-expanded","false");
 try{const config=await api("/api/config");workingChains=config.chains;fillChains();}catch(e){notice("Server configuration unavailable.",true);}
 if(workspaceToken)try{await refreshWorkspace();}catch(e){notice("Workspace could not be restored. Use Workspace to reconnect.",true);}
 const report=new URLSearchParams(location.search).get("report");if(report)try{await loadReport(report);}catch(e){notice(e.message,true);}
}
init();
