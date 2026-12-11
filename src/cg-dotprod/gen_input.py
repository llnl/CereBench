#!/usr/bin/env python3

import argparse
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--w", type=int, required=True)
    parser.add_argument("--h", type=int, required=True)
    parser.add_argument("--m", type=int, required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--mode", default="pattern")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--reduction")
    parser.add_argument("--sx", type=int)
    parser.add_argument("--sy", type=int)
    parser.add_argument("--output-dir", required=True)
    # the global B x N arrays are only for debugging; at 512x512 with
    # large K they are tens of GB each, so they are off by default
    parser.add_argument("--write-global", action="store_true")
    args = parser.parse_args()

    if min(args.w, args.h, args.m, args.n) <= 0:
        raise SystemExit("All dimensions must be positive")

    if args.mode not in ("pattern", "ones", "random"):
        raise SystemExit(
            f"Unsupported input mode {args.mode!r}; "
            "use pattern, ones, or random"
        )

    W, H, B, N = args.w, args.h, args.m, args.n
    pe_count = W * H
    K = (N + pe_count - 1) // pe_count

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)

    # per-pe tiles are written straight into memory-mapped files, one
    # global row at a time, so peak memory is a couple of rows instead
    # of the whole B x N problem
    def open_tiles(prefix):
        shapes = {
            "root": (B, K),
            "top": (W - 1, B, K),
            "lower": (H - 1, W, B, K),
        }
        tiles = {}
        for part, shape in shapes.items():
            path = output / f"{prefix}-{part}.bin"
            if 0 in shape:
                path.write_bytes(b"")
                tiles[part] = None
            else:
                tiles[part] = np.memmap(
                    path, mode="w+", dtype="<f4", shape=shape
                )
        return tiles

    def scatter_row(tiles, i, row):
        padded = np.zeros(pe_count * K, dtype=np.float32)
        padded[:N] = row
        grid = padded.reshape(H, W, K)
        tiles["root"][i] = grid[0, 0]
        if tiles["top"] is not None:
            tiles["top"][:, i] = grid[0, 1:]
        if tiles["lower"] is not None:
            tiles["lower"][:, :, i] = grid[1:]

    lhs_tiles = open_tiles("matrix")
    rhs_tiles = open_tiles("xvec")

    if args.write_global:
        lhs_global = np.memmap(
            output / "matrix-global.bin", mode="w+",
            dtype="<f4", shape=(B, N),
        )
        rhs_global = np.memmap(
            output / "vector-global.bin", mode="w+",
            dtype="<f4", shape=(B, N),
        )

    columns = np.arange(N, dtype=np.int64)
    rng = np.random.default_rng(args.seed)

    # same row order and rng call order as the old all-in-memory
    # version, so the reference sum is bit-identical
    result = np.float32(0.0)
    for i in range(B):
        if args.mode == "pattern":
            lhs = ((3 * i + 5 * columns) % 7 - 3).astype(np.float32)
            rhs = ((2 * i + 7 * columns) % 5 - 2).astype(np.float32)
        elif args.mode == "ones":
            lhs = np.ones(N, dtype=np.float32)
            rhs = np.ones(N, dtype=np.float32)
        else:
            lhs = rng.uniform(-1.0, 1.0, N).astype(np.float32)
            rhs = rng.uniform(-1.0, 1.0, N).astype(np.float32)

        scatter_row(lhs_tiles, i, lhs)
        scatter_row(rhs_tiles, i, rhs)

        if args.write_global:
            lhs_global[i] = lhs
            rhs_global[i] = rhs

        partial = np.sum(lhs * rhs, dtype=np.float32)
        result = np.float32(result + partial)

    for tiles in (lhs_tiles, rhs_tiles):
        for part in tiles.values():
            if part is not None:
                part.flush()

    if args.write_global:
        lhs_global.flush()
        rhs_global.flush()

    np.asarray([result], dtype="<f4").tofile(
        output / "reference.bin"
    )

    print(
        f"Generated CG dot product: B={B}, K={K}, "
        f"global elements={B * N}, reference={float(result)}"
    )


if __name__ == "__main__":
    main()
