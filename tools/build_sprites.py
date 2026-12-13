"""Seçilen ham parçaları animasyonlara ayırır, farklı fotoğraflardaki ölçek
farkını eşitler ve sprites/base/ altına yumuşak kenarlı PNG olarak yazar.
Uygulama bu kareleri çalışırken ölçekler, harmanlar ve yumuşatır."""
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "sprites", "raw")
OUT = os.path.join(ROOT, "sprites", "base")
os.makedirs(OUT, exist_ok=True)
for f in os.listdir(OUT):
    os.remove(os.path.join(OUT, f))

# her fotoğraftaki kedinin göreli büyüklüğü (boyları eşitlemek için)
SHEET = {"0": 1.0, "1": 0.95, "2": 1.0, "3": 0.76, "4": 0.85, "5": 0.55}
BASE = 0.8

ANIMS = {
    # sadece aynı stilde, birbirine akıcı geçen pozlar
    "walk":    ["s1_04", "s1_05"],
    "run":     ["s1_00", "s1_01", "s1_02", "s1_03"],
    "stand":   ["s1_11"],
    "sit":     ["s3_08"],
    "sit_side": ["s2_02"],
    "loaf":    ["s4_00"],
    "sleep":   ["s4_01"],
    "sleep2":  ["s3_06"],
    "lick":    ["s4_11", "s4_10"],
    "stretch": ["s4_04"],
    "yawn":    ["s4_06"],
    "happy":   ["s3_09"],
    "hiss":    ["s1_09"],
    "hold":    ["s1_08"],
    "leap":    ["s2_08"],
    "crouch":  ["s2_06"],
    "sit_back": ["s3_01"],          # sırtı dönük oturma (oyun izlerken)
    "paw_up":  ["s1_10"],           # fareye pati
    "stand_paws": ["s0_04"],
    "roll":    ["s4_15", "s3_16"],
    "play_bow": ["s3_14"],
    "scratch_ear": ["s4_08"],
    "shake":   ["s4_05"],
    "stalk":   ["s2_06", "s2_07"],
    "tongue":  ["s4_09"],
}


def strip_purple(a):
    """Zıplama karesindeki kelebeği sil (kelebek ayrı uçuyor)."""
    r, g, b = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
    purple = ((r - g) > 30) & ((b - g) > 30) | (((r - g) > 60) & ((r - b) < 60) & (g < 170) & (b > 120))
    a[..., 3][purple] = 0
    return a


def light_blue_eyes(a):
    """Gözleri parlak açık maviye çevirir (iris pikselleri: mavi baskın)."""
    rgb = a[..., :3].astype(np.float32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    eye = (a[..., 3] > 100) & ((b - r) > 12) & (b > 90)
    if eye.any():
        lum = (0.3 * r + 0.59 * g + 0.11 * b)[eye] / 255.0
        target = np.array([150, 212, 250], np.float32)        # açık gök mavisi
        light = np.clip(0.55 + 0.6 * lum, 0, 1.15)[:, None]
        new = np.clip(target * light, 0, 255)
        rgb[eye] = rgb[eye] * 0.25 + new * 0.75
        a[..., :3] = rgb.astype(np.uint8)
    return a


meta = {}
for anim, frames in ANIMS.items():
    meta[anim] = []
    for k, src in enumerate(frames):
        im = Image.open(os.path.join(RAW, src + ".png")).convert("RGBA")
        f = BASE / SHEET[src[1]] * 1.0   # yüzler yakın çekim
        im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
        a = np.asarray(im).copy()
        a = light_blue_eyes(a)
        if anim == "leap":
            a = strip_purple(a)
            h, w = a.shape[:2]
            a[: int(h * 0.2), int(w * 0.8):, 3] = 0     # sağ üst köşedeki kelebek
            ys, xs = np.nonzero(a[..., 3] > 10)
            a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        al = a[..., 3] > 115
        ys, xs = np.nonzero(al)
        cx = float(xs.mean())
        Image.fromarray(a, "RGBA").save(os.path.join(OUT, f"{anim}_{k}.png"))
        meta[anim].append({"w": int(a.shape[1]), "h": int(a.shape[0]), "cx": round(cx, 1)})

# kelebek: sayfadan doğrudan kes
src = Image.open(os.path.join(ROOT, "WhatsApp Image 2026-12-13 at 8.17.25 PMm.jpeg")).convert("RGB")
crop = np.asarray(src.crop((292, 118, 350, 172))).astype(int)
mx, mn = crop.max(axis=2), crop.min(axis=2)
m = ((mx - mn) > 40) | (crop.mean(axis=2) < 120)
from scipy import ndimage
m = ndimage.binary_closing(m, iterations=1)
lab, n = ndimage.label(m)
if n:
    big = np.argmax(ndimage.sum(m, lab, range(1, n + 1))) + 1
    m = lab == big
alpha = (ndimage.gaussian_filter(m.astype(float), 0.5) * 255).clip(0, 255).astype(np.uint8)
bf = np.dstack([crop.astype(np.uint8), alpha])
ys, xs = np.nonzero(alpha > 20)
bf = bf[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
Image.fromarray(bf, "RGBA").save(os.path.join(OUT, "butterfly.png"))

with open(os.path.join(OUT, "sprites.json"), "w", encoding="utf-8") as fh:
    json.dump(meta, fh, indent=1)
print("tamam:", sum(len(v) for v in ANIMS.values()), "kare + kelebek")
