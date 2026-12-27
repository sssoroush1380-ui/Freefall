"""Builds freefall/pieces.npz, the outlines of common piece designs, from pictures of boards in the starting position."""
import sys

import numpy as np
from PIL import Image

from freefall import chess

kinds, heights, outlines = [], [], []
for f in sys.argv[2:]:
    b = chess.find(np.asarray(Image.open(f).convert("RGB")))
    b.white_below = b.orientation()
    for (r, c), k in chess._start(b).items():
        if k != "pawn" or c in (1, 2):
            kinds.append(chess.KINDS.index(k))
            heights.append(b.height(r, c))
            outlines.append(b.shape(r, c))
packed = np.packbits(np.array(outlines).reshape(len(outlines), -1), axis=1)
keep = np.unique(packed, axis=0, return_index=True)[1]
np.savez_compressed(sys.argv[1], kinds=np.array(kinds)[keep], heights=np.array(heights)[keep], outlines=packed[keep])
print(len(keep), "outlines")
