#!/usr/bin/env python3
"""Verify compute-burn-hp results against a NumPy fp16 reference.

Replicates the kernel arithmetic (same operation order) for every PE:

    a[i] = 0.03125 * (i + 1) + 0.015625 * x
    b[i] = 0.03125 * (i + 1) + 0.015625 * y
    acc  = 0
    repeat ITER times:
        for i in [0, K): acc = acc * 0.9375 + a[i] * b[i]

All arithmetic is emulated in np.float16 (the kernel's hp type).
Operands are exact in fp16; intermediate products/accumulations are
not, so comparison is tolerance-based (fp16 eps ~ 9.8e-4; the kernel
may also fuse multiply-adds, giving a few-ulp differences).
"""

import argparse

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--w", type=int, required=True)
p.add_argument("--h", type=int, required=True)
p.add_argument("--k", type=int, required=True)
p.add_argument("--iter", type=int, required=True)
p.add_argument("--actual", required=True)
p.add_argument("--atol", type=float, default=5e-3)
p.add_argument("--rtol", type=float, default=5e-3)
args = p.parse_args()

W, H, K, ITER = args.w, args.h, args.k, args.iter

data = np.fromfile(args.actual, dtype="<f2")
if data.size != W * H:
    raise SystemExit(
        f"{args.actual}: expected {W * H} fp16 values, "
        f"found {data.size}"
    )
actual = data.reshape(H, W)

xgrid, ygrid = np.meshgrid(
    np.arange(W, dtype=np.float16),
    np.arange(H, dtype=np.float16),
)
i = np.arange(K, dtype=np.float16)

a = (
    np.float16(0.03125) * (i + 1)[None, None, :]
    + np.float16(0.015625) * xgrid[..., None]
).astype(np.float16)
b = (
    np.float16(0.03125) * (i + 1)[None, None, :]
    + np.float16(0.015625) * ygrid[..., None]
).astype(np.float16)

acc = np.zeros((H, W), dtype=np.float16)
for _ in range(ITER):
    for j in range(K):
        acc = (
            acc * np.float16(0.9375) + a[:, :, j] * b[:, :, j]
        ).astype(np.float16)

diff = np.abs(actual.astype(np.float32) - acc.astype(np.float32))
scale = args.atol + args.rtol * np.abs(acc.astype(np.float32))
worst = np.unravel_index(int(np.argmax(diff - scale)), diff.shape)
ok = np.all(diff <= scale)

print(f"max |actual - reference| = {diff.max():.3e}")
print(
    f"worst PE at (x={worst[1]}, y={worst[0]}): "
    f"actual={actual[worst]:.7e} reference={acc[worst]:.7e}"
)

if not ok:
    raise SystemExit("compute-burn-hp verification FAILED")

print(f"compute-burn-hp verification passed ({W * H} PEs)")
