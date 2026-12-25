"""AI recheck of the conditional-score example (case icml2025-0172). Own code.

C1 = theta + N1, C2 = C1 + N2, X = C1 + C2 + N3 with standard normal N1, N2, N3.
"""

theta, c1, c2, x, h = 0.4, 1.0, 0.2, 2.0, 1e-5


def marginal(theta, c1, c2):
    return -((c1 - theta) ** 2) / 2 - (c2 - c1) ** 2 / 2


def joint(theta, c1, c2, x):
    return marginal(theta, c1, c2) - (x - c1 - c2) ** 2 / 2


def slope(f):
    return round((f(h) - f(-h)) / (2 * h), 6)


print("d/dx log p(c1,c2) = 0: the marginal does not contain x")
print("d/dx log p(x,c1,c2) =", slope(lambda d: joint(theta, c1, c2, x + d)))
print("d/dtheta log p(c1,c2) =", slope(lambda d: marginal(theta + d, c1, c2)))
print("d/dc2 log p(c1,c2) =", slope(lambda d: marginal(theta, c1, c2 + d)))
