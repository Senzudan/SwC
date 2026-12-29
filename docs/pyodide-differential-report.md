# Pyodide port: differential report

Generated 2026-12-29 19:31 UTC by `tools/run_differential.py`.

## What was run

| | Reference (shipped) | Prototype |
| --- | --- | --- |
| Engine | `src/swc/compare.py` + Hypothesis | `web/py/swc_engine.py` (deterministic generator) |
| Execution | container program, host CPython | same program in Pyodide |
| Python | 3.11.2 | 3.12.7 |
| Isolation | none in this harness (Docker unavailable) | Pyodide + worker guard, no OS sandbox |
| Corpus | 40 cases (30 pairs, 10 holdout) | same |
| Inputs per case | 26 (case input + Phase 2 battery) | same |
| Evidence comparisons | 2080 | — |

Three separate comparisons, so a mismatch can be attributed:

1. **runtime** — the identical container program on host CPython 3.11 vs Pyodide's CPython 3.12.
2. **port** — container program vs `swc_engine.evaluate`, both inside Pyodide.
3. **end-to-end** — container program on host vs `swc_engine.evaluate` in Pyodide.

## Verdicts

| Verdict | Reference | Prototype |
| --- | --- | --- |
| DIFFERENT | 32 | 32 |
| NO DIFFERENCE FOUND | 8 | 8 |
| NOT TESTED | 0 | 0 |

Verdicts agree on **40/40** cases.

## Disagreements

- runtime: **0**
- port: **0**
- end-to-end: **0**
- verdict: **0**

### Runtime differences (host CPython vs Pyodide) (0)

None.

### Port differences (container program vs engine, inside Pyodide) (0)

None.

### End-to-end differences (host container vs engine in Pyodide) (0)

None.

### Verdict disagreements (0)

None.

## Every case, both implementations

| case | label | reference | prototype | agree |
| --- | --- | --- | --- | --- |
| `pairs/pair_01` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_02` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_03` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_04` | no_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_05` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_06` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_07` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_08` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_09` | no_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_10` | no_change | NO DIFFERENCE FOUND | NO DIFFERENCE FOUND | yes |
| `pairs/pair_11` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_12` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_13` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_14` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_15` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_16` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_17` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_18` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_19` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_20` | intended_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_21` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_22` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_23` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_24` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_25` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_26` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_27` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_28` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_29` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `pairs/pair_30` | surprise_change | DIFFERENT | DIFFERENT | yes |
| `holdout/case_01` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_02` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_03` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_04` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_05` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_06` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_07` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_08` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_09` | — | DIFFERENT | DIFFERENT | yes |
| `holdout/case_10` | — | DIFFERENT | DIFFERENT | yes |

## Labels (30 invented pairs, documented as unreliable)

| | missed differences | false alarms |
| --- | --- | --- |
| Reference | none | `pairs/pair_04`, `pairs/pair_09` |
| Prototype | none | `pairs/pair_04`, `pairs/pair_09` |

These are not accuracy figures. The pairs are invented, two `no_change` labels are
known to be wrong (see README), and the search settings were tuned after earlier
scores were seen.

## Sandbox lockdown during the corpus run

- Pyodide runs with the guard applied: **40** cases.
- Network probes that got through: **0**.

## Limits of this harness

- Docker was not available, so the reference side is the container program on the
  host interpreter. Container-level controls (read-only filesystem, 64 MiB memory,
  32 processes, dropped capabilities) were therefore **not** exercised here. The
  shipped project's own container tests still require Docker.
- The two sides differ in interpreter version (3.11 vs 3.12), which the runtime
  comparison isolates from port defects.
- Hypothesis and the deterministic generator produce different candidate sets, so
  verdict agreement is evidence about detection, not a proof of identical search.
