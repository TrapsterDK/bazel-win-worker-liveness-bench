"""Prints per-arm medians of every phase from the builds.tsv files under the given directory."""

import csv
import glob
import statistics
import sys

rows = []
for p in glob.glob(sys.argv[1] + "/**/builds.tsv", recursive=True):
    rows += list(csv.DictReader(open(p), delimiter="\t"))
print("| phase | arm | n | failed | wall_s median | worker spawns median | workers started median |")
print("|---|---|---|---|---|---|---|")
for phase in ("clean", "incr1", "incr2"):
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["phase"] == phase and r["arm"] == arm]
        if not rs:
            continue
        med = lambda k: statistics.median(float(r[k]) for r in rs)
        print("| %s | %s | %d | %d | %.2f | %.0f | %.1f |" % (
            phase, arm, len(rs), sum(r["rc"] != "0" for r in rs), med("wall_s"),
            med("worker_spawns"), med("workers_started")))
