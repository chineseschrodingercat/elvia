"""AI recheck of the Laplace baseline (case icml2025-0141), (1, 1e-5)-DP. Own code.

The needed scale is a numerical search over a few displacement directions, so it is a
lower estimate, not a proof. The scale 5 bound holds for every dimension.
"""

import math

import numpy as np
from scipy.optimize import brentq
from scipy.stats import norm

EPS, DELTA, SIZE = 1.0, 1e-5, 2**16


def laplace_delta(v, b):
    values, counts = np.unique(np.asarray(v, float), return_counts=True)
    a = values / b
    h = 2 * (float((counts * a).sum()) + 1) / SIZE
    spectrum = 1
    for ai, count in zip(a, counts, strict=True):
        k = np.arange(-int(ai / h) - 1, int(ai / h) + 2)
        x = k * h
        cdf = np.where(x >= ai, 1.0, np.exp((np.minimum(x, ai) - ai) / 2) / 2)
        cdf = np.where(x < -ai, 0.0, cdf)
        mass = np.maximum(np.diff(np.concatenate([[0.0], cdf])), 0)
        f = np.zeros(SIZE)
        f[k % SIZE] = mass
        spectrum = spectrum * np.fft.rfft(f) ** int(count)
    q = np.maximum(np.fft.irfft(spectrum, SIZE), 0)
    k = np.arange(SIZE)
    loss = np.where(k > SIZE // 2, k - SIZE, k) * h
    return float((q * np.maximum(1 - np.exp(EPS - loss), 0)).sum())


def gauss_delta(s):
    left = norm.cdf(0.5 / s - EPS * s)
    return left - math.exp(EPS) * norm.cdf(-0.5 / s - EPS * s)


gauss = brentq(lambda s: gauss_delta(s) - DELTA, 0.1, 50)
rng = np.random.default_rng(1)
for d in (5, 7, 10, 20, 50, 100):
    sizes = [k for k in sorted({1, 2, 3, 5, d // 2, d}) if 1 <= k <= d]
    tests = [[1 / math.sqrt(k)] * k for k in sizes]
    tests += [np.abs(u) / np.linalg.norm(u) for u in rng.normal(size=(2, min(d, 20)))]
    low, high = 0.9, math.sqrt(d) + 0.1
    for _ in range(12):
        mid = (low + high) / 2
        valid = all(laplace_delta(v, mid) <= DELTA for v in tests)
        low, high = (low, mid) if valid else (mid, high)
    errors = 2 * d * d, 2 * d * high**2, d * gauss**2
    print(f"d={d}: printed scale {math.sqrt(d):.2f}, needed about {high:.2f};", end=" ")
    print("squared error {:.0f} / {:.0f}, Gaussian {:.0f}".format(*errors))
b = 5.0
tail = math.exp(-((1 - 1 / (2 * b * b)) ** 2) * b * b / 2)
print(f"scale 5, any dimension and direction: delta <= {tail:.2e}")
