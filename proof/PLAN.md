# PROOF PLAN — prompt-cache-keepalive falsification run

HITL-locked decisions (operator answers, $(new Date().toISOString())):

| Decision | Locked choice |
|---|---|
| Test depth | Probes + mock witness (compressed-time localhost loop; zero network, zero key) |
| Artifact home | proof/ in this repo, committed on branch proof/provenance |
| Citation scope | Repo-verbatim + external Anthropic docs for the 5-min-TTL premise |
| Witness style | GRASP prove-it artifact + INCEPTION-style self-verifying receipt |

## Claim catalog (what the repo says — each becomes a hypothesis to falsify)

C01  Keepalive defaults encode a 300s TTL (the "5-minute problem" premise)
C02  Config.interval() = ttl - margin = 270s, floored so it never busy-loops
C03  The loop touches on the interval, stops at max_touches, stops on inactivity, stops on touch error
C04  README economics: 88k prefix, 540s idle -> net_savings 83,600; breakeven 0.174
C05  Cap-exhaustion honesty: 67-min idle -> 12 touches -> -105,600 (honest loss)
C06  Provider-agnostic: library imports no LLM SDK; core owns only timing + spend bound
C07  0 runtime dependencies (pyproject dependencies = [])
C08  Test suite is network-free and passes (README says 95 tests)
C09  Compaction keeps system + recent K turns byte-identical, digests older, ~4x on 88k
C10  COLD tier economics: COLD returned ONLY where it net-saves vs re-derivation
C11  COLD store safety: fail-closed scope allowlist, redaction-before-write, scope-checked reads, shred-on-page-back, 0600/0700 modes
C12  CC plugin honest scope: boundary offload only; hooks never crash the session
C13  At-scale math + "0.1x" pricing claims are internally consistent with the cost model

## Hypothesis registration (falsifiable predictions)

H1  Every one of C01-C13 survives an adversarial probe (PASS on all legs)
H2  The compressed-time mock witness shows every touch landing < TTL with >=5s spacing
H3  A deliberately fabricated quote renders NOT-FOUND in the GRASP floor (negative control must fire)
H4  The probe runner is idempotent: two runs produce byte-identical logs (ultracode f=f)

## Persistence

- All evidence lands in proof/ (sources, logs, artifacts), committed on branch proof/provenance.
