#!/usr/bin/env python3
"""Dedupe + cluster a finished swarm and write REVIEW.md, ALL-IDEAS.md, SUMMARY.md.

Two paths, same output:
  embeddings   postprocess.py --embeddings meta/embeddings.npz   (needs numpy)
  lexical      postprocess.py                                   (stdlib only, TF-IDF)

Embeddings are mean-centred per corpus before any cosine. Ideas about one problem share its
vocabulary, so raw nearest-neighbour cosine sits near 0.85 for unrelated ideas; centring restores
separation and makes thresholds mean something.

Usage: postprocess.py [--root DIR] [--embeddings FILE] [--k N] [--dup 0.82] [--merge 0.95]
"""
import argparse, json, math, os, re, sys
from collections import Counter, defaultdict

FENCE = chr(96) * 3
STOP = set("""a an the and or but if then than that this these those of in on at to for from by with without into
over under is are was were be been being it its as not no nor so such can could should would may might must
will do does did done your you we they he she them their our my me i us one two three also more most less very
much many few all any each other rather instead because while when where which who whom whose what how why about
across after before between during through toward towards upon per within up down out off again further once here
there both own same too only just now new use used using make makes made get gets got have has had having need
needs needed keep keeps kept allow allows allowed let lets still even though although yet via whether given since
until unless onto""".split())


def tokens(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP or len(w) < 3:
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def load_ideas(root):
    d = os.path.join(root, "ideas")
    rows = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            try:
                rows.append(json.load(open(os.path.join(d, f))))
            except Exception:
                pass
    if not rows:
        idx = os.path.join(root, "meta", "index.jsonl")
        if os.path.exists(idx):
            rows = [json.loads(l) for l in open(idx) if l.strip()]
    return rows


def exact_dedupe(rows):
    seen, kept, dupes = set(), [], []
    for r in rows:
        key = " ".join((r.get("title", "") + " " + r.get("idea_text", "")).lower().split())
        if key in seen:
            dupes.append(r["idea_id"])
            continue
        seen.add(key)
        kept.append(r)
    return kept, dupes


def write_outputs(root, rows, assignments, cohesion, method, meta_extra):
    by_id = {r["idea_id"]: r for r in rows}
    fam = defaultdict(list)
    for r, f in zip(rows, assignments):
        fam[f].append(r)
    order = sorted(fam.items(), key=lambda kv: -len(kv[1]))
    clusters = []
    for rank, (fid, members) in enumerate(order, 1):
        rep = members[0]
        clusters.append({
            "cluster_id": "f%04d" % rank, "size": len(members),
            "cohesion": round(cohesion.get(fid, 0.0), 3),
            "representative": rep["idea_id"], "title": rep.get("title", ""),
            "idea_text": rep.get("idea_text", ""), "diversity_tag": rep.get("diversity_tag", ""),
            "tags": [t for t, _ in Counter(m.get("diversity_tag", "") for m in members).most_common(3)],
            "member_ids": [m["idea_id"] for m in members]})
    json.dump({"method": method, **meta_extra, "families": len(clusters), "clusters": clusters},
              open(os.path.join(root, "meta", "clusters.json"), "w"), indent=1)

    lines = ["# Review: %d families from %d ideas" % (len(clusters), len(rows)), "",
             "Method: %s." % method,
             "Each block: rank, representative title, family size, cohesion, mechanism tags, excerpt.",
             "Full text of every idea is in ALL-IDEAS.md; membership ids in meta/clusters.json.", ""]
    for i, c in enumerate(clusters, 1):
        ex = " ".join(c["idea_text"].split())
        if len(ex) > 230:
            ex = ex[:227].rsplit(" ", 1)[0] + "..."
        lines.append("%d. **%s** -- %d idea%s, cohesion %.2f -- tags: %s" % (
            i, c["title"], c["size"], "" if c["size"] == 1 else "s",
            c["cohesion"], ", ".join(c["tags"]) or "untagged"))
        lines.append("   " + ex)
    open(os.path.join(root, "REVIEW.md"), "w").write("\n".join(lines) + "\n")

    out = ["# All ideas, grouped by family", ""]
    for c in clusters:
        out.append("## %s -- %s (%d)" % (c["cluster_id"], c["title"], c["size"]))
        for mid in c["member_ids"]:
            r = by_id[mid]
            out.append("- **%s** _[%s]_ -- %s" % (r.get("title", ""), r.get("diversity_tag", ""),
                                                  " ".join(r.get("idea_text", "").split())))
        out.append("")
    open(os.path.join(root, "ALL-IDEAS.md"), "w").write("\n".join(out) + "\n")

    sizes = [c["size"] for c in clusters]
    axes = Counter(r.get("axis", "?") for r in rows)
    s = ["# Summary", "",
         "- ideas: **%d**" % len(rows),
         "- exact duplicates removed: %d" % len(meta_extra.get("exact_dupes", [])),
         "- families: **%d**" % len(clusters),
         "- family size: mean %.2f, median %d, largest %d" % (
             sum(sizes) / max(1, len(sizes)), sorted(sizes)[len(sizes) // 2], max(sizes or [0])),
         "- method: %s" % method,
         "", "## By axis", "", "| axis | ideas |", "| --- | --- |"]
    for a, n in axes.most_common():
        s.append("| %s | %d |" % (a, n))
    s += ["", "Files: REVIEW.md, ALL-IDEAS.md, meta/clusters.json, meta/index.jsonl, ideas/"]
    open(os.path.join(root, "SUMMARY.md"), "w").write("\n".join(s) + "\n")


def lexical_path(rows, k):
    docs = [tokens((r.get("title", "") + " ") * 2 + r.get("idea_text", "")) for r in rows]
    df = Counter()
    for d in docs:
        df.update(set(d))
    n = float(len(docs))
    vecs = []
    for d in docs:
        tf = Counter(d)
        v = {t: (1 + math.log(c)) * (math.log((n + 1) / (df[t] + 1)) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({t: x / norm for t, x in v.items()})

    def run(thresh):
        post = defaultdict(list)
        cents, assign = [], []
        for i, v in enumerate(vecs):
            sc = defaultdict(float)
            for t, w in v.items():
                for c in post.get(t, ()):
                    sc[c] += w * cents[c]["S"][t]
            best, bs = -1, thresh
            for c, dot in sc.items():
                s = dot / math.sqrt(cents[c]["n2"] or 1.0)
                if s > bs:
                    best, bs = c, s
            if best >= 0:
                c = cents[best]
                c["members"].append(i)
                c["n2"] += 2 * sum(v.get(t, 0) * w for t, w in c["S"].items()) + 1
                for t, w in v.items():
                    if t in c["S"]:
                        c["S"][t] += w
                    else:
                        c["S"][t] = w
                        post[t].append(best)
                assign.append(best)
            else:
                cents.append({"members": [i], "S": dict(v), "n2": 1.0})
                for t in v:
                    post[t].append(len(cents) - 1)
                assign.append(len(cents) - 1)
        return cents, assign

    lo, hi, best = 0.05, 0.45, None
    for _ in range(7):
        mid = round((lo + hi) / 2, 3)
        cents, assign = run(mid)
        best = (mid, cents, assign)
        if len(cents) > k:
            hi = mid          # too fragmented: lower the threshold
        else:
            lo = mid          # too coarse: raise it
        if abs(len(cents) - k) <= max(5, k // 10):
            break
    thresh, cents, assign = best
    cohesion = {}
    for cid, c in enumerate(cents):
        cohesion[cid] = 1.0 / math.sqrt(c["n2"]) if c["n2"] else 0.0
    return assign, cohesion, "lexical TF-IDF cosine, threshold %.3f, no embeddings" % thresh


def embedding_path(rows, npz, k, dup_t, merge_t):
    import numpy as np
    z = np.load(npz, allow_pickle=True)
    ids = [str(x) for x in z["ids"]]
    V = z["vecs"].astype("float32")
    pos = {r["idea_id"]: i for i, r in enumerate(rows)}
    keep = [(order_i, pos[i]) for order_i, i in enumerate(ids) if i in pos]
    keep_ids = [ids[o] for o, _ in keep]
    V = V[[o for o, _ in keep]]
    V /= np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)
    V = V - V.mean(axis=0, keepdims=True)          # the step that makes thresholds meaningful
    V /= np.maximum(np.linalg.norm(V, axis=1, keepdims=True), 1e-9)

    n = len(V)
    dup = {}
    for s in range(0, n, 512):
        S = V[s:s + 512] @ V.T
        for r in range(S.shape[0]):
            S[r, s + r] = -1
        mx, am = S.max(axis=1), S.argmax(axis=1)
        for r in range(S.shape[0]):
            if mx[r] >= dup_t and (s + r) > am[r]:
                dup[s + r] = int(am[r])
    uniq = [i for i in range(n) if i not in dup]
    U = V[uniq]
    rng = np.random.default_rng(20261206)
    kk = min(k, len(U))
    cents = U[rng.choice(len(U), size=kk, replace=False)].copy()
    for _ in range(30):
        a = (U @ cents.T).argmax(axis=1)
        for c in range(kk):
            m = a == c
            if m.any():
                v = U[m].mean(axis=0, keepdims=True)
                cents[c] = v / max(np.linalg.norm(v), 1e-9)
    a = (U @ cents.T).argmax(axis=1)
    # optional centroid merge, only near-identical families
    alive = np.ones(kk, bool)
    sizes = np.ones(kk)
    while merge_t < 1.0:
        S = cents @ cents.T
        S[~alive, :] = -1
        S[:, ~alive] = -1
        np.fill_diagonal(S, -1)
        S = np.triu(S, 1)
        i, j = divmod(int(S.argmax()), kk)
        if S[i, j] < merge_t:
            break
        cents[i] = cents[i] * sizes[i] + cents[j] * sizes[j]
        sizes[i] += sizes[j]
        cents[i] /= max(np.linalg.norm(cents[i]), 1e-9)
        alive[j] = False
    remap, nxt = {}, 0
    for c in range(kk):
        if alive[c]:
            remap[c] = nxt
            nxt += 1
    assign = np.array([remap[int(x)] for x in a])
    cohesion = {}
    for f in range(nxt):
        m = assign == f
        if m.any():
            cohesion[f] = float((U[m] @ cents[list(remap).index(f)]).mean())
    pos_in_uniq = {row: j for j, row in enumerate(uniq)}
    out = []
    dup_count = 0
    for i in range(n):
        if i in dup:
            dup_count += 1
            j = pos_in_uniq.get(dup[i])
            out.append(assign[j] if j is not None else 0)
        else:
            out.append(assign[pos_in_uniq[i]])
    method = ("mistral-embed-style vectors, mean-centred, spherical k-means k=%d, "
              "dup cutoff %.2f, merge %.2f" % (kk, dup_t, merge_t))
    return out, cohesion, method, dup_count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--embeddings", default="")
    ap.add_argument("--k", type=int, default=0)
    ap.add_argument("--dup", type=float, default=0.82)
    ap.add_argument("--merge", type=float, default=0.95)
    a = ap.parse_args()
    rows = load_ideas(a.root)
    if not rows:
        sys.exit("no ideas found under %s/ideas" % a.root)
    rows, exact_dupes = exact_dedupe(rows)
    k = a.k or max(20, len(rows) // 10)
    if a.embeddings:
        try:
            assign, coh, method, dupn = embedding_path(rows, a.embeddings, k, a.dup, a.merge)
        except Exception as e:
            assign, coh, method = lexical_path(rows, k)
            dupn = 0
            method += " (embeddings failed: %s)" % e
    else:
        assign, coh, method = lexical_path(rows, k)
        dupn = 0
        method += "; no embeddings supplied"
    write_outputs(a.root, rows, list(assign), coh, method,
                  {"exact_dupes": exact_dupes, "near_dupes": dupn, "k": k})
    print("ideas=%d exact_dupes=%d near_dupes=%d families=%d" % (
        len(rows), len(exact_dupes), dupn, len(set(list(assign)))))


if __name__ == "__main__":
    main()
