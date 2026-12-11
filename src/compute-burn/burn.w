// burn.w -- per-PE FP32 compute saturation kernel (compute-burn)
//
// Every PE in the region runs the identical kernel: an untimed
// warm-up pass followed by a measured pass of ITER outer iterations
// of a K-element fused multiply-accumulate chain over local SRAM:
//
//   acc = 0
//   repeat ITER times:
//       for i in [0, K):
//           acc = acc * (15/16) + a[i] * b[i]
//
// The geometric decay keeps the accumulator bounded and prevents the
// loop from being collapsed into a closed form by the compiler.
// a[] and b[] are initialised from the PE's injected (x, y)
// coordinates, so every PE computes a distinct, host-verifiable
// checksum while performing the identical instruction sequence.
//
// There is no communication at all: this kernel isolates the FP32
// SIMD/FMAC datapath. Per-PE 48-bit timer snapshots around the
// measured pass expose spatial compute variance.

xp param K;
xp param ITER;
xp param WARMUP;

xp const timer_addr = 0x7b30;
xp const timer_control_addr = 0x7b34;

xp timerreg[3] address(timer_addr);
xp timercontrolreg[1] address(timer_control_addr);

xp coord[k=2];

sp a[n=K];
sp b[n=K];

sp result[n=1];

// four 48-bit timestamps, three 16-bit words each:
// reference (pre-warmup), warmup end, measured start, measured stop
xp timestamps[n=12];

xp done[n=1];

{
    xp x;
    xp y;
    xp i;
    xp w;
    sp acc;
    sp fi;
    sp fx;
    sp fy;

    x <- coord[0];
    y <- coord[1];

    done[0] <- 0;
    timercontrolreg[0] <- 4;

    i in [0, 12) {
        timestamps[i] <- 0;
    }

    // initialise operands from coordinates (dyadic fp32 values)
    fx <- (sp)x;
    fy <- (sp)y;

    i in [0, K) {
        fi <- (sp)(i + 1);
        a[i] <- 0.03125:sp * fi + 0.015625:sp * fx;
        b[i] <- 0.03125:sp * fi + 0.015625:sp * fy;
    }

    acc <- 0.0:sp;

    timestamps[0] <- timerreg[0];
    timestamps[1] <- timerreg[1];
    timestamps[2] <- timerreg[2];

    // untimed warm-up pass
    w in [0, WARMUP) {
        i in [0, K) {
            acc <- acc * 0.9375:sp + a[i] * b[i];
        }
    }

    timestamps[3] <- timerreg[0];
    timestamps[4] <- timerreg[1];
    timestamps[5] <- timerreg[2];

    acc <- 0.0:sp;

    timestamps[6] <- timerreg[0];
    timestamps[7] <- timerreg[1];
    timestamps[8] <- timerreg[2];

    // measured pass: the full-throttle FP32 MAC chain
    w in [0, ITER) {
        i in [0, K) {
            acc <- acc * 0.9375:sp + a[i] * b[i];
        }
    }

    timestamps[9] <- timerreg[0];
    timestamps[10] <- timerreg[1];
    timestamps[11] <- timerreg[2];

    result[0] <- acc;
    done[0] <- 1;
}
