---
name: idea-swarm
description: >
  Generate hundreds or thousands of genuinely distinct ideas for one hard problem by running
  independent agents in parallel on the local machine, then dedupe, cluster and blind-judge the
  results. Forces diversity with problem-specific axes, constraints, personas and banned clichés;
  names every idea so a reader understands it without the body; adapts concurrency to whatever
  harness you point it at. Use when the user wants a large volume of distinct ideas, a local idea
  swarm, parallel ideation, or a reviewable non-redundant concept set.
---

# Idea Swarm

Run many independent agents on one problem, keep them from converging, then compress the output
into something a human can actually review. Volume is easy; distinctness and legibility are the
work.

## Inputs

Ask for the first two before starting. Never assume a provider.

| input | meaning |
| --- | --- |
| HARNESS | shell command template that runs one agent and prints its answer to stdout. Placeholders: {prompt} (path to a prompt file), {workdir} (an empty directory), {timeout} (seconds). |
| PROBLEM | the problem statement, verbatim, long is fine |
| JUDGE_HARNESS | a second command, from a *different model or provider*, used only for scoring |
| optional | CONC_START / CONC_MIN / CONC_MAX, target idea count, wall-clock budget, review criteria |

Example harnesses (any of these shapes works):

    vibe --prompt-file {prompt} --yolo --model <model> --workdir {workdir}
    llm -m <model> < {prompt}
    ollama run <model> < {prompt}
    ./my-agent.sh --prompt {prompt}

## Non-negotiables

1. **Agents never write files.** They print; one orchestrator validates and writes. Anything else
   corrupts the index the moment two agents run at once.
2. **Streams stay independent during generation.** No agent sees another's output.
3. **Everything is resumable.** Jobs have stable ids; finished jobs are skipped.
4. **Harness-agnostic.** No provider SDK, no token or cost accounting, no model-specific flags.
   Measure only time, counts and outcomes — those exist for every harness.
5. **Every idea is legible on its own.** A title that needs the body to make sense is a failed
   title. See references/title-framework.md.
6. **Generation agents get no tools.** They need text in and JSON out, nothing else. A tool-less
   agent cannot read, write or execute on the machine, so no container or VM is required for
   generation: remove the capability instead of containing it. Verify the posture by behaviour with
   scripts/probe.py before the first real run, not by trusting a flag.

## 1. Plan the matrix

Make one planning call first: ask the harness for 8-12 problem-specific diversity axes, each with
6 concrete values, and reject generic ones ("industry", "audience"). Merge them with the axes you
already have. Real problems support 20-30 orthogonal axes: architectural layer, primary primitive,
mode of perception, resource strategy, who owns policy, removal stance, metaphor, failure mode,
interaction grammar, actuation authority, freshness contract, and so on.

Then write, before any generation:

- meta/problem.txt — the problem verbatim
- meta/axes.json — axes, constraints, personas, banned clichés, batch rules, seed
- meta/jobs.jsonl — one line per job: job_id, axis, axis_value, constraint, persona, banned, rule, n
- meta/prompts/<job_id>.txt — the full prompt, one file per job

Rules that produced the least redundancy in practice:

- Each job gets a unique **combination**: one axis value, one hard constraint, one persona, one
  banned cliché, one batch-composition rule. Uniqueness of the combination matters more than the
  number of jobs.
- Batch 15-25 ideas per call. One idea per call wastes context; 50 per call starts repeating.
- Constraints do the heavy lifting. "Under 200 MB RSS", "works over SSH", "keyboard only" change
  the mechanism, while "be creative" changes nothing.
- Ban the obvious answer explicitly, one per job, rotating. Name the cliché, not the topic.
- Require internal variety: "at least five implementable in a weekend", "three that remove a
  capability", "two that would fail on a 4 GB laptop".

## 2. Name every idea: Mechanism–Effect

The reader must know what the thing *is* from the title alone. Metaphor, wit and invented product
names all fail this test — they encode the author's delight instead of the mechanism.

The rule, in one line: **name the concrete artefact, then what it does to attention or state.**

- Good: "Ring buffer where builds post status and it fades in 90 s"
- Good: "Capability manifest each tool ships to declare its own salience"
- Bad: "Waggle Dance Ledger", "Brood Frame Pull", "Slew-Limited Watch Field"

Full spec, lexicons, prompt block and lint rules: **references/title-framework.md**.
Run scripts/title_lint.py over every accepted batch. If more than half a batch fails the lint,
retry that job once with the failure reasons appended.

## 3. Generate with adaptive concurrency

Before the first job, make the harness tool-less and prove it:

    python3 scripts/probe.py --harness "your harness command with {prompt} {workdir}"

The probe asks the agent to create a marker file if it can run anything, then checks whether the
marker exists. Exit 0 means tool-less. Exit 2 means the agent can execute; fix the harness before
generating, because no amount of prompt wording survives a model that decides to call a tool.

Tool-less shapes: a plain completion client has no tools at all; a full agent CLI usually has a flag
or config that denies them (for Vibe: --enabled-tools __none__ denies every tool, and the run still answers). Keep
the "no tools" line in the prompt as a reminder, not as the control.

On a real run with a tool-enabled harness, a probe prompt that asked for one command created the
marker; with tools denied, the same prompt produced 20 valid ideas and no side effect.

Fixed parallelism is either wasteful or it collapses when the backend throttles. Use AIMD on
outcomes only, so it works for any harness:

- Start at CONC_START (4). Clamp to [CONC_MIN=2, CONC_MAX].
- Evaluate every window of ~20 completions.
- **Back off** to 60% when the failure rate (timeout, non-zero exit, empty or unparsable output)
  is above 10%, or when p90 latency exceeds 2.5x the run's baseline p50.
- **Speed up** by +2 when the failure rate is at most 2% and p90 stays within 1.5x baseline.
- Hold for 20 s after any change so the effect is observable.
- Log every change with the numbers that caused it.

scripts/swarm.py implements exactly this: dispatcher, gate, retries, validation, resumability.

## 4. Post-process

Dedupe, then cluster, then compress:

1. **Exact duplicates**: normalise text, drop repeats.
2. **Near-duplicates**: cosine on embeddings, cutoff around 0.82 *after centring*.
3. **Cluster**: spherical k-means with k around n/10. Do not merge centroids at a low threshold —
   in a real run, merging at 0.88 cosine collapsed 2,719 ideas into 10 families, destroying the
   review.
4. **Centre embeddings before any cosine.** Ideas about one problem share its vocabulary, so raw
   nearest-neighbour cosine sits near 0.85 for unrelated ideas; mean-centring drops it to about
   0.36 and makes thresholds meaningful. This single step is the difference between a review sheet
   and one grey blob.
5. Report raw count, duplicate count, family count, family size distribution. Raw volume is not
   the diversity score; families are.

No embedding model available? Fall back to TF-IDF cosine with an adaptive threshold tuned to hit
the target family count, and say so in the summary.

## 5. Judge independently

Scoring with the generating model is the default failure mode: it rewards its own diction. The
judge must be **blind** (text only, no axis, persona, family size, batch id or original order),
**separate** (different model or provider), and **anchored** (explicit 1/3/5 descriptions, not
"rate 1-5"). Run two passes with different shuffles and report agreement; disagreements are the
interesting items.

Refuse to run the judge when JUDGE_HARNESS normalises to the same string as HARNESS, unless the
user explicitly accepts self-judging. Protocol, anchors and output format:
**references/judge-protocol.md**.

## 6. Output layout

    meta/problem.txt  meta/axes.json  meta/jobs.jsonl  meta/prompts/<job>.txt
    meta/index.jsonl            derived, rebuilt from ideas/ (never authoritative)
    meta/done.jsonl             per-job completion, with attempt count and latency
    meta/embeddings.npz         optional, for dedupe and clustering
    meta/clusters.json          families, cohesion, representatives
    meta/scores.json            blind judge scores, both passes, agreement
    ideas/<idea_id>.json        one file per idea; the only source of truth
    logs/out/<job>.a<n>.out     raw harness stdout/stderr per attempt
    logs/rejects/               lines that failed schema or title lint, with reasons
    logs/runner.log             progress and every concurrency decision
    logs/probe.txt              output of the pre-flight tool probe
    REVIEW.md                   one block per family, ranked by size — start here
    ALL-IDEAS.md                every idea in full, grouped by family
    TOP-IDEAS.md                blind-judged ranking, with disagreement flags

Write ideas/ first, then the done marker. Rebuild index.jsonl from ideas/ instead of appending to
it: appending plus a crash between writes double-counts ideas, and no reviewer will notice.

## 7. Budget and failure handling

- Per-job timeout, 2-3 retries with backoff, then mark the job failed and continue.
- Global wall-clock budget: stop dispatching, drain what is running, report what is missing.
- Log every failure with the exact rerun command; never silently drop a job.
- Partial output is valid output: a batch of 14 good ideas beats a discarded batch of 20.

## 8. Finish

Before reporting, check: probe passed, idea count matches files, every job is done or named, family
partition covers every idea exactly once, and REVIEW.md opens with the largest families. Then report
the paths, the raw count, the family count and the failure list — not a wall of ideas.

## Where agents run

As local child processes of the orchestrator, one process per job, each with its own empty working
directory. No tmux, no containers, no VMs: with tools denied there is nothing for a sandbox to
protect. tmux is for watching, never for running.

If a future harness genuinely needs a shell, isolate that harness process as a whole (container or
microVM with egress limited to the model endpoint and the API key held in a host-side proxy). That
is out of scope here, and generation does not need it.

## Numbers from a real run

500 jobs x 20 ideas, 16 concurrent, one laptop: 10,001 ideas in 24 minutes, 6.9 ideas/s, 15.1x
speedup, zero failed jobs, zero near-duplicates. 1,000 families at k=1,000, median 9 ideas. The
titles from that run failed the Mechanism–Effect lint almost completely — which is why section 2
exists.
