"""Two ghost measures, because the obvious one conflates leftover text with parchment texture.

`ghost_mean` is the mean darkening below a 24px local background. It counts ANY deviation, so the
artifact buckets -- whose box is a mottled, scratched metallic parchment -- rank worst on it while
showing no readable text, and the land buckets rank better while still showing legible words.

`ghost_band` averages the residual along each row first, on the theory that leftover text is banded at
the line pitch while isotropic texture cancels over ~600 px of width. It does not work either: it
measures how CONCENTRATED the residue is, not how much there is. Creature buckets have short oracle
text, so their residue sits in a few rows and the row profile spikes -- all the `_pt_` buckets rank
worst on it while looking clean. Land buckets have text filling the whole box, so the residue spreads
evenly and `land/none/plain` ranks near BEST on it while showing the most readable ghost of any bucket.

**Neither number is a proxy for what a reader can actually make out**, and they correlate only +0.43
with each other. Use them to detect change within one bucket, never to rank buckets against each other.
The authoritative artefact is textbox-all-buckets.png -- look at it.
"""
import numpy as np
from PIL import Image, ImageFilter

IN = (660, 950, 78, 676)

def residual(a, box=IN, r=24):
    v = a[box[0]:box[1], box[2]:box[3]].mean(2)
    bg = np.asarray(Image.fromarray(v.clip(0, 255).astype(np.uint8))
                    .filter(ImageFilter.GaussianBlur(r)), dtype=np.float32)
    return (bg - v).clip(0, None)

def ghost_mean(a, box=IN):
    return float(residual(a, box).mean())

def ghost_band(a, box=IN):
    """Sd of the row-averaged residual: how strongly the residue is banded into text lines."""
    return float(residual(a, box).mean(1).std())
