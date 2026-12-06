#!/usr/bin/env python3
"""Blind, two-pass judge for a finished swarm. Separate from generation on purpose.

Independence rules (see references/judge-protocol.md):
- JUDGE_HARNESS must differ from HARNESS, else the run is refused.
- The judge sees id, title, text. Never axis, persona, family, family size, batch or order.
- Two passes, two shuffles, agreement reported; disagreements are flagged, not averaged away.

Usage: judge.py --root . [--n 150] [--harness CMD] [--allow-self-judge]
Reads:  ideas/*.json, meta/clusters.json (optional, for stratified sampling)
Writes: meta/scores.json, TOP-IDEAS.md
"""
import argparse, asyncio, json, os, random, re, shlex, sys

DIMENSIONS = ("novelty", "specificity", "feasibility", "pull")

RUBRIC = """Score each idea on four dimensions, integers 1-5, using these anchors.

novelty
  1 = an existing product with a new name
  3 = a known mechanism applied to a new part of the problem
  5 = a mechanism that could not be built on the current app-centric stack without changing it
mechanism specificity
  1 = a goal or a feeling
  3 = a mechanism named, implementation hand-waved
  5 = names the data structure, the trigger and the cost
feasibility
  1 = needs a team and a fleet
  3 = one person, months, some invention
  5 = one person, weeks, commodity parts, runs on a modest laptop
pull
  1 = nobody would switch for it
  3 = mildly interesting, would try once
  5 = the target user would change their setup for it

Output exactly one JSON line per idea, in the order given, no commentary, no fences:
{"id": "<id>", "novelty": n, "specificity": n, "feasibility": n, "pull": n, "verdict": "<max 12 words>"}
"""


def norm_cmd(s):
    return " ".join((s or "").split())


def load_rows(root):
    d = os.path.join(root, "ideas")
    rows = []
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith(".json"):
                try:
                    rows.append(json.load(open(os.path.join(d, f))))
                except Exception:
                    pass
    return rows


def stratified(rows, clusters_path, n):
    by_parent = {}
    fams = []
    if clusters_path and os.path.exists(clusters_path):
        try:
            cl = json.load(open(clusters_path))["clusters"]
            fams = [c["representative"] for c in cl]
        except Exception:
            fams = []
    if not fams:
        fams = [r["idea_id"] for r in rows]
    head, tail = fams[:60], fams[60:]
    random.Random(11).shuffle(tail)
    picked = (head + tail)[:n]
    want = set(picked)
    sel = [r for r in rows if r["idea_id"] in want]
    if len(sel) < n:
        rest = [r for r in rows if r["idea_id"] not in want]
        random.Random(29).shuffle(rest)
        sel += rest[:n - len(sel)]
    return sel


def prompt_for(batch):
    lines = ["You are an independent reviewer scoring ideas from an ideation swarm.",
             "You do not know who wrote them, how they were generated, or how many exist.",
             "", RUBRIC, "", "IDEAS:"]
    for r in batch:
        lines.append("[%s] %s :: %s" % (r["idea_id"], " ".join(r.get("title", "").split()),
                                        " ".join(r.get("idea_text", "").split())[:420]))
    return "\n".join(lines)


def parse_scores(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            m = re.search(r"\{.*\}", line)
            if not m:
                continue
            line = m.group(0)
        try:
            o = json.loads(line)
        except Exception:
            continue
        if "id" in o and all(k in o for k in DIMENSIONS):
            try:
                out[str(o["id"])] = {k: int(o[k]) for k in DIMENSIONS} | {
                    "verdict": str(o.get("verdict", ""))[:120]}
            except Exception:
                continue
    return out


async def run_pass(root, harness, batch, seed, tag, timeout=240):
    batch = list(batch)
    random.Random(seed).shuffle(batch)
    pd = os.path.join(root, "meta", "judge-prompts")
    os.makedirs(pd, exist_ok=True)
    path = os.path.join(pd, "pass-%s.txt" % tag)
    open(path, "w").write(prompt_for(batch))
    wd = os.path.join(root, "scratch", "judge-%s" % tag)
    os.makedirs(wd, exist_ok=True)
    cmd = harness.format(prompt=shlex.quote(path), workdir=shlex.quote(wd), timeout=str(timeout))
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    proc = await asyncio.create_subprocess_exec("bash", "-lc", cmd, cwd=wd, env=env,
                                                stdin=asyncio.subprocess.DEVNULL,
                                                stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE)
    out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout + 20)
    open(os.path.join(root, "logs", "judge-%s.out" % tag), "w").write(out.decode("utf-8", "replace"))
    open(os.path.join(root, "logs", "judge-%s.err" % tag), "w").write(err.decode("utf-8", "replace"))
    return parse_scores(out.decode("utf-8", "replace")), len(batch)


async def main(a):
    a.root = os.path.abspath(a.root)
    rows = load_rows(a.root)
    if not rows:
        sys.exit("no ideas under %s/ideas" % a.root)
    gen = norm_cmd(a.harness_gen or os.environ.get("HARNESS", ""))
    jud = norm_cmd(a.harness or os.environ.get("JUDGE_HARNESS", ""))
    if not jud:
        sys.exit("set JUDGE_HARNESS or --harness (must differ from the generating harness)")
    if gen and jud == gen and not a.allow_self_judge:
        sys.exit("refusing to judge with the same harness that generated the ideas.\n"
                 "Point JUDGE_HARNESS at a different model or provider, or pass --allow-self-judge.")
    sel = stratified(rows, os.path.join(a.root, "meta", "clusters.json"), a.n)
    print("judging %d ideas, %d per call, two passes%s" % (
        len(sel), a.batch, "" if jud != gen else " (SELF-JUDGE, flagged)"))
    results = {}
    for tag, seed in (("a", 11), ("b", 23)):
        chunks = [sel[i:i + a.batch] for i in range(0, len(sel), a.batch)]
        got = await asyncio.gather(*[run_pass(a.root, jud, ch, seed, "%s%d" % (tag, i))
                                     for i, ch in enumerate(chunks)])
        merged = {}
        for sc, _ in got:
            merged.update(sc)
        results[tag] = merged
        print("pass %s: scored %d / %d" % (tag, len(merged), len(sel)))
    json.dump(results, open(os.path.join(a.root, "meta", "scores.raw.json"), "w"), indent=1)

    out = []
    diffs = []
    for r in sel:
        sa, sb = results["a"].get(r["idea_id"]), results["b"].get(r["idea_id"])
        if not sa or not sb:
            continue
        ta, tb = sum(sa[k] for k in DIMENSIONS), sum(sb[k] for k in DIMENSIONS)
        diffs.append(abs(ta - tb))
        out.append({"idea_id": r["idea_id"], "title": r.get("title", ""),
                    "idea_text": r.get("idea_text", ""), "diversity_tag": r.get("diversity_tag", ""),
                    "pass_a": sa, "pass_b": sb, "total_a": ta, "total_b": tb,
                    "mean": round((ta + tb) / 2, 2), "disagreement": abs(ta - tb),
                    "flag": abs(ta - tb) >= a.flag})
    out.sort(key=lambda r: (-r["mean"], r["disagreement"]))
    n = len(out)
    agree = {
        "judged": n,
        "exact_total_match": sum(1 for r in out if r["disagreement"] == 0) / max(1, n),
        "within_one": sum(1 for r in out if r["disagreement"] <= 1) / max(1, n),
        "mean_abs_total_diff": round(sum(r["disagreement"] for r in out) / max(1, n), 2),
        "flagged": sum(1 for r in out if r["flag"]),
        "self_judged": jud == gen,
        "judge_harness": jud,
    }
    json.dump({"agreement": agree, "items": out},
              open(os.path.join(a.root, "meta", "scores.json"), "w"), indent=1)

    lines = ["# Top ideas, blind-judged", "",
             "Two independent passes, shuffled differently, on anchored 1-5 scales",
             "(novelty, mechanism specificity, feasibility, pull). Total out of 20.",
             "Agreement: exact %d%%, within one point %d%%, mean absolute difference %.2f." % (
                 100 * agree["exact_total_match"], 100 * agree["within_one"],
                 agree["mean_abs_total_diff"]),
             "Items marked split differ by %d+ points between passes: a real disagreement, not a winner." % a.flag,
             "", "| # | idea | mean | pass a | pass b | split |", "| --- | --- | --- | --- | --- | --- |"]
    for i, r in enumerate(out[:60], 1):
        lines.append("| %d | **%s** | %.1f | %d | %d | %s |" % (
            i, r["title"].replace("|", "/"), r["mean"], r["total_a"], r["total_b"],
            "yes" if r["flag"] else ""))
    lines += ["", "## In full", ""]
    for i, r in enumerate(out[:40], 1):
        lines.append("%d. **%s** (%.1f/20)" % (i, r["title"], r["mean"]))
        lines.append("   " + " ".join(r["idea_text"].split()))
        lines.append("   _%s_" % r["pass_a"].get("verdict", ""))
        lines.append("")
    open(os.path.join(a.root, "TOP-IDEAS.md"), "w").write("\n".join(lines) + "\n")
    print("wrote TOP-IDEAS.md: %d ranked, %d flagged, agreement within one %.0f%%" % (
        len(out), agree["flagged"], 100 * agree["within_one"]))


def cli():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--n", type=int, default=150)
    p.add_argument("--batch", type=int, default=25)
    p.add_argument("--harness", default="")
    p.add_argument("--harness-gen", default="", help="the generating harness, for the self-judge guard")
    p.add_argument("--allow-self-judge", action="store_true")
    p.add_argument("--flag", type=int, default=2)
    asyncio.run(main(p.parse_args()))


if __name__ == "__main__":
    cli()
