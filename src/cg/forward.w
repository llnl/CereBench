sp socket v;
sp socket rx;
sp t, u;

// receive both operands first: a single op that reads and writes v trips
// the simulator's instruction pre-check
forever {
    t ← rx[];
    u ← v[];
    v[] ← u + t;
}
