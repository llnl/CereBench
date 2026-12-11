# cerebench

Benchmark suite for Cerebras wafer-scale engines (WSE), built on the Tungsten/Paint toolchain (`paint -> milink -> weight -> mielf -> simfabric -> elfmi -> miget` for simulation, `csclient` bundle/job workflow for hardware). 
The command, `cerebench` interfaces with the suite. 
Can be run on simulator or on the wafer with `--target sim|hw`.

## Layout

- `src/`: benchmark sources, one directory each (Tungsten kernels `.w`,
  fabric layout `.paint`, `Makefile`, input generators, verifiers,
  collectors).
  - `src/common/`: the shared make code. `toolchain.mk` holds the paint /
    link / simfabric / csclient plumbing, `burn.mk` the burn family,
    `variants.mk` the out-of-tree builds for benchmarks with several
    kernel variants.
- `benchmarks/`: each benchmark has a TOML config (parameters, size presets,
  simulator and hardware steps, what to keep, how to summarize).
- `sites/`: one TOML per machine (how to enter its environment, which
  targets it has, its make settings). Picked from the hostname, or with
  `--site` / `CEREBENCH_SITE`.
- `cerebench/`, `bin/cerebench`: the runner.
- `spack/`: Spack package repo and a Kingfisher environment.
- `tools/`: deck generator, variance plots, hardware lifecycle timing.
- `legacy/`: the drivers cerebench replaced (`run_experiments.py`,
  `run_compare_allreduce.py`, `run_compare_CG-dotprod.py`,
  `run_CG_k_sweep.sh`). Their paths point at the new layout, but they
  haven't been re-run since the move.
- `build/`: disposable build trees. `results/`: one timestamped
  directory per cerebench run.

## Benchmarks

| Benchmark | Layer | Stresses | Measured |
|---|---|---|---|
| `compute-burn` | micro | FP32 multiply-add datapath, no communication | cycles for a fixed FMA count, per PE |
| `compute-burn-hp` | micro | the same with fp16 | cycles per PE |
| `memory-burn` | micro | per-PE SRAM banks (2 reads + 1 write streamed across 3 banks) | cycles for a fixed word count, per PE |
| `fabric-burn` | micro | fabric links and routers (every PE exchanges with all 4 neighbours) | cycles per exchange, per PE |
| `ping-pong` | micro | point-to-point fabric across DIST relay PEs | round trips vs distance and message size |
| `latency-heatmap` | micro | messages from a centre PE to probe PEs | per-target round-trip map |
| `address-map` | probe | the SDR config address space | what every config word holds; see `src/address-map/README.md` |
| `allreduce` | collective | standalone AllReduce, `VARIANT=chain\|two_phase` | first PE start to last PE end |
| `cg-dotprod` | kernel | CG's dot product + AllReduce, `VARIANT=chain\|two_phase\|partial_fusion_chain\|partial_fusion_two_phase` | dot-product total and its parts |
| `cg` | mini-app | full CG on a 9-point stencil (Cerebras example, fixed) | cycles, error against numpy |

`bin/cerebench info <name>` prints a benchmark's spec, parameters, sizes and
steps.

### Full-throttle hardware variance ("burn" family)

These benchmarks run **every PE in the allocated region simultaneously
at maximum sustained intensity** on one hardware resource, and record a
per-PE 48-bit hardware-timer snapshot so spatial variance between PEs,
regions, dies, and wafers can be quantified.

Each burn kernel:

1. self-initialises operands from its injected (x, y) coordinates so
   every PE computes a distinct, host-verifiable checksum,
2. runs an untimed warm-up pass (thermal/pipe equalisation),
3. records 48-bit free-running-timer snapshots
   (`timerreg` at `0x7b30`, started via `timercontrolreg` at `0x7b34`)
   around the measured pass,
4. writes a `done` flag and a result checksum that the host verifies
   against a NumPy reference model.

The collector (`collect_burn_timings.py` in each benchmark directory)
reassembles the 48-bit counters, auto-detects the counter direction,
computes wraparound-safe per-PE durations, and reports
mean/pstdev/CV/min/max/p5/p50/p95 plus a spatial heatmap CSV and the
location of the extrema PEs.

#### Hardware-variance measurement protocol

When running the burn family on real hardware:

1. **Warm the wafer first.** Physical wafers are brought up via a
   space-filling curve and start with sizable per-core deltas. Run a
   full-region collective (e.g. the cg-dotprod allreduce) or several
   warm-up iterations of the burn itself before trusting any
   measurement. Every burn kernel also has an in-kernel untimed
   `WARMUP` pass.
2. **Wipe between programs.** The `csclient ... wipe` step in the
   Makefiles clears residual data, weights, and routes; never skip it
   between different programs on the same bundle.
3. **Repeat runs.** Use `--runs` / repeated `make test MODE=wse` and
   compare run-to-run (temporal) variance against the per-PE (spatial)
   variance before attributing spread to hardware.
4. **Record the wafer.** `WSE_WAFER` (default `xs20863`) selects the
   physical wafer; keep it in the result directory name or
   `run.json` for cross-chip comparisons.
5. **Watch the power band.** The WSE idles near 19.7 kW with ~23 kW
   peak; sustained full-throttle runs will approach thermal limits and
   the hardware injects thermal no-op cycles. Long `ITER`/`NITER`
   values probe that regime deliberately — document the intent when
   comparing short vs long runs.

## Running

```bash
bin/cerebench list                      # benchmarks and sites
bin/cerebench doctor                    # tools, numpy, wafer server
bin/cerebench run compute-burn --target sim --size quick
bin/cerebench run cg-dotprod --target hw -p VARIANT=two_phase -p K=2 -p B=1
bin/cerebench sweep cg-dotprod --target sim -p VARIANT=chain,two_phase -p K=1,2,4
bin/cerebench report                    # every summary.csv into results/all-results.csv
```

- `cerebench` finds the site from the hostname and, if the Cerebras tools
  aren't on PATH yet, re-runs itself inside that site's environment (the
  nix flake here, `Environment/bars-kingfisher.sh` on Kingfisher).
- Every configuration builds in a fresh directory under
  `build/cerebench/`.
- Results go to `results/<stamp>_<benchmark>_<target>/`: `run.json`
  (parameters, tool paths, site), `summary.csv`, and `configs/<tag>/` with
  the log and the benchmark's output files.
- Re-using `--results-dir` resumes a sweep.
- On hardware, a run queues one wafer job and cancels it at the end
  unless you passed `--job` or `--keep-job`.
- `--dry-run` prints every step without running anything.

The Makefiles still work on their own, e.g. inside the nix shell:

```bash
CEREBRAS_ENV=/path/to/cerebench_private/cerebras-env \
nix run /path/to/cerebench_private/cerebras-env -- \
  -c 'cd src/compute-burn && make test MODE=sim'

make -C src/cg-dotprod VARIANT=two_phase test MODE=sim W=16 H=16 M=4 N=1024
make test MODE=wse WSE_JOB=my-job WSE_SERVER=http://IP:PORT
```

### Kingfisher

1. Put this checkout and `cerebench_private/Environment` on the login node,
   and run `make venv` once in `Environment/`.
2. Check `hostname` against the patterns in `sites/kingfisher.toml`; fix
   them, or run with `--site kingfisher`. Set `CEREBENCH_ENV_DIR` if
   `Environment/` isn't at `~/cerebench_private/Environment`.
3. `bin/cerebench doctor` should find csclient and reach the wafer server
   (`http://localhost:8080`).
4. Start small: `bin/cerebench run compute-burn --target hw --size quick`.

### Spack

`spack/` has a package repo (`cerebench`, plus `cerebras-toolchain`, which
can only be an external since the SDK isn't distributed yet) and an
environment for Kingfisher that builds this checkout:

```bash
spack env activate spack/environments/kingfisher
spack install
cerebench doctor
```

The environment is built for Spack 1.2.2. The installed package puts `src/`, `benchmarks/`, `sites/` and
`tools/` under `<prefix>/share/cerebench` and sets `CEREBENCH_ROOT` there.
Runs then write to `./cerebench-work` (or `CEREBENCH_WORK`).

### Plots

Per-PE variance figures (spatial heatmap + distribution per duration
column) from any results tree or benchmark directory. Figures are
paper-sized (7.2 in two-column width, 300 dpi), use the seaborn
`paper` theme, and colourblind-safe palettes (Okabe-Ito derived
`colorblind` palette for lines/fills, blue-white-red `vlag` diverging
map for heatmaps — chosen over red/green maps so hue stays
distinguishable under deuteranopia/protanopia). seaborn isn't part of
the cerebras-env venv, so pull it in from nixpkgs:

```bash
nix-shell -p 'python311.withPackages (ps: [ ps.seaborn ])' --run \
  'python3 tools/plot_burn_variance.py results/<run>'             # a cerebench run, or results/
nix-shell -p 'python311.withPackages (ps: [ ps.seaborn ])' --run \
  'python3 tools/plot_burn_variance.py src/fabric-burn'            # a single benchmark

# useful options: --clock-mhz 850, --font-scale 1.25, --output-dir DIR
```
