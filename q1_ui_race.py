"""Q1 - UI race conditions (Playwright, Python). Run: python mock_shop_server.py & python q1_ui_race.py"""
import asyncio, random, time, sys
from playwright.async_api import async_playwright, Error as PWError, TimeoutError as PWTimeout

BASE = "http://127.0.0.1:8000"

# Records aria-busy / skeleton transitions inside the page (survives navigation via init script)
OBSERVER = """
(() => {
  window.__transitions = [];
  const log = s => window.__transitions.push({state: s, t: performance.now()});
  const attach = () => {
    const grid = document.getElementById('grid'); if (!grid) return;
    const read = () => {
      const busy = grid.getAttribute('aria-busy');
      const skel = !!grid.querySelector('[data-testid=skeleton]');
      log(busy === 'true' && skel ? 'skeleton' : busy === 'false' ? 'ready' : 'other');
    };
    read();
    new MutationObserver(read).observe(grid, {attributes: true, attributeFilter: ['aria-busy'], childList: true});
  };
  document.addEventListener('DOMContentLoaded', attach);
})();
"""

async def next_frames(page, n=1):
    """Yield to the browser for n animation frames (no static sleep)."""
    for _ in range(n):
        await page.evaluate("() => new Promise(r => requestAnimationFrame(() => r()))")

async def poll_until(page, js_expr, timeout_s=20.0, label="condition"):
    """Custom async state poll: evaluates a JS predicate once per animation frame until true or deadline."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if await page.evaluate(f"() => Boolean({js_expr})"):
            return True
        await next_frames(page)
    raise TimeoutError(f"poll timed out waiting for {label}")

class CircuitBreaker:
    """CLOSED -> (N consecutive failures) -> OPEN. Backoff = animation frames, not sleep."""
    def __init__(self, page, max_failures=3):
        self.page, self.max_failures, self.failures, self.state = page, max_failures, 0, "CLOSED"
    async def call(self, fn):
        while True:
            if self.state == "OPEN":
                raise RuntimeError("circuit OPEN: refusing further attempts")
            try:
                result = await fn()
                self.failures = 0
                return result
            except (PWError, PWTimeout) as e:      # Playwright equivalents of Stale/ClickIntercepted
                self.failures += 1
                print(f"[breaker] failure {self.failures}/{self.max_failures}: {str(e).splitlines()[0]}")
                if self.failures >= self.max_failures:
                    self.state = "OPEN"; raise
                await next_frames(self.page, 2 ** self.failures)   # exponential backoff in frames

async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        ctx = await browser.new_context()
        page = await ctx.new_page()
        console_errors, evidence = [], {}
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        await page.add_init_script(OBSERVER)

        # 1) Latency injection 3000-6000 ms on product listing
        async def slow_products(route):
            delay = random.uniform(3.0, 6.0)
            evidence["delay_s"] = round(delay, 2)
            await asyncio.sleep(delay)                      # injected network latency (allowed)
            await route.fulfill(response=await route.fetch())
        await page.route("**/api/products", slow_products)

        await page.goto(BASE)
        # 2) State poll: skeleton (aria-busy=true) -> ready (aria-busy=false)
        await poll_until(page, "window.__transitions.some(x=>x.state==='skeleton')", label="skeleton state")
        await poll_until(page, "window.__transitions.some(x=>x.state==='ready')", label="ready state")
        seq = [x["state"] for x in await page.evaluate("window.__transitions")]
        order = [s for i, s in enumerate(seq) if i == 0 or s != seq[i-1]]
        assert order.index("skeleton") < order.index("ready"), f"bad transition order {order}"
        print(f"[state] transitions={order} injected_delay={evidence['delay_s']}s")

        # 3) Flakiness trap: double-click immediately (<100 ms) after skeleton disappears
        t_ready = await page.evaluate("window.__transitions.filter(x=>x.state==='ready')[0].t")
        breaker = CircuitBreaker(page)
        size_btn = page.locator("[data-testid=size-btn]").first
        t0 = await page.evaluate("performance.now()")
        await breaker.call(lambda: size_btn.dblclick(delay=20, timeout=1500))
        print(f"[trap] dblclick fired {round(t0 - t_ready, 1)} ms after skeleton removal (breaker={breaker.state})")
        assert await page.locator("#count").inner_text() == "1", "double click must stay idempotent (qty==1)"

        # 4) Cart mutator: corrupt quantity-update response
        await page.goto(f"{BASE}/cart.html")
        async def corrupt(route):
            evidence["injected_at"] = time.time()
            await route.fulfill(status=200, content_type="application/json",
                                body='{"quantity": 2.5, "price": "NaN-USD"}')
        await page.route("**/api/cart/update", corrupt)
        seen = {}
        async def on_resp(resp):
            if resp.url.endswith("/api/cart/update"):
                seen["body"] = await resp.text()
        page.on("response", lambda r: asyncio.ensure_future(on_resp(r)))
        await page.click("#update")
        await poll_until(page, "document.querySelector('[data-testid=error-boundary]') || "
                               "document.getElementById('qty').textContent !== '1'", label="client reaction")

        # (a) detection integrity
        assert "injected_at" in evidence and '"quantity": 2.5' in seen.get("body", ""), "corrupt payload not proven"
        print("[detect] corrupted payload delivered to app thread:", seen["body"])
        # (b) behavioural capture + (c) assertions
        boundary = await page.locator("[data-testid=error-boundary]").count()
        qty = await page.locator("#qty").inner_text()
        price = await page.locator("#price").inner_text()
        print(f"[capture] boundary={boundary} qty={qty!r} price={price!r} console_errors={console_errors}")
        if boundary:
            assert qty == "1" and any("CartBoundary" in e for e in console_errors)
            print("VERDICT: SECURE ERROR-BOUNDARY FALLBACK (bad data rejected, UI state preserved, telemetry emitted)")
        else:
            print("VERDICT: HIGH-RISK SILENT FAILURE (corrupt value rendered unvalidated)"); sys.exit(1)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
