# memory-burn

Per-PE SRAM bank streaming benchmark. Every PE in a `W x H` region
streams over three explicitly bank-placed local arrays with **no
communication**, isolating the per-PE memory system:

```
repeat ITER times:
    for i in [0, L): bufC[i] <- bufA[i] + bufB[i];       # 2R + 1W
    for i in [0, L): bufA[i] <- bufA[i] + bufC[i] - bufB[i];  # 3R + 1W
```

- 5 reads + 2 writes per element per iteration — beyond the per-cycle
  structural peak (2 x 64b reads + 1 x 64b write), so the kernel is
  memory-structure-limited.
- `bufA`/`bufB` live in banks 0/1, `bufC` in bank 2 (`bank()`
  placement).
- All arithmetic is int16 wraparound, so the final `bufC` is exactly
reproducible: `C = (A0 * 2^(WARMUP+ITER-1) + B) mod 2^16`. The
  simulator path verifies the full `bufC` array; the hardware path
  verifies a compact per-PE (sum, xor) checksum (`grid.csum`) since
  fetching full arrays from a wafer is expensive.
- Per-PE 48-bit timer snapshots around the measured pass
  (`grid.timestamps`) feed `collect_burn_timings.py`.

Variance signal: identical work per PE means the `measured` heatmap
should be flat; spatial structure is hardware variance.

## Run

```bash
# simulator (inside the cerebras-env nix shell)
make test MODE=sim W=8 H=8 L=64 ITER=64 WARMUP=8

# hardware
make test MODE=wse WSE_JOB=mb-1 WSE_SERVER=http://IP:PORT \
    W=8 H=8 L=64 ITER=64
```

`OPS_PER_PE = ITER * L * 7` SRAM word accesses per PE in the measured
pass; the collector reports `sram_words/cycle/PE`.

## Knobs

| Knob | Meaning |
|---|---|
| `W H` | region size (PE count) |
| `L` | streamed array length in words (3 arrays must fit in 48KB) |
| `ITER` | measured iterations (work = `ITER*L*7` word accesses) |
| `WARMUP` | untimed warm-up iterations |
| `SIM_CYCLES` | simulator cycle budget |
