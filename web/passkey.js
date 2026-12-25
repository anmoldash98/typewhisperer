"use strict";
(()=>{
 const id=name=>document.getElementById(name);
 const supported=!!(window.isSecureContext&&window.PublicKeyCredential&&navigator.credentials);
 const decode=s=>Uint8Array.from(atob(s.replace(/-/g,"+").replace(/_/g,"/")),c=>c.charCodeAt(0));
 const encode=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"");
 async function request(path,data={}){
  const r=await fetch("/api/"+path,{method:"POST",headers:{"X-Typewhisperer":"1","Content-Type":"application/json"},body:JSON.stringify(data),signal:AbortSignal.timeout(8000)});
  const result=await r.json();
  if(!r.ok)throw new Error(result.message||"Reload and sign in again.");
  return result;
 }
 async function verify(register,remember){
  const path=register?"register":"passkey";
  const {ticket,publicKey}=await request(path+"/begin");
  publicKey.challenge=decode(publicKey.challenge);
  if(register)publicKey.user.id=decode(publicKey.user.id);
  let key;
  try{
   key=register?await navigator.credentials.create({publicKey}):await navigator.credentials.get({publicKey});
  }catch{
   throw new Error("Passkey canceled or unavailable. You can still use a Mac code.");
  }
  const response={};
  for(const k of ["clientDataJSON","attestationObject","authenticatorData","signature","userHandle"]){
   if(key.response[k])response[k]=encode(key.response[k]);
  }
  return request(path+"/finish",{ticket,remember,credential:{id:key.id,rawId:encode(key.rawId),type:key.type,response}});
 }
 window.phonePasskeys={supported,verify};
 if(location.protocol!=="https:"||!id("accessCard"))return;
 const toggle=id("rememberPhone"),create=id("createKey"),note=id("accessNote");
 id("accessCard").hidden=false;
 async function update(data={}){
  toggle.disabled=create.disabled=true;
  try{
   const state=await request("access",data);
   toggle.checked=state.remember;
   toggle.disabled=false;
   create.hidden=state.registered||!supported;
   create.disabled=false;
   note.textContent=state.registered?"Passkey saved. Use it to return without a Mac code.":supported?"Use Face ID or your device passcode if Safari asks you to sign in again.":"This browser doesn’t support passkeys. Use a Mac code to sign in.";
  }catch(e){note.textContent=e.message;}
 }
 toggle.onchange=()=>update({remember:toggle.checked});
 create.onclick=async()=>{
  create.disabled=true;
  try{await verify(true);await update();}
  catch(e){note.textContent=e.message;create.disabled=false;}
 };
 update();
})();
