# memory-burn: per-PE SRAM bank streaming benchmark
#
# build, simulator and wafer plumbing is shared with the other burns in
# ../common/burn.mk and ../common/toolchain.mk; this file keeps only what
# is particular to memory-burn
SHELL := /bin/bash

BENCH_NAME := memory-burn

# ------------------------------------------------------------
# kernel parameters
#
# every PE performs ITER * L * 7 SRAM word accesses in the measured
# pass (5 reads + 2 writes per element per iteration), plus the same
# again in the untimed warm-up pass
# ------------------------------------------------------------

W ?= 8
H ?= 8
L ?= 64
ITER ?= 64
WARMUP ?= 8
BURN_PARAMS := L ITER WARMUP

# ------------------------------------------------------------
# timing collection and results
# ------------------------------------------------------------

TIMING_WORDS := 12
STAMPS := reference,warmup_end,start,stop
# SRAM word accesses per PE in the measured pass
OPS_PER_PE := $(shell python3 -c 'print($(ITER) * $(L) * 7)')
OPS_UNIT := sram_words

SIM_RESULT ?= out-sim-bufc.bin
WSE_RESULT ?= out-wse-csum.bin
SIM_RESULT_SYMBOL := grid.bufC
SIM_RESULT_ORDER := y x n
WSE_RESULT_SYMBOL := grid.csum
WSE_RESULT_BYTES = $(W) * $(H) * 2 * 2

VERIFY_ARGS = --w $(W) --h $(H) --l $(L) --warmup $(WARMUP) --iter $(ITER)
VERIFY_SIM = --actual $(SIM_RESULT)
VERIFY_WSE = --csum $(WSE_RESULT)

include $(or $(CEREBENCH_COMMON),$(abspath $(dir $(realpath $(firstword $(MAKEFILE_LIST))))../common))/burn.mk

help:
	@echo "memory-burn targets:"
	@echo "  make build"
	@echo "  make build-run"
	@echo "  make test MODE=sim"
	@echo "  make test MODE=wse WSE_JOB=<job> WSE_SERVER=http://IP:PORT"
	@echo "  make timings-sim"
	@echo "  make timings-wse WSE_JOB=<job>"
	@echo
	@echo "Common overrides:"
	@echo "  W=8 H=8 L=64 ITER=64 WARMUP=8"
	@echo "  SIM_CYCLES=400000 CLOCK_MHZ=850"

check-config:
	@test "$(W)" -ge 1 || { echo "W must be positive"; exit 1; }
	@test "$(H)" -ge 1 || { echo "H must be positive"; exit 1; }
	@test "$(L)" -ge 1 || { echo "L must be positive"; exit 1; }
	@test "$(ITER)" -ge 1 || { echo "ITER must be positive"; exit 1; }
	@test "$(WARMUP)" -ge 0 || { echo "WARMUP must be nonnegative"; exit 1; }
	@test $$(($(L) * 3 * 2 + 64)) -le 49152 || { \
		echo "L=$(L): 3 arrays of L int16 words exceed the 48KB per-PE SRAM"; \
		exit 1; }

print-config:
	@echo "ARCH=$(ARCH)"
	@echo "W=$(W)"
	@echo "H=$(H)"
	@echo "L=$(L)"
	@echo "ITER=$(ITER)"
	@echo "WARMUP=$(WARMUP)"
	@echo "SIM_CYCLES=$(SIM_CYCLES)"
	@echo "WSE_JOB=$(WSE_JOB)"
	@echo "WSE_SERVER=$(WSE_SERVER)"
