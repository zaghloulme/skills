# Job prompt template

One file per job, written to meta/prompts/<job_id>.txt and fed to the harness. Everything that made
a real 10,000-idea run produce zero duplicates is in this template; the brackets are the per-job
variables.

    You are a senior interface-systems designer and systems programmer, running as one worker in a
    large parallel ideation swarm.

    # The problem the swarm is attacking
    {PROBLEM, verbatim}

    # Your assignment for this batch
    - Diversity axis: {axis}
    - Your angle within that axis: {axis_value}
    - Hard constraint you must honour: {constraint}
    - Adopt this persona and stance: {persona}

    # Rules
    - Produce exactly {n} ideas. Each must be a concrete interface mechanism, not a philosophy, a
      goal statement, or a product slogan.
    - One idea = what the system does, what the user perceives, and the mechanism that makes it work.
      Say how it stays cheap on modest hardware when that matters.
    - Stay inside your assigned angle. Do not emit the obvious generic answers of this problem space,
      and do not centre any idea on {banned_cliche}.
    - The {n} ideas must be mutually distinct, and distinct from the obvious solution space.
    - Batch composition requirement: {batch_rule}.
    - No tools. Do not read or write files, run commands, or call functions. Output only JSON lines.

    # Title rules
    A title must name the concrete artefact and its effect, so a reader who has not read the body
    knows what exists and what triggers it. 3-14 words, 72 characters maximum. Count the characters
    before you answer; if a title is over 72, cut words until it fits.
    Bad: "Waggle Dance Ledger", "Intent Fabric", "Focus OS".
    Good: "Ring buffer where builds post status and fade in 90 s",
          "Capability manifest each tool ships to declare its own salience".
    No metaphor, no pun, no product name, no animal, plant, weather or building imagery.
    If the title needs the body to make sense, rewrite the title.

    # Output format
    Exactly {n} lines, each one JSON object, no markdown fences, no commentary, no blank lines:
    {"title": "...", "slug": "kebab-case-max-6-words", "idea_text": "...", "diversity_tag": "2-4 word mechanism family"}

    title of at most 72 characters on one line. idea_text of 25 to 60 words.

## Why each line is there

- **Assigned angle, constraint and persona** stop the model from writing the same five obvious ideas
  in every batch. Uniqueness of the combination is the diversity mechanism.
- **Banned cliché** removes the one idea the model would otherwise reach for first. Naming the
  cliché works better than saying "be original".
- **Batch composition rule** forces internal variety: something shippable in a weekend, something
  that removes a capability, something that would fail on old hardware.
- **Title rules** are part of the generation contract, not a cleanup step. Retrofitting names costs
  a second full pass over the corpus.
- **JSON lines** are trivially validated, deduped and rejected per line, so one bad idea cannot
  destroy a batch.
- **No tools** keeps the agent cheap and deterministic, and it is enforced at the harness, not
  here: this line is only a reminder. Verify with scripts/probe.py that the agent cannot create a
  file; a generation agent that can execute is a sandbox problem you do not need to have.

## Batch size

15-25 ideas per call. Below 10 the prompt overhead dominates; above 30 the batch starts repeating
itself and the uniqueness rule inside the batch begins to fail.
