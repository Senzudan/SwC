# See What Changes — Skeptical Product Review

**Review date:** 30 December 2026
**Product stage:** Early prototype
**Current scope:** Compare two versions of a single Python function. The user predicts whether behaviour changes, then both versions execute and the user examines the evidence.
**Commercial maturity:** No real users, no demonstrated retention, no validated willingness to pay.

> Kept in the repository as the document the prototype is measured against.
> Section-by-section consequences are in `docs/product-response.md`; nothing in
> this review has been edited to make the product look better.

## Executive verdict

The biggest problem is not whether the technology works.

It is whether anyone has a sufficiently painful problem that this product solves better than their existing workflow.

There is also a positioning problem:

- If it is a learning product, why wouldn't students use Python Tutor, a debugger, or ordinary exercises?
- If it is a developer tool, why wouldn't developers use pytest, Hypothesis, or existing differential-testing tools?
- If it is a team tool, why would engineering teams trust it without repository support, CI integration, and strong execution isolation?

These are three different products competing for three different budgets and behaviours.

I would not target all three simultaneously.

## 1. Five strongest reasons this product fails

### 1.1 It can create false confidence

This is the most serious technical risk.

Suppose a developer changes:

```python
def calculate_discount(price):
    return price * 0.10
```

into:

```python
def calculate_discount(price):
    if price > 1000:
        return price * 0.15
    return price * 0.10
```

Your tool executes both versions and finds a difference.

Good.

But suppose your generated inputs never include a price above 1000.

The tool reports `NO DIFFERENCE FOUND`.

A developer might interpret that as confirmation that the change is safe.

It isn't.

The product must distinguish between:

- DIFFERENT: a difference was observed.
- NO DIFFERENCE FOUND: no difference was observed in the tested inputs.
- NOT TESTED: the comparison could not be completed reliably.

The distinction is essential.

**Failure scenario:** Developers trust the output as a safety guarantee and ship regressions that your generated inputs never exposed.

**What must be demonstrated:** Benchmark recall, false-positive rate, and the percentage of changes that cannot be tested.

### 1.2 Single-function comparison does not match real development

Developers rarely make isolated function changes in production.

A seemingly simple function may depend on:

- Imported modules.
- Global variables.
- Class state.
- Environment variables.
- Database connections.
- Files.
- Network responses.
- Other functions.
- Package versions.

Your current product assumes a relatively controlled environment.

Real codebases are not controlled environments.

This creates a major gap between a successful demonstration and a useful engineering tool.

**Failure scenario:** A developer tries the product on a real bug fix, but extracting the function and its dependencies takes longer than writing a test.

**What must be demonstrated:** A developer can take an actual code change and get meaningful evidence without manually reconstructing its entire execution environment.

### 1.3 The product does not yet have a defensible differentiation

The central workflow is:

1. Predict.
2. Execute.
3. Compare.
4. Explain.

That is understandable, but understandable does not mean differentiated.

Existing tools already perform parts of this workflow.

A developer can:

- Run tests against both versions.
- Generate inputs with Hypothesis.
- Use symbolic execution.
- Compare outputs.
- Use an AI assistant to explain the diff.

Your product needs to demonstrate why combining these capabilities creates substantially more value.

**Failure scenario:** Users try it once, understand the concept, and return to their existing tools.

**What must be demonstrated:** Users repeatedly choose See What Changes over their existing workflow.

### 1.4 Execution security is a product requirement, not an implementation detail

You are executing code supplied by users.

That code could be malicious, intentionally resource-intensive, or simply unpredictable.

A Docker container alone does not automatically establish a secure sandbox.

You need to consider:

- Network isolation.
- Filesystem restrictions.
- CPU and memory limits.
- Process limits.
- Container privileges.
- Host isolation.
- Dependency installation.
- Timeout enforcement.
- Cleanup between executions.

There is also a fundamental conflict:

Developers want to test realistic code, but realistic code often requires dependencies and environmental access.

The more realistic the environment becomes, the harder isolation becomes.

**Failure scenario:** You weaken restrictions to support more Python code, creating security risks. Alternatively, you maintain strict restrictions and users cannot test their real code.

**What must be demonstrated:** The supported execution environment can handle hostile inputs while maintaining its isolation guarantees.

### 1.5 The product has two competing value propositions

The prediction mechanic is interesting.

But who is it actually helping?

**Learning proposition:** Students develop better intuition about Python behaviour by predicting before execution.

**Engineering proposition:** Developers detect unintended behavioural changes before shipping code.

These propositions overlap technically, but their success metrics differ.

Students care about understanding, engagement, and learning progress.

Developers care about regression detection, execution time, reliability, and workflow integration.

Teams care about risk reduction, reproducibility, permissions, and auditability.

**Failure scenario:** The product becomes too educational for developers and too technically complicated for students.

**What must be demonstrated:** One customer group repeatedly uses the product for one clearly defined reason.

## 2. Existing competitors

An important distinction: not everything below is a direct competitor. Some are substitutes, research tools, or adjacent products.

### 2.1 Direct and close competitors

**CrossHair** — [diffbehavior documentation](https://crosshair.readthedocs.io/en/stable/diff_behavior.html)

CrossHair already has a `diffbehavior` feature. It uses symbolic execution and an SMT solver to explore execution paths and search for inputs that cause two versions of a function to behave differently. Its documentation explicitly warns that finding no difference does not establish equivalence. It also documents limitations involving complex code, type annotations, deterministic behaviour, and comparable inputs.

Competitive overlap: extremely high at the technical level.

Potential differentiation: prediction before execution, evidence-oriented interface, learning mode, clear explanation of observed differences, more accessible workflow. These are hypotheses, not established advantages.

**Breakcheck** — [PyPI](https://pypi.org/project/breakcheck/) · [GitHub](https://github.com/lovettsendit/breakcheck)

Breakcheck compares observable behaviour across Python code revisions and dependency upgrades. It supports fixture-bound calls, reproducible comparisons, and explicit handling of code that cannot be exercised.

Competitive overlap: high. Potential differentiation: the prediction-and-learning workflow, rather than only behavioural comparison.

**CounterPatch** — [GitHub](https://github.com/kirilkirkov/counterpatch)

CounterPatch targets code patches and AI-generated changes. It generates adversarial inputs, executes both revisions, searches for behavioural differences, and produces reproducible test cases. Its documentation describes a CLI, optional AI-assisted input generation, and integration tests using real Git repositories.

Competitive overlap: very high with the M2 and M3 roadmap. CounterPatch already describes a workflow that overlaps with the planned repository-level expansion. You cannot assume that adding Git integration alone will create differentiation.

### 2.2 Adjacent competitors and substitutes

**Hypothesis** — [documentation](https://hypothesis.readthedocs.io/en/latest/strategies.html)

Hypothesis generates inputs and tests properties of Python programs. It also documents integration with symbolic execution backends. It does not provide the guess-before-run experience, but developers can use it to discover edge cases that ordinary examples miss.

**Pynguin** — [research and documentation](https://link.springer.com/article/10.1007/s10664-022-10248-w)

Pynguin automatically generates unit tests for Python programs. It addresses the problem of discovering program behaviour through generated inputs, and illustrates the difficulty of generating useful tests for dynamically typed Python.

**mutmut** — [GitHub](https://github.com/boxed/mutmut)

mutmut performs mutation testing. Instead of comparing two developer-written versions, it introduces mutations and checks whether the existing test suite catches them. It competes for part of the same need: understanding whether tests detect meaningful behavioural changes.

### 2.3 Competitive comparison

| Product      | Main purpose                            | Overlap   |
| ------------ | --------------------------------------- | --------- |
| CrossHair    | Symbolic behavioural comparison         | Very high |
| Breakcheck   | Repository-level behavioural comparison | High      |
| CounterPatch | Adversarial regression testing          | Very high |
| Hypothesis   | Property-based testing                  | Medium    |
| Pynguin      | Automatic test generation               | Medium    |
| mutmut       | Mutation testing                        | Medium    |

### 2.4 What could not be verified

I could verify the existence and documented functionality of these projects from their public materials. I could not independently establish:

- their actual active user counts,
- their customer retention,
- their commercial revenue,
- their market share,
- their real-world detection rates across comparable workloads,
- whether their users would switch to See What Changes,
- whether their documented capabilities perform consistently in production.

I also would not treat a GitHub repository's existence or star count as proof of commercial demand.

Competitive conclusion: CrossHair, Breakcheck and CounterPatch deserve the most attention. The product needs to compete against their actual workflows, not against the absence of a tool.

## 3. Which customers should you target first?

| Factor                   | Students  | Individual developers | Engineering teams |
| ------------------------ | --------- | --------------------- | ----------------- |
| Problem clarity          | Medium    | High                  | High              |
| Current product fit      | High      | Low–medium            | Low               |
| Ease of reaching users   | High      | Medium                | Low               |
| Integration requirements | Low       | Medium                | Very high         |
| Security expectations    | Medium    | High                  | Very high         |
| Willingness to pay       | Uncertain | Uncertain             | Uncertain         |
| Sales complexity         | Low       | Medium                | High              |
| Potential repeat usage   | Uncertain | Medium–high           | Potentially high  |

These are product hypotheses, not measured market statistics.

**Students.** Their problem: they write code without always understanding the consequences of small changes. Example: `return value > 0` becomes `return value >= 0`; a student should predict what happens with `-1`, `0` and `1`, then run both versions. The product can teach boundary reasoning, control flow, mutation, exceptions and Python semantics.

Advantages: single-function scope makes sense; no repository integration required; the prediction mechanic is directly relevant; the experience can be tested without the whole roadmap. Disadvantages: students may use it once and leave; educational resources are abundant; monetisation is uncertain; a learning product needs evidence of learning, not merely engagement.

Assessment: best initial fit for the current prototype.

**Individual developers.** Their problem: a code change introduces an unintended regression — someone refactors a function and accidentally changes its handling of empty lists.

Advantages: practical engineering consequences; behavioural evidence can save debugging time; developers already understand the value of reproducible test cases. Disadvantages: single-function support is restrictive; existing testing workflows; CrossHair and others overlap substantially; they need to test real code.

Assessment: stronger long-term engineering customer, but the current product is not ready for this market.

**Engineering teams.** Their problem: a change passes existing tests but still introduces an unexpected behaviour difference; teams want reproducible evidence during code review.

Advantages: potentially recurring organisational need; CI integration could create habitual usage; behavioural evidence could become part of review workflows. Disadvantages: requires repository support, CI integration, robust execution isolation, permissions and auditability, trust and maintenance commitments.

Assessment: do not target teams yet. That would mean selling an engineering workflow before the underlying comparison is reliable.

## 4. Two-week validation experiments

Proposed experiments. None of the numbers below represent existing results. Run three separate experiments, not one combined survey.

### Experiment A: Students

**Question:** Does See What Changes help students understand behavioural changes better than simply reading code and running it?

Duration: 14 days. Participants: 15 Python students.

Procedure: pre-test; five small Python change exercises; predict; run both versions; explain the observed difference; a different post-test set.

Measure: prediction accuracy, post-test improvement, exercise completion, voluntary return.

| Metric                                       | Pass threshold                |
| -------------------------------------------- | ----------------------------- |
| Participants completing experiment           | 12/15                         |
| Students improving post-test score           | 9/15                          |
| Median prediction accuracy improvement       | At least 15 percentage points |
| Students voluntarily returning within 7 days | 6/15                          |

Fail condition: if students enjoy the interaction but show no measurable learning improvement, the learning proposition is not established.

### Experiment B: Individual developers

**Question:** Can developers use the tool to discover meaningful behavioural differences in changes they actually make?

Duration: 14 days. Participants: 10 Python developers.

Procedure: recruit developers with existing Python projects; each brings three real function-level changes; predict independently; run both versions; record discovered differences; ask whether they would use it again.

Measure: time to prepare a comparison, changes successfully compared, previously unknown differences discovered, repeat usage.

| Metric                                                        | Pass threshold  |
| ------------------------------------------------------------- | --------------- |
| Developers completing the experiment                          | 8/10            |
| Developers testing at least 2 real changes                    | 6/10            |
| Developers finding at least one previously unknown difference | 5/10            |
| Median setup and comparison time                              | Under 5 minutes |
| Developers willing to use it again                            | 6/10            |

Fail condition: if developers spend more time extracting functions and dependencies than they save investigating behaviour, the workflow is not viable.

A difference is not automatically a bug. Developers must judge whether it is intended.

### Experiment C: Engineering teams

**Question:** Can behavioural comparison become a useful part of code review?

Duration: 14 days. Participants: 3 small engineering teams.

Do not build a complete GitHub Action. Use a controlled prototype and manually select eligible function-level changes from each team's existing work.

Procedure: two Python repositories per team; identify function-level changes; ask reviewers to predict outcomes; run comparisons; have reviewers assess the evidence; ask whether they would incorporate it into review.

Measure: usable changes, time per comparison, useful differences identified, reviewer confidence in the evidence, repeat usage.

| Metric                                                   | Pass threshold  |
| -------------------------------------------------------- | --------------- |
| Teams completing the experiment                          | 3/3             |
| Teams successfully testing at least 5 changes            | 2/3             |
| Teams identifying useful, previously unknown differences | 2/3             |
| Median comparison time                                   | Under 5 minutes |
| Teams requesting another evaluation                      | 2/3             |

Fail condition: if teams find the output interesting but cannot incorporate it into their review workflow, the product has not demonstrated team-level value.

Do not expose private repositories to an external execution service during this experiment.

## 5. Final decision

| Priority | Customer              | Decision      | Reason                                                   |
| -------- | --------------------- | ------------- | -------------------------------------------------------- |
| 1        | Students              | Test now      | Current functionality matches the learning interaction   |
| 2        | Individual developers | Validate next | Stronger engineering value, but significant product gaps |
| 3        | Teams                 | Defer         | Requires substantially more infrastructure and trust     |

What I would change about the product strategy: stop treating all five milestones as equally important. The immediate question is not whether you can build repository support, AI prediction, exercises and GitHub integration. It is whether the central interaction creates measurable value.

Priority order:

1. **Validate the prediction-and-evidence interaction.** Establish whether users learn something or discover something they would otherwise miss.
2. **Validate technical reliability.** Build a benchmark with real open-source changes, recorded licences, frozen labels and an unseen evaluation set.
3. **Expand to real Python changes.** Only after the comparison engine produces useful evidence.
4. **Build the workflow around the validated customer.** Do not automatically build a GitHub Action because it appears on the roadmap.
5. **Introduce AI as an experimental layer.** AI predictions should never determine the behavioural verdict.

## 6. Five questions that need answers before more development time

1. **Differentiation:** Why should a developer use See What Changes instead of CrossHair or CounterPatch?
2. **Trust:** What does the product know, what has it actually tested, and what remains unknown?
3. **Value:** Can we demonstrate that users discover meaningful behavioural changes they would otherwise miss?
4. **Retention:** What makes someone use this tool for their tenth comparison, rather than just their first?
5. **Market:** Are we building a Python learning product or a developer regression-testing product?

The fifth question is particularly important. You can eventually support both, but trying to validate both simultaneously will make the results difficult to interpret.

**Decision: run the student and individual-developer experiments first. Defer teams. Do not invest in additional AI features until the core interaction has demonstrated value.**

The product does not yet have evidence of demand. The next milestone should produce that evidence, not another collection of features.
