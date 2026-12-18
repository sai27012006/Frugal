# AI-Native Test Lab

Solutions for the Frugal Testing / BuildNexTech Software Associate (Test) Intern assessment, Section A.

**Live demo:** https://claude.ai/artifact/Da1z1UV9J5Mt1cGfEMYPXz
(after enabling GitHub Pages, `index.html` is also served at `https://<your-username>.github.io/<repo>/`)

| Folder | Scenario | What it shows |
|---|---|---|
| `code/Q1` | UI race conditions | Playwright, 3-6 s injected latency, per-frame `aria-busy` state poll (no sleeps), double-click trap with circuit breaker, corrupted cart payload |
| `code/Q2` | Idempotency attack | Mock gateway (secure and vulnerable modes), SHA-256 `X-Idempotency-Key`, unauthenticated replay within 500 ms |
| `code/Q3` | Closed Shadow DOM | `attachShadow` hook plus recursive walker, and the chain-of-thought accessibility-locator prompt |
| `index.html` | Browser demo | Interactive simulation of all three with a "Run all" scoreboard |

## Run locally
```bash
# Q2 (no dependencies)
cd code/Q2 && python q2_idempotency_test.py

# Q1
pip install -r requirements.txt && playwright install chromium
cd code/Q1 && python mock_shop_server.py &
python q1_ui_race.py
```
Expected: Q2 passes on the secure gateway (401) and flags the vulnerable one (200); Q1 ends with `SECURE ERROR-BOUNDARY FALLBACK`.

## Deploy the demo to GitHub Pages
Settings > Pages > Deploy from branch > `main` / root.
