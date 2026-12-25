"""AI recheck of three findings (case icml2025-0210). Own exact arithmetic."""

import math
from fractions import Fraction as F

gamma, eta, x0, slope = F(3, 4), F(1, 2), F(1, 100), F(8, 3)
v0 = slope * x0
r2 = x0**2 + gamma**2 * eta**2 * v0**2
m = 4 * gamma**2
x1 = (x0 + eta * (2 * gamma - 1) * v0) / (1 + eta * gamma * slope)
average = (x1 - x0) ** 2 / 2
theta = 4 * (3 * gamma - 1) / ((1 - gamma) * (1 - m * eta**2))
print("average squared step", average)
print("printed bound", theta * r2 * r2 / 2)
print("bound without the extra factor R0^2", theta * r2 / 2)

mu = (1 - gamma) / (3 * gamma - 1)
e0 = (x0 + gamma * eta * v0) ** 2 + mu * (gamma * eta * v0) ** 2
print("E0", e0, "printed 2 R0^2", 2 * r2, "with mu", (2 + mu) * r2)

g = 0.75
sigma = math.sqrt(3 * (2 * g - 1)) / math.sqrt(10 + 61 * g + 13 * g**2 + 48 * g**3)
print("sigma at gamma = 3/4:", round(sigma, 5), "printed 0.14948")

for name, a in (("printed G", 1), ("G with the sign changed", -1)):
    e = F(1, 100)  # Psi = [[-e, 1], [a, 0]], kappa = e
    s11 = -e + e * (e * e + a * a)
    s12 = F(1 + a, 2) + e * (-e)
    s22 = e
    print(name, "determinant of the co-hypomonotone form", float(s11 * s22 - s12**2))
