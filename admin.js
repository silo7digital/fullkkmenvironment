const $ = selector => document.querySelector(selector);
const form = $('#editor');
let csrf = '', products = [], categories = [], selected = null, images = [], dirty = false, taxonomy = {};
const message = text => $('#message').textContent = text;
async function api(path, method='GET', body) {
  const response = await fetch('/api/admin/' + path, {
    method, credentials:'same-origin',
    headers: {'Content-Type':'application/json', ...(csrf ? {'X-CSRF-Token':csrf} : {})},
    ...(body === undefined ? {} : {body:JSON.stringify(body)})
  });
  const type = response.headers.get('content-type') || '';
  if (!type.includes('application/json')) throw new Error('Backend unavailable. Open the editor from the KKM development server.');
  const data = await response.json();
  if (!response.ok) {
    if(response.status===401 && path!=='login') showLogin();
    throw new Error(data.error || 'Unable to save.');
  }
  return data;
}
function showLogin() { $('#login').hidden=false; $('#dashboard').hidden=true; $('#logout').hidden=true; }
function list() {
  const openGroups = new Set([...$('#list').querySelectorAll('details[open]')].map(group=>group.dataset.category));
  $('#list').replaceChildren();
  const query = $('#search').value.trim().toLowerCase();
  const matching = products.filter(product=>product.name.toLowerCase().includes(query));
  const groups = categories.map(category=>({
    category,
    products:matching.filter(product=>(product.categories || [product.category]).includes(category))
  }));
  const unassigned = matching.filter(product=>!(product.categories || [product.category]).some(category=>categories.includes(category)));
  if(unassigned.length) groups.push({category:'Uncategorised',products:unassigned});
  groups.filter(group=>!query || group.products.length).forEach(group=>{
    const section=document.createElement('details');
    section.className='product-category';section.dataset.category=group.category;
    section.open=!!query || openGroups.has(group.category) || group.products.some(product=>selected?.id===product.id);
    const heading=document.createElement('summary');heading.textContent=group.category==='Sale'?'Sale Items':group.category;
    const items=document.createElement('div');items.className='category-products';
    group.products.forEach(product=>{
      const button=document.createElement('button');
      button.type='button';button.textContent=product.name+' · '+product.status;
      button.setAttribute('aria-pressed',String(selected?.id===product.id));
      button.addEventListener('click',()=>{if(canLeave())edit(product)});
      items.append(button);
    });
    if(!group.products.length){
      const empty=document.createElement('p');empty.className='note';empty.textContent='No products in this category yet.';items.append(empty);
    }
    section.append(heading,items);$('#list').append(section);
  });
  if(!matching.length){
    const empty=document.createElement('p');empty.className='note';empty.textContent='No products found.';
    $('#list').append(empty);
  }
}
function canLeave() { return !dirty || confirm('Discard the unsaved changes to this product?'); }
let draggedPhoto = null;
function movePhoto(from,to) {
  if(from===to || from<0 || to<0 || from>=images.length || to>=images.length)return;
  images.splice(to,0,images.splice(from,1)[0]);
  dirty=true;drawPhotos();updateImageOptions();
}
function updateVariantPreview(row) {
  const image=row.querySelector('.variant-preview');
  const url=row.querySelector('[data-field="image"]').value;
  image.hidden=!url;
  if(url)image.src=url;else image.removeAttribute('src');
  image.alt=(row.querySelector('[data-field="colour"]').value || 'Variant')+' product image';
}
function drawPhotos() {
  $('#photos').replaceChildren();
  images.forEach((url,index)=>{
    const card=document.createElement('div'); card.className='photo';
    card.draggable=true;card.tabIndex=0;
    card.setAttribute('aria-label','Product image '+(index+1)+'. Drag to reorder, or use left and right arrow keys.');
    card.addEventListener('dragstart',event=>{
      draggedPhoto=index;event.dataTransfer.effectAllowed='move';
      event.dataTransfer.setData('text/plain',String(index));card.classList.add('dragging');
    });
    card.addEventListener('dragover',event=>{
      if(draggedPhoto===null)return;
      event.preventDefault();event.dataTransfer.dropEffect='move';card.classList.add('drop-target');
    });
    card.addEventListener('dragleave',()=>card.classList.remove('drop-target'));
    card.addEventListener('drop',event=>{
      event.preventDefault();
      if(draggedPhoto!==null)movePhoto(draggedPhoto,index);
      draggedPhoto=null;
    });
    card.addEventListener('dragend',()=>{
      draggedPhoto=null;
      document.querySelectorAll('.photo').forEach(photo=>photo.classList.remove('dragging','drop-target'));
    });
    card.addEventListener('keydown',event=>{
      if(event.target!==card || !['ArrowLeft','ArrowRight'].includes(event.key))return;
      event.preventDefault();
      const target=index+(event.key==='ArrowLeft'?-1:1);
      movePhoto(index,target);$('#photos').children[Math.max(0,Math.min(images.length-1,target))]?.focus();
    });
    const image=document.createElement('img'); image.src=url; image.alt='Product image '+(index+1);image.draggable=false;
    const remove=document.createElement('button'); remove.type='button'; remove.textContent='Remove';
    remove.addEventListener('click',()=>{images.splice(index,1);dirty=true;drawPhotos();updateImageOptions();});
    card.append(image,remove);$('#photos').append(card);
  });
}
function updateImageOptions() {
  document.querySelectorAll('.variant select').forEach(select=>{
    const current=select.value; select.replaceChildren();
    select.append(new Option('No variant image',''));
    images.forEach((url,i)=>select.append(new Option('Product image '+(i+1),url)));
    select.value=images.includes(current)?current:'';
    updateVariantPreview(select.closest('.variant'));
  });
}
function addVariant(variant={}) {
  const row=document.createElement('div'); row.className='variant';
  const fields=document.createElement('div'); fields.className='variant-fields';
  for(const [key,label,type] of [['colour','Colour','text'],['size','Size','text'],['stock','Stock','number']]) {
    const wrap=document.createElement('label');wrap.textContent=label;
    const input=document.createElement('input');input.dataset.field=key;input.type=type;
    input.value=variant[key]??(key==='stock'?0:'');
    if(type==='number'){input.min='0';input.max='1000000';input.step='1';input.required=true;}
    else input.maxLength=key==='size'?40:80;
    wrap.append(input);fields.append(wrap);
  }
  const label=document.createElement('label');label.textContent='Variant image';
  const select=document.createElement('select');select.dataset.field='image';label.append(select);
  const remove=document.createElement('button');remove.type='button';remove.className='btn btn-outline';remove.textContent='Remove variant';
  remove.addEventListener('click',()=>{row.remove();dirty=true;});
  const preview=document.createElement('img');preview.className='variant-preview';preview.hidden=true;
  row.append(fields,label,preview,remove);$('#variants').append(row);updateImageOptions();select.value=variant.image||'';
  select.addEventListener('change',()=>{dirty=true;updateVariantPreview(row);});
  fields.addEventListener('input',()=>updateVariantPreview(row));
  updateVariantPreview(row);
}

function fillSubcategories(value='') {
  const select=form.elements.subcategory;
  select.replaceChildren(new Option('Choose a subcategory',''));
  (taxonomy[form.elements.format.value] || []).forEach(name=>select.append(new Option(name,name)));
  select.disabled=!(taxonomy[form.elements.format.value] || []).length;
  select.value=(taxonomy[form.elements.format.value] || []).includes(value)?value:'';
}
function fillFormats(value='', subcategory='') {
  const select=form.elements.format;
  select.replaceChildren(new Option('Choose a format',''));
  Object.keys(taxonomy).forEach(name=>select.append(new Option(name,name)));
  select.value=Object.hasOwn(taxonomy,value)?value:'';
  fillSubcategories(subcategory);
}
function fillManagerSubcategories() {
  const select=$('#manage-subcategory');
  select.replaceChildren();
  (taxonomy[$('#manage-format').value] || []).forEach(name=>select.append(new Option(name,name)));
  $('#remove-subcategory').disabled=!select.options.length;
  $('#add-subcategory').disabled=!$('#manage-format').value;
  $('#remove-format').disabled=!$('#manage-format').value;
}
function fillManager(preferred='') {
  const select=$('#manage-format');
  const current=preferred || select.value;
  select.replaceChildren();
  Object.keys(taxonomy).forEach(name=>select.append(new Option(name,name)));
  if(Object.hasOwn(taxonomy,current))select.value=current;
  fillManagerSubcategories();
}
async function changeTaxonomy(action,kind,name,parent='') {
  const status=$('#taxonomy-message');
  if(!name.trim()){status.textContent='Enter a name first.';return;}
  if(action==='remove' && !confirm('Remove '+name+'?'))return;
  const buttons=[...$('#taxonomy-manager').querySelectorAll('button')];
  buttons.forEach(button=>button.disabled=true);
  try {
    const result=await api('taxonomy','POST',{action,kind,name:name.trim(),parent});
    const fmt=form.elements.format.value, sub=form.elements.subcategory.value;
    taxonomy=result.taxonomy;fillFormats(fmt,sub);fillManager(kind==='format'&&action==='add'?name.trim():parent);
    $('#new-format-name').value='';$('#new-subcategory-name').value='';
    status.textContent=action==='add'?'Added '+name.trim()+'.':'Removed '+name+'.';
  } catch(error) {status.textContent=error.message;}
  finally {buttons.forEach(button=>button.disabled=false);fillManagerSubcategories();}
}
form.elements.format.addEventListener('change',()=>fillSubcategories());
$('#manage-format').addEventListener('change',fillManagerSubcategories);
$('#add-format').addEventListener('click',()=>changeTaxonomy('add','format',$('#new-format-name').value));
$('#remove-format').addEventListener('click',()=>changeTaxonomy('remove','format',$('#manage-format').value));
$('#add-subcategory').addEventListener('click',()=>changeTaxonomy('add','subcategory',$('#new-subcategory-name').value,$('#manage-format').value));
$('#remove-subcategory').addEventListener('click',()=>changeTaxonomy('remove','subcategory',$('#manage-subcategory').value,$('#manage-format').value));

function edit(product=null) {
  selected=product; form.reset();images=[...(product?.images || (product?.image?[product.image]:[]))];
  $('#editor-title').textContent=product?'Edit product':'New product';
  fillFormats(product?.format||'',product?.subcategory||'');
  for(const key of ['name','description','price','stock','collection','status']) {
    if(product && product[key]!==undefined)form.elements[key].value=product[key];
  }
  $('#categories').replaceChildren();
  categories.forEach(category=>{
    const label=document.createElement('label');const input=document.createElement('input');
    input.type='checkbox';input.name='category';input.value=category;
    input.checked=(product?.categories || [product?.category]).includes(category);
    label.append(input,document.createTextNode(category==='Sale'?'Sale Items':category));$('#categories').append(label);
  });
  $('#variants').replaceChildren();drawPhotos();(product?.variants||[]).forEach(addVariant);
  $('#cap-note').hidden=product?.url!=='yhwh-cap.html';
  dirty=false;list();
  if(window.staffRole==='viewer')form.querySelectorAll('input,select,textarea,button').forEach(el=>el.disabled=true);
}
async function start(data) {
  window.staffRole=data.role;
  csrf=data.csrf;categories=data.categories;
  $('#users-link').hidden=data.role!=='administrator';
  $('#new').disabled=data.role==='viewer';
  if(!data.taxonomy)throw new Error('The backend update needs a server restart.');
  taxonomy=data.taxonomy;fillManager();
  products=(await api('products')).products;
  $('#login').hidden=true;$('#dashboard').hidden=false;$('#logout').hidden=false;
  edit();message('');
}
$('#login').addEventListener('submit',async event=>{
  event.preventDefault();const button=event.submitter;button.disabled=true;
  try{await start(await api('login','POST',{password:$('#login').elements.password.value,email:$('#login').elements.email.value}));$('#login').reset();}
  catch(error){message(error.message);}finally{button.disabled=false;}
});
$('#logout').addEventListener('click',async()=>{
  if(!canLeave())return;
  try{await api('logout','POST',{});csrf='';dirty=false;showLogin();message('Signed out.');}
  catch(error){message(error.message);}
});
$('#search').addEventListener('input',list);
$('#new').addEventListener('click',()=>{if(canLeave()){edit();form.elements.name.focus();}});
$('#discard').addEventListener('click',()=>{
  edit(selected);
  message('Unsaved product changes discarded.');
});
$('#add-variant').addEventListener('click',()=>{if($('#variants').children.length>=100)return message('Use at most 100 variants.');addVariant();dirty=true;});
form.addEventListener('input',event=>{if(!event.target.closest('#taxonomy-manager'))dirty=true;});
$('#upload').addEventListener('change',async event=>{
  const files=[...event.target.files];
  if(files.length+images.length>12){message('Use at most 12 images.');event.target.value='';return;}
  $('#save').disabled=true;$('#discard').disabled=true;event.target.disabled=true;
  try{
    for(const file of files){
      if(file.size>5*1024*1024)throw new Error('Images must be under 5 MB.');
      const base64=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
      const result=await api('images','POST',{data:base64});images.push(result.url);dirty=true;
      drawPhotos();updateImageOptions();
    }
    message('Images uploaded. Save the product to apply them.');
  }catch(error){message(error.message);}finally{$('#save').disabled=false;$('#discard').disabled=false;event.target.disabled=false;event.target.value='';}
});
form.addEventListener('submit',async event=>{
  event.preventDefault();$('#save').disabled=true;$('#discard').disabled=true;
  const values=new FormData(form);
  const variants=[...document.querySelectorAll('.variant')].map(row=>Object.fromEntries([...row.querySelectorAll('[data-field]')].map(input=>[input.dataset.field,input.dataset.field==='stock'?Number(input.value):input.value])));
  const product={revision:selected?.revision||0,name:values.get('name'),description:values.get('description'),price:Number(values.get('price')),stock:Number(values.get('stock')),format:values.get('format'),subcategory:values.get('subcategory'),collection:values.get('collection'),status:values.get('status'),categories:values.getAll('category'),images,variants,size:selected?.size||[],colour:selected?.colour||[]};
  if(!product.categories.length){message('Choose at least one category.');$('#save').disabled=false;$('#discard').disabled=false;return;}
  try{
    const result=await api(selected?'products/'+selected.id:'products',selected?'PUT':'POST',product);
    products=(await api('products')).products;edit(result.product);
    message(result.product.status==='published'?'Product saved and published to the development shop.':'Draft saved. It is hidden from the development shop.');
  }catch(error){message(error.message);}finally{$('#save').disabled=false;$('#discard').disabled=false;}
});
window.addEventListener('beforeunload',event=>{if(dirty){event.preventDefault();event.returnValue='';}});
(async()=>{try{await start(await api('session'));}catch(error){if(error.message.includes('Sign in'))showLogin();else{$('#offline').hidden=false;message(error.message);}}})();
