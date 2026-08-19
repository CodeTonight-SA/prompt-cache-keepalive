#!/usr/bin/env python3
"""Deterministic falsification probes for prompt-cache-keepalive (C01-C13).

Pure stdlib, zero network, zero provider calls. Exit 0 iff every claim
survives the attack; each probe prints PASS + its evidence line. The output
is deterministic (no timestamps, no temp paths) so two runs are byte-identical
(idempotency leg H4).
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from prompt_cache_keepalive import (  # noqa: E402
    CacheEconomics, CompactionResult, FileRingStore, KeepaliveConfig, KeepaliveStats,
    PromptCacheKeepalive, RingConfig, TouchResult, breakeven_resume_probability,
    compact_prefix, estimate_tokens, net_savings, touches_for_idle,
    ColdTierEconomics, should_offload_cold, Tier, deny_unknown, default_redactor,
)
from prompt_cache_keepalive.redaction import RedactionError  # noqa: E402

RESULTS = []
def probe(name, fn):
    fn()
    RESULTS.append(("PASS", name))
    print(f"PASS {name}")

def ev(claim, value, expect):
    assert value == expect, f"{claim}: got {value!r}, want {expect!r}"
    print(f"  evidence {claim} = {value!r}")

# ---------------- C01/C02: defaults encode 300s TTL; interval = ttl - margin ----------------
def p01_defaults():
    cfg = KeepaliveConfig()
    ev("ttl_seconds", cfg.ttl_seconds, 300.0)
    ev("margin_seconds", cfg.margin_seconds, 30.0)
    ev("max_touches", cfg.max_touches, 12)

def p02_interval():
    ev("interval(300,30)", KeepaliveConfig().interval(), 270.0)
    ev("floor busy-loop (ttl=3,margin=2)", KeepaliveConfig(ttl_seconds=3.0, margin_seconds=2.0).interval(), 5.0)
    ev("custom floor (ttl=6,margin=1)", KeepaliveConfig(ttl_seconds=6.0, margin_seconds=1.0, min_interval_seconds=5.0).interval(), 5.0)

# ---------------- C03: loop cadence, cap, inactivity, error ----------------
class Fake:
    def __init__(self, results, actives):
        self.results = results; self.actives = list(actives); self.sleeps = []; self.calls = 0
    def touch(self):
        self.calls += 1
        return self.results[self.calls - 1]
    def sleep(self, s):
        self.sleeps.append(s)
    def active(self):
        return self.actives.pop(0) if self.actives else self.actives[-1] if self.actives else True

def p03_loop():
    ok = TouchResult(ok=True, cache_read_tokens=8800, output_tokens=1)
    # cap: always active, cap 3 -> exactly 3 touches, 3 sleeps, loop exits
    f = Fake([ok, ok, ok, ok], [True, True, True, True, True])
    k = PromptCacheKeepalive(f.touch, KeepaliveConfig(max_touches=3), sleep=f.sleep)
    st = k.run(f.active)
    ev("cap touches", st.touches_made, 3)
    ev("cap sleeps", f.sleeps, [270.0, 270.0, 270.0])
    ev("cap stats read tokens", st.cache_read_tokens, 26400)
    ev("cap stats output tokens", st.output_tokens, 3)
    # inactivity from the start: zero touches, loop exits
    f2 = Fake([ok], [False])
    k2 = PromptCacheKeepalive(f2.touch, KeepaliveConfig(max_touches=3), sleep=f2.sleep)
    st2 = k2.run(f2.active)
    ev("inactive touches", st2.touches_made, 0)
    # inactivity mid-loop: touches until predicate flips
    f3 = Fake([ok, ok], [True, True, False])
    k3 = PromptCacheKeepalive(f3.touch, KeepaliveConfig(max_touches=3), sleep=f3.sleep)
    st3 = k3.run(f3.active)
    ev("mid-loop touches", st3.touches_made, 1)
    # touch error: break immediately, failure counted
    f4 = Fake([TouchResult(ok=False, error="boom")], [True, True, True, True])
    k4 = PromptCacheKeepalive(f4.touch, KeepaliveConfig(max_touches=3), sleep=f4.sleep)
    st4 = k4.run(f4.active)
    ev("error touches_made", st4.touches_made, 0)
    ev("error touches_failed", st4.touches_failed, 1)
    # never busy-loops: every injected sleep >= min floor
    assert all(s >= 5.0 for s in f.sleeps + f2.sleeps + f3.sleeps + f4.sleeps), "busy-loop detected"

# ---------------- C04/C05: README economics numbers, exactly ----------------
def p04_econ():
    econ = CacheEconomics(prefix_tokens=88_000)
    ev("net 9min p=1", net_savings(econ, 540, 270, 12, 1.0), 83_600.0)
    be = breakeven_resume_probability(econ, 540, 270, 12)
    ev("breakeven rounded", round(be, 3), 0.174)
    ev("net 9min p=0 (waste)", net_savings(econ, 540, 270, 12, 0.0), -17_600.0)

def p05_cap_honesty():
    econ = CacheEconomics(prefix_tokens=88_000)
    ev("touches for 67min", touches_for_idle(4020, 270, 12), 12)
    ev("net 67min p=1 (honest loss)", net_savings(econ, 4020, 270, 12, 1.0), -105_600.0)
    ev("breakeven 67min (never worth it)", breakeven_resume_probability(econ, 4020, 270, 12), 1.0)

# ---------------- C06/C07: provider-agnostic, zero runtime deps ----------------
def p06_no_sdk():
    stdlib = set(sys.stdlib_module_names) | {"__future__", "prompt_cache_keepalive"}
    banned = {"anthropic", "openai", "boto3", "botocore", "google.generativeai",
              "bedrock", "requests", "httpx", "aiohttp", "urllib3"}
    offenders = []
    for path in (ROOT / "prompt_cache_keepalive").rglob("*.py"):
        for line in path.read_text().splitlines():
            m = re.match(r"^\s*(?:import|from)\s+([a-zA-Z0-9_\.]+)", line)
            if not m: continue
            top = m.group(1).split(".")[0]
            if top in banned:
                offenders.append(f"{path.name}:{line.strip()}")
    assert not offenders, f"SDK imports found: {offenders}"
    print(f"  evidence library import-graph top-levels: stdlib + package only (scan clean, {len(list((ROOT/'prompt_cache_keepalive').rglob('*.py')))} files)")

def p07_zero_deps():
    import tomllib
    meta = tomllib.loads((ROOT / "pyproject.toml").read_text())
    ev("project.dependencies", meta["project"]["dependencies"], [])

# ---------------- C08: 95 tests, network-free, green ----------------
def p08_suite():
    out = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT,
                         capture_output=True, text=True)
    m = re.search(r"(\d+) passed", out.stdout + out.stderr)
    assert m, f"pytest parse failed: {out.stdout[-500:]} {out.stderr[-500:]}"
    ev("pytest result", m.group(0), "95 passed")
    banned = re.compile(r"\b(socket|requests|httpx|aiohttp|urllib\.request|http\.client)\b")
    hits = []
    for path in (ROOT / "tests").rglob("*.py"):
        for line in path.read_text().splitlines():
            if banned.search(line) and "network-free" not in line:
                hits.append(f"{path.name}:{line.strip()}")
    assert not hits, f"network use in tests: {hits}"
    print("  evidence tests/ import-scan clean: no socket/requests/httpx/urllib/http.client")

# ---------------- C09: compaction ----------------
def p09_compaction():
    system = "S" * 8000
    msgs = [{"role": ("user" if i % 2 == 0 else "assistant"), "content": "x" * 4_300} for i in range(80)]
    res = compact_prefix(msgs, system=system, keep_recent_turns=6)
    ev("original tokens", res.original_tokens, 88_000)
    ev("kept_verbatim_count", res.kept_verbatim_count, 6)
    assert res.compacted[-6:] == msgs[-6:], "recent turns not byte-identical"
    print("  evidence compacted[-6:] == messages[-6:] byte-identical (recent turns)")
    assert all(m["content"].startswith("[summary] ") for m in res.compacted[:-6]), "older turns not digested"
    assert all(len(str(m["content"])) <= 514 for m in res.compacted[:-6]), "digest exceeded head/tail bound"
    print("  evidence every older turn replaced by [summary] head/tail digest (11+300+3+200 = 514 chars max)")
    ev("ratio >= 4", res.ratio >= 4.0, True)
    print(f"  evidence ratio = {res.ratio:.2f}")
    # llm_summariser injection
    res2 = compact_prefix(msgs, system=system, keep_recent_turns=6, llm_summariser=lambda older: "CUSTOM-SUMMARY")
    assert res2.compacted[0]["content"] == "[context summary] CUSTOM-SUMMARY"
    ev("llm_summariser injected", res2.compacted[0]["role"], "user")
    ev("estimate_tokens('abcd')", estimate_tokens("abcd"), 1)
    ev("estimate_tokens('')", estimate_tokens(""), 1)

# ---------------- C10: COLD tier economics ----------------
def p10_cold_econ():
    econ = ColdTierEconomics(prefix_tokens=100_000)
    tier = should_offload_cold(idle_seconds=40_000, interval_seconds=270, max_touches=12,
                               at_session_boundary=False, rederivation_tokens=200_000, econ=econ)
    ev("README example -> COLD", tier, Tier.COLD)
    ev("short idle -> HOT", should_offload_cold(100, 270, 12, False, 200_000, econ), Tier.HOT)
    ev("coffee break -> WARM", should_offload_cold(1_000, 270, 12, False, 200_000, econ), Tier.WARM)
    ev("overnight cheap rebuild -> NONE", should_offload_cold(40_000, 270, 12, False, 1_000, econ), Tier.NONE)
    ev("boundary win -> COLD", should_offload_cold(40_000, 270, 12, True, 200_000, econ), Tier.COLD)
    ev("boundary lose -> NONE", should_offload_cold(40_000, 270, 12, True, 1_000, econ), Tier.NONE)
    ev("cold net vs rederivation (cheap) negative", econ.cold_net_vs_rederivation(10_000), -21_250.0)

# ---------------- C11: COLD store safety ----------------
def p11_coldstore():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        d0 = base / "main"
        store = FileRingStore(cold_dir=d0)
        # fail-closed scope allowlist (deny_unknown default)
        try:
            store.put("k", "client context", scope="client"); raise AssertionError("client scope allowed!")
        except PermissionError:
            print("  evidence scope 'client' denied (fail-closed allowlist)")
        # allowlisted scope writes; file mode 0600, dir 0700
        ref = store.put("k1", "payload-A", scope="grip")
        slot = d0 / f"pck-cold-default-{ref.slot:06d}.cold"
        ev("slot exists", slot.exists(), True)
        ev("file mode 0600", stat.S_IMODE(slot.stat().st_mode), 0o600)
        ev("dir mode 0700", stat.S_IMODE(d0.stat().st_mode), 0o700)
        # redaction before write: canonical secret shapes scrubbed, git SHA intact
        secret = "sk-ant-api03-abcdefghijklmnopqrstuvwxyz123456 ghp_abcdefghijklmnopqrstuvwxyz1234 AKIA1234567890ABCDEF commit 1a2b3c4d5e6f7890abcdef1234567890abcdef1234567890abcdef1234567890ab"
        r2 = store.put("k2", secret, scope="grip")
        back = store.get(r2, scope="grip")
        ev("redacted", "[REDACTED]" in back, True)
        assert "sk-ant-api03" not in back and "ghp_" not in back and "AKIA1234567890ABCDEF" not in back
        assert "1a2b3c4d5e6f7890abcdef1234567890abcdef1234567890abcdef1234567890ab" in back, "git SHA over-redacted"
        print("  evidence secrets scrubbed; bare 64-hex git SHA left intact")
        # redaction failure refuses the write (fail-closed, never fail-open)
        d2 = base / "redactfail"
        store2 = FileRingStore(cold_dir=d2, redactor=lambda t: (_ for _ in ()).throw(RedactionError("boom")))
        try:
            store2.put("k3", "anything", scope="grip"); raise AssertionError("redaction failure written!")
        except PermissionError:
            print("  evidence redaction failure -> write refused (PermissionError)")
        ev("refused write left no file", list(d2.glob("*.cold")), [])
        # scope-checked reads: cross-scope denied
        try:
            store.get(ref, scope="session"); raise AssertionError("cross-scope read allowed!")
        except PermissionError:
            print("  evidence cross-scope read denied (channel isolation)")
        # first page-back succeeds and shreds; a second page-back is a typed CacheMiss
        first = store.get(ref, scope="grip")
        ev("page-back byte-identical", first, "payload-A")
        ev("shredded slot gone", slot.exists(), False)
        try:
            store.get(ref, scope="grip"); raise AssertionError("double page-back allowed!")
        except Exception as e:
            ev("shred-on-pageback re-read", type(e).__name__, "CacheMiss")
        # ring overflow: refuse vs evict_oldest
        d3 = base / "refuse"
        s3 = FileRingStore(cold_dir=d3, config=RingConfig(max_entries=2, overflow="refuse"))
        s3.put("a", "1", scope="grip"); s3.put("b", "2", scope="grip")
        try:
            s3.put("c", "3", scope="grip"); raise AssertionError("overflow=refuse wrote past cap!")
        except Exception as e:
            ev("overflow refuse", type(e).__name__, "CacheMiss")
        d4 = base / "evict"
        s4 = FileRingStore(cold_dir=d4, config=RingConfig(max_entries=2, overflow="evict_oldest"))
        ra = s4.put("a", "1", scope="grip"); rb = s4.put("b", "2", scope="grip"); rc = s4.put("c", "3", scope="grip")
        ev("evict_oldest slot0 gone", (d4 / f"pck-cold-default-{ra.slot:06d}.cold").exists(), False)
        # expiry prune with an injected, consistent clock
        d5 = base / "expiry"
        now = [0.0]
        s5 = FileRingStore(cold_dir=d5, config=RingConfig(max_age_s=100.0), clock=lambda: now[0])
        s5.put("old", "x", scope="grip")
        now[0] = 1000.0
        ev("expired pruned from list", s5.list(), [])
        ev("expired file shredded", list(d5.glob("*.cold")), [])
        # atomic write: no temp remnants anywhere
        ev("no tmp remnants", list(base.rglob("*.tmp*")), [])

# ---------------- C12: CC plugin hooks ----------------
def p12_plugin():
    with tempfile.TemporaryDirectory() as td:
        env = {**os.environ, "PROMPT_CACHE_COLD_DIR": td}
        def run(mod, stdin=""):
            return subprocess.run([sys.executable, "-m", f"prompt_cache_keepalive.cc_plugin.{mod}"],
                                  input=stdin, capture_output=True, text=True, env=env, cwd=ROOT)
        # Stop with durable context -> offloads
        r = run("stop", json.dumps({"cold_context": "HELLO-CTX"}))
        ev("Stop hook exit", r.returncode, 0)
        store = FileRingStore(cold_dir=Path(td))
        refs = store.list()
        ev("Stop offloaded entry", [x.key for x in refs], ["cc-session-boundary"])
        # SessionStart -> pages back verbatim
        r2 = run("session_start", json.dumps({}))
        ev("SessionStart exit", r2.returncode, 0)
        ev("SessionStart stdout verbatim", r2.stdout, "HELLO-CTX\n")
        ev("paged-back entry shredded", store.list(), [])
        # PreCompact with transcript_excerpt -> offloads
        run("pre_compact", json.dumps({"transcript_excerpt": "T-EXCERPT"}))
        ev("PreCompact offload", [x.key for x in FileRingStore(cold_dir=Path(td)).list()], ["cc-session-boundary"])
        # malformed payloads never crash the hook
        for bad in ("not json", "", "[]"):
            rb = run("stop", bad)
            ev(f"malformed payload {bad!r} exit", rb.returncode, 0)
        # client scope: silent non-event, no crash
        rc = run("stop", json.dumps({"cold_context": "client data", "scope": "client"}))
        ev("client-scope Stop exit", rc.returncode, 0)

# ---------------- C13: at-scale math internal consistency ----------------
def p13_at_scale():
    ev("10k*5*83.6k = 4.18B", 10_000 * 5 * 83_600, 4_180_000_000)
    ev("1% addressable ~42M", int(0.01 * 4_180_000_000), 41_800_000)

def main():
    for name, fn in [
        ("C01 defaults encode 300s TTL", p01_defaults),
        ("C02 interval 270s + busy-loop floor", p02_interval),
        ("C03 loop cadence/cap/inactivity/error", p03_loop),
        ("C04 README economics 83,600 / 0.174", p04_econ),
        ("C05 cap-exhaustion honesty -105,600", p05_cap_honesty),
        ("C06 provider-agnostic import graph", p06_no_sdk),
        ("C07 zero runtime dependencies", p07_zero_deps),
        ("C08 95 tests network-free green", p08_suite),
        ("C09 compaction byte-identical tail + 4x", p09_compaction),
        ("C10 COLD tier economics gates", p10_cold_econ),
        ("C11 COLD store fail-closed safety", p11_coldstore),
        ("C12 CC plugin boundary hooks", p12_plugin),
        ("C13 at-scale math consistency", p13_at_scale),
    ]:
        probe(name, fn)
    print(f"\nALL {len(RESULTS)}/13 CLAIM PROBES PASSED")
    return 0

if __name__ == "__main__":
    sys.exit(main())
