# compute-burn-hp

Per-PE FP32 compute saturation benchmark. Every PE in a `W x H`
region runs the identical fused multiply-accumulate chain with **no
communication**, isolating the FP32 SIMD/FMAC datapath:

```
acc = 0
repeat ITER times:
    for i in [0, K):
        acc = acc * (15/16) + a[i] * b[i]
```

- The geometric decay keeps the accumulator bounded and prevents the
  compiler from collapsing the loop into a closed form.
- `a[]`/`b[]` are initialised from the PE's injected `(x, y)`
  coordinates, so every PE produces a distinct checksum
  (`grid.result`, verified by `verify.py` against NumPy fp32) while
  executing an identical instruction stream.
- An untimed `WARMUP` pass runs first (pipe/thermal equalisation).
- Per-PE 48-bit timer snapshots around the measured pass
  (`grid.timestamps`) are collected by `collect_burn_timings.py` into
  `timings-sim{,-per-pe,-heatmap}.csv` (or `timings-wse*` on
  hardware) with mean/pstdev/CV/min/max/p5/p50/p95 statistics.

The intended variance signal: with every PE doing identical work, the
per-PE `measured` duration should be flat. Any spatial pattern in the
heatmap (die boundaries, quadrants, individual outliers) is hardware
variance, not workload imbalance.

## Run

```bash
# simulator (inside the cerebras-env nix shell)
make test MODE=sim W=8 H=8 K=32 ITER=64 WARMUP=8

# hardware
make test MODE=wse WSE_JOB=cb-1 WSE_SERVER=http://IP:PORT \
    W=8 H=8 K=32 ITER=64
```

`OPS_PER_PE = ITER * K * 2` FP32 operations per PE in the measured
pass; the collector reports `flops/cycle/PE`.

## Knobs

| Knob | Meaning |
|---|---|
| `W H` | region size (PE count) |
| `K` | MAC chain length (per outer iteration) |
| `ITER` | measured outer iterations (work = `ITER*K` FMAs) |
| `WARMUP` | untimed warm-up outer iterations |
| `SIM_CYCLES` | simulator cycle budget (must exceed total work) |
