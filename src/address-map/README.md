# address-map

Reads the SDR config address space back from every PE, using the decoded
address map in `sdr-addr-map.txt` (dumped from the SDR tile library's config
table, see the file's header). It is a probe, not a performance benchmark:
it tells you which ranges a kernel can read, what they hold, and whether the
names in the map behave like what they say.

## what it does

`gen_probe.py` turns the map into `probe.w`. Every PE reads the chosen ranges
into `dump[]`, spins `SPIN` iterations, then reads them all again. The only
write is the timer start (`0x7b34 <- 4`) that every cerebench kernel already
does. `report.py` then compares the two reads and the PEs.

| `SET` | ranges | words per read |
|---|---|---|
| `safe` (default) | timer, perf-counter block, power block, `FAB_ROW_ID`, `FAB_COL_ID` | 36 |
| `named` | every named range except `MAIN_MEM` | 416 |
| `all` | `named` plus the unnamed (`?`) ranges | 954 |

`named` and `all` leave out seven ranges the simulator refuses to read (see
below). `EXCLUDE="DCACHE 0x7800"` drops more ranges by name or start
address. `ONLY="TSC FAB_ROW_ID"` probes just those, whatever the set.

## running it

```
make test MODE=sim W=4 H=4 SET=all
make scan SET=all                 # one 2x2 simulator run per range
make test MODE=wse W=4 H=4 SET=safe WSE_JOB=<job>

bin/cerebench run address-map --target sim --size quick
bin/cerebench run address-map --target hw --size quick
```

W and H have to be at least 2: a 1-wide grid has no x (or y) dimension in
the symbol map, and the results are read back with `order="y x n"`.

## outputs

- `registers-sim.csv` / `registers-wse.csv`: one row per word with
  - the value on PE (0,0) in each read;
  - how many distinct values the PEs read;
  - `pattern`: `same`, `x+c`, `y+c` (follows the PE's x or y plus a
    constant) or `per-pe`;
  - on how many PEs the word changed between the reads.
- `checks-*.csv`. The run fails if any of these fails:
  - every PE finished;
  - the map puts `TSC` at `0x7b30`, the timer every kernel here uses;
  - the timer moves between the reads;
  - `FAB_COL_ID` steps one per PE in x and `FAB_ROW_ID` one per PE in y.
- `ranges-sim.csv` from `make scan`: for each range, `ok`, or the
  simulator's FATAL message.

## simulator results (2026-12-11, local cerebras-env)

4 x 3 grid, `SET=all`: every check passes, and 948 of the 954 words read the
same on every PE.

| register | reads | consistent with |
|---|---|---|
| `FAB_COL_ID`, `FAB_ROW_ID` | x, y (offset 0) | the PE's column and row in the region |
| `TSC[0..2]` | different per PE, moves by the same number of cycles on every PE | a free-running 48-bit timer |
| `TSC[3]` | different per PE, does not move | not part of the 48-bit count; unknown |
| `MAIN_THRD_IP` | 0x0e1c in the first read, 0x0c4a in the second | the main thread's instruction pointer (the two reads sit at different code addresses) |
| `SP` | 0x6000 | a stack starting just past the end of `MAIN_MEM` (0x5fff) |
| `ENTPT` | 0x08d0 | an entry point |
| `SDR_JMP_TARG[0]`, `0x7e00` | 0 in the first read, nonzero in the second | something the kernel's own control flow sets |
| `PERF_CNT_CTRL` | 4 | the timer start the kernel writes |

`make scan SET=all` reads 111 of the 118 ranges. The simulator stops on the
other seven, which is why `named` and `all` leave them out:

| range | simfabric says |
|---|---|
| `XDSR`, `STR`, `SRC0_DSR`, `SRC1_DSR`, `DST_DSR` | `Reading CFG[7d40] (XDSR) not allowed for SRC1, U0` (same message for each) |
| `0x72fe`, `0x72ff` (unnamed) | assertion failure in `read_exsrc` |

## hardware

Not run on hardware yet. Hardware runs default to `SET=safe`, but even those
registers have only been read on the simulator so far; only the timer has
been read on the wafer. Start small (the `quick` preset is 4 x 4). On the
wafer, expect `FAB_COL_ID` and `FAB_ROW_ID` to carry the region's offset
(`x + c`, `y + c`); the check allows any constant offset.
