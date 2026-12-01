import itertools
import random
import sys

repetitions, baseline, seed = map(int, sys.argv[1:])
rates = {name: max(1, round(baseline * fraction))
         for name, fraction in (("low", .2), ("medium", .5), ("high", .9))}
if len(set(rates.values())) != 3:
    raise SystemExit("Baseline too small for three distinct integer rates")
rows = list(itertools.product(
    ("rr", "wrr", "lc"), ("homogeneous", "heterogeneous"), rates,
    ("uniform", "variable"), range(1, repetitions + 1),
))
random.Random(seed).shuffle(rows)
print("algorithm,capacity,traffic,workload,repetition,rate")
for algorithm, capacity, traffic, workload, repetition in rows:
    print(algorithm, capacity, traffic, workload, repetition, rates[traffic], sep=",")
