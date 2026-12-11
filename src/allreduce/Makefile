# allreduce: the standalone AllReduce, one directory for every reduction variant
#
#   make VARIANT=two_phase test MODE=sim W=8 H=8 B=32
#   make VARIANT=chain build-run W=512 H=512 B=1
#   make variants
#
# builds run out of tree in BUILD_DIR (default build/allreduce/<variant>);
# see ../common/variants.mk

VARIANT ?= two_phase

include $(dir $(abspath $(firstword $(MAKEFILE_LIST))))../common/variants.mk
