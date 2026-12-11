# compute-burn-hp: per-PE fp16 compute saturation benchmark
#
# build, simulator and wafer plumbing is shared with the other burns in
# ../common/burn.mk and ../common/toolchain.mk; this file keeps only what
# is particular to compute-burn-hp
SHELL := /bin/bash

BENCH_NAME := compute-burn-hp

# ------------------------------------------------------------
# kernel parameters
#
# every PE performs ITER * K fp16 fused multiply-accumulates in the
# measured pass (plus WARMUP * K in the untimed warm-up pass)
# ------------------------------------------------------------

W ?= 8
H ?= 8
K ?= 32
ITER ?= 64
WARMUP ?= 8
BURN_PARAMS := K ITER WARMUP

# ------------------------------------------------------------
# timing collection and results
# ------------------------------------------------------------

TIMING_WORDS := 12
STAMPS := reference,warmup_end,start,stop
# FP32 operations per PE in the measured pass (1 mul + 1 add per element)
OPS_PER_PE := $(shell python3 -c 'print($(ITER) * $(K) * 2)')
OPS_UNIT := flops

SIM_RESULT ?= out-sim-result.bin
WSE_RESULT ?= out-wse-result.bin
SIM_RESULT_SYMBOL := grid.result
SIM_RESULT_ORDER := y x n
WSE_RESULT_SYMBOL := grid.result
WSE_RESULT_BYTES = $(W) * $(H) * 2

VERIFY_ARGS = --w $(W) --h $(H) --k $(K) --iter $(ITER)
VERIFY_SIM = --actual $(SIM_RESULT)
VERIFY_WSE = --actual $(WSE_RESULT)

include $(or $(CEREBENCH_COMMON),$(abspath $(dir $(realpath $(firstword $(MAKEFILE_LIST))))../common))/burn.mk

help:
	@echo "compute-burn-hp targets:"
	@echo "  make build"
	@echo "  make build-run"
	@echo "  make test MODE=sim"
	@echo "  make test MODE=wse WSE_JOB=<job> WSE_SERVER=http://IP:PORT"
	@echo "  make timings-sim"
	@echo "  make timings-wse WSE_JOB=<job>"
	@echo
	@echo "Common overrides:"
	@echo "  W=8 H=8 K=32 ITER=64 WARMUP=8"
	@echo "  SIM_CYCLES=400000 CLOCK_MHZ=850"

check-config:
	@test "$(W)" -ge 1 || { echo "W must be positive"; exit 1; }
	@test "$(H)" -ge 1 || { echo "H must be positive"; exit 1; }
	@test "$(K)" -ge 1 || { echo "K must be positive"; exit 1; }
	@test "$(ITER)" -ge 1 || { echo "ITER must be positive"; exit 1; }
	@test "$(WARMUP)" -ge 0 || { echo "WARMUP must be nonnegative"; exit 1; }

print-config:
	@echo "ARCH=$(ARCH)"
	@echo "W=$(W)"
	@echo "H=$(H)"
	@echo "K=$(K)"
	@echo "ITER=$(ITER)"
	@echo "WARMUP=$(WARMUP)"
	@echo "SIM_CYCLES=$(SIM_CYCLES)"
	@echo "WSE_JOB=$(WSE_JOB)"
	@echo "WSE_SERVER=$(WSE_SERVER)"
