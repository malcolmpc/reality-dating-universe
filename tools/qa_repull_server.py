from datetime import datetime, timezone
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "data/universe/universe_photos.json"


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_OPTIONS(self) -> None:
        self._send_json(200, {"ok": True})

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"ok": True})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path != "/repull-photo":
            self._send_json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        pid = str(body.get("person_id") or "").strip()
        entry = body.get("entry")

        doc = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        people = doc.setdefault("people", {})
        now_iso = datetime.now(timezone.utc).isoformat()

        if pid in people:
            if entry:
                people[pid]["previous_photo_url"] = people[pid].get("photo_url")
                people[pid]["photo_url"] = None
                people[pid]["status"] = "flagged_bad_match"
                people[pid]["flagged_reason"] = entry.get("reason", "wrong_person_first_name")
                people[pid]["updated_at_utc"] = now_iso
            else:
                if people[pid].get("status") == "flagged_bad_match":
                    people[pid]["status"] = "missing"
                    people[pid].pop("flagged_reason", None)
                    people[pid]["updated_at_utc"] = now_iso

        MANIFEST_PATH.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self._send_json(200, {"ok": True, "manifest_entry": people.get(pid)})


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("QA Repull Disk Saver listening on http://127.0.0.1:8765")
    server.serve_forever()
