#!/usr/bin/env python3
"""Says where the time of a test suite goes, and what changed between two runs. Python 3.8+, no packages.

times.py report PATH [PATH ...] [--top N]   PATH is a result file, or a folder that is searched for them
times.py compare BEFORE AFTER               each a file or a folder

Reads TRX (dotnet test) and JUnit XML (pytest, Vitest, Jest, cargo-nextest, GoogleTest, Maven, Gradle).
"""
import argparse
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict, namedtuple
from datetime import datetime

Case = namedtuple("Case", "group test name seconds outcome")
Run = namedtuple("Run", "path cases wall")

SETUP_FLOOR = 0.2  # seconds: below this, what every case of a class pays is not worth a look


def local(tag):
    return tag.rsplit("}", 1)[-1]


def number(text):
    try:
        return float((text or "0").replace(",", ""))
    except ValueError:
        return 0.0


def clock(text):
    """'00:01:02.5' in seconds."""
    total = 0.0
    for part in (text or "0").split(":"):
        total = total * 60 + number(part)
    return total


def moment(text):
    """A time of a TRX file. It has seven digits after the point, and Python reads six."""
    if not text:
        return None
    zone = ""
    for sign in ("+", "-"):
        at = text.rfind(sign)
        if at > 10:
            text, zone = text[:at], text[at:]
            break
    if text.endswith("Z"):
        text, zone = text[:-1], "+00:00"
    head, _, digits = text.partition(".")
    try:
        return datetime.fromisoformat(head + "." + (digits + "000000")[:6] + zone)
    except ValueError:
        return None


def method_of(name):
    """The test without the values of its row: 'Adds(a: 1)' and 'adds[1-2]' are rows of 'Adds' and 'adds'."""
    cut = min((i for i in (name.find("("), name.find("[")) if i > 0), default=len(name))
    return name[:cut].strip() or name


def read_trx(root, path):
    methods, cases, wall = {}, [], None
    for e in root.iter():
        if local(e.tag) == "UnitTest":
            for m in e:
                if local(m.tag) == "TestMethod":
                    methods[e.get("id")] = (m.get("className") or "?").split(",")[0]
        elif local(e.tag) == "Times":
            start, finish = moment(e.get("start")), moment(e.get("finish"))
            if start and finish:
                wall = (finish - start).total_seconds()
    for e in root.iter():
        if local(e.tag) != "UnitTestResult":
            continue
        group = methods.get(e.get("testId"), "?")
        name = e.get("testName") or "?"
        if name.startswith(group + "."):
            name = name[len(group) + 1:]
        outcome = {"Passed": "passed", "NotExecuted": "skipped"}.get(e.get("outcome"), "failed")
        cases.append(Case(group, method_of(name), name, clock(e.get("duration")), outcome))
    return Run(path, cases, wall)


def read_junit(root, path):
    cases = []
    for e in root.iter():
        if local(e.tag) != "testcase":
            continue
        kinds = {local(c.tag) for c in e}
        outcome = "failed" if kinds & {"failure", "error"} else "skipped" if "skipped" in kinds else "passed"
        name = e.get("name") or "?"
        # Jest and Vitest name a test with a sentence, where a bracket is part of the text.
        test = name if " " in name.split("(")[0].split("[")[0].strip() else method_of(name)
        cases.append(Case(e.get("classname") or e.get("file") or "?", test, name, number(e.get("time")), outcome))
    # pytest writes the time of the run on its only suite. The times of several suites may overlap, so they are not added up.
    timed = root if root.get("time") else root[0] if len(root) == 1 else root
    return Run(path, cases, number(timed.get("time")) or None)


def read(path):
    """The runs in a file or a folder. What is no test result in a folder is passed over."""
    if os.path.isdir(path):
        files = [os.path.join(d, f) for d, _, names in os.walk(path) for f in names if f.lower().endswith((".trx", ".xml"))]
    elif os.path.isfile(path):
        files = [path]
    else:
        sys.exit("No such file or folder: " + path)
    runs = []
    for f in sorted(files):
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError as error:
            print("Not read, damaged: %s (%s)" % (f, error), file=sys.stderr)
            continue
        kind = local(root.tag)
        if kind == "TestRun":
            runs.append(read_trx(root, f))
        elif kind in ("testsuites", "testsuite"):
            runs.append(read_junit(root, f))
    runs = [r for r in runs if r.cases]
    if not runs:
        sys.exit("No test results in " + path)
    return runs


def seconds(value):
    return "%dm%02ds" % divmod(round(value), 60) if value >= 100 else "%.1fs" % value


def short(group):
    return group if "/" in group or "\\" in group else group.rsplit(".", 1)[-1]


def report(paths, top):
    runs = [r for p in paths for r in read(p)]
    for run in runs:
        total = sum(c.seconds for c in run.cases)
        count = Counter(c.outcome for c in run.cases)
        line = "%s: %d cases, %d failed, %d skipped" % (os.path.basename(run.path), len(run.cases), count["failed"], count["skipped"])
        line += "; all cases together %s" % seconds(total)
        if run.wall:
            line += ", on the clock %s" % seconds(run.wall)
            if total > run.wall:
                line += ", so about %.1f at once" % (total / run.wall)
        print(line)

    cases = [c for r in runs for c in r.cases]
    total = sum(c.seconds for c in cases) or 1e-9
    ordered = sorted((c.seconds for c in cases), reverse=True)
    shares = []
    for part in (0.01, 0.05, 0.10):
        n = max(1, round(len(ordered) * part))
        shares.append("slowest %d%% (%d) = %d%%" % (part * 100, n, round(100 * sum(ordered[:n]) / total)))
    print("\nShare of the time: " + ", ".join(shares))
    fast = [s for s in ordered if s < 0.05]
    print("Under 0.05s: %d of %d cases, %s together. Removing those saves no time." % (len(fast), len(cases), seconds(sum(fast))))

    groups, tests = defaultdict(list), defaultdict(list)
    for c in cases:
        groups[c.group].append(c.seconds)
        tests[(c.group, c.test)].append(c.seconds)

    print("\nLongest classes or files. Where their cases run one after the other, no run is shorter than the first line:")
    for group, times in sorted(groups.items(), key=lambda g: -sum(g[1]))[:top]:
        print("  %8s %5d cases, slowest %-7s %s" % (seconds(sum(times)), len(times), seconds(max(times)), short(group)))

    print("\nSlowest tests, the rows of one together:")
    for (group, test), times in sorted(tests.items(), key=lambda t: -sum(t[1]))[:top]:
        print("  %8s %5d rows   %s.%s" % (seconds(sum(times)), len(times), short(group), test))

    floors = []
    for group, times in groups.items():
        floor = sorted(times)[len(times) // 10]
        if len(times) >= 5 and floor >= SETUP_FLOOR:
            floors.append((floor * len(times), floor, len(times), group))
    if floors:
        print("\nNearly every case takes at least this long, which looks like a setup or a wait they all pay:")
        for lost, floor, n, group in sorted(floors, reverse=True)[:top]:
            print("  %8s = %s x %d   %s" % (seconds(lost), seconds(floor), n, short(group)))


def pair_moves(gone, added):
    """Takes out of both what only changed its class: the same name, gone in one class and new in one other."""
    moved = Counter()
    places = defaultdict(lambda: ([], []))
    for side, counter in enumerate((gone, added)):
        for group, name in counter:
            places[name][side].append(group)
    for name, (a, b) in places.items():
        if len(a) == 1 and len(b) == 1 and gone[(a[0], name)] == added[(b[0], name)]:
            moved[(method_of(name), a[0], b[0])] += gone.pop((a[0], name))
            del added[(b[0], name)]
    return moved


def compare(before, after):
    sides = [[c for r in read(p) for c in r.cases] for p in (before, after)]
    walls = [[r.wall for r in read(p)] for p in (before, after)]
    old, new = (Counter((c.group, c.name) for c in side) for side in sides)
    gone, added = old - new, new - old
    moved = pair_moves(gone, added)
    print("Cases: %d -> %d (%d gone, %d new, %d moved)" % (
        len(sides[0]), len(sides[1]), sum(gone.values()), sum(added.values()), sum(moved.values())))
    print("All cases together: %s -> %s" % tuple(seconds(sum(c.seconds for c in side)) for side in sides))
    if all(w and None not in w for w in walls):
        print("On the clock: %s -> %s" % tuple(seconds(sum(w)) for w in walls))

    for title, side, counter in (("Gone", sides[0], gone), ("New", sides[1], added)):
        rows = Counter()
        left = Counter(counter)
        for c in side:
            if left[(c.group, c.name)] > 0:
                left[(c.group, c.name)] -= 1
                rows[(c.group, c.test)] += 1
        if rows:
            print("\n%s:" % title)
            for (group, test), n in sorted(rows.items()):
                print("  %s.%s%s" % (short(group), test, " (%d rows)" % n if n > 1 else ""))

    if moved:
        print("\nMoved, with the same name:")
        for (test, a, b), n in sorted(moved.items()):
            print("  %s: %s -> %s%s" % (test, short(a), short(b), " (%d rows)" % n if n > 1 else ""))

    was = {(c.group, c.name): c.outcome for c in sides[0]}
    turned = sorted({(c.group, c.name, was[(c.group, c.name)], c.outcome) for c in sides[1]
                     if was.get((c.group, c.name), c.outcome) != c.outcome})
    if turned:
        print("\nAnother result than before:")
        for group, name, a, b in turned:
            print("  %s -> %s  %s.%s" % (a, b, short(group), name))


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    r = commands.add_parser("report")
    r.add_argument("paths", nargs="+")
    r.add_argument("--top", type=int, default=15)
    c = commands.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    args = parser.parse_args()
    if args.command == "report":
        report(args.paths, args.top)
    else:
        compare(args.before, args.after)


if __name__ == "__main__":
    main()
