# shared build, simulator and wafer plumbing for the cerebench Makefiles
#
# a benchmark Makefile sets BENCH_NAME, its parameters, CONFIG_VARS (the
# parameters that force a repaint when they change) and PAINT_SETS (the
# parameters handed to paint as `set NAME=value`), then includes this file.
# Defaults here are all ?=, so anything set before the include wins.
#
# what it provides:
#   paint -> milink -> weight -> image      build
#   mielf -> simfabric -> elfmi             $(BENCH_CORE) (simulator)
#   csclient bundle / wipe / program / run  wse-queue wse-program wse-exec
#   show-symbols
# the benchmark itself still says how to load inputs into the run image,
# what to read back, and how to check and time it

# recipes in this file are tab-indented whatever the including file uses
# for .RECIPEPREFIX, which gets put back at the end
TOOLCHAIN_RECIPEPREFIX := $(.RECIPEPREFIX)
.RECIPEPREFIX :=

BENCH_SRC ?= bench.paint

BENCH_OBJ      := $(BENCH_NAME).obj
BENCH_IMG      := $(BENCH_NAME).img
BENCH_IMG_RUN  := $(BENCH_NAME)-run.img
BENCH_MAP      := $(BENCH_NAME).map
BENCH_NOTE     := $(BENCH_NAME).note
BENCH_ENTRY    := $(BENCH_NAME).entry
BENCH_PS       := $(BENCH_NAME).ps
BENCH_REGION   := $(BENCH_NAME)-region.json
BENCH_LISTING  := $(BENCH_NAME)-listing.json

BENCH_ELF      := $(BENCH_NAME).elf
BENCH_ELF_CORE := $(BENCH_NAME).elf-core
BENCH_CORE     := $(BENCH_NAME).core

CONFIG_STAMP := .build-config
PAINT_STAMP  := .paint-stamp
LINK_STAMP   := .build-linked

MODE ?= sim
ARCH ?= sdr

SIM_CYCLES ?= 400000
# extra simfabric args, e.g. SIM_FLAGS="debug=landing trace=stalls threads=8"
SIM_FLAGS ?=
SIM_JSON ?= 0

# empty by default: host-toolchain binaries (paint, milink, simfabric,
# ...) run natively inside the cerebras-env nix shell. Set
# CONTAINER_BIN=singularity (with SIF/TOOLS_BIND) to reproduce the old
# kingfisher-cluster container path
CONTAINER_BIN ?=
SIF ?= /projects/cerebras/cs_sdk-1.3.0/cbcore_sdk-1.3.0.sif
TOOLS_BIND ?= /projects/cerebras/sandbox/sysroot-zen4:/tools

SIM_ENV = --bind $(TOOLS_BIND) --env GITTOP=/tools --env PREPEND_PATH=/tools/bin

# ------------------------------------------------------------
# hardware configuration
# ------------------------------------------------------------

WSE_JOB_PREFIX ?= $(BENCH_NAME)
ifeq ($(origin WSE_JOB),undefined)
WSE_JOB := $(WSE_JOB_PREFIX)-$(shell date +%Y%m%d_%H%M%S)
endif

WSE_SERVER   ?= http://localhost:8080
WSE_WAFER    ?= xs20863
WSE_WIDTH    ?= $(W)
WSE_HEIGHT   ?= $(H)
WSE_LIFETIME ?= 1000
# "x y" of the region's corner on the wafer; empty lets the scheduler place it
WSE_ORIGIN ?=
WSE_WAIT_SECONDS ?= 10
WSE_QUEUE_NONFATAL_RC ?= 1
# seconds `csclient job run` waits, and what wse-run prints when done
WSE_RUN_WAIT ?= $(WSE_WAIT_SECONDS)
WSE_RUN_MESSAGE ?= $(BENCH_NAME) hardware run completed for $(WSE_JOB)

comma := ,

FORCE:

# rewritten only when a parameter really changes, so an unchanged rebuild
# doesn't repaint
$(CONFIG_STAMP): FORCE
	@$(MAKE) --no-print-directory check-config
	@{ \
	echo "ARCH=$(ARCH)"; \
	$(foreach v,$(CONFIG_VARS),echo "$(v)=$($(v))";) \
	} > $@.tmp
	@if ! cmp -s $@.tmp $@ 2>/dev/null; then \
		mv $@.tmp $@; \
	else \
		rm -f $@.tmp; \
	fi

# ------------------------------------------------------------
# paint and image construction
# ------------------------------------------------------------

$(PAINT_STAMP): $(BENCH_SRC) $(wildcard *.w) $(wildcard *.paint) $(CONFIG_STAMP)
	rm -f \
		$(BENCH_OBJ) $(BENCH_MAP) $(BENCH_NOTE) \
		$(BENCH_ENTRY) $(BENCH_PS) $(BENCH_REGION) \
		$(BENCH_LISTING) $(LINK_STAMP) $(BENCH_IMG) \
		$(BENCH_IMG_RUN) $(BENCH_ELF) \
		$(BENCH_ELF_CORE) $(BENCH_CORE)
	paint \
		arch=$(ARCH) \
		source=$(BENCH_SRC) \
		image=$(BENCH_OBJ) \
		map=$(BENCH_MAP) \
		note=$(BENCH_NOTE) \
		entrymap=$(BENCH_ENTRY) \
		ps=$(BENCH_PS) \
		regiondump=$(BENCH_REGION) \
		$(foreach v,$(PAINT_SETS),set $(v)=$($(v))) \
		annotate listing=$(BENCH_LISTING)
	touch $@

$(BENCH_OBJ): $(PAINT_STAMP)
$(BENCH_MAP): $(PAINT_STAMP)
$(BENCH_NOTE): $(PAINT_STAMP)
$(BENCH_ENTRY): $(PAINT_STAMP)
$(BENCH_PS): $(PAINT_STAMP)
$(BENCH_REGION): $(PAINT_STAMP)
$(BENCH_LISTING): $(PAINT_STAMP)

$(LINK_STAMP): $(BENCH_OBJ) $(BENCH_MAP) $(BENCH_NOTE)
	milink image=$(BENCH_OBJ) out=$(BENCH_OBJ) map=$(BENCH_MAP) note=$(BENCH_NOTE)
	weight image=$(BENCH_OBJ) map=$(BENCH_MAP) note=$(BENCH_NOTE)
	touch $@

$(BENCH_IMG): $(LINK_STAMP)
	cp $(BENCH_OBJ) $(BENCH_IMG)

build: $(BENCH_IMG)

build-run: $(BENCH_IMG_RUN)

# ------------------------------------------------------------
# simulation
# ------------------------------------------------------------

$(BENCH_ELF): $(BENCH_IMG_RUN)
	mielf image=$(BENCH_IMG_RUN) elf=$(BENCH_ELF)

$(BENCH_ELF_CORE): $(BENCH_ELF)
	$(if $(CONTAINER_BIN),$(CONTAINER_BIN) exec $(SIM_ENV) $(SIF),) simfabric \
		elf=$(BENCH_ELF) \
		core=$(BENCH_ELF_CORE) \
		json=$(SIM_JSON) \
		cycles=$(SIM_CYCLES) \
		$(SIM_FLAGS) \
		> $(BENCH_NAME)-sim.log 2> $(BENCH_NAME)-sim-err.log

$(BENCH_CORE): $(BENCH_ELF_CORE)
	elfmi image=$(BENCH_CORE) elf=$(BENCH_ELF_CORE)

# ------------------------------------------------------------
# hardware bundle and execution
# ------------------------------------------------------------

bundle.json: FORCE
	@printf '{\n' > $@.tmp
	@printf '  "lifetime": %s,\n' "$(WSE_LIFETIME)" >> $@.tmp
	@printf '  "regions": {\n' >> $@.tmp
	@printf '    "main_compute": {\n' >> $@.tmp
	@printf '      "wafer": "%s",\n' "$(WSE_WAFER)" >> $@.tmp
	@printf '      "width": %s,\n' "$(WSE_WIDTH)" >> $@.tmp
	@printf '      "height": %s,\n' "$(WSE_HEIGHT)" >> $@.tmp
	@printf '      "padding": 0$(if $(WSE_ORIGIN),$(comma))\n' >> $@.tmp
	$(if $(WSE_ORIGIN),@printf '      "x": %s$(comma)\n      "y": %s\n' $(WSE_ORIGIN) >> $@.tmp)
	@printf '    }\n' >> $@.tmp
	@printf '  }\n' >> $@.tmp
	@printf '}\n' >> $@.tmp
	@if ! cmp -s $@.tmp $@ 2>/dev/null; then \
		mv $@.tmp $@; \
	else \
		rm -f $@.tmp; \
	fi

wse-queue: bundle.json
	@sleep 2
	@rc=0; \
	CSRTSERV="$(WSE_SERVER)" csclient bundle \
		-bn "$(WSE_JOB)" \
		--queue bundle.json \
		-v verbose || rc=$$?; \
	nonfatal='$(strip $(WSE_QUEUE_NONFATAL_RC))'; \
	[ -n "$$nonfatal" ] || nonfatal=1; \
	case "$$rc" in \
		0) echo "Bundle queued successfully" ;; \
		"$$nonfatal") \
			echo "Queue returned nonfatal status $$rc; continuing" ;; \
		*) echo "Queue failed with status $$rc"; exit "$$rc" ;; \
	esac
	@sleep "$(WSE_WAIT_SECONDS)"

wse-program: $(BENCH_IMG_RUN) $(BENCH_MAP) wse-queue
	@sleep 2
	CSRTSERV=$(WSE_SERVER) csclient job \
		-bn $(WSE_JOB) -r main_compute wipe
	@sleep 2
	CSRTSERV=$(WSE_SERVER) csclient job \
		-bn $(WSE_JOB) -r main_compute \
		program=$(BENCH_IMG_RUN)

wse-exec: wse-program
	@sleep 2
	CSRTSERV=$(WSE_SERVER) csclient job \
		-bn $(WSE_JOB) -r main_compute run wait=$(WSE_RUN_WAIT)

wse-run: wse-exec
	$(if $(WSE_RUN_MESSAGE),@echo "$(WSE_RUN_MESSAGE)")

# ------------------------------------------------------------
# inspection
# ------------------------------------------------------------

show-symbols: $(BENCH_MAP)
	@awk '/^[A-Za-z0-9_.-]+[[:space:]]+\[/ { print $$1 }' \
		$(BENCH_MAP) | sort -u

.RECIPEPREFIX := $(TOOLCHAIN_RECIPEPREFIX)
