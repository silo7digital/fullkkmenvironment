const $=s=>document.querySelector(s);
let csrf='',inventory=[],orders=[],busy=false,catalogue=[],categoryOrder=[];
const money=cents=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(cents/100);
const status=text=>$('#message').textContent=text;
const element=(tag,text,cls)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node;};
async function api(path,method='GET',body){
  const response=await fetch('api/admin/'+path,{method,credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json',...(csrf?{'X-CSRF-Token':csrf}:{})},...(body===undefined?{}:{body:JSON.stringify(body)})});
  if(!(response.headers.get('content-type')||'').includes('application/json'))throw new Error('The custom backend needs to be running.');
  const result=await response.json();
  if(!response.ok){if(response.status===401){$('#app').hidden=true;$('#signin').hidden=false;}throw new Error(result.error||'Unable to complete this action.');}
  return result;
}

const categoryLabel=name=>name==='Sale'?'Sale Items':name;
function rowCategories(row){
  let product;
  if(row.product_id)product=catalogue.find(p=>p.id===row.product_id);
  else {const matches=catalogue.filter(p=>p.name===row.name);if(matches.length===1)product=matches[0];}
  return product?(product.categories||[product.category]):[];
}
function grouped(rows){
  const groups=categoryOrder.map(category=>({category,rows:rows.filter(row=>rowCategories(row).includes(category))}));
  const unmatched=rows.filter(row=>!rowCategories(row).some(category=>categoryOrder.includes(category)));
  if(unmatched.length)groups.push({category:'Uncategorised',rows:unmatched});
  return groups;
}
function groupView(selector,rows,render,emptyText){
  const target=$(selector),open=new Set([...target.querySelectorAll('details[open]')].map(x=>x.dataset.category));
  target.replaceChildren();
  grouped(rows).forEach(group=>{
    const details=element('details');details.dataset.category=group.category;details.open=open.has(group.category);
    details.append(element('summary',categoryLabel(group.category)));
    if(group.rows.length)render(details,group.rows);
    else details.append(element('p',emptyText,'note'));
    target.append(details);
  });
}
function stockTable(parent,rows){
  const wrap=element('div',undefined,'table-wrap'),table=element('table'),head=element('thead'),header=element('tr'),body=element('tbody');
  ['Product','Variant','On hand','Reserved','Available'].forEach(label=>header.append(element('th',label)));
  head.append(header);
  rows.forEach(row=>{const tr=element('tr');[row.name,row.variant,row.stock,row.reserved,row.available+(row.low_stock?' · Low stock':'')].forEach(value=>tr.append(element('td',String(value))));body.append(tr);});
  table.append(head,body);wrap.append(table);parent.append(wrap);
}

function fillSelector(selector,rows){
  const select=$(selector),previous=select.value;
  select.replaceChildren(new Option('Choose a product / variant',''));
  grouped(rows).filter(group=>group.rows.length).forEach(group=>{const options=document.createElement('optgroup');options.label=categoryLabel(group.category);group.rows.forEach(row=>options.append(new Option(row.name+' · '+row.variant+' · '+row.available+' available',JSON.stringify([row.product_id,row.sku]))));select.append(options);});
  if([...select.options].some(option=>option.value===previous))select.value=previous;
}
function showStock(){
  const query=$('#stock-search').value.trim().toLowerCase();
  const matching=inventory.filter(row=>(row.name+' '+row.variant).toLowerCase().includes(query));
  groupView('#stock',matching,stockTable,'No products in this category yet.');
  if(query)$('#stock').querySelectorAll('details').forEach(group=>group.open=!!group.querySelector('table'));
}
function dates(){const p=new URLSearchParams();if($('#from').value)p.set('from',$('#from').value);if($('#to').value)p.set('to',$('#to').value);return p.toString();}
async function showReport(){
  const query=dates(),data=await api('reports?'+query);
  $('#export').href='api/admin/reports.csv?'+query;
  $('#summary').replaceChildren();
  [['Gross sales',money(data.gross_cents)],['Refunds',money(data.refund_cents)],['Net sales',money(data.net_cents)],['Paid orders',data.paid_orders],['Units sold',data.units_sold],['Units returned',data.units_returned]].forEach(([label,value])=>{const p=element('p',label);p.append(element('strong',String(value)));$('#summary').append(p);});
  groupView('#sellers',data.best_sellers,(parent,rows)=>rows.forEach(row=>parent.append(element('p',row.name+' · '+row.units+' net units · '+money(row.net_cents)))),'No test sales in this category for this date range.');
  groupView('#low-stock',data.low_stock,(parent,rows)=>rows.forEach(row=>parent.append(element('p',row.name+' · '+row.variant+' · '+row.available+' available','note stock-warning'))),'No low-stock items in this category.');
  $('#ledger').replaceChildren();
  data.ledger.forEach(row=>{const tr=element('tr');const product=inventory.find(p=>p.product_id===row.product_id&&p.sku===row.sku);[new Date(row.created*1000).toISOString().replace('T',' ').slice(0,19),product?product.name+' · '+product.variant:row.product_id,String(row.change),row.reason,row.order_id].forEach(value=>tr.append(element('td',value)));$('#ledger').append(tr);});
}
async function action(path,payload,success){
  if(busy)return;
  busy=true;document.querySelectorAll('#app button').forEach(b=>b.disabled=true);
  try{await api(path,'POST',payload);await refresh();status(success);return true;}
  catch(error){status(error.message);return false;}
  finally{busy=false;document.querySelectorAll('#app button').forEach(b=>b.disabled=false);}
}
function showOrders(){
  $('#orders').replaceChildren();
  if(!orders.length)$('#orders').append(element('p','No test orders yet.','note'));
  orders.forEach(order=>{
    const box=element('details');box.className='line';
    box.append(element('summary',order.id+' · '+order.status+' · '+money(order.total_cents)));
    box.append(element('p','Created '+new Date(order.created*1000).toISOString().replace('T',' ').slice(0,19)+' UTC','note'));
    if(order.status==='pending')box.append(element('p','Reservation expires '+new Date(order.expires*1000).toISOString().slice(11,19)+' UTC','note'));
    order.lines.forEach((line,index)=>{
      box.append(element('p',line.name+' · '+line.variant+' · Quantity '+line.quantity+' · '+money(line.unit_cents)+' each'));
      if(order.status==='paid'&&line.returned<line.quantity){
        const form=element('form');form.className='return-form';
        const quantityLabel=element('label','Return quantity'),quantity=element('input');quantity.type='number';quantity.min='1';quantity.max=String(line.quantity-line.returned);quantity.step='1';quantity.value='1';quantity.required=true;quantityLabel.append(quantity);
        const restockLabel=element('label','Restock returned items'),restock=element('input');restock.type='checkbox';restock.checked=true;restockLabel.prepend(restock);
        const button=element('button','Record test return');button.className='btn btn-outline';button.type='submit';
        form.append(quantityLabel,restockLabel,button);
        let requestId=crypto.randomUUID();
        form.addEventListener('submit',async event=>{event.preventDefault();if(await action('returns',{order_id:order.id,line:index,quantity:Number(quantity.value),restock:restock.checked,request_id:requestId},'Test return recorded.'))requestId=crypto.randomUUID();});
        box.append(form);
      }
      if(line.returned)box.append(element('p',line.returned+' returned','note'));
    });
    if(order.status==='paid')box.append(element('p','Test refunds recorded: '+money(order.refunded_cents),'note'));
    if(order.status==='pending'){
      const buttons=element('div',undefined,'actions');
      [['paid','Mark test payment successful'],['failed','Mark payment failed'],['cancelled','Cancel test order']].forEach(([state,label])=>{
        const button=element('button',label);button.type='button';button.addEventListener('click',()=>action('order-status',{order_id:order.id,status:state},state==='paid'?'Test sale recorded. Stock deducted.':'Reservation released.'));buttons.append(button);
      });box.append(buttons);
    }
    $('#orders').append(box);
  });
}
async function refresh(){
  const [stockData,orderData,productData]=await Promise.all([api('inventory'),api('orders'),api('products')]);
  catalogue=productData.products;
  inventory=stockData.inventory;orders=orderData.orders;
  showStock();fillSelector('#count-item',inventory);fillSelector('#order-item',inventory.filter(row=>row.status==='published'));
  showOrders();await showReport();
}
$('#stock-search').addEventListener('input',showStock);
$('#count-form').addEventListener('submit',async event=>{
  event.preventDefault();const value=$('#count-item').value;if(!value)return;
  const [product_id,sku]=JSON.parse(value);
  if(await action('stock-count',{product_id,sku,count:Number($('#count-value').value),reason:$('#count-reason').value},'Stock count saved.'))$('#count-form').reset();
});
$('#order-form').addEventListener('submit',event=>{
  event.preventDefault();const value=$('#order-item').value;if(!value)return;
  const [product_id,sku]=JSON.parse(value);
  action('test-orders',{lines:[{product_id,sku,quantity:Number($('#order-quantity').value)}]},'Test reservation created. Open the order below to record its payment status.');
});
$('#report-form').addEventListener('submit',async event=>{event.preventDefault();try{await showReport();status('Report updated.');}catch(error){status(error.message);}});
(async()=>{
  try{const session=await api('session');csrf=session.csrf;categoryOrder=session.categories;await refresh();$('#app').hidden=false;}
  catch(error){status(error.message);}
})();
setInterval(()=>{if(!busy&&!$('#app').hidden&&!document.activeElement.closest('form'))refresh().catch(error=>status(error.message));},30000);
