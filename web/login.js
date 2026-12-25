const form=document.querySelector("form");
const error=document.querySelector("#error");
const code=document.querySelector("#code");
const submit=form.querySelector("[type=submit]");
function post(action,data){
 return fetch("/api/"+action,{method:"POST",headers:{"X-Typewhisperer":"1","Content-Type":"application/json"},body:JSON.stringify(data),signal:AbortSignal.timeout(8000)});
}
// A cross-site navigation can omit the Strict cookie. Retry from our own origin.
async function resume(){
 try{
  const res=await post("state",{});
  if(res.ok){location.replace("/");return;}
  if(res.status!==401)throw new Error();
 }catch{error.textContent="Couldn’t check your sign-in. Check home Wi-Fi and reload before requesting a code.";}
 document.querySelector("#checking")?.remove();
 form.hidden=false;
 if(window.phonePasskeys)document.querySelector("#renewOption").hidden=false;
 if(window.phonePasskeys?.supported)document.querySelector("#useKey").hidden=false;
}
const useKey=document.querySelector("#useKey");
async function signIn(passkey){
 submit.disabled=useKey.disabled=true;
 error.textContent="";
 const remember=document.querySelector("#remember").checked;
 try{
  if(passkey)await phonePasskeys.verify(false,remember);
  else{
   const res=await post("login",{code:code.value,remember});
   if(!res.ok){error.textContent=(await res.json()).message||"Check your code and try again.";return;}
  }
  if((await post("state",{})).ok){location.replace("/");return;}
  error.textContent="Safari didn’t keep the sign-in. Use a regular tab with cookies enabled.";
 }catch(e){error.textContent=e.message||"Check the home Wi-Fi connection and reload.";}
 finally{submit.disabled=useKey.disabled=false;}
}
form.onsubmit=event=>{event.preventDefault();signIn(false);};
useKey.onclick=()=>signIn(true);
resume();
