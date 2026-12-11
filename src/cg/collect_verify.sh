#!/usr/bin/env bash
# build + simulate + verify the reference cg at a few sizes and save one csv
# row per size; builds happen under build/, never in this dir
# run inside cerebras-env: ./collect_verify.sh OUT.csv [N] [W ...]
set -euo pipefail
OUT=${1:?usage: collect_verify.sh OUT.csv [N] [W ...]}
N=${2:-30}
shift $(( $# >= 2 ? 2 : 1 ))
SIZES=("$@")
[[ ${#SIZES[@]} -gt 0 ]] || SIZES=(6 10)

SRC=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
BUILD_ROOT=$(cd -- "$SRC/../.." && pwd)/build/cg
mkdir -p "$(dirname "$OUT")" "$BUILD_ROOT"
OUT=$(cd -- "$(dirname "$OUT")" && pwd)/$(basename "$OUT")

echo "grid_w,grid_h,pes_x,pes_y,problem_rows,problem_cols,iterations,cycles,cycles_per_iter,x_max_rel_err,r_max_rel_err,wafer_true_residual,numpy_true_residual,status" > "$OUT"

for W in "${SIZES[@]}"; do
    B=$BUILD_ROOT/W$W
    rm -rf "$B"
    mkdir -p "$B"
    # sources only, the shipped *.orig files stay behind
    cp "$SRC"/*.w "$SRC"/*.paint "$SRC"/input_generation.py \
       "$SRC"/verify_cg.py "$SRC"/run.sh "$B"/
    log=$(cd "$B" && ./run.sh "$W" "$W" "$N" 2>&1 || true)
    cycles=$(grep -oE '^cycles=[0-9]+' <<< "$log" | tail -1 | cut -d= -f2)
    errs=$(grep -E '^x: max rel err' <<< "$log")
    ex=$(sed -E 's/x: max rel err ([^ ]+) .*/\1/' <<< "$errs")
    er=$(sed -E 's/.*r: max rel err ([^ ]+).*/\1/' <<< "$errs")
    res=$(grep -E '^wafer' <<< "$log")
    rw=$(sed -E 's/.*= ([^ ]+) +numpy.*/\1/' <<< "$res")
    rn=$(sed -E 's/.*numpy = ([^ ]+).*/\1/' <<< "$res")
    status=$(grep -E '^(PASS|FAIL)$' <<< "$log" | tail -1)
    pes=$((W - 2))
    prob=$((pes * 8))
    iters=$((N - 1))
    cpi=$(python3 -c "print(f'{$cycles / $iters:.1f}')")
    echo "$W,$W,$pes,$pes,$prob,$prob,$iters,$cycles,$cpi,$ex,$er,$rw,$rn,${status:-ERROR}" >> "$OUT"
done
cat "$OUT"
