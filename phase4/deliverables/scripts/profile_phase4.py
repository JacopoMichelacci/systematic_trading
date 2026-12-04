"""Compare the checked-in Week 8 router with its original revision."""

import argparse
import cProfile
import gc
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

from team.week08 import LinkRouter

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "8ab39c8"


def baseline_router():
    source = subprocess.check_output(
        ["git", "show", f"{BASELINE}:team/week08.py"], cwd=ROOT, text=True,
    )
    namespace = {}
    exec(compile(source, f"{BASELINE}:team/week08.py", "exec"), namespace)
    return namespace["LinkRouter"]


def measure(router_class, iterations, trigger_every, profiler=None):
    with tempfile.TemporaryDirectory() as directory:
        router = router_class(directory, "house")
        quotes = {"GOOGL": {"buy": 100.0, "sell": 99.99}}
        for venue in ("8767", "8769", "8770", "8773"):
            router._write(f"quote-{venue}.json", [100.0, 0.002, quotes])

        def ticks(first_tick, count):
            orders = []
            for tick in range(first_tick, first_tick + count):
                now = 100.0 + tick * 0.0001
                if trigger_every and tick % trigger_every == 0:
                    router.moves["GOOGL"] = ("AMD", "buy", 6, 0.002, now)
                orders.extend(router.step(now, quotes, 0.001))
            return orders

        ticks(-100, 100)
        gc.collect()
        started = time.perf_counter_ns()
        if profiler is None:
            orders = ticks(1, iterations)
        else:
            orders = profiler.runcall(ticks, 1, iterations)
        elapsed = time.perf_counter_ns() - started
        return elapsed / iterations / 1_000, orders


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=3000)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--profile", action="store_true", help="Print cumulative cProfile stats")
    args = parser.parse_args()
    if args.iterations < 20 or args.repeats < 1:
        parser.error("Use at least 20 iterations and one repeat.")
    before = baseline_router()
    print(f"Baseline {BASELINE}; {args.repeats} repeats of {args.iterations} ticks per version")
    print("| Workload | Before (µs/tick) | After (µs/tick) | Speedup |")
    print("| --- | ---: | ---: | ---: |")
    for name, trigger_every in (("Idle", 0), ("5% leader triggers", 20)):
        samples = {before: [], LinkRouter: []}
        for repeat in range(args.repeats):
            pair = (before, LinkRouter) if repeat % 2 == 0 else (LinkRouter, before)
            results = {}
            for router_class in pair:
                elapsed, orders = measure(router_class, args.iterations, trigger_every)
                samples[router_class].append(elapsed)
                results[router_class] = orders
            assert results[before] == results[LinkRouter], "The routers returned different orders"
            assert len(results[before]) == (args.iterations // trigger_every if trigger_every else 0)
        old, new = (statistics.median(samples[cls]) for cls in (before, LinkRouter))
        print(f"| {name} | {old:.2f} | {new:.2f} | {old / new:.2f}× |")
    if args.profile:
        for router_class in (before, LinkRouter):
            profiler = cProfile.Profile()
            measure(router_class, args.iterations, 20, profiler=profiler)
            print(f"\n{'Before' if router_class is before else 'After'}")
            profiler.print_stats(sort="cumulative")


if __name__ == "__main__":
    main()
