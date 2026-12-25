# AI recheck of the Theorem 4.1 bound, the step-size constant and the Appendix A.2 example

Case: `icml2025-0210-variance-reduced-forward-reflected-backward-splitting-methods-for`. Date: 25 December 2026. The original article PDF was the reviewed file (SHA-256 `2183e27d2449b29ec7a27b4a0cdac1037388186f79682013bb86723cfcb11438`).

The three calculations were redone with exact arithmetic and hold as printed. The average squared step \(1/720000\) exceeds the printed bound \(1/1093750\). The step-size constant at \(\gamma=3/4\) is 0.1342, not 0.14948. The printed matrix \(G\) in Appendix A.2 has eigenvalues \(\pm1\), so it is not positive semidefinite.

Each one looks like a correctable slip. The proof on p. 26 gives \(\widehat\Theta_2\) without the extra factor \(\widehat R_0^2\), and without that factor the bound holds in this example. Replacing 2 by \(2+\mu\) covers the omitted term in the initial potential. Changing the sign of one off-diagonal entry of \(G\) makes the Appendix A.2 condition hold. The stated \(O(1/K)\) order is not contradicted.

The unrestricted SAGA recurrence in Problem 2 was not rechecked.

This recheck was made with AI assistance and is not independent scientific review. The Major label may overstate the impact. It is unchanged until an independent human review.

Output of `recheck.py`:

```text
average squared step 1/720000
printed bound 1/1093750
bound without the extra factor R0^2 4/875
E0 21/50000 printed 2 R0^2 1/2500 with mu 11/25000
sigma at gamma = 3/4: 0.13418 printed 0.14948
printed G determinant of the co-hypomonotone form -0.9998
G with the sign changed determinant of the co-hypomonotone form 0.0
```
