# out-of-tree builds for a benchmark with several kernel variants
#
# the benchmark's Makefile sets VARIANT's default and includes this file.
# kernels/<variant>/ holds what differs between variants (the .w kernels,
# plus an optional variant.mk of make settings); everything else in the
# directory is shared. Builds go to BUILD_DIR (default
# build/<benchmark>/<variant>), which gets symlinks to the shared sources
# and the variant's kernels, and every goal is handed to bench.mk there.
# All the usual knobs (W H B SIM_FLAGS MODE WSE_* ...) pass straight through

SHELL := /bin/bash

SRC_DIR  := $(patsubst %/,%,$(dir $(abspath $(firstword $(MAKEFILE_LIST)))))
REPO_DIR := $(abspath $(SRC_DIR)/../..)

VARIANTS  := $(sort $(notdir $(wildcard $(SRC_DIR)/kernels/*)))
BUILD_DIR ?= $(REPO_DIR)/build/$(notdir $(SRC_DIR))/$(VARIANT)

COMMON := bench.mk \
          $(notdir $(wildcard $(SRC_DIR)/*.paint $(SRC_DIR)/*.py $(SRC_DIR)/*.sh))

ifeq ($(filter $(VARIANT),$(VARIANTS)),)
$(error unknown VARIANT '$(VARIANT)', pick one of: $(VARIANTS))
endif

.DEFAULT_GOAL := all
.PHONY: all stage variants

all: stage
	@$(MAKE) --no-print-directory -C $(BUILD_DIR) -f bench.mk test

variants:
	@echo $(VARIANTS)

# a build dir reused for another variant has to repaint: the symlinked
# kernels can be older than the old paint stamp
stage:
	@mkdir -p $(BUILD_DIR)
	@if [ "$$(cat $(BUILD_DIR)/.variant 2>/dev/null)" != "$(VARIANT)" ]; then \
		rm -f $(BUILD_DIR)/.paint-stamp; \
		echo "$(VARIANT)" > $(BUILD_DIR)/.variant; \
	fi
	@for f in $(COMMON); do ln -sfn $(SRC_DIR)/$$f $(BUILD_DIR)/$$f; done
	@for f in $(SRC_DIR)/kernels/$(VARIANT)/*; do \
		ln -sfn $$f $(BUILD_DIR)/$$(basename $$f); \
	done
	@# bench.mk re-invokes plain $(MAKE), so the build dir needs a Makefile
	@ln -sfn bench.mk $(BUILD_DIR)/Makefile

# keep make from trying to rebuild the makefiles themselves
$(sort Makefile bench.mk $(MAKEFILE_LIST)): ;

# everything else (test, sim, build-run, wse-queue, clean, test/sim, ...)
%:: stage
	@$(MAKE) --no-print-directory -C $(BUILD_DIR) -f bench.mk $@
