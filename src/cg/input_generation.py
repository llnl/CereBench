from scipy import signal
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.animation as animation

import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--X", type=int, default=32)
parser.add_argument("--Y", type=int, default=32)
args = parser.parse_args()

X=args.X
Y=args.Y

avg = -1.0 * np.array([[0.25,  0.5, 0.25],
                [ 0.5, -3.0,  0.5],
                [0.25,  0.5, 0.25]])

v = np.zeros((X,Y))

for i in range(X):
  for j in range(Y):
    if ( (j>=2*Y/8) and (j<3*Y/8) and (i>=X/4) and (i<3*X/4) ):
      v[i,j] = 1.0
    if ( (j>=5*Y/8) and (j<6*Y/8) and (i>=X/4) and (i<3*X/4) ):
      v[i,j] = 1.0
    if ( (j>=3*Y/8) and (j<5*Y/8) and (i>=2*X/8) and (i<3*X/8) ):
      v[i,j] = 1.0

v.astype('float32').tofile("x.bin")
avg.astype('float32').tofile("A.bin")

print('Done!')
