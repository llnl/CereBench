// burn.w -- per-PE packed 16-bit (hp) compute saturation kernel
// (compute-burn-hp)
//
// Identical structure to compute-burn, but every operand and the
// accumulator are half-precision (hp / fp16):
//
//   acc = 0
//   repeat ITER times:
//       for i in [0, K):
//           acc = acc * (15/16) + a[i] * b[i]
//
// The PE tensor datapath is 64-bit wide with 4x 16-bit FMAC lanes,
// so hp arithmetic can retire up to 4 MACs per instruction where
// fp32 retires one: this variant targets that packed path. If the
// datapath does not engage packing for this code shape, the measured
// rate will match fp32 compute-burn -- itself a useful finding, and
// the emitted listing (hpmuls/hpadds instruction mix) distinguishes
// the two cases.
//
// a[] and b[] are initialised from the PE's injected (x, y)
// coordinates with values that are exact in fp16 (<= 7 significant
// bits), so every PE computes a distinct, host-verifiable checksum
// while performing the identical instruction sequence. Intermediate
// products are not exact in fp16, so the host verifier uses a
// tolerance appropriate to fp16 accumulation.
//
// There is no communication at all: this kernel isolates the packed
// fp16 tensor datapath. Per-PE 48-bit timer snapshots around the
// measured pass expose spatial compute variance.

xp param K;
xp param ITER;
xp param WARMUP;

xp const timer_addr = 0x7b30;
xp const timer_control_addr = 0x7b34;

xp timerreg[3] address(timer_addr);
xp timercontrolreg[1] address(timer_control_addr);

xp coord[k=2];

hp a[n=K];
hp b[n=K];

hp result[n=1];

// four 48-bit timestamps, three 16-bit words each:
// reference (pre-warmup), warmup end, measured start, measured stop
xp timestamps[n=12];

xp done[n=1];

{
    xp x;
    xp y;
    xp i;
    xp w;
    hp acc;
    hp fi;
    hp fx;
    hp fy;

    x <- coord[0];
    y <- coord[1];

    done[0] <- 0;
    timercontrolreg[0] <- 4;

    i in [0, 12) {
        timestamps[i] <- 0;
    }

    // initialise operands from coordinates (values exact in fp16:
    // <= 7 significant bits each)
    fx <- (hp)x;
    fy <- (hp)y;

    i in [0, K) {
        fi <- (hp)(i + 1);
        a[i] <- 0.03125:hp * fi + 0.015625:hp * fx;
        b[i] <- 0.03125:hp * fi + 0.015625:hp * fy;
    }

    acc <- 0.0:hp;

    timestamps[0] <- timerreg[0];
    timestamps[1] <- timerreg[1];
    timestamps[2] <- timerreg[2];

    // untimed warm-up pass
    w in [0, WARMUP) {
        i in [0, K) {
            acc <- acc * 0.9375:hp + a[i] * b[i];
        }
    }

    timestamps[3] <- timerreg[0];
    timestamps[4] <- timerreg[1];
    timestamps[5] <- timerreg[2];

    acc <- 0.0:hp;

    timestamps[6] <- timerreg[0];
    timestamps[7] <- timerreg[1];
    timestamps[8] <- timerreg[2];

    // measured pass: the full-throttle packed fp16 MAC chain
    w in [0, ITER) {
        i in [0, K) {
            acc <- acc * 0.9375:hp + a[i] * b[i];
        }
    }

    timestamps[9] <- timerreg[0];
    timestamps[10] <- timerreg[1];
    timestamps[11] <- timerreg[2];

    result[0] <- acc;
    done[0] <- 1;
}
