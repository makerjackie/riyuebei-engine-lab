"""Authoring utility. Convert Poly Haven PureSky Radiance images to the common stage.

The public asset pack already contains the aligned skies. Input files here are
the original CC0 4K panoramas, not images of the site or any scene geometry.
"""
import argparse
import math
from pathlib import Path

import cv2
import numpy as np

from shots import LIGHTS

SOURCES={
    "clouds":("kloofendal_48d_partly_cloudy_puresky",2437,4096,(1,1,1)),
    "gold":("qwantani_late_afternoon_puresky",2458,2048,(1,1,1)),
    "west":("qwantani_sunset_puresky",2457,2048,(1,1,1)),
    "ember":("industrial_sunset_02_puresky",2456,4096,(1,.981,.989)),
    "ink":("qwantani_dusk_2_puresky",2473,2048,(.655,.765,1.0))
}


def align(source,out):
    cv2.setNumThreads(2)
    out.mkdir(exist_ok=True,parents=True)
    for name,(asset,old,width,rgb) in SOURCES.items():
        img=cv2.imread(str(source/(asset+"_4k.hdr")),cv2.IMREAD_UNCHANGED)
        if img is None or img.shape!=(2048,4096,3):
            raise ValueError(f"4K input required for {asset}")
        az=LIGHTS[name][0]
        target=round(((az-90)/360+.5)*img.shape[1])
        img=np.roll(img,target-old,axis=1)*np.array(rgb[::-1],dtype="f")
        if width!=img.shape[1]:
            img=cv2.resize(img,(width,width//2),interpolation=cv2.INTER_AREA)
        # The explicit sun already provides irradiance. Limit the small solar disc
        # equally in all copies to avoid fireflies and counting its energy twice.
        peak=img.max(axis=2)
        ceiling=42 if name!="ember" else 67
        img/=np.maximum(1,peak/ceiling)[:,:,None]
        if not cv2.imwrite(str(out/(name+".hdr")),img):
            raise OSError(asset)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("dest",type=Path)
    args=p.parse_args()
    align(args.source,args.dest)
