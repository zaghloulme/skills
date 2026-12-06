# Mechanism–Effect titles

## The failure this prevents

A swarm produces beautiful nonsense names: "Waggle Dance Ledger", "Queen Cell Promotion",
"Slew-Limited Watch Field". Each is memorable, each is useless. A reader scanning 900 families
cannot tell what any of them is, so the whole review loses its value. The naming rule is part of
the generation contract, not cosmetics.

## The rule

**Name the concrete artefact first, then what it does to attention, state or time.**

    <artefact> <effect clause>
    <effect clause> <artefact>

Hard requirements:

1. 3-14 words, at most 72 characters (one line in a list).
2. At least one **concrete artefact** from the lexicon below (file, ring buffer, socket, counter,
   glyph strip, lease, queue, manifest, ledger, keybinding, tile, lane, trace, shader...).
3. At least one **effect**: what changes for the user or the system (fades, gates, promotes,
   demotes, expires, replays, stamps, samples, pins, mutes, folds, dims, sweeps, holds, drops,
   reorders, ranks, compresses, throttles...).
4. No metaphor, no pun, no invented product name, no brand, no animal, plant, weather, transport
   or building imagery.
5. No abstract-only titles: "Attention Orchestration", "Intent Fabric", "Focus OS" are banned.
6. No leading "The". Front-load the artefact so the eye lands on it.
7. The title must survive the **stranger test**: someone who has not read the body can say what
   exists on screen and what triggers it.

## Rewrites from a real corpus

| before | after |
| --- | --- |
| Waggle Dance Ledger | Shared ring buffer where builds post status |
| Volatile Clause Pheromone | Intent clause carries a salience trace that decays |
| Queen Cell Promotion | Sealed proposal capsule gets its own attention budget |
| Brood Frame Pull | Held modifier lifts one process out as a card |
| Slew-Limited Watch Field | Watch field that moves at a capped rate |
| Landing Board Visas | Admission queue each actor must clear to change intent |
| Nectar Budget Glyph | Per-actor meter drains as it consumes attention |
| Smoke Puff Damping | One key halves every non-human actor's salience for 90 s |

## Prompt block

Paste this into every generation prompt, after the problem and the angle:

    TITLE RULES
    A title must name the concrete artefact and its effect, so a reader who has not read the body
    knows what exists and what triggers it. 3-14 words, 72 characters maximum, one line.
    Bad: "Waggle Dance Ledger", "Intent Fabric", "Focus OS".
    Good: "Ring buffer where builds post status and fade in 90 s",
          "Capability manifest each tool ships to declare its own salience".
    No metaphor, no pun, no product name, no animal, plant, weather or building imagery.
    If the title needs the body to make sense, rewrite the title.

## Lint

scripts/title_lint.py checks requirements 1, 2, 3, 4, 5 and 6 mechanically and prints a pass rate
plus the offending titles. Run it per batch; if more than half the batch fails, retry the job once
with the reasons appended to the prompt. Do not silently accept a batch of metaphor names.

The lint is a floor, not a ceiling: a title can pass every check and still be vague. The stranger
test is the real acceptance test, and only a reader can apply it.

Hard checks: length, a concrete artefact, no metaphor, not abstract-only, no leading "The".
Advisory: whether an effect verb from the lexicon is present. Verb lists are always incomplete —
"masks", "powers", "jump" and "posts" all read as effects and none were in the first list — so a
missing effect verb is a nudge to look, not a rejection. Never let a lexicon decide what a good
title is.

## Why not other frameworks

- **Problem–solution** ("Build failures you never miss") reads as marketing and hides the mechanism.
- **Imperative** ("Fade everything you have not touched") is clear but cannot name a thing that
  exists; it suits documentation, not a concept index.
- **Taxonomy labels** ("Peripheral lane: build status") are machine-friendly but rigid, and they
  collapse distinct mechanisms into one bucket.
- **Mechanism–Effect** wins because readers scan for nouns, the noun is the thing that would have to
  be built, and the effect clause states the user-visible change. It also survives a format change:
  the title remains the spec's first line.
