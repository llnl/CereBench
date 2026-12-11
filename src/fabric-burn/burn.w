// burn.w -- all-PE fabric saturation kernel (fabric-burn)
//
// Every interior PE of a W x H grid exchanges its (fixed) value with
// all four cardinal neighbours on every iteration, using colorpair
// swap routing:
//
//   repeat NITER times:
//       parallel {
//           send v right (a), left (b), up (c), down (d)
//           receive from left (a), right (b), below (c), above (d)
//       }
//       sum += u_l + u_r + u_b + u_t
//
// Every PE sends 4 and receives 4 wavelets per iteration, so all
// fabric links and router ports are saturated simultaneously. The
// shore ring (moat.w) absorbs edge traffic by replying with zero.
//
// v is initialised from the PE's injected (x, y) coordinates as a
// multiple of 1/16, and the received values are multiples of 1/16,
// so `sum` stays an exact dyadic fp32 value regardless of add order:
// the host verifier can reproduce it exactly.
//
// Timestamps: reference (pre-warmup), warmup end, measured start,
// measured mid (NITER/2), measured stop -- the mid stamp separates
// the transient ramp from steady state.

xp param W;
xp param H;
xp param NITER;
xp param WARMUP;

socket a;    // sends right, receives from left
socket b;    // sends left,  receives from right
socket c;    // sends up,    receives from below
socket d;    // sends down,  receives from above

xp const timer_addr = 0x7b30;
xp const timer_control_addr = 0x7b34;

xp timerreg[3] address(timer_addr);
xp timercontrolreg[1] address(timer_control_addr);

xp coord[k=2];

sp val[n=1];
sp result[n=1];

// five 48-bit timestamps, three 16-bit words each:
// reference, warmup end, measured start, measured mid, measured stop
xp timestamps[n=15];

xp done[n=1];

{
    xp x;
    xp y;
    xp tag;
    xp i;
    xp w;
    xp half;
    sp v;
    sp sum;

    x <- coord[0];
    y <- coord[1];

    done[0] <- 0;
    timercontrolreg[0] <- 4;

    i in [0, 15) {
        timestamps[i] <- 0;
    }

    // fixed value sent to all neighbours every iteration:
    // a multiple of 1/16 derived from the PE coordinates
    tag <- (x * 7 + y * 13) & 63;
    v <- 0.0625:sp * (sp)(1 + tag);
    val[0] <- v;

    sum <- 0.0:sp;

    timestamps[0] <- timerreg[0];
    timestamps[1] <- timerreg[1];
    timestamps[2] <- timerreg[2];

    // untimed warm-up exchanges
    w in [0, WARMUP) {
        sp u_l;
        sp u_r;
        sp u_b;
        sp u_t;

        parallel {
            a[] <- v;
            b[] <- v;
            c[] <- v;
            d[] <- v;
            u_l <- a[];
            u_r <- b[];
            u_b <- c[];
            u_t <- d[];
        }

        sum <- sum + u_l + u_r + u_b + u_t;
    }

    timestamps[3] <- timerreg[0];
    timestamps[4] <- timerreg[1];
    timestamps[5] <- timerreg[2];

    sum <- 0.0:sp;

    timestamps[6] <- timerreg[0];
    timestamps[7] <- timerreg[1];
    timestamps[8] <- timerreg[2];

    // measured pass: full-throttle 4-way neighbour exchange
    half <- NITER / 2;

    w in [0, half) {
        sp u_l;
        sp u_r;
        sp u_b;
        sp u_t;

        parallel {
            a[] <- v;
            b[] <- v;
            c[] <- v;
            d[] <- v;
            u_l <- a[];
            u_r <- b[];
            u_b <- c[];
            u_t <- d[];
        }

        sum <- sum + u_l + u_r + u_b + u_t;
    }

    timestamps[9] <- timerreg[0];
    timestamps[10] <- timerreg[1];
    timestamps[11] <- timerreg[2];

    w in [0, NITER - half) {
        sp u_l;
        sp u_r;
        sp u_b;
        sp u_t;

        parallel {
            a[] <- v;
            b[] <- v;
            c[] <- v;
            d[] <- v;
            u_l <- a[];
            u_r <- b[];
            u_b <- c[];
            u_t <- d[];
        }

        sum <- sum + u_l + u_r + u_b + u_t;
    }

    timestamps[12] <- timerreg[0];
    timestamps[13] <- timerreg[1];
    timestamps[14] <- timerreg[2];

    result[0] <- sum;
    done[0] <- 1;
}
