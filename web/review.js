"use strict";
(()=>{
 let report=null, clip=null, audioURL=null, generation=0, busy=false, received=-1;
 const player=$("player"),ref=$("reference"),panel=$("accuracy");
 const when=t=>new Date(t*1000).toLocaleString(undefined,{month:"short",day:"numeric",hour:"numeric",minute:"2-digit",second:"2-digit"});
 const rate=(errors,n)=>n?(100*errors/n).toFixed(1)+"%":"—";
 const elem=(tag,label,cls="")=>{
  const e=document.createElement(tag);e.textContent=label;e.className=cls;return e;
 };
 function release(){
  player.pause();player.removeAttribute("src");player.load();
  if(audioURL)URL.revokeObjectURL(audioURL);
  audioURL=null;player.hidden=true;$("listen").hidden=false;
 }
 function clearDetail(){
  generation++;release();clip=null;
  for(const name of ["heard","delivered","changes","scoreLine","clipStats"])$(name).replaceChildren();
  ref.value="";$("detail").hidden=true;$("empty").hidden=false;
 }
 function dirty(){return clip && ref.value!==(clip.review?.reference??clip.output);}
 function leave(){return !dirty()||confirm("Discard unsaved review edits?");}
 async function api(action,data={}){
  const res=await fetch("/api/review/"+action,{method:"POST",body:JSON.stringify(data),
   headers:{"X-Typewhisperer":"1","Content-Type":"application/json"},signal:AbortSignal.timeout(15000)});
  if(res.status===401)location.replace("/");
  if(!res.ok)throw new Error((await res.json()).message||"Review unavailable");
  return action==="audio"?res.blob():res.json();
 }
 function status(h){
  $("liveDot").hidden=!h.active;
  $("privacy").textContent=h.active?"Review capture on · Audio expires within 24 hours":"Local processing · Review capture off";
  $("capture").disabled=!online||(!h.active&&s.mode!=="ready");
  $("capture").classList.toggle("active",h.active);
  $("capture").textContent=h.active?"Stop capture":"Start session";
  const minutes=Math.ceil(h.remaining/60);
  const length=[minutes>=60?Math.floor(minutes/60)+"h":"", minutes%60?(minutes%60)+"m":""].filter(Boolean).join(" ");
  $("headline").textContent=h.active?"Capture on · "+length+" left":"Capture is off";
  $("summary").textContent=h.active?"Button and web takes are saved temporarily. You can close this tab.":h.count?"Review your saved takes before they expire or the Pi restarts.":"Keep completed takes temporarily to review your accuracy.";
  $("capacity").textContent=h.count+" / 500 takes · "+(h.used/1048576).toFixed(1)+" / 256 MiB";
  $("reviewWarning").textContent=h.warning||(h.evicted?h.evicted+" older takes removed to make room.":"");
  $("reviewWarning").hidden=!$("reviewWarning").textContent;
 }
 function rows(){
  if(!report)return;
  const box=$("clips");box.replaceChildren();
  const q=$("filterText").value.trim().toLowerCase(),filter=$("filterStatus").value;
  for(const item of report.clips){
   const open=item.errors===null;
   if(!item.preview.toLowerCase().includes(q)||filter==="open"&&!open||filter==="issues"&&!item.errors||filter==="done"&&open)continue;
   const row=elem("button","");row.setAttribute("aria-current",String(clip?.id===item.id));
   const meta=elem("span","","clipMeta");
   meta.append(elem("span",when(item.created)+" · "+item.seconds.toFixed(1)+"s"),
    elem("span",open?"To review":item.errors?item.errors+" edit"+(item.errors===1?"":"s"):"Correct","badge "+(open?"open":item.errors?"issue":"")));
   row.append(meta,elem("span",item.preview||"No text after cleanup","snippet"));
   row.onclick=()=>{if(clip?.id!==item.id&&leave())select(item.id);};
   box.append(row);
  }
  if(!box.childElementCount)box.append(elem("p",report.clips.length?"No matching takes.":"No recordings yet."));
  $("nextTake").disabled=!report.clips.some(x=>x.errors===null&&x.id!==clip?.id);
 }
 function correction(box,a,b,n){
  const row=elem("div","","recommend");
  row.append(elem("span",(a||"[missing]")+" → "+(b||"[remove]")));
  if(n)row.append(elem("small",n+"×"));
  if(a&&b&&a.length<=120&&b.length<=120){
   const button=elem("button","Add to dictionary","soft");
   button.onclick=()=>{
    const index=s.rules.findIndex(([x])=>x.toLowerCase()===a.toLowerCase());
    edit(index,a);$("target").value=b;
   };
   row.append(button);
  }
  if(b&&b.length<=64&&s?.vocabulary){
   const hint=elem("button","Add to vocabulary","soft");
   hint.onclick=()=>vocabularyTerm(b);
   row.append(hint);
  }
  box.append(row);
 }
 function render(r){
  report=r;received=r.status.revision;status(r.status);
  $("reviewed").textContent=r.reviewed+" / "+r.clips.length;
  $("wordTotal").textContent=r.words.toLocaleString();
  $("rawScore").textContent=rate(r.rawErrors,r.words);
  $("finalScore").textContent=rate(r.errors,r.words);
  $("erase").disabled=!r.clips.length&&!r.status.active;
  if(clip&&!r.clips.some(c=>c.id===clip.id))clearDetail();
  rows();
  $("common").replaceChildren();
  $("commonHint").textContent=r.common.length?"Most frequent replacements from your reviews. Check the context before saving a rule.":"Review takes to find phrases you often correct. Nothing is added automatically.";
  for(const [a,b,n] of r.common)correction($("common"),a,b,n);
 }
 async function update(action="list",data={}){
  if(busy&&action==="list")return;
  const token=++generation;
  busy=true;
  try{
   const r=await api(action,data);
   if(token!==generation)return;
   render(r);
   if(action==="save"||action==="reset")await select(data.id);
   if(action==="save")toast("Review saved");
   if(action==="start")toast("Review capture is on");
   if(action==="erase"||action==="delete"||action==="stop"||action==="start")await request();
  }catch(err){toast(err.message);}
  finally{busy=false;}
 }
 async function select(id){
  const token=++generation;
  try{
   const item=await api("clip",{id});
   if(token!==generation)return;
   release();clip=item;
   $("detail").hidden=false;$("empty").hidden=true;
   $("clipTitle").textContent=when(item.created);
   $("clipStats").textContent=item.source+" · "+item.seconds.toFixed(1)+"s audio · "+item.elapsed.toFixed(2)+"s decode · Expires "+when(item.created+86400);
   $("heard").textContent=item.raw;
   $("delivered").textContent=item.output;
   ref.value=item.review?.reference??item.output;
   $("resetReview").disabled=!item.review;
   const r=item.review;
   $("scoreLine").textContent=r?r.words+" reference words · Raw WER "+rate(r.rawErrors,r.words)+" · After cleanup "+rate(r.errors,r.words):"Check the words above. Keep the wording you spoke, including fillers.";
   $("changes").replaceChildren();
   if(r)for(const [a,b] of r.changes)correction($("changes"),a,b);
   ref.oninput();rows();
  }catch(err){toast(err.message);}
 }
 ref.oninput=()=>{
  $("saveReview").textContent=clip?.review?"Update review":ref.value===clip?.output?"Mark correct":"Save review";
  $("saveReview").disabled=!ref.value.trim()||!!clip?.review&&!dirty();
 };
 $("listen").onclick=async()=>{
  const id=clip.id;
  try{
   const blob=await api("audio",{id});
   if(clip?.id!==id||panel.hidden)return;
   release();audioURL=URL.createObjectURL(blob);player.src=audioURL;player.hidden=false;
   $("listen").hidden=true;await player.play();
  }catch(err){toast(err.message);}
 };
 $("capture").onclick=()=>{
  if($("capture").classList.contains("active"))update("stop");
  else $("consent").showModal();
 };
 $("noCapture").onclick=()=>$("consent").close();
 $("yesCapture").onclick=()=>{$("consent").close();update("start",{hours:Number($("hours").value)});};
 $("erase").onclick=()=>{
  if(confirm("Stop capture and delete all review audio, scores and transcripts, including the current dictation and RETYPE memory? Saved dictionary rules stay."))update("erase");
 };
 $("deleteTake").onclick=()=>{
  if(confirm("Delete this recording and its review? If it’s the latest take, this also clears the current transcript and RETYPE."))update("delete",{id:clip.id});
 };
 $("saveReview").onclick=()=>update("save",{id:clip.id,reference:ref.value});
 $("resetReview").onclick=()=>{if(confirm("Remove this score and your reference text?"))update("reset",{id:clip.id});};
 $("nextTake").onclick=()=>{
  const item=report.clips.find(x=>x.errors===null&&x.id!==clip?.id);
  if(item&&leave())select(item.id);
 };
 $("filterText").oninput=$("filterStatus").onchange=rows;
 function switchView(review,device=false){
  if(!review&&!leave())return;
  if(countdown)cancelType();
  if(!review)clearDetail();
  history.replaceState(null,"",device?"#device":review?"#accuracy":"#dictation");
  panel.hidden=!review;$("studioView").hidden=review||device;
  $("deviceView").hidden=!device;
  $("deviceTab").setAttribute("aria-pressed",String(device));
  document.dispatchEvent(new Event("view-change"));
  $("studioTab").setAttribute("aria-pressed",String(!review&&!device));
  $("accuracyTab").setAttribute("aria-pressed",String(review));
  if(review)update();
 }
 $("deviceTab").onclick=()=>switchView(false,true);
 $("studioTab").onclick=()=>switchView(false);
 $("accuracyTab").onclick=()=>switchView(true);
 document.addEventListener("studio-state",()=>{
  if(!s.history)return;
  status(s.history);
  if(s.history.revision!==received&&!busy){
   if(!panel.hidden)update();
   else if(report){report=null;$("clips").replaceChildren();$("common").replaceChildren();}
  }
 });
 document.addEventListener("studio-offline",()=>{
  $("capture").disabled=true;
  $("headline").textContent="Connection lost";
  $("summary").textContent="Capture may still be running on the Pi. Reconnect to check or stop it.";
  $("privacy").textContent="Disconnected · Capture status unknown";
 });
 window.addEventListener("pagehide",release);
 if(location.hash==="#device")switchView(false,true);
 if(location.hash==="#accuracy")switchView(true);
})();
