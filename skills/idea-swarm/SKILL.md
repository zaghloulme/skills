---
name: idea-swarm
description: Generate a large volume of diverse ideas for any problem by running many independent agents in controlled parallel waves on the local machine. Forces diversity with problem-specific axes, unique constraints and personas, then deduplicates and clusters the results so only meaningfully distinct ideas remain. Documents everything to disk in a reviewable structure with a cluster-based review summary. Use when the user wants many distinct ideas, a local idea swarm, parallel generation with a harness of their choice, or a reviewable set of non-redundant concepts.
---

# Idea Swarm

Generate a large set of **distinct** ideas for a problem by running many independent agents in controlled parallel waves, forcing diversity, then deduplicating and clustering so the user can review the real variety instead of thousands of near-duplicates.

You are running on the user's local machine. The user defines the harness and the problem.

## User inputs

- **HARNESS**: the exact command to invoke each agent (e.g. `claude --print`, `ollama run llama3`, a custom script). Treat it as a black box. Prefer harnesses that accept a prompt on stdin and print JSON lines of ideas to stdout.
- **PROBLEM**: the topic or problem statement.
- Optional: `MAX_PARALLEL` (default: probe with a dry run; start conservative — local models often only handle 1–4), target unique ideas or max calls/tokens/minutes, review criteria.

If HARNESS or PROBLEM is missing, ask before proceeding.

## Core principles

1. **Distinct clusters matter more than raw volume.** Default goal is high unique-cluster count, not an arbitrary large number of files.
2. **Agents never write files.** They print structured JSON lines to stdout. One orchestrator owns all file writes and the index.
3. **tmux is for watching, not running.** Use a real process runner (Python asyncio, GNU parallel, `xargs -P`, etc.). Use tmux only as a monitoring UI (runner pane, live tail, optional per-wave views).
4. **Runs are resumable.** Jobs are planned up front with stable IDs. Existing outputs are skipped.
5. **Failures are isolated.** Per-job timeouts and retries; continue on failure.

## Setup

1. Create a timestamped working directory: `~/idea-swarm/YYYYMMDD-HHMM-<short-slug>/`. Confirm before overwriting an existing run folder.
2. Create:
   - `ideas/` — one JSON (or Markdown) file per idea
   - `logs/` — raw stdout/stderr + `logs/rejects/` for schema failures
   - `meta/` — jobs, prompts, manifests, index
3. Write a `README.md` explaining the layout and how to browse/review.
4. Optionally start a tmux session named `idea-swarm` for monitoring only.

## Planning phase (before any generation)

1. Make one planning call that derives **problem-specific diversity axes** (e.g. stakeholder, mechanism, business model, time horizon, constraint type, worldview). Prefer these over generic random domains.
2. Generate the full job matrix up front into `meta/jobs.jsonl` (persona/constraint/axis combinations). Record the random seed for reproducibility. Each job gets a stable ID.
3. Write each job's full prompt to `meta/prompts/<job-id>.txt`. Pipe the file into the harness on stdin (never put long prompts on the command line).
4. Run a single dry-run job to measure time, tokens, and output quality before launching waves. Use that to set sensible `MAX_PARALLEL` and budget.

## Generation

- Run jobs in controlled waves with the chosen runner and `MAX_PARALLEL`.
- Each agent receives its unique combination (persona + constraint + axis/seed) and is instructed to return a **batch of 10–20 ideas** as JSON lines (not one idea per call).
- Expected JSON line schema (minimum):
  - `idea_id` (or let orchestrator assign)
  - `title` (short)
  - `slug`
  - `idea_text`
  - `diversity_tag`
  - optional: persona, constraint, axis
- Orchestrator validates each line against the schema. Valid ideas are written as individual files under `ideas/` (include timestamp, stream/job id, full metadata). Invalid lines go to `logs/rejects/`.
- Append every accepted idea to `meta/index.jsonl`.
- Skip any job whose output already exists (resumability).
- Apply per-job timeout + 2–3 retries with backoff. Mark permanently failed jobs and continue.
- Enforce a budget guard (max calls, tokens, or wall-clock time). Stop cleanly when hit.

## Post-processing (mandatory)

1. **Deduplicate and cluster.** Embed all ideas with a local embedding model (e.g. via Ollama). Merge near-duplicates above a similarity threshold. Cluster the remainder. Record both raw count and unique-cluster count (the real diversity score). Optionally feed cluster membership back so later waves can retire axes/personas that keep landing in existing clusters.
2. Write cluster metadata into the index or a separate `meta/clusters.json`.
3. Produce `REVIEW.md`: one line per cluster with the clearest representative idea, cluster size, and diversity tags. Optionally run a judge pass that scores representatives against user-supplied criteria and ranks them so the user can start with the top N.
4. Write `SUMMARY.md` with: raw ideas, unique clusters, diversity breakdown, failed job IDs + exact rerun command, budget used, and path to the index/review.

## Constraints & failure handling

- One writer (the orchestrator) — never let agents create or overwrite files.
- Streams stay independent during generation.
- Prompt files serve as the permanent record of what each agent was told.
- On harness failure, log it, mark the job failed, and continue.
- When finished, print the working directory path and point the user at `REVIEW.md` and `meta/index.jsonl`.

Start by confirming HARNESS and PROBLEM (and optional budget/parallel limits), run the planning + dry-run step, then execute the waves and post-processing.
