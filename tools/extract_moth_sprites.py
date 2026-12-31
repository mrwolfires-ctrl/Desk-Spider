"""Extrai os quadros do sprite sheet da mariposa em PNGs transparentes limpos.

Uso:  python tools/extract_moth_sprites.py assets/moth/sprite_sheet_rascunho.png assets/moth
Gera assets/moth/frames/*.png e assets/moth/atlas.json (o que o jogo carrega).
Se o sheet mudar (quantidade de quadros por linha), ajuste `expected` abaixo.
"""
import json, os, shutil, sys, numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

SRC = sys.argv[1] if len(sys.argv) > 1 else "assets/moth/sprite_sheet_rascunho.png"
DEST = sys.argv[2] if len(sys.argv) > 2 else "assets/moth"
OUT = os.path.join(DEST, "frames")
names = ["voo_asas_batendo", "voo_asas_abertas", "pouso", "repouso_asas_fechadas", "decolagem", "alerta",
         "morte_desaparecimento", "voo_transicoes_extras", "repouso_pouso_variacoes", "escala_tamanhos",
         "variacoes_de_cor", "sprites_extras_asas"]
expected = dict(zip(names, [11, 11, 9, 11, 11, 10, 10, 14, 13, 6, 6, 10]))

im = Image.open(SRC).convert("RGBA")
a = np.array(im)
alpha = a[..., 3]
mask = alpha > 6
rgb = a[..., :3].astype(int)

# --- rótulos (pílulas escuras) ---
pill = (alpha > 200) & (rgb.max(axis=2) < 62)
lab, _ = ndi.label(ndi.binary_closing(pill, iterations=3))
labels = []
for i, (ys, xs) in enumerate(ndi.find_objects(lab), 1):
    h, w = ys.stop - ys.start, xs.stop - xs.start
    if 12 <= h <= 32 and 35 <= w <= 200 and (lab[ys, xs] == i).sum() > .5 * h * w:
        labels.append([xs.start, ys.start, xs.stop, ys.stop])
labels.sort(key=lambda l: (l[1], l[0]))
if len(labels) == 11:
    labels.append([13, 687, 118, 702]); labels.sort(key=lambda l: (l[1], l[0]))
assert len(labels) == 12, len(labels)
clean = mask.copy()
for x0, y0, x1, y1 in labels:                       # remove pílula + sombra
    clean[max(0, y0 - 3):y1 + 9, max(0, x0 - 4):x1 + 5] = False

# --- sprites ---
lab2, _ = ndi.label(ndi.binary_dilation(clean, iterations=3))
sprites = []
for i, (ys, xs) in enumerate(ndi.find_objects(lab2), 1):
    reg = (lab2[ys, xs] == i) & clean[ys, xs]
    if reg.sum() >= 40:
        sprites.append(dict(id=i, x0=xs.start, y0=ys.start, x1=xs.stop, y1=ys.stop))
rows = {n: [] for n in names}
for s in sprites:
    cx, cy = (s["x0"] + s["x1"]) / 2, (s["y0"] + s["y1"]) / 2
    if cy >= 695:
        n = names[9] if cx < 378 else names[10] if cx < 816 else names[11]
    else:
        n = names[max(i for i, l in enumerate(labels[:9]) if l[1] - 4 <= cy)]
    rows[n].append(s)

def split(s):
    x0, x1, y0, y1 = s["x0"], s["x1"], s["y0"], s["y1"]
    sub = (lab2[y0:y1, x0:x1] == s["id"]) & clean[y0:y1, x0:x1]
    col = sub.sum(axis=0).astype(float)
    w = x1 - x0
    lo, hi = int(w * .3), int(w * .7)
    k = lo + int(np.argmin(np.convolve(col, np.ones(5) / 5, mode="same")[lo:hi]))
    out = []
    for xa, xb in ((0, k), (k, w)):
        part = sub[:, xa:xb]
        ys = np.where(part.any(axis=1))[0]
        if len(ys):
            out.append(dict(id=s["id"], x0=x0 + xa, x1=x0 + xb, y0=y0 + int(ys[0]), y1=y0 + int(ys[-1]) + 1))
    return out

shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
atlas = {}
for name in names:
    ss = rows[name]
    while len(ss) < expected[name]:
        ss.sort(key=lambda s: s["x1"] - s["x0"]); ss.extend(split(ss.pop()))
    ss.sort(key=lambda s: s["x0"])
    atlas[name] = []
    for i, s in enumerate(ss):
        x0, y0, x1, y1 = s["x0"], s["y0"], s["x1"], s["y1"]
        keep = (lab2[y0:y1, x0:x1] == s["id"]) & clean[y0:y1, x0:x1]
        # descarta fragmentos soltos longe do corpo (restos de rótulo, linhas)
        pieces, n = ndi.label(ndi.binary_dilation(keep, iterations=2))
        if n > 1:
            sizes = ndi.sum(keep, pieces, range(1, n + 1))
            keep &= np.isin(pieces, [k + 1 for k, v in enumerate(sizes) if v >= .06 * sizes.max()])
        ys, xs = np.where(keep)
        if len(ys) == 0: continue
        y0, y1, x0, x1 = y0 + ys.min(), y0 + ys.max() + 1, x0 + xs.min(), x0 + xs.max() + 1
        sub = a[y0:y1, x0:x1].copy()
        full = np.zeros((y1 - y0, x1 - x0), bool)
        full[(ys + (s["y0"] - y0)), (xs + (s["x0"] - x0))] = True
        full = ndi.binary_dilation(full, iterations=1) & (sub[..., 3] > 0)   # mantém a franja suave
        sub[~full] = 0
        fr = Image.fromarray(sub, "RGBA")
        fn = f"{name}_{i:02d}.png"; fr.save(f"{OUT}/{fn}")
        atlas[name].append(dict(file=fn, w=fr.width, h=fr.height))
    print(f"{name:26s} {len(atlas[name]):2d}", [f['w'] for f in atlas[name]])
json.dump(atlas, open(os.path.join(DEST, "atlas.json"), "w"), indent=1)

# folha de contato com xadrez (mostra a transparência)
W, y = 1400, 0
sheet = Image.new("RGBA", (W, 1500), (255, 255, 255, 255))
chk = Image.new("RGBA", (16, 16), (232, 232, 236, 255)); ImageDraw.Draw(chk).rectangle((0, 0, 7, 7), fill=(210, 210, 216, 255)); ImageDraw.Draw(chk).rectangle((8, 8, 15, 15), fill=(210, 210, 216, 255))
for yy in range(0, 1500, 16):
    for xx in range(0, W, 16): sheet.paste(chk, (xx, yy))
dr = ImageDraw.Draw(sheet)
for name, frames in atlas.items():
    dr.text((8, y + 2), name, fill=(0, 0, 0, 255)); y += 14
    x, h = 10, max(f["h"] for f in frames)
    for f in frames:
        fr = Image.open(f"{OUT}/{f['file']}")
        sheet.alpha_composite(fr, (x, y)); x += fr.width + 10
    y += h + 10
sheet.crop((0, 0, W, y)).save(os.path.join(DEST, "folha_de_contato.png")); print("folha de contato salva")
