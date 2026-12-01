const photos = ["https://static.wixstatic.com/media/e1df27_9e9ad9cf36284075a9ff1a1d1e34f8e5~mv2.png","https://static.wixstatic.com/media/e1df27_0e0e24afccae4dbcb5d9ef6d9f709263~mv2.png","https://static.wixstatic.com/media/e1df27_83872324517c43ddae7af1d6614abba2~mv2.png","https://static.wixstatic.com/media/e1df27_cc8b0716bbcf424998f1bccc98363cd7~mv2.png","https://static.wixstatic.com/media/e1df27_e523935f31e0408a8c27bf30c0ff5c39~mv2.png","https://static.wixstatic.com/media/e1df27_9b139665867946039237482316230a78~mv2.png","https://static.wixstatic.com/media/e1df27_5c4b25c96dae40a3b05fa7f705c8e9b0~mv2.png","https://static.wixstatic.com/media/e1df27_a88e3e467e38459eb4540175806e69c8~mv2.png","https://static.wixstatic.com/media/e1df27_45b5e1790ff14f489a2039ca239da464~mv2.png","https://static.wixstatic.com/media/e1df27_129d6b6e256a4a1997fc1caa6242fcba~mv2.png","https://static.wixstatic.com/media/e1df27_a8c7702e425c492eac8c73e6decc6216~mv2.png","https://static.wixstatic.com/media/e1df27_f69879343cac47cba1786fa6972b3055~mv2.png"];
const colours = ['White','Black','Pink','Red','Baby Blue','Black with Red YHWH'];
const storageKey = 'kkm:demo:cap-cart';
const form = document.querySelector('#purchase');
let cart = [];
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
    const text = document.createElement('p');
    text.textContent = item.quantity+' × YHWH Signature Cap · '+item.colour+' · '+money(item.quantity*50);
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
    row.append(text,remove);
    container.append(row);
  });
  if (!cart.length) container.textContent = 'Your demo cart is empty.';
  document.querySelector('#cart-total').textContent = 'Subtotal '+money(cart.reduce((sum,item)=>sum+item.quantity*50,0));
  document.querySelector('#checkout').disabled = !cart.length;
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
  showPhoto(colourPhotos[colour] ?? 0, colour);
});
form.addEventListener('submit',event=>{
  event.preventDefault();
  const colour = form.elements.colour.value;
  const quantity = Number(form.elements.quantity.value);
  if (!colours.includes(colour) || !Number.isInteger(quantity) || quantity<1 || quantity>10) return;
  const existing = cart.find(item=>item.colour===colour);
  const status = document.querySelector('#purchase-status');
  if (existing && existing.quantity+quantity>10) {
    status.textContent = 'Maximum 10 of each colour in the demo cart.';
    return;
  }
  if (existing) existing.quantity+=quantity;
  else cart.push({colour,quantity});
  const saved = saveCart();
  renderCart();
  document.querySelector('#order-status').textContent = '';
  status.textContent = saved ? 'Added to your demo cart.' : 'Added for this visit. Browser storage is unavailable.';
});
document.querySelector('#checkout').addEventListener('click',()=>{
  if (!cart.length) return;
  const total = cart.reduce((sum,item)=>sum+item.quantity*50,0);
  const order = cart.map(item=>item.quantity+' × '+item.colour).join(', ');
  cart = [];
  const saved = saveCart();
  renderCart();
  document.querySelector('#purchase-status').textContent = '';
  document.querySelector('#order-status').textContent = 'Test order complete · '+order+' · '+money(total)+'. Nothing was charged or shipped.'+(saved?'':' Browser storage could not be updated.');
});
renderCart();
