"""Fotoğraflardaki kedileri (ve eşyaları) arka plandan ayırıp tek tek şeffaf PNG olarak kaydeder.

Arka plan açık, soğuk (mavimsi) gri; gölgeler de soğuk gri. Kedi sıcak bej/kahve,
eşyalar (kase, kutu, yumak, kelebek) doygun renkli. Bu farkla maske çıkarılır,
kenardaki gri haleler temizlenir."""
import glob
import os

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sprites", "raw")
os.makedirs(OUT, exist_ok=True)
for f in glob.glob(os.path.join(OUT, "*.png")):
    os.remove(f)


def masks(im):
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    mx, mn = im.max(axis=2), im.min(axis=2)
    bright = (r + g + b) / 3
    warm = (r - b) > 14
    dark = bright < 150
    sat = (mx - mn) > 38
    fg = warm | dark | sat
    # arka plana benzeyen: açık, soğuk, doygun olmayan
    bglike = (~warm) & (bright > 175) & ((mx - mn) < 30)
    return fg, bglike


sheet_tiles = []
files = sorted(glob.glob(os.path.join(ROOT, "*.jpeg")))
for si, path in enumerate(files):
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.int16)
    fg, bglike = masks(im)
    fg = ndimage.binary_opening(fg, iterations=1)
    fg = ndimage.binary_closing(fg, iterations=2)
    fg = ndimage.binary_fill_holes(fg)
    grown = ndimage.binary_dilation(fg, iterations=6)
    lab, n = ndimage.label(grown)
    for i, sl in enumerate(ndimage.find_objects(lab)):
        comp = (lab[sl] == i + 1) & fg[sl]
        if comp.sum() < 1500:
            continue
        sub = im[sl]
        # kenar halesi: dış kenardan başlayıp sıcak (kedi) rengi olmayan açık
        # pikselleri katman katman soy (gri hale, dışarı taşan beyaz bıyıklar)
        sr, sg, sb = sub[..., 0], sub[..., 1], sub[..., 2]
        smx, smn = sub.max(axis=2), sub.min(axis=2)
        light_cool = ((sr - sb) < 12) & (((sr + sg + sb) / 3) > 150) & ((smx - smn) < 45)
        for _ in range(8):
            ring = comp & ~ndimage.binary_erosion(comp)
            kill = ring & light_cool
            if not kill.any():
                break
            comp &= ~kill
        # bacak aralarında kapalı kalmış arka plan cepleri (beyaz lekeler): kalın
        # (aşındırmaya dayanan) açık-soğuk bölgeleri sil; ince bıyık çizgileri kalır
        # sadece gerçekten arka plan renginde olan cepler (gözlerin açık mavisi korunur)
        bgc = np.median(np.concatenate([im[0], im[-1], im[:, 0], im[:, -1]]), axis=0)
        near_bg = np.abs(sub - bgc).max(axis=2) < 24
        pocket = comp & light_cool & near_bg
        lab3, n3 = ndimage.label(pocket)
        if n3:
            core = ndimage.binary_erosion(pocket)
            keep_ids = np.unique(lab3[core])
            holes = np.isin(lab3, keep_ids[keep_ids > 0])
            comp &= ~ndimage.binary_dilation(holes, iterations=1)
        # dış kenardan son bir tur: çok açık, doygun olmayan pikselleri soy
        very_light = ((smn > 200) & ((smx - smn) < 40))
        for _ in range(3):
            ring = comp & ~ndimage.binary_erosion(comp)
            kill = ring & very_light
            if not kill.any():
                break
            comp &= ~kill
        comp = ndimage.binary_opening(comp, iterations=1)
        lab2, n2 = ndimage.label(comp)
        if n2 > 1:      # soyma sonrası kopan küçük kırıntıları at
            sizes = ndimage.sum(comp, lab2, range(1, n2 + 1))
            comp = np.isin(lab2, 1 + np.nonzero(sizes >= max(40, sizes.max() * 0.02))[0])
        mask = comp
        alpha = ndimage.gaussian_filter(mask.astype(np.float32), 0.45)
        alpha = np.clip((alpha - 0.2) * 1.8, 0, 1)
        rgba = np.dstack([sub.astype(np.uint8), (alpha * 255).astype(np.uint8)])
        ys, xs = np.nonzero(alpha > 0.05)
        rgba = rgba[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        name = f"s{si}_{i:02d}.png"
        Image.fromarray(rgba, "RGBA").save(os.path.join(OUT, name))
        sheet_tiles.append(name)

# önizleme sayfası
tw, th, cols = 180, 150, 9
rows = (len(sheet_tiles) + cols - 1) // cols
sheet = Image.new("RGB", (cols * tw, rows * th), (40, 120, 60))
d = ImageDraw.Draw(sheet)
for k, name in enumerate(sheet_tiles):
    t = Image.open(os.path.join(OUT, name))
    t.thumbnail((tw - 10, th - 25))
    x, y = (k % cols) * tw, (k // cols) * th
    sheet.paste(t, (x + 5, y + 5), t)
    d.text((x + 5, y + th - 18), name, fill=(255, 255, 255))
sheet.save(os.path.join(ROOT, "sprites", "_preview.png"))
print(len(sheet_tiles), "parça")
