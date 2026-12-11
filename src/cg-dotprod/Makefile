# CG dot-product benchmark: one directory for every reduction variant
#
#   make VARIANT=two_phase test MODE=sim W=16 H=16 M=4 N=1024
#   make VARIANT=chain build-run W=512 H=512 M=1 N=262144
#   make variants
#
# builds run out of tree in BUILD_DIR (default build/cg-dotprod/<variant>);
# see ../common/variants.mk

VARIANT ?= chain

include $(dir $(abspath $(firstword $(MAKEFILE_LIST))))../common/variants.mk
