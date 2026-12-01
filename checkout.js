const storageKey='kkm:demo:cap-cart', pendingKey='kkm:test-checkout:pending', receiptKey='kkm:test-checkout:receipt';
const $=selector=>document.querySelector(selector);
const money=cents=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(cents/100);
let lines=[], quote=null, requestId='', cartSnapshot='';
function readCart(){const value=JSON.parse(localStorage.getItem(storageKey)||'[]');if(!Array.isArray(value))throw Error('Your cart could not be read. Return to the cart.');return value;}
async function checkout(body){
  const response=await fetch('/api/test-checkout',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-KKM-Test-Checkout':'1'},body:JSON.stringify(body)});
  if(!(response.headers.get('content-type')||'').includes('application/json'))throw Error('Test checkout needs the updated development server. No order has been confirmed here.');
  const data=await response.json();if(!response.ok)throw Error(data.error||'Unable to complete test checkout.');return data;
}
function display(order){
  $('#checkout-items').replaceChildren();
  order.lines.forEach(line=>{
    const row=document.createElement('p');row.textContent=line.quantity+' × '+line.name+' · '+line.variant+' · '+money(line.quantity*line.unit_cents);
    $('#checkout-items').append(row);
  });
  $('#cart-total').textContent='Subtotal '+money(order.total_cents);
}
function confirmOrder(order){
  display(order);$('#confirmation').hidden=false;$('#order-reference').textContent='Order reference: '+order.reference;
  $('#place-order').hidden=true;$('#retry-review').hidden=true;$('#back-cart').hidden=true;
  $('#checkout-status').textContent='Test order completed.';
  $('#cart-link').textContent='Demo cart (0)';
}
async function review(){
  $('#place-order').disabled=true;$('#retry-review').hidden=true;$('#checkout-status').textContent='Checking prices and availability…';
  try{
    const cart=readCart();cartSnapshot=JSON.stringify(cart);
    if(!cart.length){
      const receipt=JSON.parse(sessionStorage.getItem(receiptKey)||'null');
      if(receipt){confirmOrder(receipt);return;}
      throw Error('Your demo cart is empty. Add a product before checking out.');
    }
    const response=await fetch('/api/products',{credentials:'same-origin'});
    if(!response.ok || !(response.headers.get('content-type')||'').includes('application/json'))throw Error('Open checkout from the development shop.');
    const data=await response.json(),product=data.products.find(item=>item.id==='sample-3-0');
    if(!product)throw Error('This product is no longer available.');
    lines=cart.map(item=>{
      if(!Number.isInteger(item.quantity)||item.quantity<1||item.quantity>10)throw Error('Return to the cart and check quantities.');
      const variant=product.variants.find(v=>v.colour===item.colour);
      if(!variant)throw Error('A selected colour is no longer available. Return to your cart.');
      return {product_id:product.id,sku:JSON.stringify([variant.colour||'',variant.size||'']),quantity:item.quantity};
    });
    const signature=JSON.stringify(lines);
    let pending=JSON.parse(sessionStorage.getItem(pendingKey)||'null');
    if(pending?.signature!==signature)pending={signature,request_id:crypto.randomUUID()};
    requestId=pending.request_id;
    // Persist before sending: retrying after a lost response cannot create a second sale.
    sessionStorage.setItem(pendingKey,JSON.stringify(pending));
    quote=await checkout({lines,review:true,request_id:requestId});
    if(quote.reference){
      sessionStorage.setItem(receiptKey,JSON.stringify(quote));
      localStorage.setItem(storageKey,'[]');sessionStorage.removeItem(pendingKey);
      confirmOrder(quote);return;
    }
    display(quote);
    $('#place-order').disabled=false;$('#checkout-status').textContent='Ready to place a test order. No payment will be taken.';
  }catch(error){$('#checkout-status').textContent=error.message;$('#retry-review').hidden=false;}
}
$('#retry-review').addEventListener('click',review);
$('#place-order').addEventListener('click',async()=>{
  if(!quote)return;
  $('#place-order').disabled=true;$('#retry-review').hidden=true;
  try{
    if(JSON.stringify(readCart())!==cartSnapshot)throw Error('Your cart changed. Review checkout again.');
    const receipt=await checkout({lines,request_id:requestId,total_cents:quote.total_cents});
    // Only clear this checkout's cart; preserve edits made in another tab.
    let storageWarning='';
    try{
      sessionStorage.setItem(receiptKey,JSON.stringify(receipt));
      if(JSON.stringify(readCart())===cartSnapshot)localStorage.setItem(storageKey,'[]');
      sessionStorage.removeItem(pendingKey);
    }catch{storageWarning=' Your browser could not clear the cart. Do not place the same order again.';}
    confirmOrder(receipt);$('#checkout-status').textContent+=storageWarning;
  }catch(error){$('#checkout-status').textContent=error.message+' You may retry safely; the same checkout reference will be reused.';$('#place-order').disabled=false;$('#retry-review').hidden=false;}
});
review();
