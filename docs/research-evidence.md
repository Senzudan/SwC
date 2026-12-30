# Research evidence for evidence-led change impact

**Reviewed:** 2026-12-30  
**Purpose:** Ground the product hypothesis in published findings without claiming that SwC has already solved the problems described.

## Executive position

Available evidence supports a problem space around review context, developer confusion, verification of automated findings and the educational value of prediction tasks. It does not establish that SwC improves review quality, reduces review time, catches regressions or has paying demand.

The product hypothesis is narrower than AI code review:

> Reviewers need to inspect which relationships were discovered, what runtime evidence was actually collected, what was only predicted, and what remains unknown.

## Evidence table

| Source | Evidence | What it can support | Caveat |
|---|---|---|---|
| LeadDev AI Code Review Report 2026 | Industry survey of 377 engineers and engineering leaders. The report says 18% consistently had enough context to judge architectural impact, dependencies and blast radius; 69% said it depends on the change. | Reviewers report a context gap. | Self-reported survey; it does not test SwC or prove a call graph solves the problem. Commercial context should be considered. |
| Ebert et al., An exploratory study on confusion in code reviews (2021) | Two complementary studies; a framework of 30 reasons for confusion, 14 impacts and 13 coping strategies. | Review confusion is a studied phenomenon with multiple causes and consequences. | Does not establish that automated impact reports eliminate confusion. |
| Lin et al., Is Agentic Code Review Helpful? (2026) | 31,073 review/feedback pairs from 10,191 PRs across 239 repositories. Reported 36.4% accepted, 7.3% discussion and 56.3% rejected in a CodeRabbit case study. | Automated review suggestions can be rejected for false positives, redundancy, scope and intent mismatch. | One agentic review system case study; do not generalize to all AI review tools. |
| Zhong et al., Human-AI Synergy in Agentic Code Review (2026) | Analysis of 278,790 conversations across 300 open-source GitHub projects. Human reviewers add feedback around understanding, testing and knowledge transfer; they exchanged 11.8% more rounds on AI-generated than human-written code. | Human review contributes context beyond automated defect screening. | Observational study; not a controlled evaluation of SwC or an impact map. |
| Prediction versus production for teaching computer programming (2024) | Randomized comparison involving 121 college students with no coding experience; the prediction condition showed greater learning and better non-cognitive outcomes than tell-and-practice. | Prediction-before-explanation is a plausible teaching mechanic. | Study concerned introductory programming tasks, not multi-file change-impact reasoning. |

## Product implications

1. Make provenance visible. A reviewer should inspect the path, method, revision, input and output behind a claim.
2. Avoid noisy overreach. Static reachability must not be described as observed impact.
3. Preserve unknowns. Dynamic dispatch, callbacks, environment gaps and unexecuted files need explicit uncertainty.
4. Keep the human responsible for intent. A behaviour difference is not automatically a defect.
5. Measure utility. A report that adds reading time or false alarms is not useful simply because it contains more information.
6. Keep prediction separate. A human/model guess must not become a fact when the UI reveals a result.

## What is not established

The reviewed evidence does not establish that the SwC four-label model improves developer decisions; that SwC identifies more regressions than existing test-selection, static-analysis or review tools; that SwC reduces review time or false positives; that developers will pay for SwC; that SwC AI predictions are accurate or calibrated; or that non-expert developers will understand the reports.

## Validation question

Does an evidence-labelled impact report help developers identify relevant consequences of a code change more accurately and efficiently than inspecting the diff alone, without increasing false alarms or overconfidence about untested paths?

A first controlled study should compare:
- A: ordinary code diff.
- B: diff plus dependency graph.
- C: diff plus separate OBSERVED / LINKED / GUESSED / UNKNOWN claims.

Measure true affected items found, irrelevant items flagged, dependencies missed, time, explanation quality and misinterpretation of untested behaviour. Treat a small initial study as formative; do not make statistical or general-market claims from a handful of participants.

## References

- LeadDev, How do you trust AI code you didn’t read? (18 Nov 2026): https://leaddev.com/technical-direction/how-do-you-trust-ai-code-you-didnt-read
- LeadDev AI Code Review Report 2026: https://leaddev.com/wp-content/uploads/2026/11/FINALL-AI-Code-Review-Report-2026.pdf
- Ebert et al., An exploratory study on confusion in code reviews (27 Jan 2021): https://link.springer.com/article/10.1007/s10664-020-09909-5
- Lin et al., Is Agentic Code Review Helpful? (3 Jul 2026; revised 23 Jul 2026): https://arxiv.org/abs/2607.03316
- Zhong et al., Human-AI Synergy in Agentic Code Review (16 Mar 2026): https://arxiv.org/abs/2603.15911
- Prediction versus production for teaching computer programming (Learning and Instruction, 91, June 2024): https://www.sciencedirect.com/science/article/abs/pii/S0959475223001408

## React Bits design reference

React Bits provides animated React components with JavaScript/TypeScript and CSS/Tailwind variants. This repository's current public app is static HTML, CSS and JavaScript, not React. This first product slice uses native CSS styling and reduced-motion-aware transitions rather than introducing a framework migration and bundle dependency.

Reference: https://reactbits.dev/get-started/introduction