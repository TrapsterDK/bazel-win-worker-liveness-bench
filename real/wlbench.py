"""A/B of two Bazel binaries: do persistent workers survive from one build to the next on Windows?

Usage: python wlbench.py <rounds> <workspace> <results dir> <scratch root> <arm>=<bazel.exe>...

Every round, each arm (in alternating order) gets a fresh server and output base, then runs
  clean: a full build,
  incr1: a build after an API change in every layer-0 library,
  incr2: a build after another API change in every layer-0 library.
Per build it records the exit code, wall time, worker spawns (exec log) and the number of worker
processes started during the build (new worker log files in <output base>/bazel-workers).
"""

import glob
import json
import os
import subprocess
import sys
import time

rounds = int(sys.argv[1])
ws, res, root = (os.path.abspath(p) for p in sys.argv[2:5])
arms = dict(a.split("=", 1) for a in sys.argv[5:])
os.makedirs(res, exist_ok=True)

FLAGS = [
    "--color=no",
    "--curses=no",
    "--show_progress_rate_limit=30",
    "--repository_cache=" + os.path.join(root, "repo"),
    "--disk_cache=",
    "--noexecution_log_sort",
    "--symlink_prefix=/",
]


def bazel(arm, *args, log=None):
    cmd = [arms[arm], "--nohome_rc", "--nosystem_rc", "--output_user_root=" + os.path.join(root, "our-" + arm)]
    cmd += list(args)
    with open(log, "w") if log else open(os.devnull, "w") as out:
        return subprocess.run(cmd, cwd=ws, stdout=out, stderr=subprocess.STDOUT).returncode


def worker_logs(arm):
    return set(glob.glob(os.path.join(root, "our-" + arm, "*", "bazel-workers", "*worker-*.log")))


def worker_spawns(path):
    n = 0
    text = open(path, encoding="utf-8").read()
    dec = json.JSONDecoder()
    pos = 0
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            break
        s, pos = dec.raw_decode(text, pos)
        if s.get("runner", "").endswith("worker"):
            n += 1
    return n


layer0 = sorted(glob.glob(os.path.join(ws, "l0", "*", "src", "C0.java")))
originals = {p: open(p, encoding="utf-8").read() for p in layer0}


def restore():
    for p, text in originals.items():
        with open(p, "w", newline="\n", encoding="utf-8") as f:
            f.write(text)


def change_api(tag):
    for p, text in originals.items():
        i = text.rindex("}")
        with open(p, "w", newline="\n", encoding="utf-8") as f:
            f.write(text[:i] + "\n  public static int added%s() {\n    return 1;\n  }\n}\n" % tag)


for arm in arms:
    restore()
    print("warm-up", arm, bazel(arm, "build", *FLAGS, "//...", log=os.path.join(res, "warmup-%s.log" % arm)), flush=True)
    bazel(arm, "shutdown")

cols = ["round", "arm", "pos", "phase", "rc", "wall_s", "worker_spawns", "workers_started"]
out = open(os.path.join(res, "builds.tsv"), "w")
out.write("\t".join(cols) + "\n")
for r in range(rounds):
    order = list(arms) if r % 2 == 0 else list(reversed(list(arms)))
    for pos, arm in enumerate(order):
        restore()
        bazel(arm, "shutdown")
        if bazel(arm, "clean", "--expunge") != 0:
            sys.exit("clean --expunge failed for " + arm)
        for phase in ("clean", "incr1", "incr2"):
            if phase != "clean":
                change_api("%d_%s" % (r, phase))
            log = os.path.join(res, "%s-%s-%d.log" % (phase, arm, r))
            ex = os.path.join(res, "exec-%s-%s-%d.json" % (phase, arm, r))
            before = worker_logs(arm)
            t0 = time.time()
            rc = bazel(arm, "build", *FLAGS, "--execution_log_json_file=" + ex, "//...", log=log)
            wall = time.time() - t0
            started = len(worker_logs(arm) - before)
            n = worker_spawns(ex)
            os.remove(ex)
            row = [r, arm, pos, phase, rc, "%.2f" % wall, n, started]
            out.write("\t".join(map(str, row)) + "\n")
            out.flush()
            print("\t".join(map(str, row)), flush=True)
for arm in arms:
    bazel(arm, "shutdown")
restore()
