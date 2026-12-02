import itertools
import random
import sys

repetitions, baseline, seed = map(int, sys.argv[1:])
rates = {name: max(1, (baseline * percent + 50) // 100)
         for name, percent in (("low", 20), ("medium", 50), ("high", 90))}
if len(set(rates.values())) != 3:
    raise SystemExit("Baseline too small for three distinct integer rates")
cases = list(itertools.product(
    ("rr", "wrr", "lc"), ("homogeneous", "heterogeneous"), rates, ("uniform", "variable"),
))
rng = random.Random(seed)
print("algorithm,capacity,traffic,workload,repetition,rate")
for repetition in range(1, repetitions + 1):
    block = cases.copy()
    rng.shuffle(block)
    for algorithm, capacity, traffic, workload in block:
        print(algorithm, capacity, traffic, workload, repetition, rates[traffic], sep=",")
