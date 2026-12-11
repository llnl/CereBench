#!/usr/bin/env python3
"""Verify fabric-burn results against an exact fp32 reference.

Every interior PE sends a fixed value

    v(x, y) = 0.0625 * (1 + ((x*7 + y*13) % 64))

to all four cardinal neighbours on every iteration and accumulates
the received values (zero for out-of-grid neighbours, supplied by the
shore moat). After NITER measured iterations:

    result(x, y) = NITER * (v(x-1, y) + v(x+1, y)
                            + v(x, y-1) + v(x, y+1))

with out-of-grid terms equal to zero. All terms are multiples of
1/16 and the total stays far below 2^24, so the fp32 sum is exact
regardless of the add order on the PE.
"""

import argparse

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--w", type=int, required=True)
p.add_argument("--h", type=int, required=True)
p.add_argument("--iter", type=int, required=True)
p.add_argument("--actual", required=True)
args = p.parse_args()

W, H, ITER = args.w, args.h, args.iter

data = np.fromfile(args.actual, dtype="<f4")
if data.size != W * H:
    raise SystemExit(
        f"{args.actual}: expected {W * H} fp32 values, "
        f"found {data.size}"
    )
actual = data.reshape(H, W)

xgrid, ygrid = np.meshgrid(
    np.arange(W, dtype=np.int64),
    np.arange(H, dtype=np.int64),
)
v = 0.0625 * (1 + ((xgrid * 7 + ygrid * 13) % 64))
v = v.astype(np.float32)

neighbour_sum = np.zeros((H, W), dtype=np.float32)
neighbour_sum[1:, :] += v[:-1, :]    # from below
neighbour_sum[:-1, :] += v[1:, :]    # from above
neighbour_sum[:, 1:] += v[:, :-1]    # from left
neighbour_sum[:, :-1] += v[:, 1:]    # from right

expected = (np.float32(ITER) * neighbour_sum).astype(np.float32)

if not np.array_equal(actual, expected):
    diff = np.abs(actual - expected)
    y, x = np.unravel_index(int(np.argmax(diff)), diff.shape)
    raise SystemExit(
        "fabric-burn verification FAILED: "
        f"worst PE at (x={x}, y={y}): "
        f"actual={actual[y, x]:.7e} expected={expected[y, x]:.7e}"
    )

print(f"fabric-burn verification passed ({W * H} PEs, exact)")
