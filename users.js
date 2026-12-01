const $=s=>document.querySelector(s);
let csrf='';
const labels={administrator:'Administrator',manager:'Store manager',viewer:'Read only'};
async function api(method='GET',body){
  const response=await fetch('/api/admin/users',{method,credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},...(body?{body:JSON.stringify(body)}:{})});
  const data=await response.json();if(!response.ok)throw Error(data.error||'Unable to manage users.');return data;
}
function text(tag,value,parent){const el=document.createElement(tag);el.textContent=value;parent.append(el);return el;}
async function act(body){
  document.querySelectorAll('#app button').forEach(b=>b.disabled=true);
  try{render(await api('POST',body));$('#message').textContent='Account updated. Check the test outbox for any new invitation or reset link.';}
  catch(e){$('#message').textContent=e.message;}
  finally{document.querySelectorAll('#app button').forEach(b=>b.disabled=false);}
}
function render(data){
  $('#users').replaceChildren();$('#outbox').replaceChildren();$('#audit').replaceChildren();
  data.users.forEach(user=>{
    const box=text('section','',$('#users'));
    text('h3',user.name,box);text('p',user.email+' · '+labels[user.role]+' · '+(!user.active?'Deactivated':user.setup?'Active':'Awaiting password setup'),box);
    const actions=text('div','',box);actions.className='actions';
    const button=(label,action)=>{const b=text('button',label,actions);b.type='button';b.className='btn btn-outline';b.addEventListener('click',()=>act({action,user_id:user.id}));};
    if(user.active){button(user.setup?'Create password reset':'Resend invitation',user.setup?'reset':'resend');button('Deactivate','deactivate');}else button('Activate','activate');
    const label=text('label','Access level',box),select=document.createElement('select');label.append(select);
    Object.entries(labels).forEach(([key,name])=>select.append(new Option(name,key)));select.value=user.role;
    const save=text('button','Update access',box);save.type='button';save.className='btn btn-outline';save.addEventListener('click',()=>act({action:'role',user_id:user.id,role:select.value}));
  });
  if(!data.outbox.length)text('p','No active invitations or password reset messages.',$('#outbox'));
  data.outbox.forEach(message=>{
    const box=text('section','',$('#outbox'));
    text('h3',(message.kind==='invite'?'Invitation for ':'Password reset for ')+message.name,box);
    text('p','To: '+message.email,box);
    text('p','Expires '+new Date(message.expires*1000).toLocaleString(),box);
    text('p',message.kind==='invite'?'You have been invited to the Kelly K Ministries backend. Use this link to choose your password.':'Use this one-time link to choose a new password.',box);
    const url=new URL(message.link,location.origin).href;
    const link=text('a','Open secure setup link →',box);link.href=url;link.className='text-link';
    const label=text('label','Invitation / reset link',box),input=document.createElement('input');input.readOnly=true;input.value=url;label.append(input);
  });
  data.audit.forEach(row=>text('p',new Date(row.created*1000).toLocaleString()+' · '+row.user+' · '+row.action,$('#audit')));
}
$('#invite').addEventListener('submit',async event=>{event.preventDefault();const data=Object.fromEntries(new FormData(event.target));await act({action:'invite',...data});});
(async()=>{try{const r=await fetch('/api/admin/session',{credentials:'same-origin'});const session=await r.json();if(!r.ok)throw Error('Sign in first.');csrf=session.csrf;if(session.role!=='administrator')throw Error('Administrator access is required.');render(await api());$('#app').hidden=false;}catch(e){$('#message').textContent=e.message;$('#signin').hidden=false;}})();
