# AI recheck of the conditional-score example

Case: `icml2025-0172-videojam-joint-appearance-motion-representations-for-enhanced-moti`. Date: 25 December 2026. The original article PDF was the reviewed file (SHA-256 `3600f9ac2e2d830e91c26fdd9a9faa068f6e57f29fadd0527a02e2a0d4280140`).

The Gaussian example was recomputed and holds. For fixed conditions, the state derivative of the conditioning marginal is zero, although its parameter derivative is 0.6. Dependence on model weights is therefore not a reason to keep that term.

The motion signal \(d_t\) is generated together with \(x_t\). For a jointly sampled coordinate, the derivative of the marginal need not vanish: it is 0.8 in the same example. The decision to keep the term can therefore be right for a different reason from the one given in the paper.

This recheck was made with AI assistance and is not independent scientific review. The Major label may overstate the impact. It is unchanged until an independent human review.

Output of `recheck.py`:

```text
d/dx log p(c1,c2) = 0: the marginal does not contain x
d/dx log p(x,c1,c2) = -0.8
d/dtheta log p(c1,c2) = 0.6
d/dc2 log p(c1,c2) = 0.8
```
