#!/usr/bin/env python3

import argparse

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--w", type=int, required=True)
p.add_argument("--h", type=int, required=True)
p.add_argument("--output", default="coords-grid.bin")
args = p.parse_args()

coords = np.array(
    [[[x, y] for x in range(args.w)] for y in range(args.h)],
    dtype=np.int16,
)
coords.tofile(args.output)
