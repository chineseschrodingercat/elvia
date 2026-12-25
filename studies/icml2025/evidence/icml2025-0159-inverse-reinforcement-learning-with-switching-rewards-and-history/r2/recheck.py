"""AI recheck of the forward pass and M-step sign (case icml2025-0159). Own code."""

import math
from fractions import Fraction as F

half = F(1, 2)
first = {"A": F(3, 4), "B": F(1, 4)}  # probability of the observed first action
second = half  # probability of the second action in either mode
true = {z: half * first[z] * second for z in first}
printed = {z: half * second for z in first}
for name, values in (("exact", true), ("printed initialization", printed)):
    total = sum(values.values())
    print(name, "likelihood", total, "posterior of mode A", values["A"] / total)


def expected_log_joint(t):
    p = 1 / (1 + math.exp(-t))
    return 0.75 * math.log(p) + 0.25 * math.log(1 - p)


step, slope = 0.1, 0.25
print(f"start {expected_log_joint(0):.6f}")
print(f"printed minus sign {expected_log_joint(-step * slope):.6f}")
print(f"plus sign {expected_log_joint(step * slope):.6f}")
