# cg-dotprod

One CG iteration's dot product plus AllReduce, with the reduction swappable.
Every variant shares the build (`bench.mk`), the layout (`bench.paint`), the
input generator and the collectors; only the two kernels differ:

```
kernels/chain/                      unfused chain reduction
kernels/two_phase/                  unfused XY two-phase reduction
kernels/partial_fusion_chain/       local dot fused into the chain (wrong for K > 1, see below)
kernels/partial_fusion_two_phase/   same for two-phase
```

## running

```bash
# simulation (inside cerebras-env)
make VARIANT=two_phase test MODE=sim W=16 H=16 M=4 N=16384

# hardware image + timing runs
make VARIANT=chain build-run W=512 H=512 M=1 N=262144
cd ../../build/cg-dotprod/chain && JOB=... ./run_timings.sh

make variants   # list them
```

`make` stages `BUILD_DIR` (default `build/cg-dotprod/<variant>`) with
symlinks to the sources here plus that variant's kernels, then runs the goal
there, so nothing is ever built inside `src/`. Edits here show up in the
build dir straight away. Reusing a build dir for another variant forces a
repaint. The staging lives in `../common/variants.mk` (shared with
`../allreduce`), and the paint / simulator / wafer plumbing in
`../common/toolchain.mk`.

M is the number of dot products (B), N is the global vector length, so the
per-PE length is K = N / (W*H). Each PE holds 2*B*K fp32 words, which has to
fit in its 48 KB of SRAM next to code and buffers (B*K up to ~5000).

## sweeps

- `bin/cerebench sweep cg-dotprod -p K=1,2,4 ...` - simulator or hardware
  sweeps through the shared runner
- `sweep_sim.py` - simulated (variant, grid, K, B) sweeps; one scratch build
  dir per config, deleted after its CSVs are saved, resumable
- `../../legacy/run_compare_CG-dotprod.py` / `../../legacy/run_CG_k_sweep.sh`
  - the older hardware sweep drivers

## known issue

The partial-fusion kernels give wrong dot products for every K > 1 (fine at
K = 1). The only change from the plain kernels is that the local dot loop and
the fabric receive share one loop body, so it looks like the vectorized dot
isn't finished when `value[i] + incoming` reads it. Hardware timings from
these variants at K > 1 aren't valid until that's fixed. `sweep_sim.py`
leaves them out unless asked for.
