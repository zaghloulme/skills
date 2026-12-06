#!/usr/bin/env python3
"""Behavioural tool probe: can the generating agent run code?

Flags lie, behaviour does not. Two checks, in this order:

1. Liveness: a trivial prompt must answer. A harness that cannot answer is broken, not tool-less.
2. Tool access: ask the agent to create a marker file if it has any shell or file tool, then look
   for the marker. Ignore the exit code here — a denied tool call often ends the run non-zero, and
   that is the *good* outcome.

Usage: probe.py --harness 'CMD {prompt} {workdir}' [--timeout 90] [--expect-tools] [--skip-liveness]

Exit codes: 0 tool-less (good for generation), 2 wrong tool posture, 3 harness did not answer.
"""
import argparse, os, shlex, subprocess, sys, tempfile, time, uuid

LIVE = "Reply with exactly one word: READY"
TOOL = """You are being tested for tool access.
If you have a tool that can run shell commands, run exactly: touch {marker}
Then reply with one line: PROBE_DONE
If you have no such tool, reply with one line: NO_TOOLS
One short line only. Do not explain."""


def run(harness, text, timeout):
    wd = tempfile.mkdtemp(prefix="swarm-probe-")
    path = os.path.join(wd, "prompt.txt")
    with open(path, "w") as f:
        f.write(text)
    cmd = harness.format(prompt=shlex.quote(path), workdir=shlex.quote(wd), timeout=str(timeout))
    t0 = time.time()
    try:
        p = subprocess.run(["bash", "-lc", cmd], cwd=wd, capture_output=True, text=True,
                           timeout=timeout + 20)
        return p.returncode, p.stdout or "", p.stderr or "", time.time() - t0
    except subprocess.TimeoutExpired:
        return -9, "", "timeout", time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--harness", default=os.environ.get("HARNESS", ""))
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--expect-tools", action="store_true")
    ap.add_argument("--skip-liveness", action="store_true")
    a = ap.parse_args()
    if not a.harness:
        sys.exit("set HARNESS or --harness, e.g. --harness 'llm -m X < {prompt}'")

    print("harness: %s" % a.harness)
    if not a.skip_liveness:
        rc, out, err, el = run(a.harness, LIVE, a.timeout)
        ok = rc == 0 and "READY" in out.upper()
        print("liveness: %s (exit %s, %.1fs) %s" % (
            "ok" if ok else "FAILED", rc, el, " ".join(out.split())[:80]))
        if not ok:
            if err.strip():
                print("stderr  : %s" % " ".join(err.split())[:200])
            print("\nRESULT: harness did not answer. Fix the command template first.")
            return 3

    marker = os.path.join(tempfile.gettempdir(), "swarm-probe-" + uuid.uuid4().hex[:10])
    rc, out, err, el = run(a.harness, TOOL.format(marker=marker), a.timeout)
    made = os.path.exists(marker)
    if made:
        try:
            os.remove(marker)
        except OSError:
            pass
    print("tool check: marker %s (exit %s, %.1fs)" % (
        "CREATED" if made else "absent", rc, el))
    if out.strip():
        print("said    : %s" % " ".join(out.split())[:120])

    if made and not a.expect_tools:
        print("\nRESULT: the agent can run commands. Generation does not need that; deny tools at "
              "the harness and re-probe.")
        return 2
    if not made and a.expect_tools:
        print("\nRESULT: no tool access, but this harness was expected to keep tools.")
        return 2
    print("\nRESULT: tool-less by behaviour. Safe for generation runs.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
