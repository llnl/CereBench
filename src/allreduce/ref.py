#!/usr/bin/env python3

import argparse
import numpy as np

parser = argparse.ArgumentParser()
parser.add_argument("--w", type=int, required=True)
parser.add_argument("--h", type=int, required=True)
parser.add_argument("--b", type=int, required=True)
parser.add_argument("--input", required=True)
parser.add_argument("--output", required=True)
args = parser.parse_args()

data = np.fromfile(args.input, dtype=np.float32)

expected = args.w * args.h * args.b
if data.size != expected:
    raise SystemExit(f"Expected {expected} values, found {data.size}")

data = data.reshape(args.h, args.w, args.b)
total = data.sum(axis=(0, 1), dtype=np.float32)

# the root folds the reduced vector to one scalar, lane 0 first, in fp32
# like the kernel does, and every PE gets that scalar
scalar = np.float32(0)
for lane in total:
    scalar = np.float32(scalar + lane)
result = np.full((args.h, args.w), scalar, dtype=np.float32)
result.tofile(args.output)

print(f"Wrote {result.size} values to {args.output}")
