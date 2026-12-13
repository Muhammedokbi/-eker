"""ChatGPT'de çizilen sprite sayfalarını kediye ekler.

Kullanım: çizimleri  yeni_cizimler/  klasörüne aşağıdaki adlarla koy, sonra
    python tools\\import_chatgpt.py
çalıştır. Yeşil (#00FF00) arka plan silinir, kareler soldan sağa (birden çok
sıra varsa yukarıdan aşağıya) sırayla okunur, hepsi aynı ölçeğe getirilir ve
sprites/base/ içine yazılır. Var olan eski pozun yerini yenisi alır.
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN = os.path.join(ROOT, "yeni_cizimler")
OUT = os.path.join(ROOT, "sprites", "base")

# dosya adı → (animasyon adı, ters sırayla da kaydedilecek ad)
SHEETS = {
    "walk":      ("walk", None),
    "run":       ("run", None),
    "idle_sit":  ("sit", None),
    "sit_down":  ("sit_down", "stand_up"),
    "lie_down":  ("lie_down", "sit_up"),
    "sleep":     ("sleep", None),
    "groom":     ("lick", None),
    "stretch":   ("stretch", None),
    "yawn":      ("yawn", None),
    "turn":      ("turn", None),
    "jump":      ("leap", None),
    "held":      ("hold", None),
    "happy":     ("happy", None),
    "loaf":      ("loaf", None),
    "stand":     ("stand", None),
    "back_watch": ("sit_back", None),
    "swat":      ("paw_up", None),
    "angry":     ("hiss", None),
    "sing":      ("sing", None),
    "roll":      ("roll", None),
    "scratch_ear": ("scratch_ear", None),
    "sleep_back": ("sleep_back", None),
}
# fotoğraftan kesilmiş eski pozlar: çizimlerle uyumsuz, kediden çıkarılır
PHOTO_ONLY = ("crouch", "stalk", "sit_side", "stand_paws", "play_bow", "scratch_ear", "shake", "tongue", "sleep2")


def color_stats(frames):
    """Krem tüyün ve koyu uçların ortalama rengi (sayfalar arası renk farkını eşitlemek için)."""
    px = np.concatenate([f[..., :3][f[..., 3] > 200].reshape(-1, 3) for f in frames]).astype(np.float32)
    lum = px.mean(1)
    light = px[lum > 150].mean(0)
    dark = px[(lum > 40) & (lum < 110)].mean(0)
    return light, dark


def match_colors(frames, ref):
    """Sayfanın rengini yürüyüş sayfasına benzetir: kimi sayfalar pembe/kırmızımsı çizilmiş."""
    light, dark = color_stats(frames)
    gl = np.clip(ref[0] / light, 0.8, 1.25)
    gd = np.clip(ref[1] / dark, 0.8, 1.25)
    out = []
    for f in frames:
        rgb = f[..., :3].astype(np.float32)
        t = np.clip((rgb.mean(2, keepdims=True) - 70) / 100, 0, 1)
        g = gd * (1 - t) + gl * t
        out.append(np.dstack([np.clip(rgb * g, 0, 255).astype(np.uint8), f[..., 3]]))
    return out
MAX_REL = {"held": 1.6}   # kucakta sarkan kedi en fazla yürüyüş boyunun 1.6 katı
WALK_BODY_H = 104.0   # yürüyen kedinin boyu (mevcut pozlarla aynı ölçek)


def key_green(rgb):
    r, g, b = [rgb[..., i].astype(np.int16) for i in range(3)]
    bg = (g - np.maximum(r, b) > 50) & (g > 110)
    fg = ~bg
    fg = ndimage.binary_opening(fg, iterations=1)
    # delikleri doldur ama bacak aralarında kalan yeşil cepleri geri aç
    fg = ndimage.binary_fill_holes(fg) & ~ndimage.binary_dilation(bg, iterations=1)
    return fg


def despill(rgb, mask):
    out = rgb.astype(np.int16)
    r, g, b = out[..., 0], out[..., 1], out[..., 2]
    edge = mask & ~ndimage.binary_erosion(mask, iterations=3)
    lim = np.maximum(r, b)
    g[edge] = np.minimum(g[edge], lim[edge])
    g[:] = np.minimum(g, lim + 4)      # kedide yeşil renk yok: kalan en ufak yeşil izi de sil
    return np.clip(out, 0, 255).astype(np.uint8)


def frames_of(path):
    rgb = np.asarray(Image.open(path).convert("RGB"))
    fg = key_green(rgb)
    rgb = despill(rgb, fg)
    grown = ndimage.binary_dilation(fg, iterations=4)
    lab, n = ndimage.label(grown)
    objs = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        m = (lab[sl] == i + 1) & fg[sl]
        if m.sum() < 400:
            continue
        objs.append((sl, m))
    if not objs:
        return []
    big = max(o[1].sum() for o in objs)
    objs = [o for o in objs if o[1].sum() > big * 0.15]
    # sıralama: sıra sıra (y merkezine göre kümele), her sırada soldan sağa
    hmed = np.median([o[0][0].stop - o[0][0].start for o in objs])
    objs.sort(key=lambda o: (round(((o[0][0].start + o[0][0].stop) / 2) / (hmed * 0.8)), o[0][1].start))
    out = []
    for sl, m in objs:
        alpha = ndimage.gaussian_filter(m.astype(np.float32), 0.5)
        alpha = (np.clip((alpha - 0.15) * 1.6, 0, 1) * 255).astype(np.uint8)
        part = rgb[sl].copy()
        part[~m] = (60, 40, 32)        # şeffaf yerlerde yeşil kalmasın (ölçeklerken kenara sızmasın)
        out.append(np.dstack([part, alpha]))
    # tabanları hizala: hepsi aynı alt çizgide dursun diye ayrı ayrı kırpılmış halde döner
    return out


def main():
    if not os.path.isdir(IN):
        os.makedirs(IN)
        print("yeni_cizimler klasörü oluşturuldu; çizimleri oraya koy.")
        return
    with open(os.path.join(OUT, "sprites.json"), encoding="utf-8") as f:
        meta = json.load(f)
    found = {}
    for name in SHEETS:
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            p = os.path.join(IN, name + ext)
            if os.path.exists(p):
                found[name] = frames_of(p)
                print(f"{name}{ext}: {len(found[name])} kare")
    if not found:
        print("yeni_cizimler içinde tanınan dosya yok. Adlar:", ", ".join(SHEETS))
        return
    # ayrı "stand" çizimi yoksa: oturma geçişinin ilk karesi (ayakta duran kedi) kullanılır
    if "stand" not in found and found.get("sit_down"):
        found["stand"] = [found["sit_down"][0]]
    # ortak ölçek: yürüme karelerinin boyu → WALK_BODY_H (yoksa tüm karelerin ortalaması)
    ref = found.get("walk") or [f for v in found.values() for f in v]
    scale = WALK_BODY_H / np.median([f.shape[0] for f in ref])
    if "walk" not in found:
        print("Uyarı: walk.png yok, ölçek tahmini; en iyi sonuç için walk.png de ekle.")
    ref_col = color_stats(found["walk"]) if "walk" in found else None
    for name, frames in found.items():
        anim, rev = SHEETS[name]
        if ref_col is not None and name != "walk":
            frames = match_colors(frames, ref_col)
        # bazı sayfalar daha büyük ölçekte çizilmiş olabilir: beklenen boydan büyükse küçült
        sheet_scale = scale
        lim = MAX_REL.get(name)
        if lim:
            sheet_scale = min(scale, lim * WALK_BODY_H / np.median([f.shape[0] for f in frames]))
        for target, seq in ((anim, frames), (rev, frames[::-1] if rev else None)):
            if not target or not seq:
                continue
            for f in os.listdir(OUT):
                if f.startswith(target + "_") and f[len(target) + 1:-4].isdigit():
                    os.remove(os.path.join(OUT, f))
            meta[target] = []
            for k, a in enumerate(seq):
                im = Image.fromarray(a, "RGBA")
                im = im.resize((max(1, round(im.width * sheet_scale)), max(1, round(im.height * sheet_scale))),
                               Image.LANCZOS)
                al = np.asarray(im)[..., 3] > 115
                ys, xs = np.nonzero(al)
                px = np.asarray(im.convert("RGBA")).copy()          # ölçeklemede sızan yeşili de temizle
                px[..., 1] = np.minimum(px[..., 1], np.maximum(px[..., 0], px[..., 2]).astype(np.int16) + 4).astype(np.uint8)
                Image.fromarray(px).save(os.path.join(OUT, f"{target}_{k}.png"))
                meta[target].append({"w": im.width, "h": im.height, "cx": round(float(xs.mean()), 1)})
            print(f"  → {target}: {len(seq)} kare")
    for old in PHOTO_ONLY:
        if old in meta and old not in [SHEETS[n][0] for n in found]:
            del meta[old]
            for f in os.listdir(OUT):
                if f.startswith(old + "_") and f[len(old) + 1:-4].isdigit():
                    os.remove(os.path.join(OUT, f))
            print(f"  ✗ {old}: fotoğraf pozu çıkarıldı")
    with open(os.path.join(OUT, "sprites.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    print("Tamam. Kediyi yeniden başlat (sağ tık > Hepsini kapat, sonra seker.pyw).")


if __name__ == "__main__":
    sys.exit(main())
