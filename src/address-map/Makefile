# address-map: reads the decoded SDR config address map back from every PE
#
# gen_probe.py turns sdr-addr-map.txt into probe.w, which reads the chosen
# ranges twice, SPIN iterations apart; report.py then says which words are
# the same everywhere, follow x or y, differ per PE, or change between the
# passes, and checks the timer and the fabric row/col ids
#
#   make test MODE=sim W=4 H=4 SET=all
#   make test MODE=wse W=4 H=4 SET=safe WSE_JOB=<job>
#
# paint / link / simfabric / csclient plumbing comes from ../common/toolchain.mk
SHELL := /bin/bash

BENCH_NAME := address-map

W ?= 4
H ?= 4
# which ranges to read: safe, named or all (see gen_probe.py)
SET ?= safe
# ranges to leave out, by name or start address, e.g. "DCACHE 0x7800"
EXCLUDE ?=
# probe only these ranges (names or start addresses), whatever SET says
ONLY ?=
SPIN ?= 64

SIM_CYCLES ?= 200000

CONFIG_VARS := W H SET EXCLUDE ONLY SPIN
PAINT_SETS := W H SPIN

.DEFAULT_GOAL := all

include $(or $(CEREBENCH_COMMON),$(abspath $(dir $(realpath $(firstword $(MAKEFILE_LIST))))../common))/toolchain.mk

PROBE_STAMP := .probe-stamp

.PHONY: all help check-config build build-run sim scan wse test test/sim test/wse \
        wse-queue wse-program wse-exec wse-run fetch-wse-results \
        show-symbols force-rebuild clean

all: test

help:
	@echo "Targets:"
	@echo "  make test MODE=sim"
	@echo "  make test MODE=wse WSE_JOB=<job>"
	@echo "  make build-run"
	@echo "  make force-rebuild"
	@echo "  make clean"
	@echo
	@echo "Overrides:"
	@echo "  W=4 H=4 SPIN=64"
	@echo "  SET=safe | named | all"
	@echo "  EXCLUDE=\"DCACHE 0x7800\"  ONLY=\"TSC FAB_ROW_ID\""
	@echo
	@echo "  make scan SET=all   one simulator run per range: readable or not"

check-config:
	@# a 1-wide grid has no x (or y) dimension in the map, and miget needs both
	@test "$(W)" -ge 2 || { echo "W must be at least 2"; exit 1; }
	@test "$(H)" -ge 2 || { echo "H must be at least 2"; exit 1; }
	@test "$(SPIN)" -ge 1 || { echo "SPIN must be positive"; exit 1; }
	@case "$(SET)" in safe|named|all) ;; \
		*) echo "SET must be safe, named or all"; exit 1 ;; esac

# ------------------------------------------------------------
# the probe kernel, written from the map
# ------------------------------------------------------------

$(PROBE_STAMP): gen_probe.py sdr-addr-map.txt $(CONFIG_STAMP)
	python3 gen_probe.py --set $(SET) --exclude "$(EXCLUDE)" --only "$(ONLY)"
	touch $@

probe.w layout.csv probe-words.txt: $(PROBE_STAMP)

# paint has to see the kernel even on a first build, before it exists
$(PAINT_STAMP): probe.w

# nothing to load: the run image is the linked image as is
$(BENCH_IMG_RUN): $(BENCH_IMG)
	cp $(BENCH_IMG) $(BENCH_IMG_RUN)

# ------------------------------------------------------------
# simulation
# ------------------------------------------------------------

out-sim-dump.bin: $(BENCH_CORE) $(BENCH_MAP)
	miget image=$(BENCH_CORE) map=$(BENCH_MAP) \
		symbol=grid.done order="y x n" data=out-sim-done.bin
	miget image=$(BENCH_CORE) map=$(BENCH_MAP) \
		symbol=grid.dump order="y x n" data=$@

sim: out-sim-dump.bin

test: test/$(MODE)

test/sim: out-sim-dump.bin layout.csv
	python3 report.py --w $(W) --h $(H) \
		--dump out-sim-dump.bin --done out-sim-done.bin \
		--registers registers-sim.csv --checks checks-sim.csv

# one probe per range in SET, on a 2x2 grid in scan/, to see which ranges the
# simulator can read at all
scan: gen_probe.py sdr-addr-map.txt
	python3 scan_ranges.py --set $(SET) --out ranges-sim.csv

# ------------------------------------------------------------
# hardware
# ------------------------------------------------------------

wse: out-wse-dump.bin

out-wse-dump.bin: wse-run $(BENCH_MAP)
	$(MAKE) --no-print-directory fetch-wse-results \
		WSE_JOB="$(WSE_JOB)" \
		WSE_SERVER="$(WSE_SERVER)"

fetch-wse-results: $(BENCH_MAP) probe-words.txt
	@set -eu; \
	fetch_one() { \
		symbol="$$1"; output="$$2"; expected="$$3"; \
		tag=$$(printf '%s' "$$symbol" | tr './' '__'); \
		dir="out_hw/$$tag"; \
		zip="out_hw/$$tag.zip"; \
		mkdir -p "$$dir"; \
		rm -f "$$zip"; \
		echo "Fetching $$symbol"; \
		CSRTSERV="$(WSE_SERVER)" csclient job \
			-bn "$(WSE_JOB)" \
			-r main_compute \
			pause \
			fetch="symbol=$$symbol savepath=$$zip map=$(BENCH_MAP)"; \
		unzip -oq "$$zip" -d "$$dir"; \
		file=$$(find "$$dir" -type f -print -quit); \
		test -n "$$file" || { \
			echo "No data found for $$symbol"; exit 1; \
		}; \
		cp "$$file" "$$output"; \
		actual=$$(wc -c < "$$output" | tr -d '[:space:]'); \
		test "$$actual" -eq "$$expected" || { \
			echo "$$symbol: expected $$expected bytes, got $$actual"; \
			exit 1; \
		}; \
	}; \
	words=$$(cat probe-words.txt); \
	fetch_one grid.done out-wse-done.bin "$$(( $(W) * $(H) * 2 ))"; \
	fetch_one grid.dump out-wse-dump.bin "$$(( $(W) * $(H) * 2 * words * 2 ))"

test/wse: out-wse-dump.bin layout.csv
	python3 report.py --w $(W) --h $(H) \
		--dump out-wse-dump.bin --done out-wse-done.bin \
		--registers registers-wse.csv --checks checks-wse.csv

# ------------------------------------------------------------
# cleanup
# ------------------------------------------------------------

force-rebuild:
	rm -f \
		$(CONFIG_STAMP) $(PAINT_STAMP) $(LINK_STAMP) $(PROBE_STAMP) \
		probe.w layout.csv probe-words.txt \
		$(BENCH_OBJ) $(BENCH_IMG) $(BENCH_IMG_RUN) \
		$(BENCH_MAP) $(BENCH_NOTE) $(BENCH_ENTRY) \
		$(BENCH_PS) $(BENCH_REGION) $(BENCH_LISTING) \
		$(BENCH_ELF) $(BENCH_ELF_CORE) $(BENCH_CORE) \
		out-sim-dump.bin out-sim-done.bin out-wse-dump.bin out-wse-done.bin \
		bundle.json

clean: force-rebuild
	rm -rf out_hw probe_artefacts scan
	rm -f probe-*.reg \
		registers-sim.csv checks-sim.csv registers-wse.csv checks-wse.csv \
		ranges-sim.csv \
		simconfig.json sim_stats.json \
		$(BENCH_NAME)-sim.log $(BENCH_NAME)-sim-err.log
