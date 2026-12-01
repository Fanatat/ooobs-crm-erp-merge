import json, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import merge
CACHE = {"t": 0, "body": None}
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            if time.time() - CACHE["t"] > 30 or CACHE["body"] is None:
                d = merge.build(); d.pop("_shared_contacts", None)
                CACHE["body"] = json.dumps(d, ensure_ascii=False).encode(); CACHE["t"] = time.time()
            b, code = CACHE["body"], 200
        except Exception as e:
            b, code = json.dumps({"error": str(e)}).encode(), 502
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", 8790), H).serve_forever()
