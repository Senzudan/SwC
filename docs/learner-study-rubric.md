# SwC learner study — scoring rubric

Use this rubric without changing the anchors during a study wave. Score the explanation the participant gives, not confidence, fluency or use of technical vocabulary. A participant can earn full credit using plain language.

## A. File-level prediction

For each task, compare the predicted CHANGED file set with the observed CHANGED set in that case's prepared-input contract.

- **True positive (TP):** participant predicts a file will show a recorded difference and the prepared case says CHANGED.
- **False positive (FP):** participant predicts a recorded difference, but the case says SAME or NOT EXERCISED.
- **False negative (FN):** the case says CHANGED, but the participant does not predict it.
- Keep NOT EXERCISED as a separate interpretation category. Do not call it a positive observation of sameness.
- Score UNKNOWN/cannot-tell selections separately; do not silently count them as SAME.

Report raw TP, FP and FN for each participant/task. Compute precision as TP/(TP+FP) and recall as TP/(TP+FN) only when the denominator is non-zero. Also report exact set match, number of files and task ID. Never combine baseline, assisted and transfer tasks into one accuracy number.

## B. Concept explanation (0–2 each)

| Concept | 2 — correct explanation | 1 — partial explanation | 0 — misconception or no explanation |
|---|---|---|---|
| LINKED but observed SAME | Says the static analyser found a source-level route, while the prepared runs recorded matching events for the tested inputs; explicitly says this does not prove all inputs are equivalent. | Understands the two labels describe different views but omits either the tested-input limit or the meaning of the route. | Says LINKED proves a behavior change, or SAME proves no possible impact. |
| NO CALL PATH but observed CHANGED | Says the static resolver did not find a path among relationships it could resolve, while runtime inputs still produced a recorded difference; missing path is not a no-impact proof. | Recognizes a runtime difference can still occur but cannot explain the limit of static resolution. | Says NO CALL PATH means unaffected or the runtime result must be wrong. |
| UNKNOWN / dynamic dispatch | Says the analyser cannot determine the target/relationship from the pattern it understands, so the result remains unresolved and must not be read as no impact. | Says the analyser is unsure but cannot explain why or what remains unknown. | Treats UNKNOWN as SAME, no impact or a definite link. |
| NOT EXERCISED | Says none of the prepared inputs entered the file, so there is no runtime observation for it; it is not evidence that the file stayed the same. | Says it was not run but does not state the implication. | Says the file was tested and unchanged. |
| NOT TESTED vs NO DIFFERENCE FOUND | Says NOT TESTED means a valid comparison was unavailable/incomplete; NO DIFFERENCE FOUND means no difference was found among finite inputs tried, not proof of equivalence or safety. | Identifies one distinction but not the finite-input limit. | Treats either label as proof that code is safe/equivalent. |

Maximum concept-explanation score: 10. Report each item separately as well as the total.

## C. Transfer explanation

Score the delayed Date formatting explanation using the same five concepts. The task is a valid unseen-transfer observation only when prior exposure is no. If exposed or unsure, record exposed/unknown_exposure and do not enter a transfer score.

Record the number of concepts scored 2, 1 and 0, plus one short de-identified note describing the strongest correct explanation and one note describing the largest misconception. Do not use a transfer total as proof of retention for a group this small.

## D. Usability and timing

Record duration in seconds, neutral help requests and task completion separately from correctness. Use one of:
- completed
- skipped_by_participant
- stopped_by_participant
- invalid_environment
- exposed
- not_scheduled

Do not assign zero for a skipped or invalid task. Missing is not incorrect.

## E. Reporting

- State sample size and counts for every result.
- Include task-level denominators and mark exposed/missing sessions.
- Use descriptive counts, ranges and anonymized examples. Do not run significance tests or claim causal learning effects.
- Report negative, mixed and null patterns. Do not report only positive examples.
- Do not turn the challenge score into a learning metric or marketing claim.
