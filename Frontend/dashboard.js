'use strict';
const gamesTab=document.getElementById('gamesTab');
const adminTab=document.getElementById('adminTab');
const gamesPanel=document.getElementById('gamesPanel');
const adminPanel=document.getElementById('adminPanel');
const gameFrame=document.getElementById('gameFrame');
const adminFrame=document.getElementById('adminFrame');
const adminDialog=document.getElementById('adminDialog');
const adminForm=document.getElementById('adminForm');
const adminCode=document.getElementById('adminCode');
const adminError=document.getElementById('adminError');
const ADMIN_CODE_SHA256='94fe12043cda31f88844a3689382ac01ef9f1a0345ce3a4bd80642827c786861';
let adminLoaded=false;
function setTab(tab){
  const admin=tab==='admin';
  gamesTab.setAttribute('aria-selected',String(!admin));
  adminTab.setAttribute('aria-selected',String(admin));
  gamesPanel.hidden=admin;
  adminPanel.hidden=!admin;
  if(admin&&adminLoaded)adminFrame.contentWindow?.postMessage({type:'floor-touch-request-state'},location.origin);
}
async function unlock(code){
  if(!globalThis.crypto?.subtle)return false;
  const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(code));
  const hex=Array.from(new Uint8Array(digest),byte=>byte.toString(16).padStart(2,'0')).join('');
  return hex===ADMIN_CODE_SHA256;
}
gamesTab.addEventListener('click',()=>setTab('games'));
adminTab.addEventListener('click',()=>{adminError.textContent='';adminCode.value='';adminDialog.showModal();adminCode.focus()});
document.getElementById('cancelAdmin').addEventListener('click',()=>adminDialog.close());
adminForm.addEventListener('submit',async event=>{
  event.preventDefault();
  if(!(await unlock(adminCode.value))){adminError.textContent='Incorrect code. Access was not granted.';adminCode.select();return}
  if(!adminLoaded){adminFrame.src='admin-calibration.html?admin=1';adminLoaded=true}
  adminDialog.close();setTab('admin');
});
window.addEventListener('message',event=>{
  if(event.origin!==location.origin||event.source!==adminFrame.contentWindow)return;
  if(event.data?.type==='floor-touch-contacts')gameFrame.contentWindow?.postMessage(event.data,location.origin);
});
