# prompt-cache-keepalive — Proven

A deterministic falsification run over the repo's own claims, in three layers,
witnessed end-to-end. Every claim in this report is bound to a verbatim quote —
click any **[n]** to see the exact span in the source.

## Layer 0 — The shipped suite (the floor)

The repo's own suite passes, exactly as its README promises: [[cite:c10]] and
the probe-measured result is [[cite:c11]]. The suite is network-free by import
scan, and the library itself never imports an LLM SDK — the injected-touch
design is stated in the README [[cite:c8]] and holds across all 15 package
files. Runtime dependencies are literally empty [[cite:c9]].

## Layer 1 — 13 adversarial probes, 13 survivors

The keepalive defaults encode the 300s TTL premise [[cite:c1]] and derive the
270s touch interval as TTL minus margin with an anti-busy-loop floor [[cite:c2]].
The loop is bounded by both the touch cap and the activity predicate
[[cite:c3]], and a failed touch stops it immediately [[cite:c4]].

The README's headline economics reproduced exactly: 83,600 token-equivalents
saved on a 9-minute idle that resumes [[cite:c5]], breakeven resume probability
0.174 [[cite:c6]], and — the honesty leg — the 67-minute cap-exhaustion regime
is reported as a negative [[cite:c7]]. The at-scale framing is arithmetically
consistent [[cite:c25]].

Compaction keeps the most-recent K turns byte-identical [[cite:c13]] and hits
its stated ~4x on a typical 88k prefix [[cite:c14]] (probe-measured ratio 4.91).
COLD economics return COLD only where it net-saves [[cite:c15]]. The store is
fail-closed: client scopes are denied by the allowlist [[cite:c16]], canonical
secret shapes are scrubbed before write [[cite:c17]], entries shred on page-back
[[cite:c18]], and the probe measured 0600 files under a 0700 dir [[cite:c19]].
The plugin's Stop hook treats a refused write as a silent non-event
[[cite:c20]], and SessionStart pages context back verbatim [[cite:c21]].
All 13 probe legs: [[cite:c12]].

## Layer 2 — The witness (a real loop, compressed time)

A live keepalive loop ran against a real localhost HTTP server with the TTL
shrunk to 6s: 4 touches at gaps of 5.011 / 5.005 / 5.007 seconds — every gap
under TTL, every gap at least one interval, every request carrying the
cache_control breakpoint. [[cite:c24]]

## The premise — Anthropic's 5-minute TTL (external)

The fix only matters if the 5-minute TTL is real. Anthropic's own docs state
the cache minimum lifetime [[cite:c22]] and instruct callers to land within it
[[cite:c23]].

## GRASP responsibility mapping

- **Polymorphism / Protected Variations** — the COLD store is an injectable
  Protocol boundary [[cite:c28]].
- **Controller** — one small pure boundary module behind three thin hook
  wrappers [[cite:c29]].
- **Indirection / Protected Variations** — the per-OS lock shim degrades
  explicitly rather than crashing [[cite:c30]].
- **Information Expert** — ring state is filesystem-authoritative, so fresh
  instances and concurrent processes agree [[cite:c31]].

## Honest limitations (the repo's own words)

The README says it prevents the miss but does not shrink the prefix
[[cite:c26]], and that "zero token cost" is true only for the disk leg
[[cite:c27]]. Nothing in this proof contradicts those boundaries.

## The proof proves itself

The probe runner is deterministic: two runs are byte-identical — same SHA-256
for run 1 and run 2 [[cite:c32]]. A separate falsifier control (one deliberately
mutated quote) rendered NOT-FOUND, proving the verifier is alive — a
hallucinated citation cannot pass.

**Verdict: the tool does what it says — every claim it makes that can be
checked without a provider, checks out.**
