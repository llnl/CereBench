#!/usr/bin/env python3
# check the wafer cg against the same fp32 cg in numpy
# the kernel runs n = 1 .. N-1 iterations of standard cg on a 9-point
# stencil with zero boundaries, starting from x = 0
import argparse

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--rows", type=int, required=True)
p.add_argument("--cols", type=int, required=True)
p.add_argument("--n", type=int, required=True)
p.add_argument("--b", default="x.bin")
p.add_argument("--stencil", default="A.bin")
p.add_argument("--x", required=True)
p.add_argument("--r", required=True)
p.add_argument("--rtol", type=float, default=1e-3)
args = p.parse_args()

Y, X = args.rows, args.cols
b = np.fromfile(args.b, dtype=np.float32).reshape(Y, X)
A = np.fromfile(args.stencil, dtype=np.float32).reshape(3, 3)


def apply(p):
    # kernel scatters A[s][t]*p[i][j] into v[i+s][j+t] and keeps the
    # interior of v, i.e. out[i][j] = sum A[s][t] * p[i+1-s][j+1-t]
    pad = np.zeros((Y + 2, X + 2), dtype=np.float32)
    pad[1:-1, 1:-1] = p
    out = np.zeros((Y, X), dtype=np.float32)
    for s in range(3):
        for t in range(3):
            out += A[s, t] * pad[2 - s:2 - s + Y, 2 - t:2 - t + X]
    return out


x = np.zeros((Y, X), dtype=np.float32)
r = b.copy()
pv = r.copy()
rsold = np.float32(np.sum(r * r, dtype=np.float32))
for _ in range(1, args.n):
    Ap = apply(pv)
    alpha = np.float32(rsold / np.float32(np.sum(pv * Ap, dtype=np.float32)))
    x += pv * alpha
    r += Ap * np.float32(-alpha)
    rsnew = np.float32(np.sum(r * r, dtype=np.float32))
    pv = pv * np.float32(rsnew / rsold) + r
    rsold = rsnew

xw = np.fromfile(args.x, dtype=np.float32).reshape(Y, X)
rw = np.fromfile(args.r, dtype=np.float32).reshape(Y, X)

scale_x = np.max(np.abs(x)) or 1.0
scale_r = np.max(np.abs(r)) or 1.0
ex = np.max(np.abs(xw - x)) / scale_x
er = np.max(np.abs(rw - r)) / scale_r
true_res = np.linalg.norm(b - apply(xw)) / np.linalg.norm(b)

print(f"iterations={args.n - 1} grid={Y}x{X}")
print(f"x: max rel err {ex:.2e}   r: max rel err {er:.2e}")
print(f"wafer ||b - A x|| / ||b|| = {true_res:.3e}   "
      f"numpy = {np.linalg.norm(b - apply(x)) / np.linalg.norm(b):.3e}")
ok = ex <= args.rtol and er <= max(args.rtol, 1e-2)
print("PASS" if ok else "FAIL")
raise SystemExit(0 if ok else 1)
