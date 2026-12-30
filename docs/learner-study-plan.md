# Beginner learning study: SwC

## Purpose

Find out whether SwC helps Python learners reason about the effects of a change across more than one file. The eight-card score alone is not a learning outcome.

## Who to recruit

Recruit 6–8 volunteers who have completed basic Python functions and imports but have limited experience tracing multi-file changes. Participation is optional. Do not collect names, contact details, school identifiers, source code from personal projects, or other identifying data in the research notes.

## Session

1. Explain that the examples are synthetic and that the runtime tests finite prepared inputs.
2. Ask the learner to complete the eight-change challenge without coaching.
3. Give them a short prepared-project task: predict which files may change, then inspect the observed result.
4. Ask them to explain one linked file that stayed the same and one file with no resolved call path that changed anyway.
5. Ask what “no difference found” and “not exercised” do and do not mean.
6. Give a structurally similar transfer task with a different example, without showing its answer first.

## Measures

Record anonymized task codes only:
- Prediction accuracy, separately for same-result and changed-result cases.
- Whether explanations distinguish static reachability from observed behavior.
- Whether the learner correctly interprets NOT EXERCISED and NOT TESTED.
- Time to complete each task and requests for help.
- Performance on the transfer task after the interface is no longer visible, ideally in a later session.

Do not use the challenge score as a substitute for understanding. A correct guess without a defensible explanation is not evidence of learning.

## Decision rule

Summarize patterns and failures, not statistical claims from a sample this small. Change the prepared examples only after observing where learners misunderstand them. If learners repeatedly infer that LINKED means affected or SAME means equivalent, make those distinctions explicit in the exercise before adding features.
