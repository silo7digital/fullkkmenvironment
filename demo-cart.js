const colourImages = {"White":"https://static.wixstatic.com/media/e1df27_9e9ad9cf36284075a9ff1a1d1e34f8e5~mv2.png","Black":"https://static.wixstatic.com/media/e1df27_5c4b25c96dae40a3b05fa7f705c8e9b0~mv2.png","Pink":"https://static.wixstatic.com/media/e1df27_e523935f31e0408a8c27bf30c0ff5c39~mv2.png","Red":"https://static.wixstatic.com/media/e1df27_83872324517c43ddae7af1d6614abba2~mv2.png","Baby Blue":"https://static.wixstatic.com/media/e1df27_a8c7702e425c492eac8c73e6decc6216~mv2.png","Black with Red YHWH":"https://static.wixstatic.com/media/e1df27_45b5e1790ff14f489a2039ca239da464~mv2.png"};
const colours = ['White','Black','Pink','Red','Baby Blue','Black with Red YHWH'];
const storageKey = 'kkm:demo:cap-cart';
let cart = [], product=null, ready=false;
try {
  const stored = JSON.parse(localStorage.getItem(storageKey) || '[]');
  if (Array.isArray(stored)) cart = stored.filter(item => colours.includes(item?.colour) && Number.isInteger(item.quantity) && item.quantity > 0 && item.quantity <= 10);
} catch {}
function saveCart() {
  try { localStorage.setItem(storageKey, JSON.stringify(cart)); return true; } catch { return false; }
}
const money = amount => new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(amount);
function renderCart() {
  const container = document.querySelector('#cart-items');
  container.replaceChildren();
  cart.forEach((item,index) => {
    const row = document.createElement('div');
    row.className = 'cart-row';
    const imageLink = document.createElement('a');
    imageLink.href = 'yhwh-cap.html';
    const image = document.createElement('img');
    image.src = product?.variants?.find(v=>v.colour===item.colour)?.image || colourImages[item.colour];
    image.alt = 'YHWH Signature Cap in '+item.colour;
    image.width = 88;
    image.height = 88;
    imageLink.className = 'cart-thumbnail';
    imageLink.append(image);
    const text = document.createElement('div');
    text.className = 'cart-item-copy';
    const title = document.createElement('a');
    title.href = 'yhwh-cap.html';
    title.className = 'cart-item-title';
    title.textContent = 'YHWH Signature Cap';
    const description = document.createElement('p');
    description.className = 'cart-item-description';
    description.textContent = 'YHWH design with a message about renewing your mind inside the cap.';
    const options = document.createElement('p');
    options.textContent = 'Colour: '+item.colour+' · Quantity: '+item.quantity;
    const price = document.createElement('p');
    price.className = 'cart-item-price';
    price.textContent = money(item.quantity*(product?.price ?? 50));
    if(ready){
      const variant=product?.variants?.find(v=>v.colour===item.colour);
      const available=variant?.available ?? variant?.stock ?? 0;
      if(item.quantity>available){const note=document.createElement('p');note.textContent=available<=0?'Out of stock':'Only '+available+' available';note.style.cssText='color:var(--red);font-weight:700';text.append(note);}
    }
    text.append(title,description,options);
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.textContent = 'Remove';
    remove.setAttribute('aria-label','Remove '+item.colour+' cap');
    remove.addEventListener('click',()=>{
      cart.splice(index,1);
      saveCart();
      renderCart();
      document.querySelector('#cart-heading').setAttribute('tabindex','-1');
      document.querySelector('#cart-heading').focus({preventScroll:true});
    });
    text.append(remove);
    row.append(imageLink,text,price);
    container.append(row);
  });
  if (!cart.length) container.textContent = 'Your demo cart is empty.';
  document.querySelector('#cart-total').textContent = 'Subtotal '+money(cart.reduce((sum,item)=>sum+item.quantity*(product?.price ?? 50),0));
  document.querySelector('#checkout').disabled = !cart.length;
  document.querySelector('#cart-link').textContent = 'Demo cart ('+cart.reduce((sum,item)=>sum+item.quantity,0)+')';
}
document.querySelector('#checkout').addEventListener('click',()=>{
  if(cart.length)location.href='checkout.html';
});
renderCart();

(async()=>{
  try{
    const response=await fetch('api/products',{cache:'no-store'});
    if(!response.ok || !(response.headers.get('content-type')||'').includes('application/json'))throw Error('This static preview cannot save orders. Use the connected development shop for test checkout.');
    product=(await response.json()).products.find(p=>p.id==='sample-3-0');
    ready=true;renderCart();
  }catch(error){document.querySelector('#checkout').disabled=true;document.querySelector('#order-status').textContent=error.message;}
})();
