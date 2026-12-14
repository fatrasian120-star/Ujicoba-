"""Transisi antar sudut kamera (geser cepat, zoom, kilat). Pakai: python post.py folder_frame_30fps"""
import json, sys, glob
import numpy as np
from PIL import Image

files = sorted(glob.glob(sys.argv[1] + "/*.png"))
cfg = json.load(open("adegan.json"))
N = 4                                              # frame sebelum dan sesudah potongan

def zoom(a, s):
    h, w = a.shape[:2]; cw, ch = w/s, h/s
    box = ((w-cw)/2, (h-ch)/2, (w+cw)/2, (h+ch)/2)
    return np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR, box=box))

def blur_x(a, L):
    if L < 2: return a.astype(np.float32)
    p = np.pad(a.astype(np.float32), ((0, 0), (L//2+1, L - L//2), (0, 0)), mode="reflect")
    c = np.cumsum(p, axis=1)
    return (c[:, L:L+a.shape[1]] - c[:, :a.shape[1]]) / L

arah = 1
for waktu, jenis in cfg["transisi"]:
    c = round(waktu * 30)
    for k in range(-N, N):
        i = c + k
        if not 0 <= i < len(files): continue
        w = 1 - abs(k + .5) / N                     # 0..1, puncak di titik potong
        e = w * w
        a = np.array(Image.open(files[i]).convert("RGB"))
        W = a.shape[1]
        if jenis == "geser":
            geser = int((-1 if k < 0 else 1) * arah * e * W * .45)
            pad = abs(geser) + 1
            p = np.pad(a, ((0, 0), (pad, pad), (0, 0)), mode="reflect")
            out = blur_x(p[:, pad+geser:pad+geser+W], int(e * W * .35))
        elif jenis == "zoom":
            out = np.mean([zoom(a, 1 + e*(.05 + .07*j)) for j in range(6)], axis=0)
        else:
            out = a + (255 - a.astype(np.float32)) * e * .85
        Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(files[i], compress_level=1)
    if jenis == "geser": arah = -arah
print("transisi selesai:", len(cfg["transisi"]))
