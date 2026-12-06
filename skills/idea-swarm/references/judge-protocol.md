# Blind judge protocol

## Why this is a separate stage

The model that wrote the ideas will recognise its own diction and reward it. Self-judging also
rewards whatever the generator found easy, which is exactly the redundant middle of the space.
Judging must be a separate run, with a separate model, blind to provenance, on an anchored rubric.

## Three independence requirements

1. **Separate harness.** JUDGE_HARNESS must differ from HARNESS (different model or provider). If
   the two normalise to the same command, the script refuses unless the user passes
   --allow-self-judge and the summary then states plainly that scores are self-judged.
2. **Blind payload.** The judge receives an id, a title and the idea text. Never the axis, the
   persona, the constraint, the batch id, the family id, the family size, the generation order or
   the other members of its family. Family size is a strong quality prior and leaks the generator's
   own clustering.
3. **Shuffled order.** Shuffle per pass with a fixed seed recorded in meta/scores.json. Two passes,
   two different seeds. Order effects are real: judges reward early items and items following a
   weak neighbour.

## Anchored rubric

Send the anchors with every batch, verbatim. Vague scales drift with the weather.

| dimension | 1 | 3 | 5 |
| --- | --- | --- | --- |
| novelty | an existing product with a new name | a known mechanism applied to a new part of the problem | a mechanism that could not be built on the current app-centric stack without changing it |
| mechanism specificity | a goal or a feeling | a mechanism named, implementation hand-waved | names the data structure, the trigger and the cost |
| feasibility | needs a team and a fleet | one person, months, some invention | one person, weeks, commodity parts, runs on a modest laptop |
| pull | nobody would switch for it | mildly interesting, would try once | the target user would change their setup for it |

Score integers only. Ask for a verdict of at most 12 words, which forces the judge to commit.

## Reading the result

- Report both passes, the mean, and the **disagreement**: items whose two pass totals differ by 2
  or more are flagged, not averaged away. Disagreement is the most informative output of the judge.
- Report agreement statistics: exact match, within one point, mean absolute difference.
- Rank by mean total, but leave the flagged items visible. A high score with high disagreement is a
  genuine split, not a winner.
- Never re-rank by family size or by generation order.

## Output

    meta/scores.json   per item: idea_id, both passes, per-dimension scores, verdicts, total, flag
    TOP-IDEAS.md       ranked table plus full text of the top 50-60, disagreements marked

## What the judge is not for

It is not a dedupe step (clustering does that), not a filter that deletes ideas (everything stays in
ALL-IDEAS.md), and not a decision that stops the swarm. Its only job is to give a human a defensible
place to start reading.
