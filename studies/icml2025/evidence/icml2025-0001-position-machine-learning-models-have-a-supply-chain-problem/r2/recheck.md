# AI recheck of Figure 3, Problems 1 and 2

Case: `icml2025-0001-position-machine-learning-models-have-a-supply-chain-problem`. Date: 25 December 2026. The original article PDF was the reviewed file (SHA-256 `947a9773a5078903f3c1fa9b070e581ad96fef023716b1c02f5872d3461434f0`).

Figure 3 was reread and run with ideal primitives. Problems 1 and 2 hold. Query returns 1 with an inclusion proof, but Verify checks inclusion when the response is 0. Commit stores entries at the hashed VRF output, while Query and Verify use the raw output.

Both look like slips in the pseudocode. Exchanging the two branches and using one address convention removes them. The paper is a position paper, and the finding does not show a fault in the deployed signing software.

This recheck was made with AI assistance and is not independent scientific review. The Major label may overstate the impact. It is unchanged until an independent human review.

Output of `recheck.py`:

```text
member
  printed branches, one address: False
  swapped back, one address: True
  swapped back, hashed commit and raw query: False
nonmember
  printed branches, one address: False
  swapped back, one address: True
  swapped back, hashed commit and raw query: True
```
