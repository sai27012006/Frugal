"""Mock booking gateway with idempotency. python mock_gateway.py <port> [--vulnerable]
secure     : authenticate FIRST, then consult idempotency cache.
--vulnerable: consults idempotency cache BEFORE auth (replays cached 200 to unauthenticated callers)."""
import hashlib, json, re, sys, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8081
VULNERABLE = "--vulnerable" in sys.argv
TOKENS, BOOKINGS, IDEM, NEXT = set(), {}, {}, [1]

class H(BaseHTTPRequestHandler):
    def _json(self, code, obj, extra=None):
        d = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(d)))
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(d)
    def _body(self):
        return self.rfile.read(int(self.headers.get("Content-Length", 0)))
    def _authed(self):
        return self.headers.get("Authorization", "").replace("Bearer ", "") in TOKENS
    def do_POST(self):
        raw = self._body()
        if self.path == "/auth":
            t = uuid.uuid4().hex; TOKENS.add(t); return self._json(200, {"token": t})
        if self.path == "/booking":
            if not self._authed(): return self._json(401, {"error": "unauthorized"})
            bid = NEXT[0]; NEXT[0] += 1; BOOKINGS[bid] = json.loads(raw)
            return self._json(201, {"bookingid": bid, "booking": BOOKINGS[bid]})
        self._json(404, {"error": "not found"})
    def do_PUT(self):
        raw = self._body(); m = re.match(r"^/booking/(\d+)$", self.path)
        if not m: return self._json(404, {"error": "not found"})
        key = self.headers.get("X-Idempotency-Key"); bh = hashlib.sha256(raw).hexdigest()
        def replay():
            if key and key in IDEM:
                ph, code, resp = IDEM[key]
                if ph != bh: return self._json(422, {"error": "idempotency key reuse with different payload"}) or True
                return self._json(code, resp, {"Idempotent-Replay": "true"}) or True
            return False
        if VULNERABLE and replay(): return          # BUG: cache consulted before authentication
        if not self._authed(): return self._json(401, {"error": "unauthorized"})
        if replay(): return
        bid = int(m.group(1))
        if bid not in BOOKINGS: return self._json(404, {"error": "no such booking"})
        BOOKINGS[bid] = json.loads(raw); resp = {"bookingid": bid, "booking": BOOKINGS[bid]}
        if key: IDEM[key] = (bh, 200, resp)
        self._json(200, resp)
    def log_message(self, *a): pass

if __name__ == "__main__":
    print(f"gateway on :{PORT} vulnerable={VULNERABLE}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
