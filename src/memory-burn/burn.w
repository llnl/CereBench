// burn.w -- per-PE SRAM bank streaming kernel (memory-burn)
//
// Every PE in the region runs the identical kernel: an untimed
// warm-up pass followed by a measured pass of ITER iterations of two
// streaming sweeps over three explicitly bank-placed local arrays:
//
//   repeat ITER times:
//       for i in [0, L): bufC[i] <- bufA[i] + bufB[i];      // 2R + 1W
//       for i in [0, L): bufA[i] <- bufA[i] + bufC[i]
//                                  - bufB[i];              // 3R + 1W
//
// That is 5 reads + 2 writes per element per iteration -- more read
// pressure than the per-cycle structural peak (2 x 64b reads +
// 1 x 64b write), so the kernel is memory-structure-limited and
// saturates the SRAM banks.
//
// All arithmetic is 16-bit wraparound, so the final state is exactly
// reproducible by the host verifier:
//
//   A_iter ≡ 2 * A_prev  (mod 2^16)
//   bufC   ≡ A0 * 2^(ITER-1) + B  (mod 2^16)
//
// bufA/bufB are initialised from the PE's injected (x, y)
// coordinates. There is no communication at all.

xp param L;
xp param ITER;
xp param WARMUP;

xp const timer_addr = 0x7b30;
xp const timer_control_addr = 0x7b34;

xp timerreg[3] address(timer_addr);
xp timercontrolreg[1] address(timer_control_addr);

xp coord[k=2];

xp bufA[n=L] bank(0);
xp bufB[n=L] bank(1);
xp bufC[n=L] bank(2);

// hardware-friendly checksum of the final bufC (sum and xor),
// 2 words per PE
xp csum[n=2];

// four 48-bit timestamps, three 16-bit words each:
// reference (pre-warmup), warmup end, measured start, measured stop
xp timestamps[n=12];

xp done[n=1];

{
    xp x;
    xp y;
    xp i;
    xp w;

    x <- coord[0];
    y <- coord[1];

    done[0] <- 0;
    timercontrolreg[0] <- 4;

    i in [0, 12) {
        timestamps[i] <- 0;
    }

    i in [0, 2) {
        csum[i] <- 0;
    }

    // initialise operands from coordinates (int16 wraparound)
    i in [0, L) {
        bufA[i] <- i + x;
        bufB[i] <- i + y;
        bufC[i] <- 0;
    }

    timestamps[0] <- timerreg[0];
    timestamps[1] <- timerreg[1];
    timestamps[2] <- timerreg[2];

    // untimed warm-up pass
    w in [0, WARMUP) {
        i in [0, L) {
            bufC[i] <- bufA[i] + bufB[i];
        }
        i in [0, L) {
            bufA[i] <- bufA[i] + bufC[i] - bufB[i];
        }
    }

    timestamps[3] <- timerreg[0];
    timestamps[4] <- timerreg[1];
    timestamps[5] <- timerreg[2];

    // leave bufA/bufC in the warm-up state: the measured pass
    // continues deterministically from wherever warm-up ended

    timestamps[6] <- timerreg[0];
    timestamps[7] <- timerreg[1];
    timestamps[8] <- timerreg[2];

    // measured pass: full-throttle streamed bank traffic
    w in [0, ITER) {
        i in [0, L) {
            bufC[i] <- bufA[i] + bufB[i];
        }
        i in [0, L) {
            bufA[i] <- bufA[i] + bufC[i] - bufB[i];
        }
    }

    timestamps[9] <- timerreg[0];
    timestamps[10] <- timerreg[1];
    timestamps[11] <- timerreg[2];

    // checksums of the final bufC state
    i in [0, L) {
        csum[0] <- csum[0] + bufC[i];
        csum[1] <- csum[1] ^ bufC[i];
    }

    done[0] <- 1;
}
