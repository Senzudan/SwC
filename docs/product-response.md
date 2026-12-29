# What the prototype does about the review

The review in `docs/product-review.md` is the specification this prototype was
built against. This document maps each demand to something that now exists, and is
equally explicit about what has not been established.

## Positioning decision (review §1.5, §3, §5)

**One customer, one reason: students first.** The page is written for a learner who
must commit to a prediction before seeing evidence. It does not claim to be a
regression-detection tool, and it does not offer team features.

Consequences taken seriously:

- No AI in the loop. The `predict.py` path and the "ask AI" checkbox are **not**
  carried into this prototype. Review §5 item 5: AI must never determine the
  behavioural verdict, and AI evaluation needs an approved provider and budget.
- No repository support, no GitHub Action, no CI, no accounts. Review §3: teams are
  deferred; building for them now would sell a workflow before the comparison is
  demonstrably reliable.
- The landing copy names the scope ("One function · two versions") and the limits,
  instead of implying a codebase-level guarantee.

## The five failure modes

### 1. False confidence (review §1.1)

Built:

- Three verdicts, phrased as claims about observation, never about equivalence:
  `DIFFERENT` (a difference was observed, with a reproduction), `NO DIFFERENCE
  FOUND` (none was observed in the inputs below), `NOT TESTED` (unknown — a
  timeout, unsupported code, or a crash outside your function).
- `NO DIFFERENCE FOUND` is rendered with the caveat inline: *"This is not proof of
  equivalence — a change that only shows up on an untried input looks exactly like
  this."* The same sentence is asserted by `tests/test_web_assets.py` so it cannot
  silently disappear.
- Every run shows **what was actually tried**: the full list of inputs, how each
  argument's values were generated, the seed, and the evaluation count. The learner
  can see the gap between "tried" and "could be".
- `NOT TESTED` is never scored against the learner's guess, and it is styled
  differently from a pass.
- The engine returns `tested_inputs`, so a later "coverage" metric has data to work
  from instead of being retrofitted.

Not established: benchmark recall, false-positive rate, and the share of changes
that cannot be tested. The corpus is 40 invented cases (see README caveats); recall
against real changes is still unknown. That is review §5 item 2 and it is not done.

### 2. Single-function scope (review §1.2)

Built: the limit is stated on the page, not buried. Code needing a package, a file,
a database or the network yields `NOT TESTED` with the actual exception, because
only the Python standard library is present in the browser.

Not built: dependency reconstruction, module extraction, repository support. The
review's failure scenario — extraction costing more than writing a test — is
unaddressed and unfixable within this scope.

### 3. Differentiation (review §1.3)

Executed differently: the prototype now runs **entirely in the browser**, so the
claim it makes is narrow and checkable — *code never leaves your machine, and the
evidence is reproducible from the seed shown*. That is a property CrossHair,
Breakcheck and CounterPatch do not offer by default, and it is the only
differentiation this build asserts.

Hypotheses still untested: prediction-before-evidence changes what people notice;
showing the tested inputs reduces false confidence. Both are Experiment A/B
questions, not claims.

### 4. Execution security (review §1.4)

Built and measured (details in `docs/pyodide-prototype.md`):

| Control | Implementation | Evidence |
| --- | --- | --- |
| Network isolation | page CSP + worker's own CSP (`connect-src 'self'`) + JS API removal + import/audit hooks | probe with negative control: control 1 canary hit / 8 leaks, locked 0 hits / 0 leaks |
| Timeout enforcement | 6 s watchdog terminates the worker | UI test: hanging run reported `NOT TESTED`, worker terminated at 6.0 s |
| Cleanup between executions | one worker per run; interpreter discarded | UI test: 3 runs, 3 workers, all terminated |
| Resource limits | none beyond the timeout | **missing** — no memory cap, no CPU quota, no process limit |
| Filesystem restrictions | none; Pyodide's filesystem is in-memory and dies with the worker | **weaker than Docker**; documented, not glossed |
| Host isolation | the code runs in the user's own browser process | **not a boundary** against a browser exploit |

This is a genuine trade in the review's sense: the browser environment is safer by
default for the operator (nothing to host, nothing to escape to) and weaker per
execution (no memory/CPU caps). Both halves are stated on the page and in the docs.

### 5. Competing value propositions (review §1.5)

Resolved by choosing: student-facing language, learner-visible reasoning, no
developer-workflow claims. The developer path is explicitly "not ready".

## The five questions (review §6)

1. **Differentiation** — Answer for this prototype: nothing leaves the device, and
   the run is reproducible from a seed and case input. Not answered against
   CrossHair/CounterPatch on detection power.
2. **Trust** — Answered structurally: what was tried is listed; the three verdicts
   are distinct; "no difference found" carries the equivalence warning; the sandbox
   reports its own network probe result in the result footer, and a leak would be
   shown as an alarm.
3. **Value** — Open. Requires Experiment B.
4. **Retention** — Open. There is no tenth-comparison story yet.
5. **Market** — Decided for the prototype: learning product, students first.

## Validation plan (review §4) — status

Nothing below has been run. No participants, no numbers.

### Experiment A — students (next)

- [ ] 15 participants, 14 days, pre/post tests, five exercises each
- [ ] Report prediction accuracy, post-test improvement, completion, 7-day return
- Pass: 12/15 complete · 9/15 improve · ≥15 pp median accuracy gain · 6/15 return

### Experiment B — individual developers (after A)

- [ ] 10 developers, three real changes each, self-prediction before run
- [ ] Report preparation time, changes compared, previously unknown differences, repeat use
- Pass: 8/10 complete · 6/10 test ≥2 real changes · 5/10 find a new difference ·
  median time < 5 min · 6/10 would reuse

### Experiment C — teams (deferred)

Not scheduled. Prerequisite: a licensed benchmark and a credible isolation story.

### Benchmark before any accuracy claim

- [ ] Licensed real open-source changes, frozen labels, an unseen evaluation set
- [ ] Published recall, false-positive rate, and `NOT TESTED` share
- [ ] Published per-case timing

Until then the only claim is the differential one: on the existing 40 invented
cases, the Pyodide path and the Docker-era path reported identical evidence on all
2,080 comparisons and agreed on all 40 verdicts
(`docs/pyodide-differential-report.md`).

## Deliberately not built

| Not built | Why |
| --- | --- |
| AI prediction/explanation | Review §5: never let AI determine the verdict; no approved provider or budget |
| Repository/PR integration | Review §3: teams deferred until the comparison is trustworthy |
| Accounts, sharing, persistence | No validated retention; adds attack surface for no learning benefit |
| Deployment | Explicitly awaiting approval |
| Docker removal from the repo | The Docker path is the reference implementation this port was diffed against |
