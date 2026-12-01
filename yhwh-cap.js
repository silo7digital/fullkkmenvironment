const photos = ["https://static.wixstatic.com/media/e1df27_9e9ad9cf36284075a9ff1a1d1e34f8e5~mv2.png","https://static.wixstatic.com/media/e1df27_0e0e24afccae4dbcb5d9ef6d9f709263~mv2.png","https://static.wixstatic.com/media/e1df27_83872324517c43ddae7af1d6614abba2~mv2.png","https://static.wixstatic.com/media/e1df27_cc8b0716bbcf424998f1bccc98363cd7~mv2.png","https://static.wixstatic.com/media/e1df27_e523935f31e0408a8c27bf30c0ff5c39~mv2.png","https://static.wixstatic.com/media/e1df27_9b139665867946039237482316230a78~mv2.png","https://static.wixstatic.com/media/e1df27_5c4b25c96dae40a3b05fa7f705c8e9b0~mv2.png","https://static.wixstatic.com/media/e1df27_a88e3e467e38459eb4540175806e69c8~mv2.png","https://static.wixstatic.com/media/e1df27_45b5e1790ff14f489a2039ca239da464~mv2.png","https://static.wixstatic.com/media/e1df27_129d6b6e256a4a1997fc1caa6242fcba~mv2.png","https://static.wixstatic.com/media/e1df27_a8c7702e425c492eac8c73e6decc6216~mv2.png","https://static.wixstatic.com/media/e1df27_f69879343cac47cba1786fa6972b3055~mv2.png"];
const colours = ['White','Black','Pink','Red','Baby Blue','Black with Red YHWH'];
const storageKey = 'kkm:demo:cap-cart';
const form = document.querySelector('#purchase');
let cart = [], stockProduct=null;
const buy=form.querySelector('button[type="submit"]');
buy.disabled=true;
const stockNote=form.querySelector('.demo-note');
function stockState(){
  const colour=form.elements.colour.value;
  const variant=stockProduct?.variants?.find(v=>v.colour===colour);
  const available=variant?.available ?? variant?.stock ?? 0;
  buy.disabled=!variant || available<=0;
  buy.textContent=variant && available<=0?'Out of stock':'Add to demo cart →';
  stockNote.textContent=!stockProduct?'Stock unavailable. Open the connected development shop.':!colour?'Select a colour to check availability.':available<=0?'Out of stock — this colourway is currently unavailable.':'In stock';
  stockNote.style.cssText='margin:0;color:var(--red);font-weight:700';
}
try {
  const stored = JSON.parse(localStorage.getItem(storageKey) || '[]');
  if (Array.isArray(stored)) cart = stored.filter(item => colours.includes(item?.colour) && Number.isInteger(item.quantity) && item.quantity > 0 && item.quantity <= 10);
} catch {}
function saveCart() {
  try { localStorage.setItem(storageKey, JSON.stringify(cart)); return true; } catch { return false; }
}
const money = amount => new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(amount);
function renderCart() {
  document.querySelector('#cart-link').textContent = 'Demo cart ('+cart.reduce((sum,item)=>sum+item.quantity,0)+')';
}
const colourPhotos = {White:0,Black:6,Pink:4,Red:2,'Baby Blue':10,'Black with Red YHWH':8};
function showPhoto(index, colour) {
  const photo = document.querySelector('#main-photo');
  photo.src = photos[index];
  photo.alt = colour ? 'YHWH Signature Cap in '+colour : 'YHWH Signature Cap, product photo '+(index+1);
  document.querySelectorAll('[data-image]').forEach(button=>button.setAttribute('aria-pressed',String(Number(button.dataset.image)===index)));
}
document.querySelector('.thumbnails').addEventListener('click',event=>{
  const button = event.target.closest('[data-image]');
  if (button) showPhoto(Number(button.dataset.image));
});
form.elements.colour.addEventListener('change',()=>{
  const colour = form.elements.colour.value;
  showPhoto(colourPhotos[colour] ?? 0, colour);stockState();
});
form.addEventListener('submit',event=>{
  event.preventDefault();
  const colour = form.elements.colour.value;
  const quantity = Number(form.elements.quantity.value);
  if (!colours.includes(colour) || !Number.isInteger(quantity) || quantity<1 || quantity>10) return;
  const variant=stockProduct?.variants?.find(v=>v.colour===colour);
  const available=variant?.available ?? variant?.stock ?? 0;
  const existing = cart.find(item=>item.colour===colour);
  if(quantity+(existing?.quantity||0)>available){document.querySelector('#purchase-status').textContent='This quantity is not available for the selected colour.';stockState();return;}
  const status = document.querySelector('#purchase-status');
  if (existing && existing.quantity+quantity>10) {
    status.textContent = 'Maximum 10 of each colour in the demo cart.';
    return;
  }
  if (existing) existing.quantity+=quantity;
  else cart.push({colour,quantity});
  const saved = saveCart();
  renderCart();
  status.textContent = saved ? 'Added to your demo cart.' : 'Added for this visit. Browser storage is unavailable.';
});
renderCart();

async function loadSavedGallery() {
  try {
    const response=await fetch('/api/products',{credentials:'same-origin'});
    if(!response.ok || !(response.headers.get('content-type') || '').includes('application/json'))return;
    const data=await response.json();
    const product=data.products.find(item=>item.id==='sample-3-0');
    stockProduct=product || null;
    if(product){
      for(const option of form.elements.colour.options){
        if(!option.value)continue;
        const variant=product.variants?.find(v=>v.colour===option.value);
        const available=variant?.available ?? variant?.stock ?? 0;
        option.value=option.value;
        option.textContent=option.value+(available<=0?' — Out of stock':'');
      }
      document.querySelector('.cap-price').textContent=money(product.price)+' USD';
    }
    stockState();
    if(!product?.images?.length)return;
    const colourUrls=Object.fromEntries(Object.entries(colourPhotos).map(([colour,index])=>[colour,photos[index]]));
    photos.splice(0,photos.length,...product.images);
    (product.variants || []).forEach(variant=>{if(variant.image)colourUrls[variant.colour]=variant.image;});
    Object.keys(colourPhotos).forEach(colour=>{colourPhotos[colour]=Math.max(0,photos.indexOf(colourUrls[colour]));});
    const gallery=document.querySelector('.thumbnails');gallery.replaceChildren();
    photos.forEach((url,index)=>{
      const button=document.createElement('button');button.type='button';button.dataset.image=index;
      button.setAttribute('aria-label','View product photo '+(index+1));
      const image=document.createElement('img');image.src=url;image.alt='';image.loading='lazy';image.width=150;image.height=150;
      button.append(image);gallery.append(button);
    });
    const colour=form.elements.colour.value;
    showPhoto(colour ? colourPhotos[colour] ?? 0 : 0,colour);
    gallery.dataset.savedOrder='true';
  } catch {
    // Static GitHub Pages keeps the existing gallery when the development API is unavailable.
  }
}
stockState();
loadSavedGallery();
