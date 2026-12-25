"use strict";
(()=>{
 const desktop=location.protocol==="http:", visible=()=>!$("deviceView").hidden&&!document.hidden;
 let info,working=false,reading=false,shutting=false,expiry,lastList="";
 $("phoneCard").hidden=!desktop;
 function hideCode(){clearTimeout(expiry);$("otp").hidden=true;$("otp").textContent="";}
 async function api(action,data={}){
  const r=await fetch("/api/"+action,{method:"POST",headers:{"X-Typewhisperer":"1","Content-Type":"application/json"},body:JSON.stringify(data),signal:AbortSignal.timeout(8500)});
  if(r.status===401)location.replace("/");
  const result=await r.json();
  if(!r.ok)throw new Error(result.message||"Control unavailable.");
  return result;
 }
 function controls(){
  const active=info?.pairing.active, idle=online&&s?.mode==="ready"&&!working&&!shutting;
  $("power").disabled=!idle||!!active;
  $("pair").disabled=active?working:!idle||!info;
  $("issue").disabled=working||!info?.phone;
  $("revoke").disabled=working;
  $("btState").textContent=!online?"Offline":s?.bluetooth?"Connected · Ready to type":s?.bluetoothNote||"Checking keyboard…";
  for(const b of $("peers").querySelectorAll("button"))b.disabled=!idle||active;
 }
 async function actDevice(fn){
  if(working||shutting)return;
  working=true;controls();$("deviceError").textContent="";
  try{await fn();}
  catch(e){$("deviceError").textContent=e.message;}
  finally{working=false;controls();refresh();}
 }
 function render(){
  const {selected,computers,pairing,phone}=info;
  $("selectedName").textContent=computers?.[selected]||"Select a device";
  const key=JSON.stringify([selected,computers]);
  if(key!==lastList){
   lastList=key;
   $("peers").replaceChildren();
   if(!computers)$("peers").textContent="Bluetooth list unavailable.";
   for(const [id,name] of Object.entries(computers||{})){
    const row=document.createElement("div"),label=document.createElement("strong");
    row.className="peer";label.textContent=name+" · "+id.slice(-5).replace("_",":");
    const b=document.createElement(id===selected?"span":"button");
    if(id===selected){b.textContent="Selected";b.className="badge";}
    else{b.textContent="Select";b.onclick=()=>actDevice(async()=>{
     if(confirm("Disconnect the previous device and send future dictation and RETYPE to "+label.textContent+"?"))await api("device/select",{target:id});
    });}
    const forget=document.createElement("button");
    forget.className="forget";forget.textContent="Forget";
    forget.setAttribute("aria-label","Forget "+label.textContent);
    forget.onclick=()=>actDevice(async()=>{
     if(!confirm("Forget "+label.textContent+" on the Pi? You’ll need to pair it again. Other devices stay saved."))return;
     await api("device/forget",{target:id,confirm:id});
     toast("Device forgotten. Remove the old pairing on that device too.");
    });
    row.append(label,b,forget);$("peers").append(row);
   }
  }
  $("pair").textContent=pairing.active?"Cancel pairing":"Pair a device";
  const note=pairing.note.startsWith("Choose ")?`Choose ${$("keyboardName").textContent} in Bluetooth settings. No code needed.`:pairing.note;
  $("pairNote").textContent=pairing.active?note:pairing.note.startsWith("Paired.")&&computers?.[selected]?"Pairing closed.":pairing.note;
  $("phoneNote").textContent=phone?"On home Wi-Fi, visit https://typewhisperer.local:8766 in Safari. A code lasts 5 minutes. Signing in replaces the previous phone session. Revoke access also disables the passkey.":"Private HTTPS is unavailable. Check the Pi’s home Wi-Fi.";
  controls();
 }
 async function refresh(){
  if(!visible()||working||reading||shutting)return;
  reading=true;
  try{const result=await api("device/list");if(!working){info=result;render();}}
  catch(e){$("btState").textContent="Device status unavailable";}
  finally{reading=false;}
 }
 $("issue").onclick=()=>actDevice(async()=>{
  hideCode();const result=await api("phone/issue");
  if(visible()){$("otp").textContent=result.code;$("otp").hidden=false;expiry=setTimeout(hideCode,300000);}
 });
 $("revoke").onclick=()=>actDevice(async()=>{
  if(confirm("Sign out the phone, revoke its passkey and invalidate any unused code?")){await api("phone/revoke");hideCode();toast("Phone access revoked");}
 });
 $("pair").onclick=()=>actDevice(async()=>{
  if(info.pairing.active)await api("device/cancel");
  else if(confirm("Allow nearby devices to pair without a code for up to 90 seconds? Only select a device you recognize."))await api("device/pair");
 });
 $("power").onclick=()=>actDevice(async()=>{
  const result=await api("device/prepare");
  if(!confirm("Power off Typewhisperer? This clears "+result.count+" temporary review(s), the transcript and RETYPE memory. Saved dictionary entries stay."))return;
  $("powerNote").textContent="Requesting shutdown… Keep power connected.";
  try{
   await api("device/power",{ticket:result.ticket});
   shutting=true;
   $("powerNote").textContent="Shutdown requested. Wait for the Pi’s onboard light to stay red before unplugging. Reload after restarting.";
  }catch(e){$("powerNote").textContent="Shutdown unconfirmed. Keep power connected and check the Pi.";throw e;}
 });
 document.addEventListener("view-change",()=>{hideCode();refresh();});
 document.addEventListener("visibilitychange",()=>{if(document.hidden)hideCode();else refresh();});
 for(const event of ["studio-state","studio-offline"])document.addEventListener(event,controls);
 setInterval(refresh,850);refresh();
})();
