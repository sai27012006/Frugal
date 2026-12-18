"""Q2 - API chaining, dynamic X-Idempotency-Key and the 'security pivot'. Runs against secure + vulnerable mock."""
import hashlib, json, subprocess, sys, time, urllib.request, urllib.error

def call(method, url, body=None, headers=None):
    data = json.dumps(body, separators=(",", ":")).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r: return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")

def scenario(port, label):
    base, findings = f"http://127.0.0.1:{port}", []
    print(f"\n=== {label} (port {port}) ===")
    _, auth = call("POST", f"{base}/auth"); token = auth["token"]
    # 1) chaining: POST -> extract id
    s, created = call("POST", f"{base}/booking", {"firstname": "Asha", "totalprice": 100}, {"Authorization": f"Bearer {token}"})
    assert s == 201; bid = created["bookingid"]; print(f"[1] created booking id={bid}")
    # 2) PUT with dynamic key = SHA-256(raw payload + timestamp)
    payload = {"firstname": "Asha", "totalprice": 250}
    raw = json.dumps(payload, separators=(",", ":"))
    key = hashlib.sha256((raw + str(time.time_ns())).encode()).hexdigest()
    s1, _ = call("PUT", f"{base}/booking/{bid}", payload, {"Authorization": f"Bearer {token}", "X-Idempotency-Key": key})
    t_done = time.monotonic(); print(f"[2] authed PUT -> {s1} key={key[:16]}...")
    assert s1 == 200
    # 3) pivot: same body + same key, token stripped, within 500 ms
    s2, body2 = call("PUT", f"{base}/booking/{bid}", payload, {"X-Idempotency-Key": key})
    gap_ms = (time.monotonic() - t_done) * 1000
    print(f"[3] unauthenticated replay -> {s2} (gap {gap_ms:.0f} ms)")
    assert gap_ms < 500, "replay exceeded 500 ms window"
    # 4) assertion layer
    if s2 in (401, 403):
        print("PASS: server enforced authentication before idempotency replay")
        return True
    if s2 == 200:
        msg = ("HIGH-RISK SECURITY VULNERABILITY: unauthenticated PUT returned 200 via idempotency cache "
               "(auth bypass / unsafe idempotency tracking)")
        print("FAIL: " + msg); findings.append(msg); return False
    print(f"UNEXPECTED status {s2}"); return False

if __name__ == "__main__":
    procs = [subprocess.Popen([sys.executable, "mock_gateway.py", "8081"]),
             subprocess.Popen([sys.executable, "mock_gateway.py", "8082", "--vulnerable"])]
    time.sleep(1.0)   # process start-up only
    try:
        secure_ok = scenario(8081, "SECURE gateway")
        vuln_ok = scenario(8082, "VULNERABLE gateway")
    finally:
        for p in procs: p.terminate()
    # Suite succeeds when it PASSES the secure target AND DETECTS the vulnerable one.
    sys.exit(0 if secure_ok and not vuln_ok else 1)
