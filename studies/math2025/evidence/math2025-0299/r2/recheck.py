"""AI recheck of the first requirement in the proof of Theorem B (math2025-0299)."""

import math

for k in (1, 2, 10, 11, 1000, 10**8):
    delta = 1 / k
    eps = 100 * math.sqrt(delta * math.log(1 / delta))
    in_domain = "yes" if delta < 1 / 10 else "no"
    print(f"k={k}: delta={delta:.3g}, epsilon={eps:.3g}, Lemma 4 applies: {in_domain}")
print(
    "At k=1 the set E can be all of [d(n)], so the projection norm is 1, not below 0."
)
