"""Pasar malam: Rahasia Lempar Gelang (35 dtk, 9:16). Blender (bpy 4.5) + Cycles CPU."""
import argparse, math, os, random
import bpy
from mathutils import Vector

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=32)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--out", default="out")
a = ap.parse_args()

random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
FRAMES = 1050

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

def box(x, y, z, sx, sy, sz, m, bevel=0.0):
    v = [(i*sx/2, j*sy/2, k*sz/2) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1)]
    f = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
    o = obj("box", mesh("box", v, f, m), (x, y, z))
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
    return o

# ---------- bentuk tambahan ----------
def bola(loc, r, m, sc=(1, 1, 1), n=24):
    v, f = [], []
    for j in range(n//2 + 1):
        t = math.pi * j / (n//2)
        for i in range(n):
            p = 2*math.pi*i/n
            v.append((r*math.sin(t)*math.cos(p), r*math.sin(t)*math.sin(p), r*math.cos(t)))
    for j in range(n//2):
        for i in range(n):
            f.append((j*n+i, (j+1)*n+i, (j+1)*n+(i+1)%n, j*n+(i+1)%n))
    d = mesh("bola", v, f, m)
    for p in d.polygons: p.use_smooth = True
    o = obj("bola", d, loc); o.scale = sc
    return o

def cincin(R, r, m, n=48, k=10):
    v, f = [], []
    for i in range(n):
        a1 = 2*math.pi*i/n
        for j in range(k):
            a2 = 2*math.pi*j/k
            q = R + r*math.cos(a2)
            v.append((q*math.cos(a1), q*math.sin(a1), r*math.sin(a2)))
    for i in range(n):
        for j in range(k):
            f.append((i*k+j, ((i+1)%n)*k+j, ((i+1)%n)*k+(j+1)%k, i*k+(j+1)%k))
    return obj("cincin", mesh("cincin", v, f, m))

def tulis(isi, loc, size, warna="ffffff", tebal=.02):
    c = bpy.data.curves.new("t", "FONT"); c.body = isi; c.size = size
    c.align_x = c.align_y = "CENTER"; c.offset = size*tebal; c.space_line = .9
    c.materials.append(flat(warna))
    o = obj("t", c, loc); o.rotation_euler.x = math.pi/2
    return o

def lampu(loc, warna, energi, radius=.15):
    l = bpy.data.lights.new("l", "POINT"); l.energy = energi; l.color = lin(warna)[:3]
    l.shadow_soft_size = radius
    return obj("l", l, loc)

# ---------- tanah ----------
tanah = mat("tanah", "3a2e28", "64503f", 3.0, .45, .7)
obj("lantai", mesh("lantai", [(-60,-30,0), (60,-30,0), (60,90,0), (-60,90,0)], [(0,1,2,3)], tanah))
batu = [mat(f"batu{i}", c, rough=.4) for i, c in enumerate(["6b6058", "8a7a66", "4c4440"])]
for _ in range(700):
    bola((random.uniform(-4, 4), random.uniform(-6, 4), 0), random.uniform(.012, .045),
         random.choice(batu), (1, 1, .4), 8)

# ---------- stan lempar gelang ----------
kayu = mat("kayu", "6b3f22", "b4773f", 9, .6, .5)
merah = mat("merah", "c32320", rough=.6)
krem = mat("krem", "f5e2b8", rough=.6)
biru = mat("biru", "1d4f8f", "2a6ab5", 12, .7, .3)
for x in (-2.15, 2.15):
    for y in (.75, 3.8):
        box(x, y, 1.7, .13, .13, 3.4, kayu, .02)
box(0, 3.9, 1.7, 4.3, .06, 3.2, biru)                      # dinding belakang
for i in range(12):                                        # atap bergaris + rumbai
    x = -2.2 + i*.4 + .2; m = merah if i % 2 == 0 else krem
    box(x, 2.3, 3.45, .4, 3.4, .1, m)
    bola((x, .6, 3.4), .2, m, (1, .25, 1))
box(0, .62, 3.9, 3.3, .1, .62, mat("papan", "7a1512", rough=.5), .05)
tulis("LEMPAR GELANG", (0, .55, 3.9), .33, "ffd84d")
for x in (-1.5, 1.5):
    box(x, .65, 3.55, .08, .08, .2, kayu)
# papan harga, digantung dengan tali supaya tidak melayang
for x in (-1.6, -.5):
    box(x, 1.2, 3.1, .015, .015, .65, krem)
box(-1.05, 1.22, 2.6, 1.3, .07, .5, mat("kuning", "f2b714", rough=.5), .04)
tulis("Rp5.000\n3 GELANG", (-1.05, 1.17, 2.6), .2, "2a1206")
# pagar pembatas rendah
box(0, .8, .56, 4.3, .12, .09, kayu, .02)
for i in range(12):
    box(-2.1 + i*.38, .8, .27, .07, .07, .54, kayu, .012)
# meja hadiah
box(0, 2.3, .26, 3.9, 2.3, .52, merah, .02)
box(0, 2.3, .535, 3.95, 2.35, .03, mat("taplak", "1f7a4d", "27915c", 30, .9))

# ---------- hadiah ----------
warna = [mat(f"h{i}", c, rough=.35) for i, c in enumerate(["e4572e", "2e86de", "8e44ad", "16a085", "f39c12", "e84393"])]
alas = mat("alas", "d8b27a", "b98d55", 25, .6, .3)
HERO = Vector((0, 1.35, .55))
for iy, y in enumerate((1.85, 2.3, 2.75)):
    for ix in range(8):
        x = -1.65 + ix*.45 + (iy % 2)*.1
        box(x, y, .6, .22, .22, .1, alas, .012)
        m = random.choice(warna)
        if (ix + iy) % 2:
            box(x, y, .76, .13, .1, .22, m, .025)
        else:
            bola((x, y, .71), .07, m); bola((x, y, .82), .045, m)
            bola((x, y, .89), .025, krem)
# alas utama (sisi .26, hampir sebesar gelang) dan sabun
box(HERO.x, HERO.y, .60, .26, .26, .10, alas, .008)
sabun_m = mat("sabun", "18a558", rough=.3)
box(HERO.x, HERO.y, .70, .17, .10, .10, sabun_m, .02)
tulis("SABUN\nCOLEK", (HERO.x, HERO.y - .052, .70), .032, "ffffff")

# boneka raksasa
bulu = mat("bulu", "a9672f", "d18f4c", 45, 1.0, 1.0)
muda = mat("moncong", "f0d2a4", rough=.9)
hitam = mat("hitam", "120d0a", rough=.25)
bx, by = 1.0, 3.15
bola((bx, by, 1.15), .55, bulu, (1, .85, 1.1))
bola((bx, by-.05, 2.02), .43, bulu)
for s in (-1, 1):
    bola((bx + s*.33, by, 2.38), .16, bulu)
    bola((bx + s*.33, by-.11, 2.38), .085, muda, (1, .5, 1))
    bola((bx + s*.55, by-.15, 1.35), .17, bulu, (1, 1, 1.7)).rotation_euler.y = -s*.6
    bola((bx + s*.34, by-.42, .72), .22, bulu)
    bola((bx + s*.34, by-.62, .72), .12, muda, (1, .4, 1))
    bola((bx + s*.15, by-.44, 2.1), .05, hitam)
bola((bx, by-.4, 1.93), .17, muda, (1, .7, .8))
bola((bx, by-.53, 1.99), .055, hitam)
for s in (-1, 1):
    bola((bx + s*.13, by-.5, 1.62), .12, merah, (1.2, .5, .75))
bola((bx, by-.54, 1.62), .06, merah)

# ---------- suasana pasar malam ----------
def pijar(c):
    return mat("pijar_" + c, c, emit=6.0)
bohlam = [pijar(c) for c in ["ffcf6b", "ff6b5e", "6bd5ff", "8dff8a"]]
def untaian(p0, p1, n, turun, r=.045):
    p0, p1 = Vector(p0), Vector(p1)
    for i in range(n + 1):
        t = i/n; p = p0.lerp(p1, t); p.z -= math.sin(t*math.pi)*turun
        bola(p, r, bohlam[0] if i % 3 else bohlam[(i//3) % 4], n=10)
untaian((-2.2, .6, 3.35), (2.2, .6, 3.35), 22, .14)
untaian((-7, 4, 4.6), (-2.2, .7, 3.4), 24, .5)
untaian((2.2, .7, 3.4), (7, 5, 4.6), 24, .5)
untaian((-9, 9, 4.8), (9, 9, 4.8), 50, .9, .06)

tiang = mat("besi", "55606e", rough=.35, metal=.8)
def batang(p0, p1, t, m):
    p0, p1 = Vector(p0), Vector(p1); d = p1 - p0
    o = box(0, 0, 0, t, t, d.length, m)
    o.location = (p0 + p1)/2; o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return o
pusat = Vector((-6.5, 26, 6.2))                             # bianglala
tepi = [pusat + Vector((math.cos(i/16*6.283)*5, 0, math.sin(i/16*6.283)*5)) for i in range(16)]
for i, p in enumerate(tepi):
    batang(pusat, p, .07, tiang); batang(p, tepi[(i+1) % 16], .09, tiang)
    box(p.x, p.y, p.z - .45, .7, .5, .55, warna[i % 6], .1)
    for k in range(5):
        bola(pusat.lerp(p, (k+1)/5) + Vector((0, -.1, 0)), .11, bohlam[i % 4], n=8)
for s in (-1, 1):
    batang(pusat, (pusat.x + s*3, pusat.y, 0), .22, tiang)
for x, y, c in [(-5.2, 8, 1), (-8.5, 15, 3), (5.2, 9, 4), (7.5, 17, 0), (2.5, 22, 2), (11, 28, 5), (-13, 30, 4)]:
    box(x, y, 1.0, 2.4, 1.8, 2.0, warna[c], .05)
    for i in range(6):
        box(x - 1.15 + i*.46, y, 2.2, .46, 2.1, .25, merah if i % 2 else krem, .08)
    untaian((x-1.3, y-1.1, 2.05), (x+1.3, y-1.1, 2.05), 10, .12, .05)
    lampu((x, y-1.4, 1.8), "ffb45c", 60)
for _ in range(45):                                         # pengunjung jauh (siluet)
    x, y = random.choice([-1, 1])*random.uniform(3.4, 11), random.uniform(6, 24)
    box(x, y, .65, .34, .2, 1.0, hitam, .12); bola((x, y, 1.35), .2, hitam, n=10)

# ---------- langit malam dan cahaya ----------
w = bpy.data.worlds.new("malam"); S.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
g = N.new("ShaderNodeValToRGB"); e = g.color_ramp.elements
e[0].position, e[0].color = 0.0, lin("5a3a72")
e[1].position, e[1].color = 0.5, lin("0b1440")
L.new(sep.outputs["Z"], g.inputs["Fac"])
L.new(g.outputs["Color"], N["Background"].inputs["Color"])
N["Background"].inputs["Strength"].default_value = .8
for _ in range(220):
    bola((random.uniform(-70, 70), 95, random.uniform(5, 75)), random.uniform(.05, .13), pijar("dfe8ff"), n=6)
bola((13, 90, 36), 2.6, mat("bulan", "fff1c9", emit=2.0))
for x in (-1.3, 0, 1.3):
    lampu((x, 1.7, 3.05), "ffc77a", 55)
lampu((-2.2, -2.6, 3.0), "ffe2bd", 110, .8)
lampu((2.6, -1.0, 2.2), "7aa8ff", 60, .5)
bulan_l = bpy.data.lights.new("s", "SUN"); bulan_l.energy = .5; bulan_l.color = (.45, .55, 1.0)
obj("s", bulan_l).rotation_euler = (math.radians(50), 0, math.radians(30))

# ---------- karakter 2D ----------
INK = "15110f"
def poli(pts, c, lapis, parent):
    v = [(x, -lapis*.0022, z) for x, z in pts]
    return obj("p", mesh("p", v, [tuple(range(len(v)))], flat(c)), parent=parent)

def oval(cx, cz, rx, rz, n=40):
    return [(cx + rx*math.cos(i/n*6.283), cz + rz*math.sin(i/n*6.283)) for i in range(n)]

def bulat(cx, cz, rx, rz, c, lapis, parent, tepi=.026):
    if tepi: poli(oval(cx, cz, rx+tepi, rz+tepi), INK, lapis, parent)
    return poli(oval(cx, cz, rx, rz), c, lapis+1, parent)

def garis(p0, p1, t, c, lapis, parent):
    d = Vector((p1[0]-p0[0], p1[1]-p0[1])).normalized(); n = Vector((-d.y, d.x))*t/2
    poli([(p0[0]+n.x, p0[1]+n.y), (p0[0]-n.x, p0[1]-n.y), (p1[0]-n.x, p1[1]-n.y), (p1[0]+n.x, p1[1]+n.y)], c, lapis, parent)
    for p in (p0, p1):
        poli(oval(p[0], p[1], t/2, t/2, 16), c, lapis, parent)

def orang(nama, baju, peci=False, kumis=False):
    r = obj(nama, None)
    for s in (-1, 1):
        garis((s*.09, .56), (s*.13, .07), .085, INK, 1, r)
        garis((s*.09, .55), (s*.127, .09), .045, "34495e", 2, r)
        bulat(s*.17, .055, .1, .05, "7a3b1d", 3, r)
    poli([(-.27, .47), (.27, .47), (.2, 1.04), (-.2, 1.04)], INK, 5, r)
    poli([(-.245, .495), (.245, .495), (.178, 1.015), (-.178, 1.015)], baju, 6, r)
    for s in (-1, 1):                                   # kerah
        poli([(0, .9), (s*.17, 1.03), (s*.03, 1.05)], INK, 7, r)
        poli([(s*.015, .925), (s*.14, 1.02), (s*.035, 1.035)], "fbfaf6", 8, r)
    for z in (.6, .71, .82):
        bulat(0, z, .016, .016, "ffe8a3", 9, r, .006)
    poli([(.06, .74), (.16, .74), (.155, .83), (.065, .83)], INK, 9, r)
    poli([(.07, .75), (.15, .75), (.147, .815), (.073, .815)], baju, 10, r)
    tangan = []
    for s in (-1, 1):
        t = obj("t", None, (s*.18, -.004, .95), r); tangan.append(t)
        garis((0, 0), (s*.15, -.32), .062, INK, 11, t)
        garis((0, 0), (s*.07, -.15), .09, baju, 12, t)
        bulat(s*.165, -.35, .05, .05, "fbfaf6", 13, t)
    for s in (-1, 1):
        bulat(s*.38, 1.39, .065, .08, "fbfaf6", 14, r)
    bulat(0, 1.41, .37, .35, "fbfaf6", 16, r)
    if peci:
        poli([(-.29, 1.62), (.29, 1.62), (.23, 1.92), (-.23, 1.92)], INK, 20, r)
    else:                                               # rambut berjambul
        poli([(-.385, 1.45), (-.37, 1.66), (-.24, 1.8), (-.08, 1.86), (.02, 1.99), (.08, 1.85),
              (.27, 1.8), (.37, 1.65), (.385, 1.45), (.31, 1.6), (.12, 1.66), (.05, 1.6),
              (-.08, 1.68), (-.3, 1.6)], "2b1a12", 20, r)
    mata, alis = [], []
    for s in (-1, 1):
        m = obj("m", None, (s*.125, 0, 1.44), r); mata.append(m)
        bulat(0, 0, .04, .056, INK, 24, m, 0); bulat(.012, .02, .012, .015, "ffffff", 26, m, 0)
        b = obj("a", None, (s*.125, 0, 1.55), r); alis.append(b)
        garis((-.065, 0), (.065, 0), .028, INK, 24, b)
        bulat(s*.23, 1.33, .055, .028, "ffb3a7", 22, r, 0)
    if kumis:
        for s in (-1, 1):
            garis((0, 1.34), (s*.13, 1.30), .045, INK, 30, r)
    mulut = obj("mulut", None, (0, 0, 1.24), r)
    bulat(0, 0, .085, .05, "6d1f1f", 28, mulut, .014)
    keringat = obj("keringat", None, (.29, 0, 1.6), r)
    poli([(-.045, 0), (0, .12), (.045, 0)], "6fc3ff", 32, keringat)
    bulat(0, 0, .045, .045, "6fc3ff", 32, keringat, 0)
    bayang = bola((0, 0, .004), .3, flat("17100d"), (1, .55, .01))
    return dict(r=r, tangan=tangan, mata=mata, alis=alis, mulut=mulut, keringat=keringat, bayang=bayang)

dimas = orang("dimas", "1f9d8f")
abang = orang("abang", "d9542b", peci=True, kumis=True)

# gelang yang dilempar, gelang di tangan, sabun di tangan
gm = mat("gelang", "ff2d55", rough=.25, emit=.35)
gelang = cincin(.21, .02, gm)
stok = [cincin(.12, .014, gm) for _ in range(3)]
pegang = obj("pegang", None)
for o in (box(0, 0, 0, .34, .14, .22, sabun_m, .035), tulis("SABUN\nCOLEK", (0, -.075, 0), .062, "ffffff")):
    o.parent = pegang

# ---------- adegan (detik, dari jeda suara) ----------
ADEGAN = [("buka", 0), ("stan", 4.55), ("boneka", 6.6), ("yakin", 11.0), ("lempar1", 13.1),
          ("lempar2", 15.5), ("boros", 18.6), ("rahasia", 22.6), ("miring", 27.0),
          ("menang", 30.0), ("sabun", 32.3)]
STILL = [2.0, 5.5, 8.5, 12.0, 14.0, 16.6, 20.5, 25.0, 28.4, 31.4, 34.0]

def clamp(x): return max(0.0, min(1.0, x))
def ease(x): return 1 - (1 - clamp(x))**3
V = Vector

def terbang(u, awal, akhir, tinggi):
    u = clamp(u); p = awal.lerp(akhir, u); p.z += math.sin(u*math.pi)*tinggi
    return p

def atur(o, pos_cam, x, y, z, t, ekspresi, bicara):
    r = o["r"]; r.location = (x, y, z)
    r.rotation_euler.z = math.atan2(pos_cam.x - x, -(pos_cam.y - y))
    r.scale.z = 1 + math.sin(t*5)*.012
    o["bayang"].location = (x, y + .02, .004)
    kedip = (t % 2.7) < .12
    for m in o["mata"]:
        m.scale.z = .12 if kedip else {"kaget": 1.35, "senang": .45, "datar": .5}.get(ekspresi, 1)
    for s, b in zip((-1, 1), o["alis"]):
        b.location.z = {"kaget": 1.6, "datar": 1.52}.get(ekspresi, 1.55)
        b.rotation_euler.y = {"yakin": -s*.28, "sedih": s*.33, "datar": 0}.get(ekspresi, 0)
    o["mulut"].scale.z = .3 + abs(math.sin(t*14))*.9 if bicara else {"kaget": 1.6, "senang": 1.3}.get(ekspresi, .22)
    o["keringat"].scale = (1, 1, 1) if ekspresi == "sedih" else (0, 0, 0)

def pose(f):
    t = f / 30
    nama, mulai = [a_ for a_ in ADEGAN if a_[1] <= t + 1e-6][-1]
    selesai = next((s for _, s in ADEGAN if s > mulai), FRAMES/30)
    u = t - mulai; p = clamp(u / (selesai - mulai))
    def geser(a0, a1): return V(a0).lerp(V(a1), ease(p))
    dx, dy, dz = -.85, -.3, 0.0
    ex, ab_ex = "biasa", "senang"
    angkat = [0.0, 0.0]          # putaran tangan kiri, kanan
    gpos, grot = V((0, 0, -5)), (0, 0, 0)
    stok_n, sabun = 0, False
    lens, fstop, fokus = 35, 2.8, None
    awal = V((-.45, -.35, 1.05)); atas = V((0, 1.35, .80))
    if nama == "buka":
        pos, tgt = geser((2.6, -11, 4.2), (.3, -7.2, 2.6)), V((-.2, 1.5, 2.6)); lens = 30
    elif nama == "stan":
        pos, tgt = geser((-.9, -6.6, 1.9), (-.4, -5.4, 2.1)), V((0, .8, 2.35)); lens = 34
        angkat[1] = -.6 - math.sin(t*4)*.2
    elif nama == "boneka":
        pos, tgt = geser((-.4, -2.6, 1.2), (.45, -1.2, 1.6)), V((1.0, 3.1, 1.6)); lens = 42; fstop = 1.8
        dx = -2.6
    elif nama == "yakin":
        pos, tgt = geser((-.5, -4.6, 1.15), (-.75, -3.8, 1.2)), V((-.85, -.3, 1.15)); lens = 42
        ex, stok_n = "yakin", 3; angkat[0] = .9*ease(u/.25)
    elif nama in ("lempar1", "lempar2"):
        sisi = 1 if nama == "lempar1" else -1
        pos = geser((1.5*sisi + .1, -3.9, 2.2), (1.1*sisi, -3.3, 2.0)); tgt = V((-.3, .5, 1.0)); lens = 34
        stok_n = 2 if nama == "lempar1" else 1
        angkat[1] = -2.0*ease(u/.25) + 1.2*ease((u-.35)/.15)
        if u < .35: gpos = awal
        elif u < 1.2: gpos, grot = terbang((u-.35)/.85, awal, atas, .8), (math.sin(u*9)*.3, .2, u*8)
        else:
            k = clamp((u-1.2)/.7)
            gpos = terbang(k, atas, V((sisi*.75, .95, .05)), .55); grot = (k*3.0, k*1.5, 0)
        ex = "yakin" if u < 1.3 else "kaget"
    elif nama == "boros":
        pos, tgt = geser((-.3, -4.8, 1.5), (-.7, -3.7, 1.35)), V((-.85, -.3, 1.15)); lens = 42
        ex, ab_ex = "sedih", "senang"
    elif nama == "rahasia":
        pos, tgt = geser((.75, .02, 2.0), (.12, .55, 1.75)), V((0, 1.35, .66)); lens = 46; fstop = 1.6
        fokus = HERO + V((0, 0, .15)); dx = -2.4
        gpos = V((0, 1.35, .98 - .2*ease(u/2.5))); grot = (0, 0, u)
    elif nama == "miring":
        pos, tgt = geser((-.55, .15, 1.55), (-.4, .35, 1.4)), V((0, 1.35, .68)); lens = 46; fstop = 1.8
        fokus = HERO + V((0, 0, .15)); dx = -2.4
        k = ease(u/.7)
        gpos = V((0, 1.35, 1.15)).lerp(V((.06, 1.35, .70)), k); grot = (0, -.38*k, 0)
        if u > 1.6:
            j = clamp((u-1.6)/.6)
            gpos = V((.06, 1.35, .70)).lerp(V((.45, 1.25, .57)), j); grot = (0, -.38*(1-j), 0)
    elif nama == "menang":
        gpos = V((0, 1.35, 1.25)).lerp(V((0, 1.35, .572)), ease(u/.6))
        if u < .9:
            pos, tgt = V((.2, .2, 1.8)), V((0, 1.35, .65)); lens = 46; fokus = HERO; dx = -2.4
        else:
            pos, tgt = V((-.5, -4.6, 1.4)), V((-.8, -.3, 1.3)); lens = 40; gpos = V((0, 1.35, .572))
            dz = abs(math.sin((u-.9)*8))*.2; ex = "senang"
            angkat = [2.3, -2.3]
    else:  # sabun
        pos, tgt = geser((-.85, -4.3, 1.2), (-.85, -3.5, 1.15)), V((-.85, -.3, 1.12)); lens = 42
        ex, sabun = "datar", u > .5
        angkat = [-.55, .55] if sabun else [0, 0]
        gpos = V((0, 1.35, .572))

    bicara = nama in ("yakin",) and u < 1.2
    atur(dimas, pos, dx, dy, dz, t, ex, bicara)
    atur(abang, pos, 1.55, 1.05, .1, t + 1.3, ab_ex, nama == "stan")
    for tng, a_ in zip(dimas["tangan"], angkat):
        tng.rotation_euler.y = a_
    abang["tangan"][0].rotation_euler.y = 1.6 if nama == "stan" else 0
    gelang.location = gpos; gelang.rotation_euler = grot
    for i, s in enumerate(stok):
        s.location = (dx - .52 - i*.015, dy - .09 - i*.015, .84 + i*.03) if i < stok_n else (0, 0, -5)
        s.rotation_euler = (math.pi/2 - .3, i*.2, 0)
    pegang.location = (dx, dy - .16, .72 + dz) if sabun else (0, 0, -5)
    pegang.rotation_euler.z = dimas["r"].rotation_euler.z
    co.location = pos; cam.lens = lens
    co.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = ((fokus or tgt) - pos).length
    cam.dof.aperture_fstop = fstop

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co; cam.dof.use_dof = True
# ---------- render ----------
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = a.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = .03
S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.max_bounces = 4
S.cycles.sample_clamp_indirect = 8
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

frames = [int(s*30) for s in STILL] if a.mode == "stills" else list(range(FRAMES))[a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f in frames:
    pose(f)
    S.render.filepath = os.path.abspath(f"{a.out}/f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
