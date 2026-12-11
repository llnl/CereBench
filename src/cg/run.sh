#!/usr/bin/env bash
# build + sim + verify the reference cg port: ./run.sh W H N [simfabric args...]
set -euo pipefail
W=$1 H=$2 N=$3; shift 3
X=$(( (W - 2) * 8 ))
rm -f bench.obj
paint arch=sdr source=bench.paint image=bench.obj map=bench.map note=bench.note \
    entrymap=bench.entry ps=bench.ps regiondump=bench-region.json \
    set W=$W set H=$H set N=$N
milink image=bench.obj out=bench.obj map=bench.map note=bench.note
weight image=bench.obj map=bench.map note=bench.note
cp bench.obj bench.img
python3 input_generation.py --X $X --Y $X > /dev/null
miset image=bench.img out=bench.img map=bench.map symbol=conjgrad.b order='y yy x xx _word' data=x.bin
miset image=bench.img out=bench.img map=bench.map symbol=conjgrad.A order='r s _word' data=A.bin
mielf image=bench.img elf=bench.elf
simfabric elf=bench.elf core=bench.elf-core cycles=2000000 "$@" > sim.log 2>&1 || true
grep -oE 'cycles=[0-9]+' sim.log | tail -1
elfmi image=bench.core elf=bench.elf-core
miget image=bench.core map=bench.map symbol=conjgrad.x order='y yy x xx _word' data=x_out.bin
miget image=bench.core map=bench.map symbol=conjgrad.r order='y yy x xx _word' data=r_out.bin
python3 verify_cg.py --rows $X --cols $X --n $N --x x_out.bin --r r_out.bin
