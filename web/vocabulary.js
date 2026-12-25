"use strict";
let vocabularyTerm;
(()=>{
 const panel=$("vocabCard"),modal=$("termDialog"),input=$("term");
 let before,index,shown="",saving=false;
 function render(){
  const v=s?.vocabulary;
  if(!v)return;
  panel.hidden=false;
  $("vocabOn").checked=v.enabled;
  $("vocabOnLabel").textContent=v.enabled?"On":"Off";
  $("boost").value=v.strength;
  const list=$("vocabTerms"),key=JSON.stringify(v.words);
  if(key!==shown){
   list.replaceChildren();
   v.words.forEach((term,i)=>{
    const button=document.createElement("button");
    button.className="soft";button.append(term,icon("edit"));
    button.onclick=()=>vocabularyTerm(term,i);
    list.append(button);
   });
   shown=key;
  }
  const busy=saving||!online||s.mode!=="ready"||!!countdown;
  for(const el of panel.querySelectorAll("button,input,select"))el.disabled=busy;
  $("boost").disabled=busy||!v.enabled;
  $("vocabNote").textContent=saving?"Saving vocabulary…":!v.enabled?"Off · Using standard recognition. Your terms are saved.":!v.words.length?"Add a term to enable vocabulary hints.":v.words.length+" of 100 terms · Select a term to edit or remove it.";
 }
 async function update(base,changes){
  if(pending||saving||!online||s.mode!=="ready"||countdown){
   render();throw new Error("Wait until dictation is ready.");
  }
  pending=saving=true;controls();
  $("saveTerm").disabled=$("deleteTerm").disabled=true;
  $("vocabNote").textContent="Saving vocabulary…";
  try{
   await request("vocabulary",{before:base,settings:{...base,...changes}});
   toast("Vocabulary saved for future recordings");
  }finally{
   pending=saving=false;controls();render();
   $("saveTerm").disabled=$("deleteTerm").disabled=false;
  }
 }
 vocabularyTerm=(term="",i=-1)=>{
  before=s.vocabulary;index=i;
  $("termTitle").textContent=i<0?"Add to vocabulary":"Edit vocabulary term";
  $("deleteTerm").hidden=i<0;
  $("termError").textContent="";
  input.value=term;
  modal.showModal();input.focus();
 };
 $("newTerm").onclick=()=>vocabularyTerm();
 $("cancelTerm").onclick=()=>modal.close();
 $("termForm").onsubmit=async e=>{
  e.preventDefault();
  const words=before.words.slice();
  words[index<0?words.length:index]=input.value;
  try{await update(before,{words});modal.close();}
  catch(err){$("termError").textContent=err.message;}
 };
 $("deleteTerm").onclick=async()=>{
  const words=before.words.slice();words.splice(index,1);
  try{await update(before,{words});modal.close();}
  catch(err){$("termError").textContent=err.message;}
 };
 $("vocabOn").onchange=e=>update(s.vocabulary,{enabled:e.target.checked}).catch(err=>toast(err.message));
 $("boost").onchange=e=>update(s.vocabulary,{strength:e.target.value}).catch(err=>toast(err.message));
 document.addEventListener("studio-state",render);
 document.addEventListener("studio-offline",render);
 render();
})();
