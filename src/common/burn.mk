# shared Makefile for the burn family (compute-burn, compute-burn-hp,
# memory-burn, fabric-burn): every PE runs one resource flat out and keeps a
# per-PE timer snapshot
#
# a burn Makefile sets, before including this file:
#   BENCH_NAME, W, H, its own parameters, BURN_PARAMS (paint and config
#   order after W H), TIMING_WORDS, STAMPS, OPS_PER_PE, OPS_UNIT,
#   SIM_RESULT/_SYMBOL/_ORDER, WSE_RESULT/_SYMBOL/_BYTES (a shell
#   arithmetic expression), VERIFY_ARGS, VERIFY_SIM, VERIFY_WSE
# and defines help, check-config and print-config itself

.DEFAULT_GOAL := all

COORD_STAMP := .coords-stamp
COORD_BIN := coords-grid.bin

CLOCK_MHZ ?= 850
TIMER_DIRECTION ?= auto

CONFIG_VARS := W H $(BURN_PARAMS)
PAINT_SETS := W H $(BURN_PARAMS)

include $(dir $(lastword $(MAKEFILE_LIST)))toolchain.mk

.PHONY: all help check-config print-config build build-run load-coords \
        sim test test/sim test/wse timings-sim csv-sim \
        wse wse-queue wse-program wse-exec wse-run \
        fetch-wse-results verify-wse timings-wse csv-wse \
        show-symbols force-rebuild clean

all: test

# ------------------------------------------------------------
# coordinate generation (one (x, y) pair per PE)
# ------------------------------------------------------------

$(COORD_STAMP): gen_coords.py $(CONFIG_STAMP)
	python3 gen_coords.py --w $(W) --h $(H) --output $(COORD_BIN)
	touch $@

$(COORD_BIN): $(COORD_STAMP)

# ------------------------------------------------------------
# install coordinates into the run image
# ------------------------------------------------------------

$(BENCH_IMG_RUN): $(BENCH_IMG) $(BENCH_MAP) $(COORD_BIN)
	cp $(BENCH_IMG) $(BENCH_IMG_RUN)
	miset image=$(BENCH_IMG_RUN) out=$(BENCH_IMG_RUN) \
		map=$(BENCH_MAP) symbol=grid.coord \
		order="y x k" data=$(COORD_BIN)

load-coords: build-run

# ------------------------------------------------------------
# simulation
# ------------------------------------------------------------

$(SIM_RESULT): $(BENCH_CORE) $(BENCH_MAP)
	miget image=$(BENCH_CORE) map=$(BENCH_MAP) \
		symbol=$(SIM_RESULT_SYMBOL) order="$(SIM_RESULT_ORDER)" data=$@

sim: $(SIM_RESULT)

test: test/$(MODE)

test/sim: $(SIM_RESULT) timings-sim
	python3 verify.py \
		$(VERIFY_ARGS) \
		$(VERIFY_SIM)
	@echo "$(BENCH_NAME) simulation passed"
	@miget image=$(BENCH_CORE) map=$(BENCH_MAP) \
		symbol=grid.done text || true

# ------------------------------------------------------------
# hardware results
# ------------------------------------------------------------

wse: $(WSE_RESULT)

$(WSE_RESULT): wse-run $(BENCH_MAP)
	$(MAKE) --no-print-directory fetch-wse-results \
		WSE_JOB="$(WSE_JOB)" \
		WSE_SERVER="$(WSE_SERVER)" \
		WSE_RESULT="$(WSE_RESULT)"

fetch-wse-results: $(BENCH_MAP)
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
	fetch_one $(WSE_RESULT_SYMBOL) "$(WSE_RESULT)" \
		"$$(( $(WSE_RESULT_BYTES) ))"; \
	fetch_one grid.timestamps out_hw/timestamps.bin \
		"$$(( $(W) * $(H) * $(TIMING_WORDS) * 2 ))"; \
	fetch_one grid.done out_hw/done.bin \
		"$$(( $(W) * $(H) * 2 ))"

verify-wse: $(WSE_RESULT)
	python3 verify.py \
		$(VERIFY_ARGS) \
		$(VERIFY_WSE)

test/wse: $(WSE_RESULT) verify-wse timings-wse
	@echo "$(BENCH_NAME) hardware run passed"

# ------------------------------------------------------------
# timing collection
# ------------------------------------------------------------

timings-sim: $(BENCH_CORE) $(BENCH_MAP) collect_burn_timings.py
	miget image=$(BENCH_CORE) map=$(BENCH_MAP) \
		symbol=grid.timestamps order="y x n" \
		data=out-timing-sim.bin
	python3 collect_burn_timings.py \
		--w $(W) \
		--h $(H) \
		--stamps $(STAMPS) \
		--timestamps out-timing-sim.bin \
		--summary timings-sim.csv \
		--per-pe timings-sim-per-pe.csv \
		--heatmap timings-sim-heatmap.csv \
		--clock-mhz $(CLOCK_MHZ) \
		--counter-direction $(TIMER_DIRECTION) \
		--ops-per-pe $(OPS_PER_PE) \
		--ops-unit $(OPS_UNIT)

timings-wse: fetch-wse-results
	python3 collect_burn_timings.py \
		--w $(W) \
		--h $(H) \
		--stamps $(STAMPS) \
		--timestamps out_hw/timestamps.bin \
		--summary timings-wse.csv \
		--per-pe timings-wse-per-pe.csv \
		--heatmap timings-wse-heatmap.csv \
		--clock-mhz $(CLOCK_MHZ) \
		--counter-direction $(TIMER_DIRECTION) \
		--ops-per-pe $(OPS_PER_PE) \
		--ops-unit $(OPS_UNIT)

csv-sim: timings-sim
csv-wse: timings-wse

# ------------------------------------------------------------
# cleanup
# ------------------------------------------------------------

force-rebuild:
	rm -f \
		$(CONFIG_STAMP) $(PAINT_STAMP) $(LINK_STAMP) \
		$(COORD_STAMP) \
		$(BENCH_OBJ) $(BENCH_IMG) $(BENCH_IMG_RUN) \
		$(BENCH_MAP) $(BENCH_NOTE) $(BENCH_ENTRY) \
		$(BENCH_PS) $(BENCH_REGION) $(BENCH_LISTING) \
		$(BENCH_ELF) $(BENCH_ELF_CORE) $(BENCH_CORE) \
		$(SIM_RESULT) $(WSE_RESULT) \
		bundle.json out-timing-sim.bin

clean: force-rebuild
	rm -rf out_hw
	rm -f \
		$(COORD_BIN) \
		timings-sim.csv timings-sim-per-pe.csv \
		timings-sim-heatmap.csv \
		timings-wse.csv timings-wse-per-pe.csv \
		timings-wse-heatmap.csv \
		$(BENCH_NAME)-sim.log $(BENCH_NAME)-sim-err.log
