# reference CG port

Port of the Cerebras-supplied Tungsten CG (`tutorial-cerebras/Tungsten_CG.tar`,
`CG/app/cg`) to the current toolchain in cerebras-env. It verifies against an
fp32 numpy CG to ~1e-6 (see below) and is the model for our fully fused CG:
every PE adds its local dot partial into the `hr` wavelet as it passes along
the row (`hr[] ←̟ dotout`), the right column (`forward.w`) chains the row sums
downwards, the bottom tile recolors to `bc` and the result floods back to
every PE. The SpMV is a 9-point stencil over an 8x8 tile per PE with halo
exchange; the grid interior is (W-2) x (H-2) PEs.

## run (inside cerebras-env)

```bash
./run.sh W H N          # e.g. ./run.sh 6 6 30 -> 29 CG iterations, 32x32 problem
```

`run.sh` paints, links, loads `b` and the stencil, simulates, pulls `x` and
`r` and runs `verify_cg.py` (numpy fp32 CG with the same update order).

| W x H | problem | iterations | cycles | cycles/iter | x rel err |
|---|---|---|---|---|---|
| 6 x 6 | 32 x 32 | 29 | 140136 | ~4830 | 3.7e-7 |
| 10 x 10 | 64 x 64 | 29 | 145800 | ~5030 | 1.1e-6 |

## what had to change

Toolchain:
- paint fails with `/dev/fd/5: invalid file format` unless `entrymap=`, `ps=`
  and `regiondump=` are all given (true for the tutorial examples too)
- `toolflag w liveness` is rejected, dropped
- `wlib.math.invsp` doesn't compile (`0x5f37 -c x` and `∸` both rejected), so
  `conjgrad.w` divides directly: `rsold / dotout`, `rsnew / rsold`
- `forward.w`: `∀i in [0,∞) v[] ← v[] + rx[]` fails type inference, and a
  single op that reads and writes the `v` queue trips the sim's instruction
  pre-check, so it is a `forever` loop that receives both operands first

Bugs in the shipped code (would hang or be wrong on any toolchain):
- `bounds_zero.w`: the four `forever dispatch` handlers were back to back, so
  only the first one (left shore) ever ran and the right/top/bottom shores
  never answered the halo exchange: deadlock. Now wrapped in `parallel {}`
- `bounds_zero.w`: shore replies were `hp`, the interior receives `sp`, so
  the edge columns waited for a second half-word. Now `sp` zeros
- `conjgrad.w`: `dotout ←̟ ...` accumulated on top of the previous broadcast
  result, so every dot after the first was off by (#PEs x previous dot).
  `dotout ← 0.0` before each local dot

The `*.orig` files are the shipped versions. `verify_cg.py` and `run.sh` are
new (the original only plotted the result).
