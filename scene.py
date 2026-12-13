"""Short edukatif 62 detik: Kenapa baju di kos nggak kering-kering dan jadi apek?
Dunia: kamar kos (rumah boneka: tanpa atap dan tanpa dinding depan) + karakter 2D anak kos.
Blender (bpy 4.5) + Cycles CPU, dirender lewat GitHub Actions.
STATUS: belum pernah dirender. Jalankan mode stills dulu (1 foto per adegan), kirim fotonya, baru perbaiki.
Durasi tiap adegan ada di DUR (detik). Ubah angkanya mengikuti rekaman narasi; FRAMES ikut otomatis."""
import argparse, math, os, random, sys

FPS = 24
#       1 hook, 2 sains, 3 kamar tertutup, 4 bakteri, 5 peras, 6 jarak, 7 kipas+jendela, 8 jangan dilipat, 9 penutup
DUR = [6, 7, 9, 8, 6, 6, 6, 7, 7]
START = [sum(DUR[:i]) * FPS for i in range(len(DUR))]
FRAMES = sum(DUR) * FPS

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=24)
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

def gelap(h, k=.82):
    return "%02x%02x%02x" % tuple(int(int(h[i:i+2], 16) * k) for i in (0, 2, 4))

def mat(name, c1, c2=None, scale=5.0, rough=0.8, bump=0.0, metal=0.0, emit=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    p = N["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(c1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if alpha < 1:
        p.inputs["Alpha"].default_value = alpha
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

HIDDEN = (0, 0, -60)
def taruh(o, x, y, z, s=1.0):
    o.location = (x, y, z); o.scale = (s, s, s)
def buang(o):
    o.location = HIDDEN

DINAMIS = []     # semua yang muncul-hilang per adegan (disembunyikan dulu tiap frame)
HADAP = []       # kartu 2D yang selalu menghadap kamera

# ---------- ruangan ----------
RY, RZ = 1.7, 2.05          # tali jemuran: y dan tinggi
W, T, H, D = 2.2, .12, 2.9, 3.6
lantai = mat("lantai", "cdbfa6", "e6dcc8", 3, .55, .25)
dinding = mat("dinding", "efe3c2", "f6edd2", 2.2, .9, .1)
dinding2 = mat("dinding2", "dbe6d0", "e8efde", 2.2, .9, .1)
kayu = mat("kayu", "8a6a46", "b08a5a", 14, .85, .5)
kayu2 = mat("kayu2", "b08a5a", "caa670", 12, .8, .4)
putih = mat("putih", "f4f0e6", rough=.7)
kawat = mat("kawat", "6a6a6a", rough=.4, metal=1)

plane(-W - T, W + T, 0, D + T, 0, lantai)
by = D + T / 2
box(0, by, .55, 2*W + 2*T, T, 1.1, dinding)                  # dinding belakang, bagian bawah
box(0, by, 2.65, 2*W + 2*T, T, .5, dinding)                  # bagian atas
box(-1.51, by, 1.75, 1.62, T, 1.3, dinding)                  # kiri jendela
box(1.51, by, 1.75, 1.62, T, 1.3, dinding)                   # kanan jendela
box(-W - T/2, (D + T)/2, H/2, T, D + T, H, dinding2)         # dinding kiri
box(W + T/2, (D + T)/2, H/2, T, D + T, H, dinding2)          # dinding kanan

# jendela: bingkai + daun kaca yang bisa dibuka
for (x, z, sx, sz) in [(0, 1.1, 1.5, .05), (0, 2.4, 1.5, .05), (-.7, 1.75, .05, 1.3), (.7, 1.75, .05, 1.3)]:
    box(x, D - .02, z, sx, .1, sz, putih)
kaca = mat("kaca", "cfe3f2", rough=.05, alpha=.25)
daun = obj("daun", None, (-.7, D - .04, 1.1))
box(.7, 0, .65, 1.4, .02, 1.3, kaca, 0, daun)
for (x, z, sx, sz) in [(.7, 0, 1.4, .04), (.7, 1.3, 1.4, .04), (0, .65, .04, 1.3), (1.4, .65, .04, 1.3), (.7, .65, .03, 1.3)]:
    box(x, 0, z, sx, .03, sz, putih, 0, daun)

# kasur
sprei = mat("sprei", "6fb7a8", "86cbbb", 20, .9, .3)
selimut = mat("selimut", "d9825b", "e69a74", 18, .9, .3)
box(-1.45, 2.6, .17, 1.5, 2.0, .34, kayu, .02)
box(-1.45, 2.6, .44, 1.46, 1.96, .2, sprei, .06)
box(-1.45, 3.35, .6, .9, .35, .12, putih, .05)
box(-1.45, 2.2, .56, 1.4, .9, .06, selimut, .03)
box(-1.45, D - .015, 1.95, .8, .02, .55, mat("poster", "e4572e", "f2b714", 3, .8))

# meja lipat + laptop + gelas
box(-1.7, .55, .36, .8, .5, .03, kayu2, .01)
for sx_ in (-1, 1):
    for sy_ in (-1, 1):
        box(-1.7 + sx_ * .34, .55 + sy_ * .2, .17, .04, .04, .34, kayu2)
box(-1.7, .6, .395, .34, .24, .02, mat("laptop", "3b3f48", rough=.4, metal=.6))
lp = box(-1.7, .73, .5, .34, .015, .22, mat("layar", "9fc7e8", rough=.3, emit=.6))
lp.rotation_euler.x = -.25
tabung(-1.35, .5, .42, .04, .08, mat("gelas", "e4572e", rough=.4))

# lemari (pintu bisa dibuka)
LX0, LX1, LY0 = 1.2, 2.1, 2.9
box(LX0 + .02, 3.25, .98, .04, .7, 1.84, kayu2)
box(LX1 - .02, 3.25, .98, .04, .7, 1.84, kayu2)
box(1.65, 3.25, 1.9, .9, .7, .04, kayu2)
box(1.65, 3.25, .08, .9, .7, .04, kayu2)
box(1.65, 3.57, .98, .9, .03, 1.84, kayu)
for z_ in (.7, 1.3):
    box(1.65, 3.25, z_, .86, .68, .03, kayu2)
warna_lipat = ["5aa0e8", "6bbf6a", "f0a04b", "d6c3a0"]
for n, z_ in enumerate((.7, 1.3)):
    for k in range(2):
        box(1.45 + k * .35, 3.3, z_ + .06 + (n * k) * .01, .3, .3, .09 + .02 * k, mat("lipatan%d%d" % (n, k), warna_lipat[n*2+k], rough=.9), .01)
pintu_k = obj("pintu_k", None, (LX0, LY0, .06))
box(.225, 0, .92, .45, .03, 1.8, kayu, .01, pintu_k)
pintu_r = obj("pintu_r", None, (LX1, LY0, .06))
box(-.225, 0, .92, .45, .03, 1.8, kayu, .01, pintu_r)

# kipas angin berdiri (menghadap -x, ke arah jemuran)
kipas_b = mat("kipas_b", "d8dde3", rough=.5)
bilah_m = mat("bilah", "5aa0e8", rough=.5)
FX, FY = 1.75, 1.35
tabung(FX, FY, .03, .22, .06, kipas_b)
box(FX, FY, .62, .05, .05, 1.2, kipas_b)
kipas = obj("kipas", None, (FX, FY, 1.28))
mt = tabung(0, 0, 0, .075, .16, kipas_b, 16, kipas); mt.rotation_euler.y = math.pi / 2
BALING = obj("baling", None, (-.07, 0, 0), kipas)
for k in range(3):
    h_ = obj("bl", None, (0, 0, 0), BALING); h_.rotation_euler.x = k * 2.094
    box(0, 0, .11, .012, .075, .2, bilah_m, .004, h_)
cg = tabung(-.1, 0, 0, .22, .012, mat("sangkar", "e8eef4", rough=.3, alpha=.18), 24, kipas)
cg.rotation_euler.y = math.pi / 2

# tali jemuran + pakaian
box(0, RY, RZ + .005, 2 * W, .012, .012, mat("tali", "d8c9a6", rough=.9))
KAIN = []
def kain(nama, kering_hex, basah_hex):
    m = mat(nama, kering_hex, rough=.9)
    KAIN.append((m, lin(basah_hex), lin(kering_hex)))
    return m

def hanger(parent, lebar):
    box(0, 0, .04, .016, .016, .08, kawat, 0, parent)
    for s_ in (-1, 1):
        o = box(s_ * lebar * .24, 0, -.005, lebar * .52, .01, .012, kawat, 0, parent)
        o.rotation_euler.y = s_ * .3

GAR = []
def pakaian(jenis, nama, kering_hex, basah_hex, x_crowd, x_spaced, idx):
    mA = kain(nama, kering_hex, basah_hex)
    mB = kain(nama + "_b", gelap(kering_hex), gelap(basah_hex))
    g = obj(nama, None, (x_crowd, RY + idx * .03, RZ))
    if jenis == "kaos":
        box(0, 0, -.34, .52, .025, .56, mA, .01, g)
        for s_ in (-1, 1):
            o = box(s_ * .3, 0, -.1, .22, .025, .17, mA, 0, g); o.rotation_euler.y = s_ * .55
        box(0, -.014, -.035, .17, .012, .05, mB, 0, g)       # kerah
        box(.12, -.016, -.2, .1, .01, .11, mB, 0, g)         # saku
        hanger(g, .5)
    elif jenis == "celana":
        for s_ in (-1, 1):
            box(s_ * .115, 0, -.4, .2, .025, .66, mA, .01, g)
        box(0, -.014, -.07, .46, .026, .12, mB, 0, g)
        hanger(g, .46)
    else:
        box(0, 0, -.46, .62, .02, .9, mA, .01, g)
        for z_ in (-.7, -.8):
            box(0, -.012, z_, .62, .01, .05, mB, 0, g)
        hanger(g, .5)
    GAR.append({"o": g, "crowd": x_crowd, "spaced": x_spaced, "y": RY + idx * .03})

pakaian("kaos", "kaos_biru", "5aa0e8", "2c5f9c", -.3, -1.1, 0)
pakaian("celana", "celana", "8a8f99", "4a4f58", -.15, -.37, 1)
pakaian("handuk", "handuk", "f0a04b", "a8672a", 0.0, .37, 2)
pakaian("kaos", "kaos_hijau", "6bbf6a", "3a7a3a", .15, 1.1, 3)

# tetes air, uap, hujan, angin
air = mat("air", "8ec9ee", rough=.1, alpha=.8)
TETES = []
tetes_mesh = bola(.028, air, 8, 6)
for n in range(10):
    o = obj("tetes", tetes_mesh); o.scale = (1, 1, 1.5); TETES.append(o)
uap_m = mat("uap", "f2f6fa", rough=1.0, emit=.25, alpha=.3)
uap_mesh = bola(.16, uap_m, 10, 7)
UAP = [obj("uap", uap_mesh) for _ in range(28)]
hujan_m = mat("hujan", "e8f0f7", rough=.5, emit=3.0)
HUJAN = []
for n in range(16):
    o = box(0, 3.75, 2.0, .012, .012, .22, hujan_m); o.rotation_euler.y = .12; HUJAN.append(o)
angin_m = mat("angin", "ffffff", rough=.5, emit=1.5, alpha=.5)
ANGIN = [box(0, 1.52, 1.0, .3, .012, .012, angin_m) for _ in range(6)]
DINAMIS += TETES + UAP + HUJAN + ANGIN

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

def geser(pts, dx, dz, k=1.0):
    return [(x * k + dx, z * k + dz) for x, z in pts]

root = obj("karakter", None)
BIRU = "2f6fd0"
for s_ in (-1, 1):                                              # kaki + sandal jepit
    garis((s_*.10, .62), (s_*.12, .10), .12, INK, 1, root)
    garis((s_*.10, .62), (s_*.12, .10), .085, KULIT, 2, root)
    bulat(s_*.15, .05, .12, .05, "e4572e", 3, root, .02)
poli([(-.27,.50), (.27,.50), (.25,.86), (-.25,.86)], INK, 4, root)       # celana pendek
poli([(-.245,.52), (.245,.52), (.225,.84), (-.225,.84)], "5b6573", 5, root)
poli([(0,.52), (0.01,.52), (.01,.70), (0,.70)], INK, 6, root)
poli([(-.30,.80), (.30,.80), (.25,1.34), (-.25,1.34)], INK, 7, root)      # kaos oversize
poli([(-.275,.83), (.275,.83), (.225,1.31), (-.225,1.31)], BIRU, 8, root)
poli(oval(0, 1.31, .10, .05), INK, 9, root)                              # kerah
poli(oval(0, 1.31, .08, .035), "1f4fa0", 10, root)
poli([(-.17,1.12), (-.06,1.12), (-.06,1.01), (-.17,1.01)], "1f4fa0", 9, root)   # saku
bulat(-.01, .9, .02, .02, "ffe8a3", 9, root, 0)

def buat_lengan(s_):
    p = obj("lengan", None, (s_ * .22, -.03, 1.27), root)
    garis((0, 0), (s_ * .17, -.33), .105, INK, 12, p)
    garis((0, 0), (s_ * .17, -.33), .07, KULIT, 13, p)
    bulat(s_ * .19, -.36, .06, .06, KULIT, 14, p, .02)
    bulat(0, 0, .09, .09, BIRU, 16, p, .022)                              # lengan baju
    return p
RA, LA = buat_lengan(1), buat_lengan(-1)

for s_ in (-1, 1):
    bulat(s_ * .265, 1.50, .045, .06, KULIT, 20, root, .018)                 # telinga
bulat(0, 1.50, .27, .27, KULIT, 22, root)                                   # kepala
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

# properti di tangan (dipindah mengikuti tangan tiap frame)
TEE_PTS = [(-.09,.07), (-.04,.09), (.04,.09), (.09,.07), (.19,.0), (.15,-.06), (.10,-.03), (.10,-.14), (-.10,-.14), (-.10,-.03), (-.15,-.06), (-.19,.0)]
def buat_tee(warna):
    o = obj("tee", None, HIDDEN, root)
    poli([(x * 1.18, z * 1.18) for x, z in TEE_PTS], INK, 40, o)
    poli(TEE_PTS, warna, 41, o)
    poli(oval(0, .085, .05, .025, 14), INK, 42, o)
    return o
TEE_B, TEE_K = buat_tee("2c5f9c"), buat_tee("5aa0e8")
LIPAT = obj("lipat", None, HIDDEN, root)
poli([(-.13,-.09), (.13,-.09), (.13,.09), (-.13,.09)], INK, 40, LIPAT)
poli([(-.11,-.07), (.11,-.07), (.11,.07), (-.11,.07)], "8fb3d9", 41, LIPAT)
for z_ in (-.02, .03):
    poli([(-.11, z_), (.11, z_), (.11, z_ + .012), (-.11, z_ + .012)], "6e93be", 42, LIPAT)

GULUNG = obj("gulungan", None, HIDDEN, root)                               # handuk digulung (adegan 5)
poli([(-.62,-.095), (.62,-.095), (.62,.095), (-.62,.095)], INK, 40, GULUNG)
bulat(-.62, 0, .095, .095, "f0a04b", 40, GULUNG, .02); bulat(.62, 0, .095, .095, "f0a04b", 40, GULUNG, .02)
poli([(-.62,-.075), (.62,-.075), (.62,.075), (-.62,.075)], "f0a04b", 41, GULUNG)
for x_ in (-.35, 0, .35):
    poli([(x_ - .02, -.075), (x_ + .02, -.075), (x_ + .02, .075), (x_ - .02, .075)], "c9782a", 42, GULUNG)
DINAMIS += [TEE_B, TEE_K, LIPAT, GULUNG, root]
HADAP.append(root)

# bakteri 2D berpesta
def buat_bakteri():
    r = obj("bakteri", None, HIDDEN)
    bulat(0, 0, .11, .10, "7fc241", 1, r, .02)
    for s_ in (-1, 1):
        bulat(s_ * .04, .025, .028, .032, "ffffff", 3, r, .008)
        bulat(s_ * .04, .02, .012, .014, INK, 5, r, 0)
    bulat(0, -.04, .03, .017, "2b2320", 3, r, .006)
    poli([(-.05,.085), (.05,.085), (0,.20)], INK, 6, r)
    poli([(-.038,.09), (.038,.09), (0,.18)], "e4572e", 7, r)
    return r
BK = [buat_bakteri() for _ in range(10)]
BK_POS = [(-.5,.4), (-.2,.55), (.15,.45), (.45,.35), (-.4,0), (-.05,.15), (.3,0), (.5,-.2), (-.3,-.35), (.05,-.4)]

# bau apek (garis hijau bergelombang)
BAU = obj("bau", None, HIDDEN)
for x0 in (-.12, 0, .12):
    pts = [(x0 + (.035 if k % 2 else -.035), k * .09) for k in range(7)]
    for p0, p1 in zip(pts, pts[1:]):
        garis(p0, p1, .055, INK, 50, BAU, False)
    for p0, p1 in zip(pts, pts[1:]):
        garis(p0, p1, .032, "8fbf35", 51, BAU, False)

# tetes air 2D (adegan peras), tanda silang, pewangi, bintang, cincin
TETES2D = []
for n in range(6):
    r = obj("tetes2d", None, HIDDEN); bulat(0, 0, .03, .045, "4aa3e8", 1, r, .008); TETES2D.append(r)
SILANG = obj("silang", None, HIDDEN)
for p0, p1 in (((-.17, -.17), (.17, .17)), ((-.17, .17), (.17, -.17))):
    garis(p0, p1, .1, INK, 50, SILANG); garis(p0, p1, .065, "d6332b", 51, SILANG)
WANGI = []
for n in range(3):
    r = obj("wangi", None, HIDDEN); bulat(0, 0, .13, .11, "f58fb5", 52, r, .015); bulat(.03, .03, .04, .03, "ffd0e0", 54, r, 0); WANGI.append(r)
BINTANG = []
for n in range(8):
    r = obj("bintang", None, HIDDEN)
    pts = [((.08 if k % 2 == 0 else .03) * math.cos(k * math.pi / 4 + math.pi / 2), (.08 if k % 2 == 0 else .03) * math.sin(k * math.pi / 4 + math.pi / 2)) for k in range(8)]
    poli([(x * 1.3, z * 1.3) for x, z in pts], INK, 50, r); poli(pts, "ffe066", 51, r); BINTANG.append(r)
RING = []
for n in range(2):
    r = obj("cincin", None, HIDDEN)
    for k in range(14):
        p0 = (.11 * math.cos(k / 14 * 6.2832), .11 * math.sin(k / 14 * 6.2832))
        p1 = (.11 * math.cos((k + 1) / 14 * 6.2832), .11 * math.sin((k + 1) / 14 * 6.2832))
        garis(p0, p1, .024, "ffd84d", 50, r)
    RING.append(r)
DINAMIS += BK + [BAU, SILANG] + TETES2D + WANGI + BINTANG + RING
HADAP += BK + [BAU, SILANG] + TETES2D + WANGI + BINTANG + RING

# ---------- langit, cahaya, kamera ----------
w = bpy.data.worlds.new("langit"); S.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
SKY = N.new("ShaderNodeValToRGB")
SKY.color_ramp.elements[0].position, SKY.color_ramp.elements[1].position = 0.0, 0.55
L.new(sep.outputs["Z"], SKY.inputs["Fac"])
L.new(SKY.outputs["Color"], N["Background"].inputs["Color"])
N["Background"].inputs["Strength"].default_value = 1.0
SKY_M = (lin("c3ccd4"), lin("8f9cab"))      # mendung
SKY_C = (lin("cfe8f7"), lin("2f74d0"))      # cerah

sun = bpy.data.lights.new("matahari", "SUN"); sun.angle = math.radians(2.5)
so = obj("matahari", sun)
so.rotation_euler = Vector((.35, .55, -.75)).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co
cam.dof.use_dof = True

# (posisi awal, posisi akhir, target awal, target akhir, lensa awal, lensa akhir) per adegan
CAM = [
    ((.1, -2.6, 1.25), (.05, -2.2, 1.25), (0, 1.0, 1.1), (0, 1.0, 1.1), 36, 38),
    ((0, -6.2, 1.9), (0, -5.4, 1.8), (0, 1.8, 1.5), (0, 1.8, 1.5), 34, 34),
    ((1.2, -5.0, 2.0), (-.8, -4.6, 2.1), (0, 2.0, 1.6), (0, 2.0, 1.6), 34, 34),
    ((-.1, -1.0, 1.6), (-.1, -.8, 1.6), (-.1, 1.6, 1.7), (-.1, 1.6, 1.7), 38, 40),
    ((0, -2.0, 1.2), (0, -1.7, 1.2), (0, .9, 1.1), (0, .9, 1.1), 40, 40),
    ((0, -5.0, 1.8), (0, -4.6, 1.8), (0, 1.7, 1.6), (0, 1.7, 1.6), 30, 30),
    ((1.0, -5.2, 1.8), (.3, -4.6, 1.8), (0, 1.9, 1.5), (0, 1.9, 1.5), 34, 34),
    ((1.2, -2.4, 1.3), (1.0, -2.0, 1.3), (1.5, 2.9, 1.1), (1.5, 2.9, 1.1), 36, 36),
    ((0, -3.2, 1.5), (0, -6.0, 1.9), (0, 1.5, 1.3), (0, 1.5, 1.4), 34, 32),
]

def hadap(o, pos):
    p = o.location
    o.rotation_euler.z = math.atan2(pos.x - p[0], -(pos.y - p[1]))

def tangan(ar):
    """Posisi tangan kanan di koordinat lokal karakter untuk sudut lengan ar."""
    return (.22 + .19 * math.cos(ar) + .36 * math.sin(ar), 1.27 + .19 * math.sin(ar) - .36 * math.cos(ar))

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
    cam.dof.aperture_fstop = 2.2 if i in (3, 4, 7) else 3.2

    # cuaca, cahaya, tingkat kering
    cerah = ease(ts / 2.0) if i == 8 else 0.0
    if i < 6: kering = 0.0
    elif i == 6: kering = .55 * smooth(u)
    elif i == 7: kering = .55 + .05 * u
    else: kering = .6 + .4 * smooth(ts / 4.0)
    for n, e_ in enumerate(SKY.color_ramp.elements):
        e_.color = [lerp(x, y, cerah) for x, y in zip(SKY_M[n], SKY_C[n])]
    sun.energy = lerp(1.6, 4.4, cerah)
    sun.color = (lerp(.85, 1.0, cerah), lerp(.9, .86, cerah), lerp(1.0, .66, cerah))
    for m_, basah, kering_c in KAIN:
        b = m_.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = [lerp(x, y, kering) for x, y in zip(basah, kering_c)]
        b.inputs["Roughness"].default_value = lerp(.35, .92, kering)

    # jendela, lemari, kipas
    jendela = smooth(ts / 1.5) if i == 6 else (1.0 if i >= 7 else 0.0)
    lemari = smooth(ts / 1.0) if i == 7 else (1.0 if i > 7 else 0.0)
    daun.rotation_euler.z = -1.5 * jendela
    pintu_k.rotation_euler.z = -1.9 * lemari
    pintu_r.rotation_euler.z = 1.9 * lemari
    BALING.rotation_euler.x = f * .85 if i in (6, 7) else 0.0

    # pakaian di jemuran
    jarak = smooth((ts - 1.0) / 2.0) if i == 5 else (0.0 if i < 5 else 1.0)
    angin_k = 1.0 if i in (6, 7) else 0.0
    GX = []
    for n, g in enumerate(GAR):
        gx = lerp(g["crowd"], g["spaced"], jarak); GX.append(gx)
        g["o"].location = (gx, g["y"], RZ)
        g["o"].rotation_euler.y = math.sin(t * (1.1 + .23 * n) + n) * (.025 + .07 * angin_k) + .13 * angin_k

    if kering < .45 and i <= 6:
        for n, d_ in enumerate(TETES):
            c = (t * .7 + n * .37) % 1.0
            taruh(d_, GX[n % 4] + ((n * .29) % 1 - .5) * .3, GAR[n % 4]["y"] - .05, 1.3 - c * 1.2)

    if i < 8:
        for n, r_ in enumerate(HUJAN):
            c = (t * 1.9 + n * .137) % 1.0
            taruh(r_, -.62 + 1.24 * ((n * .618) % 1), 3.75, 2.5 - c * 1.5)
    if i in (6, 7):
        for n, w_ in enumerate(ANGIN):
            c = (t * 1.6 + n * .17) % 1.0
            taruh(w_, 1.45 - c * 3.0, 1.52 + .03 * (n % 3), 1.0 + .12 * n)

    mode = {1: "naik", 2: "muter", 6: "keluar"}.get(i)
    if mode:
        for n, b in enumerate(UAP):
            c = (t * .32 + n / len(UAP)) % 1.0
            sz = .8 + .5 * ((n * .37) % 1)
            if mode == "naik":
                x, y, z, s = -.45 + .9 * ((n * .618) % 1), 1.55, 1.2 + 1.6 * c, math.sin(math.pi * c)
            elif mode == "muter":
                aa = t * .9 + n * 2.4
                x, y, z, s = 1.5 * math.cos(aa), 1.5 + .55 * math.sin(aa * 1.3), 2.45 + .22 * math.sin(aa * 2.1 + n), 1.0
            else:
                sx = -.45 + .9 * ((n * .618) % 1)
                x, y, z, s = lerp(sx, 0.0, ease(c * 1.1)), lerp(1.55, 3.9, c), lerp(1.9, 1.8, c), math.sin(math.pi * c)
            taruh(b, x, y, z, max(.02, s) * sz)

    # karakter
    show, cx, cy = True, 0.0, 1.0
    ar = al = 0.0
    mata_s, alis_r, sm_x = .6, 0.0, 1.0
    prop, gulung = None, False
    bicara = .3 < ts < DUR[i] - .5
    if i == 0:
        if ts < 3.8:
            ar, mata_s, alis_r, sm_x, prop = 2.35 * ease(ts), .4, .38, .6, "basah"
        else:
            ar, al, mata_s = 2.35 * (1 - ease((ts - 3.8) / .5)), 2.6 * ease((ts - 4.0) / .6), .85
    elif i == 1:
        cx, ar, mata_s = -1.55, 1.55 * ease(ts / .8), .9
    elif i == 2:
        wv = .12 * math.sin(t * 3)
        cx, ar, al, mata_s, alis_r = 1.55, 1.35 + wv, 1.35 - wv, .9, -.3
    elif i == 3:
        show = False
    elif i == 4:
        wv = .13 * math.sin(t * 6)
        cy, ar, al, mata_s, gulung = .9, .95 + wv, .95 + wv, .9, True
    elif i == 5:
        cx, al, mata_s = 1.5, 1.9 * ease(ts / .7), .9
    elif i == 6:
        cx, ar, mata_s = 1.0, 1.5, .9
    elif i == 7:
        cx, cy, ar, mata_s, alis_r, prop = .55, .8, 2.0, .7, .2, "lipat"
    else:
        ar, mata_s, alis_r, sm_x, prop = 2.35 * ease(ts / .8), .25, -.25, 1.4, "kering"
    if show:
        hop = abs(math.sin(f * .3)) * .04 if bicara else 0.0
        taruh(root, cx, cy, hop)
        RA.rotation_euler.y = -ar
        LA.rotation_euler.y = al
        kedip = f % 73 < 4
        for m_ in MATA:
            m_.scale.z = .12 if kedip else mata_s
        for s_, b_ in zip((-1, 1), ALIS):
            b_.rotation_euler.y = -s_ * alis_r
        MULUT.scale = (sm_x, 1, (.35 + abs(math.sin(f * .75))) if bicara else .25)
        hx, hz = tangan(ar)
        for p_, nm in ((TEE_B, "basah"), (TEE_K, "kering"), (LIPAT, "lipat")):
            if prop == nm:
                p_.location = (hx - .14, 0, hz - .1)
        if gulung:
            GULUNG.location = (0, 0, 1.21); GULUNG.scale = (1, 1, 1 - .25 * abs(math.sin(t * 5)))
        if i == 0 and ts < 4.0:
            taruh(BAU, cx + hx - .05, cy - .12, hz + .05, .6 * ease(ts / 1.5))
    if i == 4:
        for n, d_ in enumerate(TETES2D):
            c = (t * .9 + n * .17) % 1.0
            taruh(d_, cx + (n - 2.5) * .08, cy - .08, 1.12 - c * 1.05)

    # bakteri + bau (adegan 4 dan 8)
    if i in (3, 7):
        C, esc, sp = ((-.1, 1.42, 1.55), 1.7, 1.0) if i == 3 else ((1.45, 2.4, 1.15), 1.25, .8)
        for n, b in enumerate(BK):
            kk = ease((ts - n * .45) / .35)
            if kk > 0:
                ox, oz = BK_POS[n]
                taruh(b, C[0] + ox * sp, C[1], C[2] + oz * sp + abs(math.sin(t * 5 + n)) * .03, esc * kk)
                b.rotation_euler.y = math.sin(t * 6 + n) * .15
        if i == 3:
            taruh(BAU, C[0], C[1] - .1, 2.1, 1.3)
        else:
            taruh(BAU, 1.55, 2.3, 1.75, 1.0)
            taruh(SILANG, .75, 2.0, 1.5, (1 + .1 * math.sin(t * 6)) * ease((ts - 2.2) / .4))
            for n, wg in enumerate(WANGI):
                taruh(wg, 1.35 + .2 * n, 2.2, 1.55 + .05 * (n % 2), ease((ts - 4.2 - n * .2) / .4))

    # rambu penekanan adegan 6 dan kilau adegan 9
    if i == 5 and ts > 2.2:
        for r_, (dx, dz, sc) in zip(RING, ((0, 0, 1.0), (.12, -.17, .85))):
            taruh(r_, GX[0] + dx, RY - .12, RZ - .02 + dz, sc * (1 + .08 * math.sin(t * 6)))
    if i == 8:
        for n, b_ in enumerate(BINTANG):
            c = max(0.0, math.sin(t * 3 + n * 1.3))
            taruh(b_, GX[n % 4] + ((n * .37) % 1 - .5) * .4, RY - .15, 1.4 + ((n * .53) % 1) * .8, c)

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
S.cycles.max_bounces = 4
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

if a.mode == "stills":
    frames = [(START[i] + int(DUR[i] * FPS * .65), "s%d_f" % (i + 1)) for i in range(len(DUR))]
else:
    frames = [(f, "f") for f in range(FRAMES)][a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f, pre in frames:
    pose(f)
    S.render.filepath = os.path.abspath("%s/%s%04d.png" % (a.out, pre, f))
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
