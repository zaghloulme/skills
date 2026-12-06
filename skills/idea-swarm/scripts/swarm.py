#!/usr/bin/env python3
"""Harness-agnostic idea-swarm orchestrator with AIMD concurrency.

HARNESS must be a shell command template with {prompt}, {workdir} and optionally {timeout}:
    vibe --prompt-file {prompt} --enabled-tools __none__ --model <m> --workdir {workdir}
    llm -m <m> < {prompt}
    ollama run <m> < {prompt}

Design notes
- One writer (this process). Agents print; we validate and write.
- ideas/<idea_id>.json is the source of truth; meta/index.jsonl is derived (--reindex).
- Writes are atomic and idempotent, so a crash mid-job cannot double-count.
- Concurrency adapts on outcomes only: failure rate and latency, no provider APIs.
"""
import argparse, asyncio, json, os, re, shlex, sys, time
from collections import deque

FENCE = chr(96) * 3
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    from title_lint import lint_title
except Exception:
    lint_title = None


def now():
    return time.strftime("%H:%M:%S")


class Gate:
    """AIMD concurrency limiter driven by outcome and latency windows."""

    def __init__(self, start, lo, hi, window=20, cooldown=20.0, log=print):
        self.limit = start
        self.lo, self.hi = lo, hi
        self.window = window
        self.cooldown = cooldown
        self.log = log
        self.active = 0
        self.samples = deque(maxlen=window)
        self.baseline = None
        self.last_change = 0.0
        self.changes = []
        self._cond = asyncio.Condition()

    async def acquire(self):
        async with self._cond:
            while self.active >= self.limit:
                await self._cond.wait()
            self.active += 1

    async def release(self, ok=None, elapsed=0.0):
        async with self._cond:
            self.active -= 1
            self._cond.notify_all()
        if ok is not None:
            self.observe(ok, elapsed)

    def observe(self, ok, elapsed):
        """Record one attempt outcome. Retries must be visible to the controller."""
        self.samples.append((bool(ok), float(elapsed)))
        if len(self.samples) >= self.window:
            batch = list(self.samples)
            self.samples.clear()
            self._adjust(batch)

    def _adjust(self, batch):
        n = len(batch)
        fails = sum(1 for ok, _ in batch if not ok)
        fail_rate = fails / n
        lat = sorted(e for _, e in batch)
        p50 = lat[n // 2]
        p90 = lat[min(n - 1, int(0.9 * n))]
        if self.baseline is None:
            self.baseline = max(p50, 0.05)
        grow_ok = fail_rate <= 0.02 and p90 <= 1.5 * self.baseline
        back_off = fail_rate >= 0.10 or p90 > 2.5 * self.baseline
        if time.time() - self.last_change < self.cooldown:
            return
        if back_off:
            new = max(self.lo, int(self.limit * 0.6))
            why = "fail=%.0f%% p90=%.1fs base=%.1fs" % (100 * fail_rate, p90, self.baseline)
        elif grow_ok:
            new = min(self.hi, self.limit + 2)
            why = "fail=%.0f%% p90=%.1fs base=%.1fs" % (100 * fail_rate, p90, self.baseline)
        else:
            return
        if new == self.limit:
            return
        self.changes.append({"t": now(), "from": self.limit, "to": new, "why": why,
                             "fail_rate": round(fail_rate, 3), "p90": round(p90, 3)})
        self.log("conc %d -> %d (%s)" % (self.limit, new, why))
        self.limit = new
        self.last_change = time.time()


def parse_lines(text):
    objs = []
    s = text.strip()
    if s.startswith("["):
        try:
            data = json.loads(s)
            if isinstance(data, list):
                objs = [o for o in data if isinstance(o, dict)]
        except Exception:
            objs = []
    if not objs:
        for line in text.splitlines():
            line = line.strip().strip(",")
            if not line or line.startswith(FENCE):
                continue
            cand = line
            if not cand.startswith("{"):
                m = re.search(r"\{.*\}", cand)
                if not m:
                    continue
                cand = m.group(0)
            try:
                o = json.loads(cand)
            except Exception:
                continue
            if isinstance(o, dict):
                objs.append(o)
    return objs


def validate(objs, n_expected):
    good, bad, seen = [], [], set()
    for o in objs:
        title = str(o.get("title", "")).strip()
        text = str(o.get("idea_text", "") or o.get("text", "") or o.get("description", "")).strip()
        words = len(text.split())
        reasons = []
        if len(title) < 8:
            reasons.append("title-short")
        if words < 8 or words > 140:
            reasons.append("text-length")
        if title and lint_title is not None:
            reasons.extend(lint_title(title))
        if reasons and "title-short" not in reasons and "text-length" not in reasons:
            # a lint-only failure still yields a usable idea; record it
            o = dict(o)
            o["_title_lint"] = reasons
            reasons = []
        key = re.sub(r"[^a-z0-9]+", "-", title.lower())[:48]
        if key in seen:
            bad.append({"reason": "duplicate-in-batch", "title": title})
            continue
        seen.add(key)
        if reasons:
            bad.append({"reason": ",".join(reasons), "title": title})
            continue
        good.append({"title": title[:120],
                     "slug": str(o.get("slug", "")).strip()[:60],
                     "idea_text": text,
                     "diversity_tag": str(o.get("diversity_tag", "") or o.get("tag", "")).strip()[:60],
                     "title_lint": o.get("_title_lint", [])})
    return good, bad


class Runner:
    def __init__(self, a):
        self.a = a
        self.root = os.path.abspath(a.root)
        self.dirs = {k: os.path.join(self.root, v) for k, v in
                     (("jobs", a.jobs), ("prompts", a.prompts), ("ideas", a.ideas),
                      ("logs", a.logs), ("meta", a.meta))}
        for k in ("prompts", "ideas", "logs", "meta"):
            os.makedirs(self.dirs[k], exist_ok=True)
        os.makedirs(os.path.join(self.dirs["logs"], "out"), exist_ok=True)
        os.makedirs(os.path.join(self.dirs["logs"], "rejects"), exist_ok=True)
        self.stats = {"ok": 0, "fail": 0, "skip": 0, "ideas": 0, "start": time.time()}
        self.write_lock = asyncio.Lock()

    def log(self, msg):
        line = now() + " " + msg
        print(line, flush=True)
        with open(os.path.join(self.dirs["logs"], "runner.log"), "a") as f:
            f.write(line + "\n")

    def job_done(self, jid):
        return os.path.exists(os.path.join(self.dirs["logs"], "out", jid + ".done")) and not self.a.force

    async def attempt(self, job, i):
        jid = job["job_id"]
        prompt = os.path.join(self.dirs["prompts"], jid + ".txt")
        wd = os.path.join(self.root, self.a.workdir, jid)
        os.makedirs(wd, exist_ok=True)
        cmd = self.a.harness.format(prompt=shlex.quote(prompt), workdir=shlex.quote(wd),
                                    timeout=str(self.a.timeout))
        t0 = time.time()
        proc = await asyncio.create_subprocess_exec(
            "bash", "-lc", cmd, cwd=wd, stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=self.a.timeout + 15)
        except asyncio.TimeoutError:
            proc.kill()
            try:
                await asyncio.wait_for(proc.wait(), 10)
            except Exception:
                pass
            out, err = b"", b"timeout"
        elapsed = time.time() - t0
        op = os.path.join(self.dirs["logs"], "out", "%s.a%d.out" % (jid, i))
        ep = os.path.join(self.dirs["logs"], "out", "%s.a%d.err" % (jid, i))
        open(op, "wb").write(out)
        open(ep, "wb").write(err)
        return out.decode("utf-8", "replace"), err.decode("utf-8", "replace"), proc.returncode, elapsed

    async def run_job(self, job, gate):
        jid = job["job_id"]
        err = "unknown"
        for i in range(self.a.retries + 1):
            try:
                text, stderr, rc, elapsed = await self.attempt(job, i)
            except Exception as e:
                text, stderr, rc, elapsed = "", repr(e), -1, 0.0
            good, bad = ([], [])
            if text.strip() and (rc == 0 or not self.a.strict_exit):
                good, bad = validate(parse_lines(text), job.get("n", 20))
            gate.observe(bool(good), elapsed)
            if good:
                await self.write_ideas(job, good, bad, i, elapsed)
                await gate.release()
                return
            err = "rc=%s empty=%s rejected=%d" % (rc, not text.strip(), len(bad))
            await asyncio.sleep(2 + 3 * i)
        await gate.release()
        self.stats["fail"] += 1
        self.log("FAIL %s (%s)" % (jid, err))
        with open(os.path.join(self.dirs["logs"], "failures.jsonl"), "a") as f:
            f.write(json.dumps({"job_id": jid, "error": err,
                                "rerun": "rerun this job after fixing the harness"}) + "\n")

    async def write_ideas(self, job, good, bad, attempt, elapsed):
        jid = job["job_id"]
        async with self.write_lock:
            for k, g in enumerate(good, 1):
                idea_id = "%s-%02d" % (jid, k)
                rec = {"idea_id": idea_id, "job_id": jid, "title": g["title"], "slug": g["slug"],
                       "idea_text": g["idea_text"], "diversity_tag": g["diversity_tag"],
                       "title_lint": g["title_lint"], "axis": job.get("axis"),
                       "axis_value": job.get("axis_value"), "constraint": job.get("constraint"),
                       "persona": job.get("persona"),
                       "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                path = os.path.join(self.dirs["ideas"], idea_id + ".json")
                tmp = path + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(rec, f, indent=1)
                os.replace(tmp, path)
            if bad:
                with open(os.path.join(self.dirs["logs"], "rejects", jid + ".jsonl"), "a") as f:
                    for b in bad:
                        f.write(json.dumps(b) + "\n")
            marker = os.path.join(self.dirs["logs"], "out", jid + ".done")
            with open(marker + ".tmp", "w") as f:
                json.dump({"job_id": jid, "accepted": len(good), "rejected": len(bad),
                           "attempt": attempt + 1, "elapsed": round(elapsed, 1)}, f)
            os.replace(marker + ".tmp", marker)
            with open(os.path.join(self.dirs["meta"], "done.jsonl"), "a") as f:
                f.write(json.dumps({"job_id": jid, "accepted": len(good), "rejected": len(bad),
                                    "attempt": attempt + 1, "elapsed": round(elapsed, 1)}) + "\n")
            self.stats["ok"] += 1
            self.stats["ideas"] += len(good)
        self.log("ok   %s n=%d (attempt %d, %.0fs)" % (jid, len(good), attempt + 1, elapsed))

    async def main(self):
        jobs = [json.loads(l) for l in open(os.path.join(self.dirs["jobs"])) if l.strip()]
        if self.a.limit:
            jobs = jobs[: self.a.limit]
        pending = [j for j in jobs if not self.job_done(j["job_id"])]
        self.stats["skip"] = len(jobs) - len(pending)
        self.log("start: %d jobs, %d pending, conc %d->%d max %d, harness=%s" % (
            len(jobs), len(pending), self.a.conc_start, self.a.conc_max, self.a.conc_max,
            self.a.harness.split()[0]))
        gate = Gate(self.a.conc_start, self.a.conc_min, self.a.conc_max, window=self.a.window, log=self.log)
        queue = asyncio.Queue()
        for j in pending:
            queue.put_nowait(j)
        stop = {"v": False}

        async def worker():
            while not stop["v"]:
                try:
                    job = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                if time.time() - self.stats["start"] > self.a.budget:
                    stop["v"] = True
                    return
                await gate.acquire()
                await self.run_job(job, gate)

        await asyncio.gather(*[worker() for _ in range(min(self.a.conc_max, max(1, len(pending))))])
        wall = time.time() - self.stats["start"]
        self.log("done: ok=%d fail=%d skipped=%d ideas=%d wall=%.0fs final_conc=%d changes=%d" % (
            self.stats["ok"], self.stats["fail"], self.stats["skip"], self.stats["ideas"],
            wall, gate.limit, len(gate.changes)))
        json.dump({"changes": gate.changes, "final_limit": gate.limit,
                   "stats": {k: v for k, v in self.stats.items() if k != "start"},
                   "wall": round(wall, 1)},
                  open(os.path.join(self.dirs["meta"], "concurrency.json"), "w"), indent=1)
        if self.a.reindex:
            n = reindex(self.root, self.a)
            self.log("reindexed %d ideas" % n)


def reindex(root, a):
    ideas_dir = os.path.join(root, a.ideas)
    rows = []
    for f in sorted(os.listdir(ideas_dir)):
        if f.endswith(".json"):
            try:
                rows.append(json.load(open(os.path.join(ideas_dir, f))))
            except Exception:
                pass
    with open(os.path.join(root, a.meta, "index.jsonl"), "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    return len(rows)


def cli():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--window", type=int, default=int(os.environ.get("CONC_WINDOW", "20")))
    p.add_argument("--meta", default="meta")
    p.add_argument("--jobs", default="meta/jobs.jsonl")
    p.add_argument("--prompts", default="meta/prompts")
    p.add_argument("--ideas", default="ideas")
    p.add_argument("--logs", default="logs")
    p.add_argument("--workdir", default="scratch")
    p.add_argument("--harness", default=os.environ.get("HARNESS", ""))
    p.add_argument("--conc-start", type=int, default=int(os.environ.get("CONC_START", "4")))
    p.add_argument("--conc-min", type=int, default=int(os.environ.get("CONC_MIN", "2")))
    p.add_argument("--conc-max", type=int, default=int(os.environ.get("CONC_MAX", "24")))
    p.add_argument("--timeout", type=int, default=int(os.environ.get("JOB_TIMEOUT", "300")))
    p.add_argument("--retries", type=int, default=2)
    p.add_argument("--budget", type=int, default=int(os.environ.get("BUDGET", "10800")))
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--force", action="store_true")
    p.add_argument("--strict-exit", action="store_true")
    p.add_argument("--reindex", action="store_true")
    p.add_argument("--reindex-only", action="store_true")
    a = p.parse_args()
    if a.reindex_only:
        print("reindexed", reindex(a.root, a))
        return
    if not a.harness:
        sys.exit("set HARNESS or --harness, e.g. --harness 'llm -m X < {prompt}'")
    asyncio.run(Runner(a).main())


if __name__ == "__main__":
    cli()
