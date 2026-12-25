# AI recheck of the Laplace baseline

Case: `icml2025-0141-approximate-differential-privacy-of-the-ell-2-mechanism`. Date: 25 December 2026. The original article PDF was the reviewed file (SHA-256 `63074cceccc66744c293167faebc07c7a484d26f270d7cbfbb3a49c9dda8fb8c`).

The calculation was redone and holds. For \((1,10^{-5})\)-differential privacy, a Laplace scale of 5 is enough in every dimension. The printed scale grows with the dimension and is 10 at \(d=100\).

The effect on the main comparison looks small. In a numerical search over several displacement directions, the printed scale was within 1% of the smallest valid scale up to \(d=10\). At each tested dimension from 10 to 100, the Gaussian mechanism had lower error than either Laplace scale. The comparison with the better of the two baselines did not change in these tests. This search is not a proof.

This recheck was made with AI assistance and is not independent scientific review. The Major label may overstate the impact. It is unchanged until an independent human review.

Output of `recheck.py`:

```text
d=5: printed scale 2.24, needed about 2.24; squared error 50 / 50, Gaussian 70
d=7: printed scale 2.65, needed about 2.64; squared error 98 / 98, Gaussian 97
d=10: printed scale 3.16, needed about 3.13; squared error 200 / 196, Gaussian 139
d=20: printed scale 4.47, needed about 3.49; squared error 800 / 488, Gaussian 278
d=50: printed scale 7.07, needed about 3.63; squared error 5000 / 1319, Gaussian 696
d=100: printed scale 10.00, needed about 3.70; squared error 20000 / 2736, Gaussian 1392
scale 5, any dimension and direction: delta <= 6.11e-06
```
