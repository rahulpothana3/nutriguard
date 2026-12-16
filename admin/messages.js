document.addEventListener("DOMContentLoaded", async () => {
 const host=document.getElementById("messages"), status=document.getElementById("status");
 const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 async function load(){
  try{
   const r=await fetch("/api/messages",{credentials:"same-origin"});
   const d=await r.json(); if(r.status===401){location.href="/authentication/login.html";return}
   if(!r.ok) throw new Error(d.message||"Unable to load messages");
   const items=d.messages||[]; status.textContent=`${items.length} message(s)`;
   host.innerHTML=items.length?items.map(m=>`<article class="message-card"><div class="message-head"><div><strong>${esc(m.subject)}</strong><div class="muted">${esc(m.user_email)} · ${esc(m.created_at)} · ${esc(m.category)}</div></div><label>Status <select data-id="${esc(m.id)}"><option ${m.status==="Pending"?"selected":""}>Pending</option><option ${m.status==="In Progress"?"selected":""}>In Progress</option><option ${m.status==="Resolved"?"selected":""}>Resolved</option><option ${m.status==="Closed"?"selected":""}>Closed</option></select></label></div><p>${esc(m.message)}</p></article>`).join(""):"<p>No messages yet.</p>";
   host.querySelectorAll("select[data-id]").forEach(sel=>sel.addEventListener("change",async()=>{const resp=await fetch(`/api/admin/messages/${encodeURIComponent(sel.dataset.id)}`,{method:"PUT",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:sel.value})});if(!resp.ok){alert("Could not update message status");load()}}));
  }catch(e){status.textContent=e.message}
 }
 load();
});