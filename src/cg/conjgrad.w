// invsp from wlib.math does not compile here, plain division instead

xp param Y=8;
xp param X=8;
xp param N=10;

sp b[yy=Y][xx=X];
sp x[yy=Y][xx=X];
sp r[yy=Y][xx=X];
sp v[yy=Y+2][xx=X+2];

sp A[yy=Y][xx=X][r=3][s=3];
sp p[yy=Y][xx=X];
sp Ap[yy=Y][xx=X];
sp dota[yy=Y][xx=X];
sp dotb[yy=Y][xx=X];

let i in [0,Y);
let j in [0,X);
let s in [0,3);
let t in [0,3);

sp socket aa;
sp socket bb;
sp socket cc;
sp socket dd;

sp socket hr;
sp socket bc;

sp α;
xp n = 1;

sp rsold, rsnew, acc, alpha, frac, dotout;
wv tempwv;
xp sign, temp;

main {
	∀i ∀j r[i][j]    ← b[i][j];
	∀i ∀j p[i][j]    ← r[i][j];
	∀i ∀j dota[i][j] ← r[i][j];
	∀i ∀j dotb[i][j] ← r[i][j];

	/*call dot;*/
    // ←̟ accumulates into whatever dotout holds, which is the last
    // broadcast result, so start each local dot from zero
    dotout ← 0.0;
    ∀i ∀j dotout ←̟ dota[i][j] * dotb[i][j];
    hr[]         ←̟ dotout;
    dotout       ← bc[];

    rsold ← dotout;

	while (n < N) {

		/*call stencilAp;*/
    	∀i ∀j {
    		α ← p[i][j];
    		∀s ∀t v[i+s][j+t] ←̟ A[i][j][s][t] * α;
    	}
    	/* Reduce right/left halos */
    	parallel {
    		∀i in [0,Y+2) bb[]    ← v[i][0];
    		∀i in [0,Y+2) aa[]    ← v[i][X+1];
    		∀i in [0,Y+2) v[i][1] ←̟ aa[];
    		∀i in [0,Y+2) v[i][X] ←̟ bb[];
    	}
    	/* Reduce top/bottom halos */
    	parallel {
    		∀j in [1,X+1) dd[]    ← v[0][j];
    		∀j in [1,X+1) cc[]    ← v[Y+1][j];
    		∀j in [1,X+1) v[1][j] ←̟ cc[];
    		∀j in [1,X+1) v[Y][j] ←̟ dd[];
    	}
    	∀i ∀j Ap[i][j] ← v[i+1][j+1];
    	∀i in [0,Y+2) ∀j in [0,X+2) v[i][j] ← 0.0;


		∀i ∀j dotb[i][j] ← Ap[i][j];
		∀i ∀j dota[i][j] ← p[i][j];

		/*call dot;*/
    	// ←̟ accumulates into whatever dotout holds, which is the last
    	// broadcast result, so start each local dot from zero
    	dotout ← 0.0;
    	∀i ∀j dotout ←̟ dota[i][j] * dotb[i][j];
    	hr[]         ←̟ dotout;
    	dotout       ← bc[];

		alpha ← rsold / dotout;
		∀i ∀j x[i][j] ←̟ p[i][j] * alpha;
		∀i ∀j r[i][j] ←̟ Ap[i][j] * (alpha*-1.0);

		∀i ∀j dota[i][j] ← r[i][j];
		∀i ∀j dotb[i][j] ← r[i][j];

		/*call dot;*/
    	// ←̟ accumulates into whatever dotout holds, which is the last
    	// broadcast result, so start each local dot from zero
    	dotout ← 0.0;
    	∀i ∀j dotout ←̟ dota[i][j] * dotb[i][j];
    	hr[]         ←̟ dotout;
    	dotout       ← bc[];

		rsnew ← dotout;

		frac          ← rsnew / rsold;
		∀i ∀j p[i][j] ← p[i][j] * frac;
		∀i ∀j p[i][j] ←̟ r[i][j];
		rsold         ← rsnew;

		n ←̟ 1;
	}
}
