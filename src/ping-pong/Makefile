# ping-pong: the west PE sends NUM_MSGS messages of tensor_size words east
# across DIST relay PEs and each one is echoed back; the returned data has to
# match what was sent
#
# paint / link / simfabric / csclient plumbing comes from ../common/toolchain.mk
SHELL := /bin/bash

BENCH_NAME := latency-test
BENCH_SRC  := $(BENCH_NAME).paint

tensor_size ?= 1
DIST ?= 0
NUM_MSGS ?= 1

FETCH_SYMBOL ?= west.a

SIM_CYCLES ?= 20000

WSE_JOB_PREFIX := $(BENCH_NAME)-run
WSE_WIDTH    ?= 10
WSE_HEIGHT   ?= 10
WSE_LIFETIME ?= 600
WSE_RUN_WAIT := 5

CONFIG_VARS := tensor_size DIST NUM_MSGS
PAINT_SETS := tensor_size DIST NUM_MSGS

.DEFAULT_GOAL := all

include $(or $(CEREBENCH_COMMON),$(abspath $(dir $(realpath $(firstword $(MAKEFILE_LIST))))../common))/toolchain.mk

MAP_SYMS := $(shell awk '/^[A-Za-z0-9_.-]+[[:space:]]+\[/ { print $$1 }' $(BENCH_MAP) 2>/dev/null | sed 's/[[:space:]]*$$//' | sort -u)
DATA_SYMS := $(shell awk '/^(west|east)\.a[[:space:]]+\[/ { print $$1 }' $(BENCH_MAP) 2>/dev/null | sort -u)

.PHONY: all help check-config build build-run sim wse wse-run test clean \
        show-symbols extract-all extract-all-text-img extract-all-text-sim \
        extract-data-text-img extract-data-text-sim

all: test

help:
	@echo "Targets:"
	@echo "  make build"
	@echo "  make sim"
	@echo "  make wse WSE_JOB=<unique-name>"
	@echo "  make test MODE=sim"
	@echo "  make test MODE=wse WSE_JOB=<unique-name>"
	@echo "  make show-symbols"
	@echo "  make extract-all"
	@echo "  make extract-all-text-img"
	@echo "  make extract-all-text-sim"
	@echo "  make extract-data-text-img"
	@echo "  make extract-data-text-sim"
	@echo "  make clean"
	@echo
	@echo "Common overrides:"
	@echo "  FETCH_SYMBOL=west.a"
	@echo "  WSE_JOB=$(BENCH_NAME)-run-$$(date +%s)"
	@echo "  WSE_SERVER=http://IP:PORT"

check-config:
	@test "$(tensor_size)" -ge 1 || { echo "tensor_size must be positive"; exit 1; }
	@test "$(DIST)" -ge 0 || { echo "DIST must be nonnegative"; exit 1; }
	@test "$(NUM_MSGS)" -ge 1 || { echo "NUM_MSGS must be positive"; exit 1; }

sim: out-sim.bin

wse: out-wse.bin

test: test/$(MODE)

test/sim: out-ref.bin out-sim.bin
	cmp $^

test/wse: out-ref.bin out-wse.bin
	cmp $^

clean:
	rm -f $(CONFIG_STAMP) $(PAINT_STAMP) $(LINK_STAMP) \
	      $(BENCH_OBJ) $(BENCH_IMG) $(BENCH_IMG_RUN) $(BENCH_MAP) $(BENCH_NOTE) \
	      $(BENCH_ENTRY) $(BENCH_PS) $(BENCH_REGION) $(BENCH_LISTING) \
	      $(BENCH_ELF) $(BENCH_ELF_CORE) $(BENCH_CORE) \
	      $(BENCH_NAME)-sim.log $(BENCH_NAME)-sim-err.log \
	      out-ref.bin out-sim.bin out-wse.bin result.zip bundle.json
	rm -rf out_hw out_map out_text_img out_text_sim out_data_text_img out_data_text_sim

# nothing to load: the run image is the linked image as is
$(BENCH_IMG_RUN): $(BENCH_IMG)
	cp $(BENCH_IMG) $(BENCH_IMG_RUN)

out-ref.bin: ref.py $(CONFIG_STAMP)
	python3 ref.py $@ $(tensor_size) $(DIST) $(NUM_MSGS)

out-sim.bin: $(BENCH_CORE) $(BENCH_MAP)
	miget image=$(BENCH_CORE) map=$(BENCH_MAP) symbol=$(FETCH_SYMBOL) data=$@

# the run itself is wse-run from toolchain.mk; then pause and fetch
out-wse.bin: wse-run $(BENCH_MAP)
	rm -f result.zip
	rm -rf out_hw
	mkdir -p out_hw
	CSRTSERV=$(WSE_SERVER) csclient job -bn $(WSE_JOB) -r main_compute pause fetch="symbol=$(FETCH_SYMBOL) savepath=result.zip map=$(BENCH_MAP)"
	unzip -o result.zip -d out_hw
	@f=$$(find out_hw -maxdepth 1 -type f \( -name '$(FETCH_SYMBOL)' -o -name '$(FETCH_SYMBOL).bin' -o -name '*_$(FETCH_SYMBOL).bin' \) | head -n 1); \
	if [ -n "$$f" ]; then \
		echo "Using fetched file: $$f"; \
		cp "$$f" $@; \
	else \
		echo "Could not find fetched WSE output for symbol $(FETCH_SYMBOL) in out_hw"; \
		echo "Contents of out_hw:"; \
		ls -la out_hw; \
		exit 1; \
	fi

extract-all: $(BENCH_IMG) $(BENCH_MAP)
	rm -rf out_map
	mkdir -p out_map
	for s in $(MAP_SYMS); do \
		echo "Extracting $$s from $(BENCH_IMG)"; \
		miget image=$(BENCH_IMG) map=$(BENCH_MAP) symbol=$$s data=out_map/$${s}.bin || true; \
	done

extract-all-text-img: $(BENCH_IMG) $(BENCH_MAP)
	rm -rf out_text_img
	mkdir -p out_text_img
	for s in $(MAP_SYMS); do \
		echo "Extracting $$s from $(BENCH_IMG) as text"; \
		miget image=$(BENCH_IMG) map=$(BENCH_MAP) symbol=$$s text data=out_text_img/$${s}.txt || true; \
	done

extract-all-text-sim: $(BENCH_CORE) $(BENCH_MAP)
	rm -rf out_text_sim
	mkdir -p out_text_sim
	for s in $(MAP_SYMS); do \
		echo "Extracting $$s from $(BENCH_CORE) as text"; \
		miget image=$(BENCH_CORE) map=$(BENCH_MAP) symbol=$$s text data=out_text_sim/$${s}.txt || true; \
	done

extract-data-text-img: $(BENCH_IMG) $(BENCH_MAP)
	rm -rf out_data_text_img
	mkdir -p out_data_text_img
	for s in $(DATA_SYMS); do \
		echo "Extracting $$s from $(BENCH_IMG) as text"; \
		miget image=$(BENCH_IMG) map=$(BENCH_MAP) symbol=$$s text data=out_data_text_img/$${s}.txt; \
	done

extract-data-text-sim: $(BENCH_CORE) $(BENCH_MAP)
	rm -rf out_data_text_sim
	mkdir -p out_data_text_sim
	for s in $(DATA_SYMS); do \
		echo "Extracting $$s from $(BENCH_CORE) as text"; \
		miget image=$(BENCH_CORE) map=$(BENCH_MAP) symbol=$$s text data=out_data_text_sim/$${s}.txt; \
	done
