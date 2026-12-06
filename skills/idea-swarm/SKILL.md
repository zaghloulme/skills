---
name: idea-swarm
description: Generate thousands of diverse, non-redundant ideas for any problem by orchestrating many parallel agents via tmux on the local machine. Forces diversity through independent streams, unique constraints, personas, random priming, and cross-domain combination. Documents every idea to disk in a reviewable structure. Use when the user wants a large volume of ideas, a swarm of agents, tmux-based parallel generation, or to document ideas for later review.
---

# Idea Swarm (tmux-orchestrated)

Generate a large volume of distinct ideas for a problem by running many independent agents in parallel via **tmux**, forcing diversity so outputs do not collapse into the same ideas, and writing everything to disk in a structured, reviewable form.

You are running on the user's local machine. The user will define the harness (the exact command used to invoke each agent) and the problem.

## User inputs

- **HARNESS**: the exact command or tool to call for each agent (e.g. `claude --print`, `ollama run llama3`, a custom script, an API CLI, etc.). Treat it as a black box — just invoke it.
- **PROBLEM**: the topic or problem statement.
- Optional: target volume (default aim for 1,000–5,000+ unique ideas).

If either is missing, ask for it before proceeding.

## Setup

1. Create a timestamped working directory:
   `~/idea-swarm/YYYYMMDD-HHMM-<short-slug-of-problem>/`
2. Inside it create:
   - `ideas/` — all generated ideas
   - `logs/` — raw agent stdout/stderr
   - `meta/` — manifests, diversity tags, tmux session info
3. Write a `README.md` in the root explaining the structure and how to browse the results.
4. Create one main tmux session named `idea-swarm`.

## Diversity strategy (mandatory)

Generate ideas in **independent streams**. Never let agents see each other’s outputs while generating (this causes semantic collapse).

For every batch, assign each agent a unique combination of:
- A distinct persona or worldview (contrarian, systems thinker, child-like explorer, historical analog, domain specialist, skeptic, etc.)
- A unique constraint (extreme resource limit, reverse assumption, time box, must-use-only-X, etc.)
- A random priming phrase or cross-domain seed (pull from distant domains: marine biology, medieval castles, jazz, quantum mechanics, street food, etc.)
- An explicit instruction to sample low-probability / orthogonal ideas

## Scaling with tmux

- Do not launch thousands of processes at once. Use controlled parallelism in waves.
- Recommended starting point: 20–50 concurrent agents per wave. Launch the next wave when the previous finishes, or run several windows in parallel if resources allow.
- For each agent:
  - Create a unique pane or window in the `idea-swarm` tmux session
  - Pass a tightly scoped prompt that includes its assigned persona, constraint, random prime, and the core PROBLEM
  - Redirect full output to a unique log file under `logs/`
  - Have it write structured idea files under `ideas/`
- Name panes/windows with the stream ID so the user can reattach and inspect later.
- After each wave, write a summary to `meta/wave-N.json` listing the diversity parameters used.

## Documentation format

Every idea must be written to disk as a separate Markdown or JSON file under `ideas/` (or stream subfolders) containing at least:
- `idea_id`
- `stream_id` / `agent_id`
- `persona`
- `constraint`
- `random_prime` / cross-domain seed
- `idea_text`
- `diversity_tag` (short explanation of what makes it different)
- `timestamp`

Also maintain a master index (`meta/index.csv` or `meta/index.jsonl`) listing every idea with its path and tags so the user can filter and sort later.

## Execution loop

1. Plan the number of waves and agents needed for high volume.
2. Launch waves via tmux.
3. Monitor completion (tmux list-panes, wait for processes, or simple polling).
4. After all waves finish, write a final `SUMMARY.md` with:
   - Total ideas generated
   - Breakdown by diversity mechanism
   - Path to the master index
   - Any failed agents
5. Leave the tmux session alive so the user can attach and inspect if desired.
6. Print the full path to the working directory and tell the user they can browse `ideas/` and `meta/`.

## Constraints

- Prefer many small files over one giant file.
- Keep streams fully independent.
- If a harness command fails, log the error and continue with the remaining agents.
- When finished, clearly report the working directory path.

Start by confirming the HARNESS and PROBLEM, then execute.
