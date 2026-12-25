"""AI recheck of Figure 3 (case icml2025-0001) with ideal primitives. Own code."""

import hashlib


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def vrf(data):
    return digest("vrf" + data)


def verify(committed, response, address, branches_swapped):
    included = address in committed
    checks_inclusion = response == (0 if branches_swapped else 1)
    return included if checks_inclusion else not included


data = ["a", "b", "c"]
committed_hashed = {digest(vrf(d)) for d in data}
committed_raw = {vrf(d) for d in data}
for label, query in (("member", "a"), ("nonmember", "z")):
    response = int(query in data)
    raw = vrf(query)
    print(label)
    print(
        "  printed branches, one address:", verify(committed_raw, response, raw, True)
    )
    print("  swapped back, one address:", verify(committed_raw, response, raw, False))
    print(
        "  swapped back, hashed commit and raw query:",
        verify(committed_hashed, response, raw, False),
    )
