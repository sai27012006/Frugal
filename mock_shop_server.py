"""Local MFE-style mock shop: skeleton (aria-busy) -> products -> late re-hydration, cart update API."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

INDEX = """<!doctype html><html><head><meta charset="utf-8"><title>Mock MFE Shop</title></head><body>
<h1>Mock MFE Shop</h1>
<main id="grid" aria-busy="true">
  <div class="skeleton" data-testid="skeleton">Loading...</div>
  <div class="skeleton" data-testid="skeleton"></div>
</main>
<a id="cart-link" href="/cart.html">Cart (<span id="count">0</span>)</a>
<script>
function renderCards(items){
  const g=document.getElementById('grid'); g.replaceChildren();
  items.forEach(p=>{
    const c=document.createElement('article');
    c.innerHTML='<h2>'+p.name+'</h2><p>'+p.price+'</p>';
    ['S','M','L'].forEach(s=>{
      const b=document.createElement('button');
      b.setAttribute('data-testid','size-btn'); b.textContent=s;
      b.addEventListener('click',()=>{            // idempotent add
        localStorage.setItem('cart',JSON.stringify({sku:p.sku,qty:1}));
        document.getElementById('count').textContent='1';
      });
      c.appendChild(b);
    });
    g.appendChild(c);
  });
}
fetch('/api/products').then(r=>r.json()).then(items=>{
  renderCards(items);
  document.getElementById('grid').setAttribute('aria-busy','false');
  setTimeout(()=>renderCards(items),60);          // late hydration = flakiness trap
});
</script></body></html>"""

CART = """<!doctype html><html><head><meta charset="utf-8"><title>Cart</title></head><body>
<h1>Cart</h1>
<p>Qty: <span id="qty">1</span> | Price: <span id="price">$1299.00</span></p>
<button id="update">Update qty to 2</button>
<div id="root"></div>
<script>
document.getElementById('update').addEventListener('click', async ()=>{
  const sku=(JSON.parse(localStorage.getItem('cart')||'{}')).sku||'sku-1';
  try{
    const r=await fetch('/api/cart/update',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({sku,qty:2})});
    const d=await r.json();
    if(!Number.isInteger(d.quantity) || !/^\\$\\d+\\.\\d{2}$/.test(String(d.price)))
      throw new Error('Invalid cart payload: '+JSON.stringify(d));
    document.getElementById('qty').textContent=d.quantity;
    document.getElementById('price').textContent=d.price;
  }catch(e){
    console.error('[CartBoundary]',e.message);
    document.getElementById('root').innerHTML='<div data-testid="error-boundary" role="alert">Cart temporarily unavailable</div>';
  }
});
</script></body></html>"""

PRODUCTS = [{"sku": "sku-1", "name": "Denim Jacket", "price": "$1299.00"},
            {"sku": "sku-2", "name": "Linen Shirt", "price": "$799.00"}]

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        data = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        if self.path in ("/", "/index.html"): self._send(200, INDEX, "text/html")
        elif self.path == "/cart.html": self._send(200, CART, "text/html")
        elif self.path == "/api/products": self._send(200, json.dumps(PRODUCTS), "application/json")
        else: self._send(404, "not found", "text/plain")
    def do_POST(self):
        if self.path == "/api/cart/update":
            self._send(200, json.dumps({"quantity": 2, "price": "$2598.00"}), "application/json")
        else: self._send(404, "not found", "text/plain")
    def log_message(self, *a): pass

if __name__ == "__main__":
    print("Mock shop on http://127.0.0.1:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), H).serve_forever()
