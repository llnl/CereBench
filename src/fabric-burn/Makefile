# fabric-burn: all-PE fabric saturation benchmark
#
# build, simulator and wafer plumbing is shared with the other burns in
# ../common/burn.mk and ../common/toolchain.mk; this file keeps only what
# is particular to fabric-burn
SHELL := /bin/bash

BENCH_NAME := fabric-burn

# ------------------------------------------------------------
# kernel parameters
#
# every interior PE performs NITER 4-way neighbour exchanges in the
# measured pass (4 sends + 4 receives per iteration), plus WARMUP
# exchanges in the untimed warm-up pass. The allocated region is
# (W+2) x (H+2): the outer shore ring runs the moat kernel.
# ------------------------------------------------------------

W ?= 8
H ?= 8
NITER ?= 64
WARMUP ?= 8
BURN_PARAMS := NITER WARMUP

WSE_WIDTH    ?= $(shell python3 -c 'print($(W) + 2)')
WSE_HEIGHT   ?= $(shell python3 -c 'print($(H) + 2)')

# ------------------------------------------------------------
# timing collection and results
# ------------------------------------------------------------

TIMING_WORDS := 15
STAMPS := reference,warmup_end,start,mid,stop
# fabric wavelets per PE in the measured pass (4 sends + 4 recvs)
OPS_PER_PE := $(shell python3 -c 'print($(NITER) * 8)')
OPS_UNIT := wavelets

SIM_RESULT ?= out-sim-result.bin
WSE_RESULT ?= out-wse-result.bin
SIM_RESULT_SYMBOL := grid.result
SIM_RESULT_ORDER := y x n _word
WSE_RESULT_SYMBOL := grid.result
WSE_RESULT_BYTES = $(W) * $(H) * 4

VERIFY_ARGS = --w $(W) --h $(H) --iter $(NITER)
VERIFY_SIM = --actual $(SIM_RESULT)
VERIFY_WSE = --actual $(WSE_RESULT)

include $(or $(CEREBENCH_COMMON),$(abspath $(dir $(realpath $(firstword $(MAKEFILE_LIST))))../common))/burn.mk

help:
	@echo "fabric-burn targets:"
	@echo "  make build"
	@echo "  make build-run"
	@echo "  make test MODE=sim"
	@echo "  make test MODE=wse WSE_JOB=<job> WSE_SERVER=http://IP:PORT"
	@echo "  make timings-sim"
	@echo "  make timings-wse WSE_JOB=<job>"
	@echo
	@echo "Common overrides:"
	@echo "  W=8 H=8 NITER=64 WARMUP=8   (region is (W+2) x (H+2))"
	@echo "  SIM_CYCLES=400000 CLOCK_MHZ=850"

check-config:
	@test "$(W)" -ge 1 || { echo "W must be positive"; exit 1; }
	@test "$(H)" -ge 1 || { echo "H must be positive"; exit 1; }
	@test "$(NITER)" -ge 2 || { echo "NITER must be at least 2"; exit 1; }
	@test "$(WARMUP)" -ge 0 || { echo "WARMUP must be nonnegative"; exit 1; }

print-config:
	@echo "ARCH=$(ARCH)"
	@echo "W=$(W) (interior)"
	@echo "H=$(H) (interior)"
	@echo "region=(W+2)x(H+2)=$(WSE_WIDTH)x$(WSE_HEIGHT)"
	@echo "NITER=$(NITER)"
	@echo "WARMUP=$(WARMUP)"
	@echo "SIM_CYCLES=$(SIM_CYCLES)"
	@echo "WSE_JOB=$(WSE_JOB)"
