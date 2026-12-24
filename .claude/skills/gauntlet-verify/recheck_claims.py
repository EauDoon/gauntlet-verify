"""List changed claims and every conclusion that depends on them for re-verification."""

import argparse
import heapq
import json
from collections import deque
from pathlib import Path


def claim_map(pairs):
    claims = {}
    for name, dependencies in pairs:
        if not name.strip() or name in claims:
            raise ValueError("use a distinct nonblank ID for each claim")
        claims[name] = dependencies
    return claims


def schedule(claims, dependents, affected, workers=None, *, priority=None):
    remaining = {name: sum(dep in affected for dep in claims[name]) for name in affected}
    ready = deque() if priority is None else []
    order = 0

    def enqueue(name):
        nonlocal order
        if priority is None:
            ready.append(name)
        else:
            heapq.heappush(ready, (-priority[name], order, name))
            order += 1

    for name, count in remaining.items():
        if count == 0:
            enqueue(name)
    stages = []
    while ready:
        # Reserve the entire stage before unlocking work for the next one.
        size = len(ready) if workers is None else min(workers, len(ready))
        if priority is None:
            stages.append([ready.popleft() for _ in range(size)])
        else:
            stages.append([heapq.heappop(ready)[2] for _ in range(size)])
        for source in stages[-1]:
            for name in dependents[source]:
                if name not in remaining:
                    continue  # This dependent is deferred outside the selected targets.
                remaining[name] -= 1
                if not remaining[name]:
                    enqueue(name)
    blocked = [name for name, count in remaining.items() if count]
    return stages, blocked


def shorter_schedule(claims, dependents, affected, workers, stages):
    # Work backwards through the FIFO plan, ignoring deferred and blocked work.
    # A longest remaining chain gives a lower bound on the number of stages.
    depth = {}
    for stage in reversed(stages):
        for name in stage:
            depth[name] = 1 + max((depth.get(child, 0) for child in dependents[name]), default=0)
    if len(stages) <= max(depth.values(), default=0) or len(stages) <= (len(depth) + workers - 1) // workers:
        return stages
    candidate, _ = schedule(claims, dependents, affected, workers, priority=depth)
    return candidate if len(candidate) < len(stages) else stages


def timeline(claims, dependents, stages, workers, minutes, *, duration_first=False):
    """Start a ready check when a verifier is free. Break ties by stage order."""
    if (not isinstance(minutes, dict) or minutes.keys() != claims.keys()
            or any(type(n) is not int or n <= 0 for n in minutes.values())):
        raise ValueError("supply positive whole minutes for every claim ID")
    order = {name: rank for rank, name in enumerate(n for stage in stages for n in stage)}
    if duration_first:
        # Stages give a topological order for runnable work only. Prefer
        # the longest remaining path in minutes, preserving ties.
        remaining = {}
        for name in reversed(order):
            remaining[name] = minutes[name] + max(
                (remaining[child] for child in dependents[name] if child in order), default=0)
        ranked = sorted(order, key=remaining.get, reverse=True)
        order = {name: rank for rank, name in enumerate(ranked)}
    pending = {name: sum(source in order for source in claims[name]) for name in order}
    ready = [(order[name], name) for name in order if not pending[name]]
    heapq.heapify(ready)
    active, checks = [], []
    now = 0
    while ready or active:
        while ready and len(active) < workers:
            rank, name = heapq.heappop(ready)
            finish = now + minutes[name]
            checks.append({"claim": name, "start": now, "finish": finish})
            heapq.heappush(active, (finish, rank, name))
        now = active[0][0]
        # Release all simultaneous completions before filling the next slots.
        while active and active[0][0] == now:
            _, _, source = heapq.heappop(active)
            for child in dependents[source]:
                if child in pending:
                    pending[child] -= 1
                    if not pending[child]:
                        heapq.heappush(ready, (order[child], child))
    return checks


def deadline_evidence(claims, timeline, deadline, workers):
    """Separate dependency delay from a limit on the number of verifiers."""
    earliest, parent = {}, {}
    total = 0
    for row in timeline:
        name = row["claim"]
        duration = row["finish"] - row["start"]
        total += duration
        prior = max((dep for dep in claims[name] if dep in earliest), key=earliest.get, default=None)
        parent[name] = prior
        earliest[name] = earliest.get(prior, 0) + duration
    tip = max(earliest, key=earliest.get, default=None)
    bound = earliest.get(tip, 0)
    chain = []
    while tip is not None:
        chain.append(tip)
        tip = parent[tip]
    # Even an optimal assignment needs enough worker-minutes and must
    # finish the longest chain. Passing both bounds does not prove fit.
    return {"criticalPath": chain[::-1], "criticalMinutes": bound,
            "unavoidableDelayMinutes": max(0, bound - deadline),
            "workMinutes": total, "minimumWorkersByVolume": (total + deadline - 1) // deadline,
            "capacityShortfallMinutes": max(0, total - workers * deadline)}


def diagnose(claims, dependents, blocked):
    # Find strongly connected components in the unscheduled subgraph. Use
    # explicit stacks so a long chain after a cycle needs no recursion.
    unseen = set(blocked)
    finished = []
    for root in blocked:
        if root not in unseen:
            continue
        unseen.remove(root)
        stack = [(root, iter(claims[root]))]
        while stack:
            name, inputs = stack[-1]
            source = next(inputs, None)
            if source is None:
                finished.append(name)
                stack.pop()
            elif source in unseen:
                unseen.remove(source)
                stack.append((source, iter(claims[source])))

    unseen = set(blocked)
    cycles = []
    waiting = []
    for root in reversed(finished):
        if root not in unseen:
            continue
        unseen.remove(root)
        group = [root]
        for source in group:
            for name in dependents[source]:
                if name in unseen:
                    unseen.remove(name)
                    group.append(name)
        if len(group) > 1 or root in claims[root]:
            cycles.append(sorted(group))
        else:
            waiting.append(root)
    return {"cycles": sorted(cycles), "waiting": sorted(waiting)}


def index_claims(claims):
    if not isinstance(claims, dict) or not claims:
        raise ValueError("supply a JSON object mapping claim IDs to lists of dependencies")
    dependents = {name: [] for name in claims}
    for name, dependencies in claims.items():
        if not isinstance(dependencies, list):
            raise ValueError(f"{name}: list the claim IDs this claim uses")
        for source in dependencies:
            if not isinstance(source, str) or source not in claims:
                raise ValueError(f"{name}: each dependency needs its own entry in the claim map")
            dependents[source].append(name)

    return dependents


def explain_target(claims, affected, target, cycle_for):
    """Find a shortest path from each correction and each blocking cycle."""
    if target not in affected:
        return [], []
    # Walk toward the inputs once, including past claims that changed themselves.
    toward = {target: None}
    pending = deque([target])
    paths = []
    blockers = {}
    while pending:
        name = pending.popleft()
        cycle = cycle_for.get(name)
        # Breadth-first traversal visits the nearest member of each cycle first.
        first_in_cycle = cycle is not None and cycle not in blockers
        if affected[name] is None or first_in_cycle:
            path = [name]
            while toward[path[-1]] is not None:
                path.append(toward[path[-1]])
            if affected[name] is None:
                paths.append(path)
            if first_in_cycle:
                blockers[cycle] = path
        for source in claims[name]:
            if source in affected and source not in toward:
                toward[source] = name
                pending.append(source)
    return paths, [blockers[index] for index in sorted(blockers)]


def plan(claims, changed, *, stages=False, previous=None, diagnostic=False, targets=(), workers=None,
         explain=False, critical_first=False, compare_text=None, minutes=None, duration_first=False,
         scoped_minutes=False):
    if duration_first and minutes is None:
        raise ValueError("use --duration-first with --minutes")
    if minutes is not None and workers is None:
        raise ValueError("use --minutes with --workers")
    if critical_first and workers is None:
        raise ValueError("use --critical-first with --workers")
    if explain and not targets:
        raise ValueError("supply at least one --target to explain")
    if workers is not None and (workers < 1 or not (stages or diagnostic)):
        raise ValueError("use a positive --workers count with --stages or --diagnose")
    dependents = index_claims(claims)
    result = {}
    if compare_text is not None and previous is None:
        raise ValueError("use --compare-text with --previous")
    if previous is not None:
        earlier = read_map(previous)
        index_claims(earlier)
        edits = [name for name, deps in claims.items()
                 if name not in earlier or set(deps) != set(earlier[name])]
        if compare_text is not None:
            old, new = (read_map(path) for path in compare_text)
            for snapshot, graph in ((old, earlier), (new, claims)):
                if not isinstance(snapshot, dict) or snapshot.keys() != graph.keys():
                    raise ValueError("each text snapshot must cover exactly the IDs in its claim map")
                if any(not isinstance(value, str) or not value.strip() for value in snapshot.values()):
                    raise ValueError("each claim needs nonblank text in its snapshot")
            result["textChanged"] = [name for name in claims if name in old and old[name] != new[name]]
            edits.extend(result["textChanged"])
        changed = [*changed, *edits]
        result["removed"] = [name for name in earlier if name not in claims]
    # Start with all corrections so a shared conclusion gets one shortest explanation.
    via = {}
    for name in changed:
        if name not in claims:
            raise ValueError(f"unknown changed claim: {name}")
        via[name] = None
    pending = deque(via)
    while pending:
        source = pending.popleft()
        for name in dependents[source]:
            if name not in via:
                via[name] = source
                pending.append(name)
    if targets:
        result["targets"] = list(dict.fromkeys(targets))
        for name in result["targets"]:
            if name not in claims:
                raise ValueError(f"unknown target claim: {name}")
        # Walk back through every affected dependency. The single shortest
        # explanation in via would miss parallel inputs to the same conclusion.
        needed = set(result["targets"]).intersection(via)
        pending = deque(needed)
        while pending:
            for source in claims[pending.popleft()]:
                if source in via and source not in needed:
                    needed.add(source)
                    pending.append(source)
        result["deferred"] = [name for name in via if name not in needed]
        via = {name: source for name, source in via.items() if name in needed}
    if stages or diagnostic:
        ready, blocked = schedule(claims, dependents, via, workers)
        if critical_first:
            ready = shorter_schedule(claims, dependents, via, workers, ready)
        if diagnostic:
            result["runnableStages"] = ready
            result.update(diagnose(claims, dependents, blocked))
        elif blocked:
            raise ValueError("circular dependencies block scheduling: " + ", ".join(blocked))
        else:
            result["stages"] = ready
        if minutes is not None:
            durations = read_map(minutes)
            timed_claims = claims
            if scoped_minutes:
                timed_claims = {name: claims[name] for stage in ready for name in stage}
                if not isinstance(durations, dict) or not durations.keys() <= claims.keys():
                    raise ValueError("use only known claim IDs in the minutes map")
                missing = [name for name in timed_claims if name not in durations]
                if missing:
                    raise ValueError("missing minutes for runnable claims: " + ", ".join(missing))
                if any(type(n) is not int or n <= 0 for n in durations.values()):
                    raise ValueError("supply positive whole minutes for all estimates")
                durations = {name: durations[name] for name in timed_claims}
            checks = timeline(timed_claims, dependents, ready, workers, durations)
            if duration_first:
                alternative = timeline(timed_claims, dependents, ready, workers, durations, duration_first=True)
                original = max((task["finish"] for task in checks), default=0)
                proposed = max((task["finish"] for task in alternative), default=0)
                if proposed < original:
                    checks = alternative
                result["durationComparison"] = {"originalMinutes": original, "trialMinutes": proposed,
                                                "savedMinutes": max(0, original - proposed)}
            result["timeline"] = checks
    else:
        result["recheck"] = [{"claim": name, "via": source} for name, source in via.items()]
    if explain:
        cycle_for = {name: index for index, group in enumerate(result.get("cycles", [])) for name in group}
        result["paths"] = {}
        if diagnostic:
            result["blockedBy"] = {}
        for target in result["targets"]:
            paths, blockers = explain_target(claims, via, target, cycle_for)
            result["paths"][target] = paths
            if diagnostic:
                result["blockedBy"][target] = blockers
    return result


def read_map(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=claim_map)
    except ValueError as error:
        # One command can read five maps, so say which one to fix.
        raise ValueError(f"{path}: {error}") from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("claims", type=Path, help="JSON object mapping each claim ID to the IDs it uses")
    parser.add_argument("--changed", action="append", default=[], metavar="ID",
                        help="corrected or relabeled claim, repeat for every change")
    parser.add_argument("--previous", action="append", type=Path, metavar="MAP",
                        help="include new claims and changed dependencies since the earlier map")
    parser.add_argument("--compare-text", nargs=2, action="append", type=Path, metavar=("BEFORE", "AFTER"),
                        help="also compare the text of matching claim IDs in two complete JSON snapshots")
    parser.add_argument("--target", action="append", default=[], metavar="ID",
                        help="limit work to the affected inputs and conclusions needed for this claim, repeatable")
    parser.add_argument("--workers", action="append", type=int, metavar="N",
                        help="limit parallel checks in each stage to N available verifiers")
    parser.add_argument("--minutes", action="append", type=Path, metavar="MAP",
                        help="also estimate start and finish minutes without stage barriers, "
                             "using --workers and a JSON map of all claim IDs to positive whole minutes")
    parser.add_argument("--deadline", type=int, action="append", metavar="MINUTES",
                        help="compare staffing from one to --workers (up to 32) against a positive "
                             "deadline with --stages and --minutes")
    parser.add_argument("--duration-first", action="store_true",
                        help="with --minutes, try the longest remaining path in minutes first. "
                             "Change only the timeline and only if it finishes earlier. "
                             "The stage groups stay unchanged. This heuristic need not be optimal.")
    parser.add_argument("--critical-first", action="store_true",
                        help="try longer chains first with --workers, keeping the shorter schedule")
    parser.add_argument("--explain", action="store_true",
                        help="trace each change to each --target, plus blocking cycles with --diagnose")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stages", action="store_true",
                      help="group independent rechecks, putting affected inputs before their conclusions")
    mode.add_argument("--diagnose", action="store_true",
                      help="show runnable stages, circular groups and waiting conclusions (exit 2 if blocked)")
    parser.add_argument("--changed-file", action="append", type=Path, metavar="JSON",
                        help="read a nonempty JSON list of corrected claim IDs, combined with --changed")
    parser.add_argument("--scoped-minutes", action="store_true",
                        help="require estimates only for runnable work in the selected scope")
    parser.add_argument("--target-times", action="store_true",
                        help="report each selected target's finish, unaffected or blocked status")
    parser.add_argument("--explain-deadline", action="store_true",
                        help="show the longest dependency chain and worker-minute constraints")
    args = parser.parse_args()
    try:
        if args.changed_file:
            if len(args.changed_file) != 1:
                parser.error("supply --changed-file once")
            supplied = read_map(args.changed_file[0])
            if not isinstance(supplied, list) or not supplied or not all(
                    isinstance(name, str) and name.strip() for name in supplied):
                parser.error("supply a nonempty JSON array of claim IDs")
            args.changed.extend(supplied)
        if args.explain_deadline and not args.deadline:
            parser.error("use --explain-deadline with --deadline")
        if args.target_times and not (args.target and args.minutes):
            parser.error("use --target-times with --target and --minutes")
        if args.scoped_minutes and not args.minutes:
            parser.error("use --scoped-minutes with --minutes")
        if not args.changed and not args.previous:
            parser.error("supply --changed or --previous")
        if args.previous and len(args.previous) != 1:
            parser.error("supply --previous once")
        if args.workers and len(args.workers) != 1:
            parser.error("supply --workers once")
        if args.minutes and len(args.minutes) != 1:
            parser.error("supply --minutes once")
        if args.compare_text and len(args.compare_text) != 1:
            parser.error("supply --compare-text once")
        prior = args.previous[0] if args.previous else None
        if args.deadline and (len(args.deadline) != 1 or args.deadline[0] <= 0 or not args.stages
                              or args.diagnose or not args.minutes or not args.workers
                              or not 1 <= args.workers[0] <= 32):
            parser.error("use one positive --deadline with --minutes, --stages and 1 to 32 workers")
        claims = read_map(args.claims)
        def estimate(count):
            return plan(claims, args.changed, stages=args.stages, previous=prior,
                        diagnostic=args.diagnose, targets=args.target, workers=count, explain=args.explain,
                        critical_first=args.critical_first,
                        compare_text=args.compare_text[0] if args.compare_text else None,
                        minutes=args.minutes[0] if args.minutes else None, duration_first=args.duration_first,
                        scoped_minutes=args.scoped_minutes)

        workers = args.workers[0] if args.workers else None
        result = estimate(workers)
        if args.deadline:
            deadline = args.deadline[0]
            finishes = []
            for count in range(1, workers + 1):
                run = result if count == workers else estimate(count)
                finishes.append(max((row["finish"] for row in run["timeline"]), default=0))
            first = next((n for n, finish in enumerate(finishes, 1) if finish <= deadline), None)
            result["staffing"] = {"deadlineMinutes": deadline, "finishMinutesByWorkerCount": finishes,
                                  "firstCountMeetingDeadline": first}
            if args.explain_deadline:
                result["deadlineEvidence"] = deadline_evidence(claims, result["timeline"], deadline, workers)
        if args.target_times:
            finishes = {row["claim"]: row["finish"] for row in result["timeline"]}
            blocked = set(result.get("waiting", []))
            for cycle in result.get("cycles", []):
                blocked.update(cycle)
            result["targetTimes"] = [
                {"target": name, "finish": finishes.get(name),
                 "status": "blocked" if name in blocked else "scheduled" if name in finishes else "unaffected"}
                for name in result["targets"]]
        print(json.dumps(result, indent=2))
        if result.get("cycles"):
            parser.exit(2)
    except (OSError, ValueError) as error:
        parser.exit(1, f"recheck claims: {error}\n")
