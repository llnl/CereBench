#!/usr/bin/env python3
"""Verify memory-burn results against an exact int16 reference.

Kernel state machine (all arithmetic mod 2^16):

    A0[i] = i + x,  B[i] = i + y
    each iteration:  C = A + B;  A = 2*A
    after T = WARMUP + ITER iterations:
        C[i]  = (A0[i] * 2^(T-1) + B[i]) mod 2^16

Two verification paths:
  --actual  full bufC array fetched from the simulator ("y x n")
  --csum    per-PE checksum pair (sum, xor) fetched from hardware
"""

import argparse

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--w", type=int, required=True)
p.add_argument("--h", type=int, required=True)
p.add_argument("--l", type=int, required=True)
p.add_argument("--warmup", type=int, required=True)
p.add_argument("--iter", type=int, required=True)
p.add_argument("--actual")
p.add_argument("--csum")
args = p.parse_args()

W, H, L = args.w, args.h, args.l
T = args.warmup + args.iter

if not args.actual and not args.csum:
    raise SystemExit("provide --actual and/or --csum")

xgrid, ygrid = np.meshgrid(
    np.arange(W, dtype=np.int64),
    np.arange(H, dtype=np.int64),
)
i = np.arange(L, dtype=np.int64)

A0 = (i[None, None, :] + xgrid[..., None]) % 65536
B = (i[None, None, :] + ygrid[..., None]) % 65536

pow2 = pow(2, T - 1, 65536)
expected_c = ((A0 * pow2) % 65536 + B) % 65536
expected_c = expected_c.astype("<u2")

failures = []

if args.actual:
    data = np.fromfile(args.actual, dtype="<i2")
    if data.size != W * H * L:
        raise SystemExit(
            f"{args.actual}: expected {W * H * L} int16 values, "
            f"found {data.size}"
        )
    actual = data.reshape(H, W, L).view("<u2")

    bad = actual != expected_c
    if bad.any():
        count = int(bad.sum())
        y, x, i_bad = np.unravel_index(int(np.argmax(bad)), bad.shape)
        failures.append(
            f"bufC mismatch at {count} positions, first at "
            f"(x={x}, y={y}, i={i_bad}): "
            f"actual={int(actual[y, x, i_bad])} "
            f"expected={int(expected_c[y, x, i_bad])}"
        )
    else:
        print(f"bufC verified exactly ({W * H * L} values)")

if args.csum:
    data = np.fromfile(args.csum, dtype="<i2")
    if data.size != W * H * 2:
        raise SystemExit(
            f"{args.csum}: expected {W * H * 2} int16 values, "
            f"found {data.size}"
        )
    actual = data.reshape(H, W, 2).view("<u2")

    expected_sum = (
        expected_c.astype(np.int64).sum(axis=2) % 65536
    ).astype("<u2")
    expected_xor = np.bitwise_xor.reduce(
        expected_c.astype(np.uint32), axis=2
    ).astype("<u2")

    bad_sum = actual[:, :, 0] != expected_sum
    bad_xor = actual[:, :, 1] != expected_xor
    if bad_sum.any() or bad_xor.any():
        for label, bad in (("sum", bad_sum), ("xor", bad_xor)):
            if bad.any():
                y, x = np.unravel_index(int(np.argmax(bad)), bad.shape)
                failures.append(
                    f"csum {label} mismatch at {int(bad.sum())} PEs, "
                    f"first at (x={x}, y={y})"
                )
    else:
        print(f"csum verified exactly ({W * H} PEs)")

if failures:
    for line in failures:
        print(f"FAIL: {line}")
    raise SystemExit("memory-burn verification FAILED")

print(f"memory-burn verification passed ({W * H} PEs)")
