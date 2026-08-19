#!/usr/bin/env python3
"""Compressed-time mock-API witness: a REAL keepalive loop against a REAL
localhost HTTP server (stdlib), with the TTL shrunk so a ~20s run exercises a
full sub-TTL cadence. Zero external network; the only bytes on the wire are
127.0.0.1. Proves the loop's pacing mechanism end-to-end: each touch lands
before the TTL expires, spaced by >= interval.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prompt_cache_keepalive import KeepaliveConfig, PromptCacheKeepalive, TouchResult

TAGS = []  # (unix_ts, request_snippet)

SYSTEM = "PREFIX-SYSTEM-BLOCK"

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("content-length", 0))
        body = self.rfile.read(n).decode()
        TAGS.append((time.time(), body[:120]))
        resp = json.dumps({"usage": {"cache_read_input_tokens": 8800, "output_tokens": 1}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)
    def log_message(self, *a):
        pass

def main() -> int:
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def touch() -> TouchResult:
        payload = json.dumps({
            "model": "mock-claude",
            "max_tokens": 1,
            "system": [{"type": "text", "text": SYSTEM,
                        "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": "."}],
        })
        req = Request(f"http://127.0.0.1:{port}/v1/messages", data=payload.encode(),
                      headers={"content-type": "application/json"})
        with urlopen(req, timeout=5) as r:
            u = json.loads(r.read())["usage"]
        return TouchResult(ok=True, cache_read_tokens=u["cache_read_input_tokens"],
                           output_tokens=u["output_tokens"])

    # Compressed time: TTL 6s, margin 1s -> interval = max(5, 5) = 5s (the floor).
    cfg = KeepaliveConfig(ttl_seconds=6.0, margin_seconds=1.0, max_touches=4)
    keepalive = PromptCacheKeepalive(touch, cfg)
    t0 = time.time()
    stats = keepalive.run(is_active=lambda: True)
    elapsed = time.time() - t0
    srv.shutdown()

    gaps = [round(TAGS[i][0] - TAGS[i-1][0], 3) for i in range(1, len(TAGS))]
    in_window = [round(t - t0, 3) for t, _ in TAGS]
    all_under_ttl = all(g < cfg.ttl_seconds + 1e-9 for g in gaps)
    all_at_least_interval = all(g >= cfg.interval() - 1e-9 for g in gaps)
    all_cache_control = all("cache_control" in b for _, b in TAGS)

    transcript = {
        "compressed_config": {"ttl_seconds": 6.0, "margin_seconds": 1.0,
                              "interval_seconds": cfg.interval(), "max_touches": 4},
        "elapsed_seconds": round(elapsed, 3),
        "touches": len(TAGS),
        "touch_gaps_seconds": gaps,
        "touch_offsets_from_start": in_window,
        "every_gap_under_ttl": all_under_ttl,
        "every_gap_at_least_interval": all_at_least_interval,
        "every_request_carried_cache_control": all_cache_control,
        "stats": {"touches_made": stats.touches_made, "touches_failed": stats.touches_failed,
                  "cache_read_tokens": stats.cache_read_tokens,
                  "output_tokens": stats.output_tokens},
    }
    Path(ROOT, "proof", "logs").mkdir(parents=True, exist_ok=True)
    Path(ROOT, "proof", "logs", "witness.json").write_text(json.dumps(transcript, indent=2))

    verdict = "VERIFIED" if (len(TAGS) == 4 and all_under_ttl and all_at_least_interval
                             and all_cache_control and stats.touches_made == 4
                             and stats.cache_read_tokens == 35200) else "FAILED"
    print(json.dumps(transcript, indent=2))
    print(f"WITNESS: {verdict}")
    return 0 if verdict == "VERIFIED" else 1

if __name__ == "__main__":
    raise SystemExit(main())
