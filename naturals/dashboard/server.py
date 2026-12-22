"""Local governance dashboard server (stdlib only).

    python -m naturals.dashboard.server [--port 8080]

Serves the SPA + JSON APIs + an SSE task stream backed by the TaskStore.
Runs network audits and sub-agent summons in background threads via the
LocalOperationRunner (the same engine the Temporal backend uses).
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

STATIC = Path(__file__).parent / "static"
_CONTENT = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}

# single background run at a time (keeps the ops story legible)
_RUN_LOCK = threading.Lock()
_CURRENT_RUN: Optional[str] = None


def _agents():
    from ..adk_app import agents as A
    return A


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------- utils
    def log_message(self, fmt, *args):  # quiet
        pass

    def _json(self, obj, status: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _err(self, msg: str, status: int = 400) -> None:
        self._json({"error": msg}, status)

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except (json.JSONDecodeError, ValueError):
            return {}

    # ------------------------------------------------------------- routes
    def do_GET(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        path = u.path
        try:
            if path in ("/", "/index.html"):
                return self._file(STATIC / "index.html")
            if path.startswith("/static/"):
                name = Path(path[len("/static/"):]).name
                return self._file(STATIC / name)
            if path == "/api/overview":
                A = _agents()
                gov = A.get_network_overview()
                store = A._ensure_state()["store"]
                gov["run_log"] = {"stats": store.stats(), "runs": store.runs(15)}
                return self._json(gov)
            if path == "/api/outlets":
                return self._json(_agents().list_outlets())
            if path.startswith("/api/outlet/"):
                salon_id = path[len("/api/outlet/"):]
                return self._json(self._outlet_detail(salon_id))
            if path == "/api/tasks":
                q = parse_qs(u.query)
                after = int(q.get("after", ["0"])[0])
                salon = q.get("salon", [""])[0]
                A = _agents()
                return self._json(
                    A._ensure_state()["store"].recent_tasks(
                        after_id=after, salon_id=salon))
            if path == "/api/runs":
                A = _agents()
                return self._json(A._ensure_state()["store"].runs(30))
            if path == "/api/specialists":
                from salon_gap.agents.specialists import SPECIALIST_META
                return self._json([{"key": k, **v}
                                   for k, v in SPECIALIST_META.items()])
            if path == "/api/core_agents":
                return self._json([
                    {"key": "digital_audit", "name": "Digital Audit Agent",
                     "icon": "🩺",
                     "description": "Presence analysis, gap detection and the "
                                    "0-100 digital health score across 7 weighted dimensions.",
                     "phase": "A"},
                    {"key": "seo_aeo_geo", "name": "SEO · AEO · GEO Agent",
                     "icon": "📡",
                     "description": "Hyperlocal rankings, answer-engine readiness, "
                                    "geo signals, AI visibility index and competitor benchmarking.",
                     "phase": "A"},
                    {"key": "hyperlocal_ads", "name": "Hyperlocal Ads Agent",
                     "icon": "📣",
                     "description": "Tracking-tag forensics, paid share-of-voice, "
                                    "brand-keyword theft and local ad pressure.",
                     "phase": "A"},
                    {"key": "supervisor", "name": "Supervisor",
                     "icon": "🧠",
                     "description": "Runs after phase A and summons specialist "
                                    "sub-agents mid-pipeline based on explainable trigger rules.",
                     "phase": "B"},
                    {"key": "growth_strategy", "name": "Growth Strategy Agent",
                     "icon": "🚀",
                     "description": "De-duplicates every finding into a prioritised "
                                    "now/30/60/90-day plan with an urgency index.",
                     "phase": "C"},
                    {"key": "root_cause", "name": "Root-Cause Engine",
                     "icon": "🔍",
                     "description": "Answers 'why is it underperforming' with "
                                    "measured causal chains and business impact.",
                     "phase": "C"},
                ])
            if path == "/api/stream":
                return self._sse()
            return self._err("not found", 404)
        except BrokenPipeError:
            pass
        except Exception as exc:  # noqa: BLE001
            try:
                self._err(f"{type(exc).__name__}: {exc}", 500)
            except Exception:
                pass

    def do_POST(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        try:
            if u.path == "/api/run":
                return self._start_run()
            if u.path == "/api/summon":
                payload = self._body()
                return self._start_summon(payload.get("salon_id", ""),
                                          payload.get("specialist", ""),
                                          payload.get("reason", "dashboard summon"))
            return self._err("not found", 404)
        except BrokenPipeError:
            pass
        except Exception as exc:  # noqa: BLE001
            try:
                self._err(f"{type(exc).__name__}: {exc}", 500)
            except Exception:
                pass

    # ---------------------------------------------------------- handlers
    def _file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            return self._err("not found", 404)
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type",
                         _CONTENT.get(path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def _read_report(salon_id: str) -> Optional[dict]:
        A = _agents()
        out = Path(A._ensure_state()["engine"].output_dir)
        files = sorted(out.glob(f"{salon_id}_*.json"))
        if not files:
            return None
        return json.loads(files[-1].read_text(encoding="utf-8"))

    def _outlet_detail(self, salon_id: str) -> dict:
        A = _agents()
        st = A._ensure_state()
        data = self._read_report(salon_id)
        outlet = st["network"].by_id(salon_id)
        tasks = st["store"].recent_tasks(after_id=0, salon_id=salon_id, limit=200)
        summons = st["store"].summons(salon_id=salon_id)
        return {
            "outlet": outlet.to_dict() if outlet else {"id": salon_id},
            "report": data,
            "tasks": list(reversed(tasks)),
            "summons": summons,
        }

    def _start_run(self) -> None:
        global _CURRENT_RUN
        self._body()  # drain request body (keep-alive safety)
        if not _RUN_LOCK.acquire(blocking=False):
            return self._json({"error": "a run is already in progress"}, 409)
        try:

            def _work():
                global _CURRENT_RUN
                try:
                    A = _agents()
                    st = A._ensure_state()
                    res = st["runner"].run_network(st["network"])
                    _CURRENT_RUN = res["run_id"]
                except Exception as exc:  # noqa: BLE001
                    A = _agents()
                    st = A._ensure_state()
                    st["store"].add_task("ui-run", "", "governance", "failed",
                                         str(exc))
                finally:
                    _RUN_LOCK.release()

            _CURRENT_RUN = "starting…"
            threading.Thread(target=_work, daemon=True,
                             name="dashboard-run").start()
            return self._json({"status": "started"})
        except Exception:
            _RUN_LOCK.release()
            raise

    def _start_summon(self, salon_id: str, specialist: str,
                      reason: str) -> None:
        if not salon_id or not specialist:
            return self._err("salon_id and specialist required")

        def _work():
            try:
                A = _agents()
                st = A._ensure_state()
                st["runner"].summon(st["network"], salon_id, specialist,
                                    reason=reason, triggered_by="dashboard")
            except Exception as exc:  # noqa: BLE001
                st = A._ensure_state()
                st["store"].add_task("ui-summon", salon_id,
                                     f"specialist.{specialist}", "failed",
                                     str(exc))

        threading.Thread(target=_work, daemon=True,
                         name="dashboard-summon").start()
        return self._json({"status": "summoning", "salon_id": salon_id,
                           "specialist": specialist})

    def _sse(self) -> None:
        A = _agents()
        store = A._ensure_state()["store"]
        q = parse_qs(urlparse(self.path).query)
        after = int(q.get("after", ["0"])[0])
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while True:
                tasks = store.recent_tasks(after_id=after, limit=100)
                for t in tasks:
                    after = max(after, t["id"])
                    payload = json.dumps(t, default=str)
                    self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                self.wfile.write(b": ping\n\n")
                self.wfile.flush()
                time.sleep(1.0)
        except (BrokenPipeError, ConnectionResetError):
            return


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="naturals-dashboard",
                                description="Naturals digital governance UI")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8080)
    args = p.parse_args(argv)

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"🌿 Naturals Digital Governance → http://{args.host}:{args.port}")
    print("   tabs: Network · Operations · Sub-agents · Automation")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
