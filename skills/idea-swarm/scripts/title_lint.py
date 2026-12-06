#!/usr/bin/env python3
"""Mechanism-Effect title lint. Reporting only; never rewrites a title.

Usage: title_lint.py <index.jsonl|ideas-dir> [--field title] [--show 15]
Exit code 0 always, 1 if the pass rate is below --min-pass (default 0).
"""
import argparse, json, os, re, sys

ARTIFACTS = """file socket pipe fifo ring buffer queue stack heap log journal ledger table index map cache
manifest registry lease token lane strip tile glyph badge meter counter timer clock cursor pane window
shader sprite canvas grid mesh frame chunk partition slot cell hatch bus channel socket port socket
keybinding chord gesture dial strip patch binder clip card tab column row matrix list set graph tree
trace span sample probe hook filter gate fence rail dock tray digest capsule contract record event
stream daemon worker thread process cgroup pidfd inode path glob hash bloom sketch vector cluster
segment segment offset pointer arena slab page region band zone tier stage pass batch job cron""".split()

EFFECTS = """fade fades fading gate gates gating promote promotes demote demotes expire expires replay replays
stamp stamps sample samples pin pins mute mutes fold folds dim dims sweep sweeps hold holds drop drops
reorder reorders rank ranks compress compresses throttle throttles show shows hide hides move moves lift
lifts queue queues drain drains count counts surface surfaces suppress suppresses escalate escalates
renew renews cap caps halve halves double doubles decay decays age ages rotate rotates swap swaps sort
sorts group groups split splits merge merges mirror mirrors freeze freezes replay rewind rewind coalesce
coalesces batch batches admit admits reject rejects defer defers evict evicts warm warms seed seeds""".split()

BANNED = """waggle brood queen hive pheromone nectar comb swarm bee garden weed bloom tide pool coral reef
radar sonar cockpit annunciator orchestra symphony stage wing curtain aquarium zoo forest jungle river
ocean lighthouse cockpit dashboard temple cathedral castle bridge tower cockpit kitchen pass ticket
switchboard patch cable loom weave thread spun fabric tapestry chorus choir relay baton""".split()

ABSTRACT = """orchestration fabric awareness synergy paradigm ecosystem framework platform experience
flow zen harmony canvas-of consciousness substrate-of magic intelligence copilot assistant agent-os
operating-system-for-intent attention-os""".split()

ART_STEMS = ("buff", "queu", "sock", "socke", "fifo", "pipe", "ledger", "journal", "manifest", "regist",
             "lease", "strip", "tile", "glyph", "badge", "meter", "count", "timer", "cursor", "pane",
             "shader", "canvas", "grid", "frame", "chunk", "partition", "slot", "cell", "channel",
             "keybind", "gesture", "dial", "card", "column", "matrix", "graph", "tree", "trace",
             "sample", "probe", "hook", "filter", "gate", "rail", "dock", "tray", "digest", "capsule",
             "contract", "record", "event", "stream", "daemon", "worker", "thread", "process",
             "cgroup", "pidfd", "inode", "path", "glob", "hash", "vector", "cluster", "index", "cache",
             "table", "log", "file", "stack", "heap", "map", "list", "set", "band", "zone", "tier",
             "stage", "batch", "job", "cron", "window", "tab", "label", "tag", "flag", "bar", "spark",
             "line", "row", "ring", "arena", "page", "region", "sketch", "profil", "metric")

EFFECT_STEMS = ("fad", "gat", "promot", "demot", "expir", "replay", "stamp", "sampl", "pin", "mut",
                "fold", "dim", "sweep", "hold", "drop", "reorder", "rank", "compress", "throttl",
                "show", "hid", "move", "lift", "queu", "drain", "count", "surfac", "suppress",
                "escalat", "renew", "cap", "halv", "doubl", "decay", "age", "rotat", "swap", "sort",
                "group", "split", "merg", "mirror", "freez", "rewind", "coalesc", "batch", "admit",
                "reject", "defer", "evict", "warm", "seed", "gate", "stamp", "pin")


def lint_title(title):
    t = (title or "").strip()
    low = t.lower()
    words = re.findall(r"[a-z0-9][a-z0-9\-]*", low)
    reasons = []
    if len(words) < 3:
        reasons.append("too-short")
    if len(words) > 14:
        reasons.append("too-long-words")
    if len(t) > 72:
        reasons.append("too-long-chars")
    if low.startswith("the "):
        reasons.append("leading-the")
    hit = [w for w in BANNED if re.search(r"\b" + w + r"\w*", low)]
    if hit:
        reasons.append("metaphor:" + ",".join(sorted(set(hit))[:3]))
    if any(a in low for a in ABSTRACT) and not any(s in low for s in ART_STEMS):
        reasons.append("abstract-only")
    if not any(s in low for s in ART_STEMS):
        reasons.append("no-artifact")
    if not any(s in low for s in EFFECT_STEMS):
        reasons.append("no-effect")
    return reasons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--field", default="title")
    ap.add_argument("--show", type=int, default=15)
    ap.add_argument("--min-pass", type=float, default=0.0)
    a = ap.parse_args()
    rows = []
    if os.path.isdir(a.path):
        for f in sorted(os.listdir(a.path)):
            if f.endswith(".json"):
                rows.append(json.load(open(os.path.join(a.path, f))))
    else:
        rows = [json.loads(l) for l in open(a.path) if l.strip()]
    total = passed = 0
    bad = []
    for r in rows:
        if a.field not in r:
            continue
        total += 1
        reasons = lint_title(r[a.field])
        if reasons:
            bad.append((r[a.field], reasons))
        else:
            passed += 1
    if not total:
        print("no titles found in", a.path)
        return 0
    hard_fail = [b for b in bad if any(r != "no-effect" for r in b[1])]
    adv = [b for b in bad if all(r == "no-effect" for r in b[1])]
    rate = (total - len(hard_fail)) / total
    print("titles: %d  pass: %d (%.0f%%)  hard fail: %d  advisory only: %d" % (
        total, total - len(hard_fail), 100 * rate, len(hard_fail), len(adv)))
    from collections import Counter
    c = Counter(reason.split(":")[0] for _, rs in hard_fail for reason in rs)
    print("hard failure modes:", dict(c.most_common()))
    for title, reasons in bad[:a.show]:
        print("  - %-58s %s" % (title[:58], ",".join(reasons)))
    return 0 if rate >= a.min_pass else 1


if __name__ == "__main__":
    sys.exit(main())
