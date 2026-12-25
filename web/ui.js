"use strict";
const $ = id => document.getElementById(id);
const paths = {
 mic:"M9 5a3 3 0 1 1 6 0v7a3 3 0 1 1-6 0z M5 10v2a7 7 0 0 0 14 0v-2 M12 19v3 M9 22h6",
 trash:"M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7",
 plus:"M5 12h14 M12 5v14", x:"M5 5l14 14 M5 19L19 5",
 copy:"M8 8h12v13H8z M4 16H3V3h12v1",
 bluetooth:"M5 6l13 12-6 4V2l6 4L5 18",
 search:"M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0 M15 15l6 6",
 lock:"M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3",
 arrow:"M4 12h15 M13 6l6 6-6 6", edit:"M4 16L16 4l4 4L8 20H4z M13 7l4 4",
 stop:"M6 6h12v12H6z"
};
function icon(name) {
 const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
 svg.setAttribute("viewBox","0 0 24 24");
 svg.setAttribute("aria-hidden","true");
 svg.innerHTML = '<path stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="'+paths[name]+'"/>';
 return svg;
}
document.querySelectorAll("[data-icon]").forEach(el=>el.replaceChildren(icon(el.dataset.icon)));
let s, original=false, draft="", edited=false, online=false, pending=false, seq=0;
let countdown=null, editIndex, baseline, toastTimer, selection="";
const text=$("text"), dialog=$("editor");
function toast(msg) {
 $("toast").textContent=msg;
 $("toast").hidden=false;
 clearTimeout(toastTimer);
 toastTimer=setTimeout(()=>$("toast").hidden=true,3200);
}
function showError(msg) {
 $("notice").hidden=!msg;
 $("notice").textContent=msg;
}
function liveDraft(){
 return s && "preview" in s && ["recording","transcribing"].includes(s.mode);
}
function showDraft(){
 const live=liveDraft();
 const value=live?s.preview:original?s?.raw||"":draft;
 if(text.value!==value){
  text.value=value;
  if(live)text.scrollTop=text.scrollHeight;
 }
 text.placeholder=live?"Listening…":"Your words will appear here…";
 if(live){$("learn").hidden=true;$("tip").hidden=false;}
 $("tip").textContent=s?.liveTyping?"Typing live · Cancel stops future keystrokes only.":live?"Live preview · Words may change until you stop.":"Select a phrase to teach the dictionary.";
}
function controls() {
 const ready=online && !pending && s?.mode==="ready";
 $("autocorrect").disabled=!ready||!!countdown;
 $("fillers").disabled=!ready||!!countdown;
 const live=s?.mode==="recording";
 $("record").disabled=!!countdown || (!ready && !(live && online && !pending));
 $("discard").hidden=!live;
 $("discard").disabled=pending || !online;
 $("record").classList.toggle("live",live);
 $("recLabel").textContent=live?"Stop":"Record";
 const recIcon=$("record").firstElementChild;
 if(recIcon.dataset.icon!==(live?"stop":"mic")) {
  recIcon.dataset.icon=live?"stop":"mic";
  recIcon.replaceChildren(icon(recIcon.dataset.icon));
 }
 $("type").disabled=!countdown && (!ready || !text.value.trim());
 $("clear").disabled=!ready || !!countdown || !(text.value || s?.raw);
 $("copy").disabled=!text.value.trim();
 $("add").disabled=!online;
 $("original").disabled=!!countdown||liveDraft();
 $("corrected").disabled=!!countdown||liveDraft();
 text.readOnly=original || !!countdown || !ready;
 const n=text.value.trim().match(/\S+/g)?.length || 0;
 $("metrics").textContent=n+" word"+(n===1?"":"s")+(liveDraft()?" · Live preview":s?.elapsed?" · "+s.elapsed.toFixed(2)+"s decode":"");
}
function tab(raw) {
 original=raw;
 $("original").setAttribute("aria-pressed",String(raw));
 $("corrected").setAttribute("aria-pressed",String(!raw));
 showDraft();
 selected();
 controls();
}
function apply(state) {
 const previous=s;
 s=state;
 online=true;
 $("connection").className="online";
 $("link").textContent="Pi connected";
 $("micLabel").textContent=s.mic;
 $("autoOption").hidden=typeof s.liveAutocorrect!=="boolean";
 $("autocorrect").checked=!!s.liveAutocorrect;
 $("fillerOption").hidden=typeof s.removeFillers!=="boolean";
 $("fillers").checked=!!s.removeFillers;
 const fresh=previous?.version!==s.version;
 if (fresh || (!edited && previous?.text!==s.text)) {
  draft=s.text;
  edited=false;
  tab(fresh?false:original);
 }
 if(liveDraft() || ["recording","transcribing"].includes(previous?.mode)){
  showDraft();
  $("original").setAttribute("aria-pressed",String(!liveDraft()&&original));
  $("corrected").setAttribute("aria-pressed",String(liveDraft()||!original));
 }
 if(JSON.stringify(previous?.rules)!==JSON.stringify(s.rules)) list();
 const sec=Math.floor(s.seconds);
 $("timer").textContent=[Math.floor(sec/60),sec%60].map(n=>String(n).padStart(2,"0")).join(":");
 $("status").textContent=({ready:"Ready to record",loading:"Loading model…",recording:s.liveTyping?"Recording · Live typing":"Recording",transcribing:"Checking full recording…",typing:"Typing…",discarding:"Discarding…",failed:"Model unavailable",shutting:"Shutdown requested"})[s.mode];
 if(previous?.mode==="typing" && s.mode==="ready" && !s.error) toast("Sent over Bluetooth");
 showError(s.error || (s.mode==="ready" && s.deliveryNote));
 document.dispatchEvent(new Event("studio-state"));
 controls();
}
async function request(action="state",data={}) {
 const id=++seq;
 let response;
 try {
  response=await fetch("/api/"+action,{method:"POST",headers:{"Content-Type":"application/json","X-Typewhisperer":"1"},body:JSON.stringify(data),signal:AbortSignal.timeout(action==="vocabulary"?20000:6000)});
  if(response.status===401)location.replace("/");
  const state=await response.json();
  if(!response.ok) throw new Error(state.message);
  if(id===seq) apply(state);
 } catch(err) {
  if(!response && id===seq) {
   online=false;
   document.dispatchEvent(new Event("studio-offline"));
   $("connection").className="";
   $("link").textContent="Disconnected";
   $("status").textContent="Reconnecting…";
   cancelType();
   controls();
  }
  throw err;
 }
}
async function act(action,data) {
 if(pending) return;
 pending=true; controls();
 try {await request(action,data);}
 catch(err){toast(err.message);}
 finally{pending=false;controls();}
}
async function poll(){
 if(!pending) {
  try {await request();} catch(err){showError(online?err.message:"Connection lost. Check your connection. Recordings stop after two minutes.");}
 }
 setTimeout(poll,s?.mode==="recording"?130:s?.mode==="ready"&&$("deviceView").hidden?1200:380);
}
$("record").onclick=()=>{
 if(s.mode==="ready" && draft.trim() && !confirm("Replace the current transcript with a new take?")) return;
 act(s.mode==="recording"?"stop":"record");
};
$("autocorrect").onchange=async()=>{
 const enabled=$("autocorrect").checked;
 await act("autocorrect",{enabled});
 $("autocorrect").checked=!!s.liveAutocorrect;
 if(enabled===s.liveAutocorrect)toast(enabled?"Live Autocorrect on · Keep the cursor in place":"Live Autocorrect off");
};
$("fillers").onchange=async()=>{
 const enabled=$("fillers").checked;
 await act("fillers",{enabled});
 $("fillers").checked=!!s.removeFillers;
 if(s.removeFillers===enabled)toast(edited?"Saved for future takes. Your edits are unchanged.":enabled?"Filler removal on":"Filler removal off");
};
$("discard").onclick=()=>act("discard");
$("clear").onclick=()=>{if(confirm("Clear this transcript and your edits?")) act("clear");};
$("corrected").onclick=()=>tab(false);
$("original").onclick=()=>tab(true);
text.oninput=()=>{draft=text.value;edited=draft!==s?.text;controls();};
$("copy").onclick=async()=>{
 try {await navigator.clipboard.writeText(text.value);toast("Copied to clipboard");}
 catch {text.focus();text.select();toast("Press ⌘C to copy the selection");}
};
function cancelType(){
 clearInterval(countdown);countdown=null;
 $("typeLabel").textContent="Type in 5s";
 controls();
}
$("type").onclick=()=>{
 if(countdown){cancelType();return;}
 const send=text.value,destination=s.destination;
 const end=Date.now()+5000;
 toast("Focus the destination. Click Cancel here to stop.");
 $("typeLabel").textContent="Cancel · 5";
 countdown=setInterval(()=>{
  const left=end-Date.now();
  if(left>0){$("typeLabel").textContent="Cancel · "+Math.ceil(left/1000);return;}
  cancelType();
  if(left < -1800 || !online || s.mode!=="ready" || send!==text.value) return toast("Typing canceled");
  act("type",{text:send,destination});
 },150);
 controls();
};
document.addEventListener("keydown",e=>{if(e.key==="Escape" && countdown)cancelType();});
function selected(){
 selection=text.value.slice(text.selectionStart,text.selectionEnd).trim();
 $("learn").hidden=liveDraft()||!selection || selection.length>120 || /[\r\n]/.test(selection);
 $("tip").hidden=!$("learn").hidden;
}
text.onselect=text.onkeyup=text.onmouseup=selected;
function list(){
 $("count").textContent=s.rules.length;
 const q=$("query").value.trim().toLowerCase();
 const box=$("entries");box.replaceChildren();
 s.rules.forEach(([a,b],i)=>{
  if(![a,b].some(v=>v.toLowerCase().includes(q)))return;
  const row=document.createElement("button");row.className="row";
  const from=document.createElement("span"),to=document.createElement("b");
  from.textContent=a;to.textContent=b;
  row.append(from,icon("arrow"),to,icon("edit"));
  row.onclick=()=>edit(i);box.append(row);
 });
 if(!box.childElementCount) {
  const note=document.createElement("p");
  note.textContent=q?"No matching entries.":"Add your first correction above.";
  box.append(note);
 }
}
$("query").oninput=()=>{if(s)list();};
function edit(i=-1,word=""){
 editIndex=i;baseline=s.rules;
 $("editorTitle").textContent=i<0?"Add correction":"Edit correction";
 $("remove").hidden=i<0;
 $("remove").textContent="Delete";
 [$("source").value,$("target").value]=baseline[i]||[word,""];
 $("formError").textContent="";
 dialog.showModal();
 $(word || i>=0?"target":"source").focus();
}
$("add").onclick=()=>edit();
$("learn").onclick=()=>edit(s.rules.findIndex(([a])=>a.toLowerCase()===selection.toLowerCase()),selection);
$("cancel").onclick=$("close").onclick=()=>dialog.close();
async function save(remove){
 if(pending)return;
 const rules=baseline.slice();
 if(remove)rules.splice(editIndex,1);
 else rules[editIndex<0?rules.length:editIndex]=[$("source").value.trim(),$("target").value.trim()];
 pending=true;
 try {
  await request("rules",{before:baseline,rules});
  dialog.close();$("query").value="";list();
  if(!edited)tab(false);
  toast(edited?"Saved for future takes. Your edits were kept.":remove?"Correction deleted":"Correction saved");
 } catch(err){$("formError").textContent=err.message;}
 finally{pending=false;controls();}
}
$("form").onsubmit=e=>{e.preventDefault();save(false);};
$("remove").onclick=()=>{if(confirm("Delete this correction?")) save(true);};
const canvas=$("wave"),ctx=canvas.getContext("2d"),levels=[];
let last=0;
function wave(t){
 if($("studioView").hidden){setTimeout(()=>requestAnimationFrame(wave),300);return;}
 const w=canvas.clientWidth,h=canvas.clientHeight,dpr=window.devicePixelRatio||1;
 if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){
  canvas.width=w*dpr;canvas.height=h*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);
 }
 const live=online&&s?.mode==="recording";
 if(t-last>65){
  levels.push(live?Math.min(1,Math.sqrt(s.level*2.4)):0);
  if(levels.length>250)levels.shift();
  last=t;
 }
 ctx.clearRect(0,0,w,h);
 const n=Math.floor(w/6);
 for(let i=0;i<n;i++){
  const x=i/n;
  let v=live?(levels[levels.length-n+i]||0):(.11+.89*Math.sin(x*Math.PI)**2)*(.23+.58*Math.sin(12*x+.4)**4+.25*Math.cos(33*x)**2)*(.53+.47*Math.cos(i*15)**2);
  if(s?.mode==="transcribing") v*=.65+.35*Math.sin(t/170+i/6);
  const len=3+v*(h-5);
  ctx.fillStyle=live?"#d0f98c":"rgba(193,237,157,"+(.34+v*.66)+")";
  ctx.beginPath();ctx.roundRect(6*i+1,(h-len)/2,3,len,2);ctx.fill();
 }
 if(live||s?.mode==="transcribing")requestAnimationFrame(wave);
 else setTimeout(()=>requestAnimationFrame(wave),200);
}
requestAnimationFrame(wave);
poll();
