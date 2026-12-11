# fabric-burn

All-PE fabric saturation benchmark. Every interior PE of a `W x H`
grid exchanges a fixed value with **all four cardinal neighbours on
every iteration**, using colorpair swap routing (4 sends + 4 receives
per PE per iteration), so every fabric link and router port in the
region carries traffic continuously:

```
repeat NITER times:
    parallel { send v right/left/up/down; recv from left/right/below/above }
    sum += u_l + u_r + u_b + u_t
```

- The allocated region is `(W+2) x (H+2)`: the outer shore ring runs
  `moat.w`, which absorbs edge traffic by replying zero, so every
  interior exchange is symmetric and no edge PEs stall.
- `v` is a multiple of 1/16 derived from the PE's injected `(x, y)`,
  and received values are too — the accumulated `sum` stays an exact
  dyadic fp32 value, verified **exactly** by `verify.py`
  (`result = NITER * sum of neighbour values`, zero outside the grid).
- Timestamps: reference / warmup end / measured start / **mid**
  (`NITER/2`) / measured stop — the mid stamp separates the ramp-up
  transient from steady state.
- Per-PE 48-bit timer snapshots feed `collect_burn_timings.py`.

Variance signal: in steady state every PE should complete an exchange
in the same number of cycles. Per-PE cycles/iteration differences,
spatial patterns (die boundaries add a few cycles per hop), or
first-half vs second-half drift (thermal) are the hardware variance
signals this benchmark isolates.

## Run

```bash
# simulator (inside the cerebras-env nix shell)
make test MODE=sim W=8 H=8 NITER=64 WARMUP=8

# hardware
make test MODE=wse WSE_JOB=fb-1 WSE_SERVER=http://IP:PORT \
    W=8 H=8 NITER=64
```

`OPS_PER_PE = NITER * 8` wavelets per PE in the measured pass; the
collector reports `wavelets/cycle/PE` and the per-PE
`cycles per exchange iteration` (divide `measured` by `NITER`).

## Knobs

| Knob | Meaning |
|---|---|
| `W H` | interior grid size (region is `(W+2) x (H+2)`) |
| `NITER` | measured exchange iterations |
| `WARMUP` | untimed warm-up iterations |
| `SIM_CYCLES` | simulator cycle budget |
