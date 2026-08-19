#!/usr/bin/env python3
"""Build the prove-it spec: verify every claim->quote pair through the GRASP
deterministic ladder BEFORE rendering (authoring safety net: a bad quote fails
loudly here instead of shipping a RED not_found in the artifact)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path.home() / "CodeTonight" / "grasp"))
from grasp.prove_it import verify_quote, STATUS_NOT_FOUND  # noqa: E402

P = ROOT / "proof"
LOGS = P / "logs"
SOURCES = P / "sources"

FILES = {
    "readme":     ROOT / "README.md",
    "keepalive":  ROOT / "prompt_cache_keepalive" / "keepalive.py",
    "cost":       ROOT / "prompt_cache_keepalive" / "cost_model.py",
    "compaction": ROOT / "prompt_cache_keepalive" / "compaction.py",
    "coldecon":   ROOT / "prompt_cache_keepalive" / "cold_economics.py",
    "coldstore":  ROOT / "prompt_cache_keepalive" / "coldstore.py",
    "redaction":  ROOT / "prompt_cache_keepalive" / "redaction.py",
    "coldscope":  ROOT / "prompt_cache_keepalive" / "cold_scope.py",
    "boundary":   ROOT / "prompt_cache_keepalive" / "cc_plugin" / "boundary.py",
    "sstart":     ROOT / "prompt_cache_keepalive" / "cc_plugin" / "session_start.py",
    "stop":       ROOT / "prompt_cache_keepalive" / "cc_plugin" / "stop.py",
    "io":         ROOT / "prompt_cache_keepalive" / "cc_plugin" / "_io.py",
    "hooks":      ROOT / "hooks" / "hooks.json",
    "_locking":   ROOT / "prompt_cache_keepalive" / "_locking.py",
    "pyproject":  ROOT / "pyproject.toml",
    "probes":     P / "falsify_probes.py",
    "probeslog":  LOGS / "probes_run1.log",
    "witness":    P / "mock_witness.py",
    "witnesslog": LOGS / "witness_run.log",
    "idem":       LOGS / "idempotency.log",
}

# ---- external docs excerpt: window around the two quoted spans ----
DOCS_FULL = (SOURCES / "anthropic_prompt_caching.txt").read_text(encoding="utf-8", errors="replace")
Q1 = "Cached entries have a minimum lifetime of 5 minutes (standard) or 1 hour (extended), after which they are promptly, though not immediately, deleted."
Q2 = "Check that calls are made within the cache lifetime (5 minutes by default)"
i1 = DOCS_FULL.find(Q1); i2 = DOCS_FULL.find(Q2)
assert i1 != -1 and i2 != -1, "docs excerpt anchors missing from extracted text"
lo, hi = sorted([i1, i2])
DOCS_EXCERPT = DOCS_FULL[max(0, lo - 4000): hi + 4000]
(SOURCES / "anthropic_prompt_caching_excerpt.txt").write_text(DOCS_EXCERPT)
FILES["docs"] = SOURCES / "anthropic_prompt_caching_excerpt.txt"

TEXT = {k: v.read_text(encoding="utf-8") for k, v in FILES.items()}

CITATIONS = [
    # claim, source, quote
    ("The keepalive defaults encode the 300s TTL premise", "keepalive",
     "ttl_seconds: float = 300.0           # provider cache TTL (Anthropic 5-min default)"),
    ("interval() is TTL minus margin, floored against busy-looping", "keepalive",
     "return max(self.min_interval_seconds, self.ttl_seconds - self.margin_seconds)"),
    ("The loop is bounded by the touch cap AND the activity predicate", "keepalive",
     "while self.stats.touches_made < self._cfg.max_touches and is_active():"),
    ("A failed touch stops the loop immediately", "keepalive",
     "if not self.touch_once().ok:\n                break"),
    ("README's 9-minute example saves 83,600 token-equivalents", "readme",
     "# -> 83_600.0   saved on a 9-minute idle that resumes"),
    ("Breakeven resume probability: 0.174", "readme",
     "# -> 0.174      keepalive wins whenever the session is >17% likely to resume"),
    ("Cap-exhaustion regime reported as an honest loss", "readme",
     "12 | yes | **−105,600 tok** (honest loss) |"),
    ("The library never imports an LLM SDK", "readme",
     "the library never imports an SDK (see examples/)."),
    ("Zero runtime dependencies", "pyproject",
     "dependencies = []"),
    ("README promises 95 network-free tests", "readme",
     "pytest -q          # 95 tests, network-free"),
    ("The shipped suite passes: 95 passed", "probeslog",
     "evidence pytest result = '95 passed'"),
    ("All 13 adversarial falsification probes survived", "probeslog",
     "ALL 13/13 CLAIM PROBES PASSED"),
    ("Compaction keeps the most-recent K turns byte-identical", "compaction",
     "recent = msgs[-keep_recent_turns:] if keep_recent_turns < len(msgs) else msgs"),
    ("Compaction targets ~4x on a typical 88k prefix", "compaction",
     "(higher is better; ≥ 4 on a typical 88k prefix)."),
    ("COLD is returned ONLY where it net-saves", "coldecon",
     "COLD is returned ONLY where it\n    net-saves; WARM/HOT/NONE everywhere it would lose."),
    ("Fail-closed scope allowlist refuses client scopes", "coldstore",
     "if not self._scope.is_cold_safe(scope):\n            raise PermissionError(f\"scope {scope!r} denied COLD persistence (fail-closed)\")"),
    ("Canonical secret shapes scrubbed before write", "readme",
     "and keychain locators are scrubbed before write;"),
    ("Entries shred on page-back", "coldstore",
     "if self._cfg.shred_on_pageback:\n            with file_lock(self._lock_path):\n                self._shred(self._slot_path(ref.slot))"),
    ("0600 files under a 0700 dir (probe-measured)", "probeslog",
     "evidence file mode 0600 = 384\nevidence dir mode 0700 = 448"),
    ("A refused COLD write is a silent non-event in the Stop hook", "stop",
     "A scope-denied or redaction-refused write is a silent non-event (never breaks the Stop)."),
    ("SessionStart pages context back verbatim (probe-measured)", "probeslog",
     "evidence SessionStart stdout verbatim = 'HELLO-CTX\\n'"),
    ("Anthropic docs: cache minimum lifetime 5 minutes", "docs", Q1),
    ("Anthropic docs: calls must land within the 5-minute lifetime", "docs", Q2),
    ("Compressed-time live loop: every touch landed under TTL and at least interval apart", "witnesslog",
     "WITNESS: VERIFIED"),
    ("At-scale math: ~4.18B token-equivalents/day", "readme",
     "10,000 × 5 × ~83,600 saved  ≈  4.18 billion token-equivalents / day"),
    ("Honest limitation: it prevents the miss, it does not shrink the prefix", "readme",
     "It prevents the miss; it doesn't shrink the prefix."),
    ("Honest COLD framing: zero token cost is only the disk leg", "readme",
     '"Zero token cost" is true only for the disk write/read leg.'),
    ("GRASP Polymorphism: injectable ColdStore protocol", "coldstore",
     "class ColdStore(Protocol):\n    \"\"\"The injectable COLD-store boundary (dependency inversion).\"\"\""),
    ("GRASP Controller: one small pure boundary module behind three thin hooks", "boundary",
     "Kept deliberately small and pure so the three hook entry-points are thin wrappers."),
    ("GRASP Indirection + Protected Variations: platform lock shim degrades explicitly", "_locking",
     "If neither is available the lock degrades to a no-op (single-process correctness only)"),
    ("GRASP Information Expert: filesystem-authoritative ring state", "coldstore",
     "State is FILESYSTEM-authoritative — slots are derived from existing files under a per-OS advisory lock, so concurrent processes and fresh instances stay consistent and no write is lost."),
    ("Idempotent proof: two probe runs byte-identical", "idem",
     "88bbdc754eb5e847c68f448ce0dd1e5147ada4df37a4f6317f4dece67c93a2a4  proof/logs/probes_run1.log\n88bbdc754eb5e847c68f448ce0dd1e5147ada4df37a4f6317f4dece67c93a2a4  proof/logs/probes_run2.log"),
]

bad = []
for i, (claim, sid, quote) in enumerate(CITATIONS, 1):
    status, st, en = verify_quote(quote, TEXT[sid])
    tag = f"c{i}"
    if status == STATUS_NOT_FOUND:
        bad.append((tag, sid, quote[:80]))
    print(f"{tag:>3} {status:>9}  {sid:>10}  off={st}..{en}  {claim[:60]}")

if bad:
    print("\nNOT-FOUND quotes (authoring failures — fix before rendering):")
    for tag, sid, q in bad:
        print(f"  {tag} [{sid}] {q!r}")
    sys.exit(1)

sources = [{"id": k, "label": k, "text": t} for k, t in TEXT.items()]
citations = [{"id": f"c{i}", "claim": cl, "source_id": sid, "quote": q}
             for i, (cl, sid, q) in enumerate(CITATIONS, 1)]
spec = {"title": "prompt-cache-keepalive — Proven (falsification run)",
        "response": (P / "response.md").read_text(encoding="utf-8"),
        "sources": sources, "citations": citations}
(P / "spec.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False))

# ---- falsifier control: one deliberately mutated quote MUST render not_found ----
falsifier = json.loads(json.dumps(spec))
falsifier["title"] = "FALSIFIER CONTROL — one mutated quote (negative control)"
for c in falsifier["citations"]:
    if c["id"] == "c1":
        c["quote"] = c["quote"].replace("300.0", "301.0")
(P / "spec-falsifier.json").write_text(json.dumps(falsifier, indent=1, ensure_ascii=False))
print("\nspec.json + spec-falsifier.json written;", len(citations), "citations all grounded")
