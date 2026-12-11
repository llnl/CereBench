sp socket a;
sp socket b;
sp socket c;
sp socket d;

// sp, not hp: the interior receives 32-bit halo values, so hp zeros
// leave it waiting for the other half
// all four handlers have to be live at once: written back to back, the
// first forever dispatch never returns and only the left shore replies
parallel {

    forever dispatch(b) {
        wavelet() {
            a[] ← 0.0;
        }
    }

    forever dispatch(a) {
        wavelet() {
            b[] ← 0.0;
        }
    }

    forever dispatch(d) {
        wavelet() {
            c[] ← 0.0;
        }
    }

    forever dispatch(c) {
        wavelet() {
            d[] ← 0.0;
        }
    }

}
