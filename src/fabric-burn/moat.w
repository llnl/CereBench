// moat.w -- shore kernel for fabric-burn
//
// Shore tiles sit on the outer ring of the (W+2) x (H+2) beach. They
// absorb edge traffic from the interior by replying with zero on the
// paired socket, keeping every interior exchange symmetric.
//
// Socket pairing (mirrors the wave-equation moat):
//   recv b -> send 0 on a   (horizontal)
//   recv a -> send 0 on b   (horizontal)
//   recv d -> send 0 on c   (vertical)
//   recv c -> send 0 on d   (vertical)

socket a;
socket b;
socket c;
socket d;

parallel {

    forever dispatch(b) {
        wavelet() {
            a[] <- 0:sp;
        }
    }

    forever dispatch(a) {
        wavelet() {
            b[] <- 0:sp;
        }
    }

    forever dispatch(d) {
        wavelet() {
            c[] <- 0:sp;
        }
    }

    forever dispatch(c) {
        wavelet() {
            d[] <- 0:sp;
        }
    }

}
