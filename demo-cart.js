const colours = ['White','Black','Pink','Red','Baby Blue','Black with Red YHWH'];
const storageKey = 'kkm:demo:cap-cart';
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
document.querySelector('#checkout').addEventListener('click',()=>{
  if (!cart.length) return;
  const total = cart.reduce((sum,item)=>sum+item.quantity*50,0);
  const order = cart.map(item=>item.quantity+' × '+item.colour).join(', ');
  cart = [];
  const saved = saveCart();
  renderCart();
  document.querySelector('#order-status').textContent = 'Test order complete · '+order+' · '+money(total)+'. Nothing was charged or shipped.'+(saved?'':' Browser storage could not be updated.');
});
renderCart();
