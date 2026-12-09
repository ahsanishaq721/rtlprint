"""Make a photo worse the way the blurred cases in this folder were made (blur, low resolution, faded ink,
noise, a slight tilt, strong JPEG).

    pip install pillow numpy
    python degrade.py photo.jpg worse.jpg --blur 2.2 --scale 0.5 --fade 0.6 --seed 15

The numbers for each case are in cases/*-blurred.json under "degrade". Seed = the row number in the dataset.
"""
import argparse
import random

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter


def degrade(img, seed, blur=2.0, scale=0.5, fade=0.55, noise=10, tilt=1.5):
    rnd = random.Random(seed)
    img = img.convert("RGB")
    w, h = img.size
    img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR).resize((w, h), Image.BILINEAR)
    img = img.filter(ImageFilter.GaussianBlur(blur))
    img = ImageEnhance.Contrast(img).enhance(fade)
    img = ImageEnhance.Brightness(img).enhance(1.12)
    a = np.asarray(img).astype(np.float32)
    a += np.random.default_rng(seed).normal(0, noise, a.shape)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return img.rotate(rnd.uniform(-tilt, tilt), resample=Image.BICUBIC, expand=True, fillcolor=(235, 235, 235))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blur", type=float, default=2.0)
    ap.add_argument("--scale", type=float, default=0.5)
    ap.add_argument("--fade", type=float, default=0.55)
    ap.add_argument("--noise", type=float, default=10)
    ap.add_argument("--tilt", type=float, default=1.5)
    ap.add_argument("--quality", type=int, default=22)
    a = ap.parse_args()
    degrade(Image.open(a.src), a.seed, a.blur, a.scale, a.fade, a.noise, a.tilt).save(a.dst, quality=a.quality)
    print("saved", a.dst)
