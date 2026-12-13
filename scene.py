"""Short horor komedi 47 detik: Kuntilanak Ketawa Hihihi, Ternyata Lagi Nonton Drakor.
Dunia: potongan kos dua kamar (rumah boneka tanpa atap dan dinding depan), malam hari.
Kamar kiri = anak kos. Kamar kanan = kamar "kosong" tempat kuntilanak nonton drakor.
Karakter 2D datar yang selalu menghadap kamera. Blender (bpy 4.5) + Cycles CPU, render lewat GitHub Actions.
STATUS: belum pernah dirender. Jalankan mode stills dulu (2 foto per adegan), kirim fotonya, baru perbaiki.
Durasi tiap adegan ada di DUR (detik). Ubah angkanya mengikuti rekaman dialog; FRAMES ikut otomatis."""
import argparse, math, os, random, sys

FPS = 24
#       1 tengah malam, 2 suara hihihi, 3 ketuk dinding, 4 kamar sebelah, 5 muncul dan ditegur, 6 wifi, 7 penutup
DUR = [6, 6, 6, 8, 8, 7, 6]
START = [sum(DUR[:i]) * FPS for i in range(len(DUR))]
FRAMES = sum(DUR) * FPS

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=32)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--out", default="out")
ap.add_argument("--info", action="store_true", help="cetak 'FRAMES FPS' lalu keluar")
a = ap.parse_args()
if a.info:
    print(FRAMES, FPS)
    sys.exit(0)

import bpy
from mathutils import Vector

random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene

# ---------- alat bantu ----------
def lin(h):
    c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1]

def mat(name, c1, c2=None, scale=5.0, rough=0.8, bump=0.0, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    p = N["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(c1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if emit:
        p.inputs["Emission Color"].default_value = lin(c1)
        p.inputs["Emission Strength"].default_value = emit
    if c2:
        tc = N.new("ShaderNodeNewGeometry")
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = 8
        rp = N.new("ShaderNodeValToRGB")
        e = rp.color_ramp.elements
        e[0].position, e[0].color = 0.38, lin(c1)
        e[1].position, e[1].color = 0.64, lin(c2)
        L.new(tc.outputs["Position"], nz.inputs["Vector"])
        L.new(nz.outputs["Fac"], rp.inputs["Fac"])
        L.new(rp.outputs["Color"], p.inputs["Base Color"])
        if bump:
            b = N.new("ShaderNodeBump")
            b.inputs["Strength"].default_value = bump
            b.inputs["Distance"].default_value = 0.05
            L.new(nz.outputs["Fac"], b.inputs["Height"])
            L.new(b.outputs["Normal"], p.inputs["Normal"])
    return m

FLATS = []
def flat(h):
    """Warna datar untuk karakter 2D (tidak terpengaruh cahaya)."""
    key = "flat_" + h
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    e = N.new("ShaderNodeEmission"); e.inputs["Color"].default_value = lin(h)
    L.new(e.outputs[0], N["Material Output"].inputs["Surface"])
    FLATS.append(e)
    return m

def mesh(name, verts, faces, m=None):
    d = bpy.data.meshes.new(name); d.from_pydata(verts, [], faces); d.update()
    if m: d.materials.append(m)
    return d

def obj(name, data, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, data); S.collection.objects.link(o)
    o.location = loc
    if parent: o.parent = parent
    return o

def box(x, y, z, sx, sy, sz, m, bevel=0.0, parent=None):
    v = [(i*sx/2, j*sy/2, k*sz/2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    f = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
    o = obj("box", mesh("box", v, f, m), (x, y, z), parent)
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
    return o

def plane(x0, x1, y0, y1, z, m):
    obj("plane", mesh("plane", [(x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z)], [(0,1,2,3)], m))

def tabung(x, y, z, r, h, m, seg=20, parent=None):
    """Silinder dengan sumbu Z, berpusat di (x, y, z)."""
    v = [(r*math.cos(i/seg*6.2832), r*math.sin(i/seg*6.2832), s*h/2) for s in (-1, 1) for i in range(seg)]
    f = [(i, (i+1) % seg, seg+(i+1) % seg, seg+i) for i in range(seg)]
    f += [tuple(reversed(range(seg))), tuple(range(seg, 2*seg))]
    return obj("tabung", mesh("tabung", v, f, m), (x, y, z), parent)

def bola(r, m, seg=10, ring=7):
    v = [(0, 0, r)]
    for j in range(1, ring):
        th = math.pi * j / ring
        for i in range(seg):
            ph = 2 * math.pi * i / seg
            v.append((r*math.sin(th)*math.cos(ph), r*math.sin(th)*math.sin(ph), r*math.cos(th)))
    v.append((0, 0, -r))
    f = [(0, 1+i, 1+(i+1) % seg) for i in range(seg)]
    for j in range(ring - 2):
        for i in range(seg):
            p0 = 1 + j*seg + i; p1 = 1 + j*seg + (i+1) % seg
            f.append((p0, p0+seg, p1+seg, p1))
    last = len(v) - 1; base = 1 + (ring-2)*seg
    f += [(last, base+(i+1) % seg, base+i) for i in range(seg)]
    return mesh("bola", v, f, m)

def lerp(p, q, k): return p + (q - p) * k
def ease(t):
    t = max(0, min(1, t)); return 1 - (1 - t) ** 3
def smooth(t):
    t = max(0, min(1, t)); return t * t * (3 - 2 * t)
def dalam(wins, ts):
    return any(w0 <= ts <= w1 for w0, w1 in wins)

HIDDEN = (0, 0, -60)
def taruh(o, x, y, z, s=1.0):
    o.location = (x, y, z); o.scale = (s, s, s)
def buang(o):
    o.location = HIDDEN

DINAMIS = []     # semua yang muncul-hilang per adegan (disembunyikan dulu tiap frame)
HADAP = []       # kartu 2D yang selalu menghadap kamera

# ---------- potongan kos: dua kamar, partisi di x=0 ----------
W, T, H, D = 2.2, .12, 2.9, 3.6
lantai = mat("lantai", "8a7b68", "a39580", 3, .6, .25)
dinding = mat("dinding", "6f7f78", "8a9a92", 2.2, .9, .1)
dinding2 = mat("dinding2", "7d6f86", "958aa0", 2.2, .9, .1)
kayu = mat("kayu", "5a4430", "7a5e42", 14, .85, .5)
kayu2 = mat("kayu2", "7a5e42", "9a7a56", 12, .8, .4)
putih = mat("putih", "cfcabf", rough=.7)

plane(-W - T, W + T, 0, D + T, 0, lantai)
by = D + T / 2
box(0, by, .6, 2*W + 2*T, T, 1.2, dinding)                  # belakang bawah (z 0-1.2)
box(0, by, 2.6, 2*W + 2*T, T, .6, dinding)                   # belakang atas (z 2.3-2.9)
for (cx_, w_) in ((-1.96, .72), (.15, 1.1), (2.11, .42)):    # tiang antar jendela
    box(cx_, by, 1.75, w_, T, 1.1, dinding)
for cxw in (-1.0, 1.3):                                      # bingkai dua jendela (lebar 1.2)
    for (x, z, sx, sz) in [(cxw, 1.2, 1.3, .05), (cxw, 2.3, 1.3, .05), (cxw - .6, 1.75, .05, 1.1), (cxw + .6, 1.75, .05, 1.1)]:
        box(x, D - .02, z, sx, .1, sz, putih)
box(-W - T/2, (D + T)/2, H/2, T, D + T, H, dinding2)         # dinding kiri
box(W + T/2, (D + T)/2, H/2, T, D + T, H, dinding2)          # dinding kanan
box(0, .5, H/2, T, 1.0, H, dinding)                          # partisi depan
box(0, 2.75, H/2, T, 1.7, H, dinding)                        # partisi belakang
box(0, 1.45, 2.45, T, .9, .9, dinding)                       # atas pintu (pintu tembus y 1.0-1.9)
for y_ in (1.0, 1.9):
    box(0, y_, 1.0, .16, .06, 2.0, putih)                    # kusen pintu

bulan_m = mat("bulan", "fff3cf", rough=.5, emit=8.0)
obj("bulan", bola(.45, bulan_m, 16, 10), (-1.0, 5.6, 2.0))

# kamar kiri (anak kos): kasur, nakas, lampu tidur, sandal
sprei = mat("sprei", "4f6f88", "6a8aa3", 20, .9, .3)
selimut = mat("selimut", "8a5a4a", "a8705d", 18, .9, .3)
box(-1.5, 2.7, .17, 1.4, 1.8, .34, kayu, .02)
box(-1.5, 2.7, .44, 1.36, 1.76, .2, sprei, .06)
box(-1.5, 3.35, .6, .8, .35, .12, putih, .05)
box(-1.5, 2.3, .56, 1.3, .8, .06, selimut, .03)
box(-.5, 3.3, .25, .4, .4, .5, kayu2, .01)
tabung(-.5, 3.3, .53, .09, .06, kayu)
lampu_m = mat("lampu_kap", "ffd9a0", rough=.6, emit=3.0)
tabung(-.5, 3.3, .66, .11, .2, lampu_m, 16)
box(-1.0, .5, .02, .3, .14, .04, mat("sandal", "b8452e", rough=.8), .01)

# kamar kanan ("kosong"): kasur busa, kardus, laptop di peti, camilan, tisu
busa = mat("busa", "9d8f73", "b5a688", 16, .95, .3)
karton = mat("karton", "9a7a4e", "b8955f", 10, .95, .3)
box(1.5, 2.95, .12, 1.4, 1.4, .24, busa, .03)
box(.55, 3.2, .2, .5, .4, .4, karton, .01)
box(.75, 3.25, .55, .35, .3, .3, karton, .01)
box(1.75, 1.5, .15, .6, .45, .3, kayu2, .01)
LAP = obj("laptop", None, (1.75, 1.5, .3)); LAP.rotation_euler.z = -.5
box(0, 0, .01, .42, .3, .02, mat("laptop", "3b3f48", rough=.4, metal=.6), 0, LAP)
layar_m = mat("layar", "9fc7e8", rough=.3, emit=3.0)
sc = box(0, .15, .14, .42, .015, .26, layar_m, 0, LAP); sc.rotation_euler.x = -.2
mangkuk_m = mat("mangkuk", "c9402e", rough=.5)
tabung(1.2, 1.0, .06, .18, .12, mangkuk_m, 18)
keripik_m = mat("keripik", "f2b714", rough=.6)
kr = bola(.04, keripik_m, 6, 4)
for k in range(6):
    o = obj("keripik", kr, (1.2 + (k % 3 - 1) * .07, 1.0 + (k // 3 - .5) * .07, .15 + (k % 2) * .03))
tisu_m = mat("tisu", "f5f3ee", rough=.9)
TISU, TISU_POS = [], []
for k in range(9):
    px_, py_ = .75 + (k % 4) * .17 + ((k * .37) % 1) * .1, 1.3 + (k // 4) * .16 + ((k * .53) % 1) * .1
    o = box(px_, py_, .03, .13, .1, .05, tisu_m, .01)
    o.rotation_euler.z = k * .7
    TISU.append(o); TISU_POS.append((px_, py_))
DINAMIS += TISU

# ---------- karakter 2D ----------
INK = "15110f"
KULIT = "e0a878"

def poli(pts, warna, lapis, parent):
    v = [(x, -lapis * .0025, z) for x, z in pts]
    return obj("p", mesh("p", v, [tuple(range(len(v)))], flat(warna)), parent=parent)

def oval(cx, cz, rx, rz, n=28):
    return [(cx + rx*math.cos(i/n*6.2832), cz + rz*math.sin(i/n*6.2832)) for i in range(n)]

def bulat(cx, cz, rx, rz, warna, lapis, parent, tepi=.028):
    if tepi: poli(oval(cx, cz, rx + tepi, rz + tepi), INK, lapis, parent)
    return poli(oval(cx, cz, rx, rz), warna, lapis + 1, parent)

def garis(p0, p1, tebal, warna, lapis, parent, tutup=True):
    d = Vector((p1[0] - p0[0], p1[1] - p0[1])).normalized(); n = Vector((-d.y, d.x)) * tebal / 2
    poli([(p0[0]+n.x, p0[1]+n.y), (p0[0]-n.x, p0[1]-n.y), (p1[0]-n.x, p1[1]-n.y), (p1[0]+n.x, p1[1]+n.y)], warna, lapis, parent)
    if tutup:
        for p in (p0, p1):
            poli(oval(p[0], p[1], tebal/2, tebal/2, 12), warna, lapis, parent)

def besar(pts, kx, kz, cz):
    return [(x * kx, (z - cz) * kz + cz) for x, z in pts]

# --- anak kos ---
root = obj("anak_kos", None)
BIRU = "2f6fd0"
for s_ in (-1, 1):
    garis((s_*.10, .62), (s_*.12, .10), .12, INK, 1, root)
    garis((s_*.10, .62), (s_*.12, .10), .085, KULIT, 2, root)
    bulat(s_*.15, .05, .12, .05, "e4572e", 3, root, .02)
poli([(-.27,.50), (.27,.50), (.25,.86), (-.25,.86)], INK, 4, root)
poli([(-.245,.52), (.245,.52), (.225,.84), (-.225,.84)], "5b6573", 5, root)
poli([(-.30,.80), (.30,.80), (.25,1.34), (-.25,1.34)], INK, 7, root)
poli([(-.275,.83), (.275,.83), (.225,1.31), (-.225,1.31)], BIRU, 8, root)
poli(oval(0, 1.31, .10, .05), INK, 9, root)
poli(oval(0, 1.31, .08, .035), "1f4fa0", 10, root)
poli([(-.17,1.12), (-.06,1.12), (-.06,1.01), (-.17,1.01)], "1f4fa0", 9, root)

def buat_lengan(s_):
    p = obj("lengan", None, (s_ * .22, -.03, 1.27), root)
    garis((0, 0), (s_ * .17, -.33), .105, INK, 12, p)
    garis((0, 0), (s_ * .17, -.33), .07, KULIT, 13, p)
    bulat(s_ * .19, -.36, .06, .06, KULIT, 14, p, .02)
    bulat(0, 0, .09, .09, BIRU, 16, p, .022)
    return p
RA, LA = buat_lengan(1), buat_lengan(-1)

for s_ in (-1, 1):
    bulat(s_ * .265, 1.50, .045, .06, KULIT, 20, root, .018)
bulat(0, 1.50, .27, .27, KULIT, 22, root)
poli([(-.30,1.62), (-.29,1.75), (-.22,1.84), (-.12,1.90), (0,1.92), (.12,1.90), (.22,1.84), (.29,1.75), (.30,1.62), (.285,1.48),
      (.22,1.62), (.13,1.70), (.04,1.63), (-.05,1.71), (-.13,1.63), (-.21,1.69), (-.275,1.56)], INK, 30, root)
for pts in ([(-.12,1.88), (-.19,2.02), (-.03,1.91)], [(.0,1.91), (.07,2.06), (.13,1.89)], [(.14,1.87), (.27,1.97), (.22,1.8)]):
    poli(pts, INK, 30, root)
MATA, ALIS = [], []
for s_ in (-1, 1):
    m = obj("mata", None, (s_ * .10, 0, 1.49), root); MATA.append(m)
    bulat(0, 0, .038, .052, INK, 34, m, 0)
    bulat(.011, .018, .012, .014, "ffffff", 36, m, 0)
    b = obj("alis", None, (s_ * .10, 0, 1.585), root); ALIS.append(b)
    garis((-.055, 0), (.055, 0), .028, INK, 34, b)
MULUT = obj("mulut", None, (0, 0, 1.36), root)
bulat(0, 0, .07, .045, "6d1f1f", 34, MULUT, .014)

SENTER = obj("senter", None, HIDDEN, root)                       # senter di tangan
poli([(-.04,-.09), (.04,-.09), (.04,.05), (-.04,.05)], INK, 40, SENTER)
poli([(-.027,-.08), (.027,-.08), (.027,.04), (-.027,.04)], "4a4f58", 41, SENTER)
poli([(-.06,.05), (.06,.05), (.075,.13), (-.075,.13)], INK, 40, SENTER)
poli([(-.045,.055), (.045,.055), (.058,.12), (-.058,.12)], "ffe27a", 41, SENTER)
DINAMIS += [SENTER, root]
HADAP.append(root)

# --- kuntilanak (versi lucu: gaun putih, rambut panjang, pipi merah muda) ---
GAUN, PUCAT = "f2efe8", "e9e4dc"
kunti = obj("kuntilanak", None)
poli([(-.36,1.84), (-.42,1.5), (-.44,1.0), (-.42,.5), (-.30,.42), (-.2,.55), (-.1,.45), (0,.55), (.1,.45), (.2,.55), (.30,.42),
      (.42,.5), (.44,1.0), (.42,1.5), (.36,1.84), (.22,2.0), (0,2.06), (-.22,2.0)], INK, 1, kunti)
HEM = [(-.25,1.36), (.25,1.36), (.54,.38), (.34,.3), (.17,.42), (0,.3), (-.17,.42), (-.34,.3), (-.54,.38)]
poli(besar(HEM, 1.07, 1.04, .85), INK, 4, kunti)
poli(HEM, GAUN, 5, kunti)
for x_ in (-.2, .0, .2):
    poli([(x_ - .015, 1.25), (x_ + .015, 1.25), (x_ * 2 + .03, .45), (x_ * 2 - .03, .45)], "d6d2c8", 6, kunti)

def buat_lengan_k(s_):
    p = obj("lengan_k", None, (s_ * .21, -.03, 1.30), kunti)
    garis((0, 0), (s_ * .12, -.45), .13, INK, 12, p)
    garis((0, 0), (s_ * .12, -.45), .095, GAUN, 13, p)
    bulat(s_ * .13, -.48, .055, .055, PUCAT, 14, p, .02)
    return p
KRA, KLA = buat_lengan_k(1), buat_lengan_k(-1)

bulat(0, 1.56, .25, .27, PUCAT, 20, kunti)
for s_ in (-1, 1):
    bulat(s_ * .15, 1.46, .05, .03, "f4a6b0", 22, kunti, 0)
    poli([(s_ * .27, 1.84), (s_ * .33, 1.5), (s_ * .36, .95), (s_ * .28, .9), (s_ * .22, 1.3), (s_ * .2, 1.72)], INK, 30, kunti)
poli([(-.3,1.70), (-.25,1.9), (0,1.97), (.25,1.9), (.3,1.70), (.2,1.78), (.08,1.7), (-.04,1.77), (-.16,1.70)], INK, 30, kunti)
KMATA, KALIS = [], []
for s_ in (-1, 1):
    m = obj("mata_k", None, (s_ * .09, 0, 1.55), kunti); KMATA.append(m)
    bulat(0, 0, .052, .07, INK, 34, m, 0)
    bulat(.016, .022, .016, .018, "ffffff", 36, m, 0)
    bulat(-.014, -.022, .008, .008, "ffffff", 36, m, 0)
    b = obj("alis_k", None, (s_ * .09, 0, 1.655), kunti); KALIS.append(b)
    garis((-.05, 0), (.05, 0), .022, INK, 34, b)
KMULUT = obj("mulut_k", None, (0, 0, 1.40), kunti)
bulat(0, 0, .045, .03, "7a1f2b", 34, KMULUT, .012)
TIRAI = obj("tirai_rambut", None, (0, 0, 1.80), kunti)          # rambut menutup wajah (efek seram)
poli([(-.3,0), (.3,0), (.28,-.5), (.15,-.6), (0,-.5), (-.15,-.62), (-.28,-.5)], INK, 48, TIRAI)
TISU_P = obj("tisu_p", None, HIDDEN, kunti)                      # tisu di tangan
poli([(-.07,-.05), (.07,-.05), (.07,.05), (-.07,.05)], INK, 40, TISU_P)
poli([(-.055,-.04), (.055,-.04), (.055,.04), (-.055,.04)], "ffffff", 41, TISU_P)
DINAMIS += [kunti]
HADAP.append(kunti)

TETES2D = []                                                       # air mata
for n in range(6):
    r = obj("tetes2d", None, HIDDEN); bulat(0, 0, .03, .045, "4aa3e8", 1, r, .008); TETES2D.append(r)
DINAMIS += TETES2D; HADAP += TETES2D

# ---------- langit, cahaya, kamera ----------
w = bpy.data.worlds.new("langit"); S.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
sky = N.new("ShaderNodeValToRGB")
sky.color_ramp.elements[0].position, sky.color_ramp.elements[1].position = 0.0, 0.55
sky.color_ramp.elements[0].color = lin("1b2845")
sky.color_ramp.elements[1].color = lin("070b18")
L.new(sep.outputs["Z"], sky.inputs["Fac"])
L.new(sky.outputs["Color"], N["Background"].inputs["Color"])
N["Background"].inputs["Strength"].default_value = .55
for e in FLATS:
    e.inputs["Strength"].default_value = .85          # karakter 2D sedikit redup di malam hari

bln = bpy.data.lights.new("cahaya_bulan", "SUN"); bln.angle = math.radians(3)
bo = obj("cahaya_bulan", bln)
bo.rotation_euler = Vector((.35, .5, -.75)).to_track_quat("-Z", "Y").to_euler()
bln.color = (.6, .72, 1.0)

lt = bpy.data.lights.new("lampu_tidur", "POINT"); lt.shadow_soft_size = .15; lt.color = (1.0, .72, .42)
obj("lampu_tidur", lt, (-.55, 3.2, .95))
ll = bpy.data.lights.new("cahaya_laptop", "POINT"); ll.shadow_soft_size = .2
obj("cahaya_laptop", ll, (1.55, 1.2, .85))

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co
cam.dof.use_dof = True

# (posisi awal, posisi akhir, target awal, target akhir, lensa awal, lensa akhir) per adegan
CAM = [
    ((0, -8.0, 2.2), (-.5, -6.0, 1.9), (0, 1.8, 1.4), (-.8, 1.8, 1.4), 28, 30),
    ((-1.0, -4.0, 1.5), (-.3, -3.3, 1.5), (-1.0, 1.4, 1.3), (-.2, 1.4, 1.3), 34, 32),
    ((-.8, -3.0, 1.4), (-.5, -2.6, 1.4), (-.8, 1.4, 1.25), (-.45, 1.4, 1.25), 34, 38),
    ((1.1, -4.5, 1.6), (1.2, -3.7, 1.5), (1.2, 1.6, 1.3), (1.2, 1.6, 1.3), 32, 34),
    ((.6, -4.2, 1.6), (.7, -3.4, 1.5), (.7, 1.6, 1.3), (.7, 1.6, 1.3), 32, 32),
    ((.9, -3.6, 1.4), (1.0, -3.0, 1.4), (1.0, 1.6, 1.25), (1.0, 1.6, 1.25), 34, 36),
    ((.4, -4.5, 1.7), (0, -8.0, 2.2), (.5, 1.6, 1.3), (0, 1.8, 1.4), 32, 28),
]

# kapan tiap tokoh bicara (detik di dalam adegan): dipakai untuk gerak mulut, cocokkan dengan rekaman
BICARA_ANAK = {0: [(.4, 3.0)], 1: [(.4, 4.6)], 2: [(2.5, 4.2)], 4: [(6.3, 7.6)], 5: [(.5, 2.2), (4.3, 5.6)], 6: [(3.8, 5.0)]}
BICARA_KUNTI = {3: [(.4, 2.4), (3.0, 6.8)], 4: [(3.7, 6.0)], 5: [(2.6, 4.0), (5.8, 6.6)], 6: [(.5, 3.5)]}
WARNA_LAYAR = [(1.0, .48, .66), (.42, .66, 1.0), (1.0, .85, .6), (.8, .6, 1.0)]

def hadap(o, pos):
    p = o.location
    o.rotation_euler.z = math.atan2(pos.x - p[0], -(pos.y - p[1]))

def tangan(a_, s_, px, pz, lx, lz):
    """Posisi tangan di koordinat lokal karakter untuk lengan bersudut a_ (0 = turun, besar = naik)."""
    return (s_ * (px + lx * math.cos(a_) + lz * math.sin(a_)), pz + lx * math.sin(a_) - lz * math.cos(a_))

def berkedip(ts, w0, w1):
    return 1.0 if not (w0 <= ts <= w1) else (1.0 if math.sin(ts * 38) > 0 else .12)

def pose(f):
    i = max(k for k in range(len(DUR)) if f >= START[k])
    t = f / FPS
    ts = (f - START[i]) / FPS            # detik di dalam adegan
    u = ts / DUR[i]
    for o in DINAMIS:
        buang(o)

    # kamera
    p0, p1, g0, g1, l0, l1 = CAM[i]
    k = smooth(u)
    pos = Vector(p0).lerp(Vector(p1), k); tgt = Vector(g0).lerp(Vector(g1), k)
    co.location = pos; cam.lens = lerp(l0, l1, k)
    co.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = (tgt - pos).length
    cam.dof.aperture_fstop = 2.4 if i in (2, 3, 4, 5) else 3.5

    # cahaya: lampu tidur berkedip saat ada suara seram, bulan meredup saat kuntilanak menoleh
    kedip = 1.0
    if i == 0: kedip = berkedip(ts, 3.1, 3.7)
    if i == 1: kedip = berkedip(ts, 2.9, 3.6)
    if i == 2: kedip = berkedip(ts, 5.2, 5.7)
    if i == 4: kedip = berkedip(ts, 1.5, 3.0)
    lt.energy = 170 * kedip
    bln.energy = .7 * (.35 if (i == 4 and 1.5 <= ts <= 3.6) else 1.0)
    ci = (t * 1.3) % len(WARNA_LAYAR); c0 = int(ci); fr = smooth(ci - c0)
    wl = [lerp(x, y, fr) for x, y in zip(WARNA_LAYAR[c0], WARNA_LAYAR[(c0 + 1) % len(WARNA_LAYAR)])]
    ll.color = tuple(wl)
    ll.energy = (45 + 20 * math.sin(t * 7)) * (1.0 if i != 4 or not (1.5 <= ts <= 3.0) else .4)
    lb = layar_m.node_tree.nodes["Principled BSDF"]
    lb.inputs["Emission Color"].default_value = wl + [1]
    lb.inputs["Base Color"].default_value = wl + [1]

    # anak kos
    show, cx, cy = True, 0.0, 1.4
    ar = al = 0.0
    mata_s, alis_r, sm_x = .6, 0.0, 1.0
    prop, goyang = None, 0.0
    if i == 0:
        cx = -1.3
        if ts < 3.2: mata_s, sm_x = .35, 1.3
        else: mata_s, alis_r, sm_x = 1.3, -.35, .6
    elif i == 1:
        cx, goyang, mata_s, alis_r = -1.3, .015 * math.sin(f * 2.5), 1.2, -.35
        ar = 1.5 * ease((ts - 3.2) / .8)
    elif i == 2:
        cx = lerp(-1.3, -.45, smooth(ts / 1.5))
        al, prop, mata_s, alis_r = .9, "senter", .85, -.2
        ar = 1.5 + .15 * math.sin(f * 1.6) if 1.5 < ts < 2.5 else .3
        if ts > 5.3: mata_s, goyang = 1.3, .015 * math.sin(f * 2.5)
    elif i == 3:
        show = False
    elif i == 4:
        cx, cy, al, prop = .3, 1.3, .9, "senter"
        if ts < 5.8: mata_s, alis_r, goyang = 1.2, -.35, .015 * math.sin(f * 2.5)
        else: mata_s, alis_r = .6, -.3
    elif i == 5:
        cx, cy, mata_s = .45, 1.3, .9
        if ts > 4.2: ar = al = 2.4 * ease((ts - 4.2) / .3); mata_s, sm_x = 1.3, 1.2
    else:
        cx, cy, mata_s = .45, 1.3, .8
        if ts > 3.6: ar = 2.0 * ease((ts - 3.6) / .4)
    bicara = dalam(BICARA_ANAK.get(i, []), ts)
    if show:
        hop = abs(math.sin(f * .3)) * .04 if bicara else 0.0
        taruh(root, cx + goyang, cy, hop)
        RA.rotation_euler.y = -ar
        LA.rotation_euler.y = al
        kd = f % 73 < 4
        for m_ in MATA:
            m_.scale.z = .12 if kd else mata_s
        for s_, b_ in zip((-1, 1), ALIS):
            b_.rotation_euler.y = -s_ * alis_r
        MULUT.scale = (sm_x, 1, (.35 + abs(math.sin(f * .75))) if bicara else .25)
        if prop == "senter":
            hx, hz = tangan(al, -1, .22, 1.27, .19, .36)
            SENTER.location = (hx, 0, hz - .02)

    # kuntilanak
    emosi, tirai, kx, ky = "diam", 0.0, 1.05, 1.9
    if i == 3:
        emosi = "ketawa" if ts < 2.6 else ("diam" if ts < 3.0 else "nangis")
    elif i == 4:
        if ts < 1.5: emosi = "ketawa"
        elif ts < 3.0: emosi, tirai = "seram", ease((ts - 1.5) / 1.5)
        else: emosi, tirai = "marah", 1 - ease((ts - 3.0) / .6)
    elif i == 5:
        emosi = "diam" if ts < 5.8 else "ketawa"
        if ts < .5: emosi = "nangis"
    elif i == 6:
        emosi = "diam" if ts < 3.5 else "ketawa"
    if i >= 3:
        kb = dalam(BICARA_KUNTI.get(i, []), ts)
        kmata, kalis, kmx, kmz, kar, tisu = .6, 0.0, 1.0, .25, .3, False
        if emosi == "ketawa": kmata, kalis, kmx, kmz, kar = .25, -.2, 1.6, 1.0, 1.2
        elif emosi == "nangis": kmata, kalis, kmx, kmz, kar, tisu = .6, -.4, .9, .5 + .3 * math.sin(f * .5), 2.3, True
        elif emosi == "seram": kmata, kmz = 1.0, .2
        elif emosi == "marah": kmata, kalis, kmx, kmz = .5, .5, .8, .4
        gy = .02 * math.sin(f * 1.9) if emosi in ("ketawa", "nangis") else 0.0
        taruh(kunti, kx + gy, ky, .15 + .05 * math.sin(t * 2))
        KRA.rotation_euler.y = -kar
        KLA.rotation_euler.y = kar * .6
        for m_ in KMATA:
            m_.scale.z = .12 if f % 91 < 4 else kmata
        for s_, b_ in zip((-1, 1), KALIS):
            b_.rotation_euler.y = -s_ * kalis
        KMULUT.scale = (kmx, 1, (kmz + .3 * abs(math.sin(f * .75))) if (kb or emosi == "ketawa") else kmz)
        TIRAI.scale = (1, 1, max(.001, tirai))
        if tisu:
            hx, hz = tangan(kar, 1, .21, 1.30, .12, .45)
            TISU_P.location = (hx - .05, 0, hz + .02)
        if emosi == "nangis":
            for n, d_ in enumerate(TETES2D[:4]):
                c = (t * 1.1 + n * .23) % 1.0
                taruh(d_, kx + (.1 if n % 2 else -.1), ky - .1, .15 + 1.52 - c * .7)

    # tisu menumpuk di lantai
    nt = 0
    if i == 3: nt = 2 + int(ts / 2)
    elif i >= 4: nt = 7 if i == 4 else 9
    for n, o in enumerate(TISU):
        if n < nt:
            taruh(o, TISU_POS[n][0], TISU_POS[n][1], .03)

    for o in HADAP:
        hadap(o, pos)

# ---------- render ----------
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = a.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = .03
S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.max_bounces = 5
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

if a.mode == "stills":
    frames = [(START[i] + int(DUR[i] * FPS * q), "s%d%s_f" % (i + 1, tag)) for i in range(len(DUR)) for q, tag in ((.35, "a"), (.8, "b"))]
else:
    frames = [(f, "f") for f in range(FRAMES)][a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f, pre in frames:
    pose(f)
    S.render.filepath = os.path.abspath("%s/%s%04d.png" % (a.out, pre, f))
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
