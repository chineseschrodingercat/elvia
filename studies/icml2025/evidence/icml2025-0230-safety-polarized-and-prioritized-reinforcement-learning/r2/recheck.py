"""AI recheck of the Theorem 4.4 counterexample (case icml2025-0230). Own code."""

import random

seeds, steps = 20, 200_000
high_good, low_bad = 0.0, 9.0
for seed in range(seeds):
    rnd = random.Random(seed)
    q = {("x", "g"): 0.0, ("x", "b"): 0.5, ("y", "g"): 0.0, ("y", "b"): 0.0}
    for t in range(steps):
        n, state = t // 2, "xy"[t % 2]
        other = "yx"[t % 2]
        action = rnd.choice("gb")
        beta = 2.0 ** -(n + 5) if state == "x" else 1 / (n + 2)
        reward = 1.0 if (state, action) == ("x", "g") else 0.0
        target = reward + 0.5 * max(q[other, "g"], q[other, "b"])
        q[state, action] += beta * (target - q[state, action])
    high_good = max(high_good, q["x", "g"])
    low_bad = min(low_bad, q["x", "b"])
print(f"{seeds} runs of {steps} steps")
print(f"largest Q(x,g) = {high_good:.4f}, analytic bound 1/8")
print(f"smallest Q(x,b) = {low_bad:.4f}, analytic bound 15/32")
