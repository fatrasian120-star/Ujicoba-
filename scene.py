"""Pasar malam: Rahasia Lempar Gelang (35 dtk, 9:16). Blender (bpy 4.5) + Cycles CPU."""
import argparse, math, os, random
import bpy
from mathutils import Vector, Quaternion

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=20)
ap.add_argument("--step", type=int, default=1)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--out", default="out")
a = ap.parse_args()

random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
import json
FRAMES = round(json.load(open("adegan.json"))["durasi"] * 30)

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
        p.inputs["Base Color"].default_value = lin(c2)
    if False:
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
box(0, 3.9, .65, 4.3, .06, 1.3, biru)                      # dinding rendah, pasar terlihat
for i in range(12):                                        # atap bergaris + rumbai
    x = -2.2 + i*.4 + .2; m = merah if i % 2 == 0 else krem
    box(x, 2.3, 3.45, .4, 3.4, .1, m)
    bola((x, .6, 3.4), .2, m, (1, .25, 1))
box(0, .62, 3.9, 3.3, .1, .62, mat("papan", "7a1512", rough=.5), .05)
tulis("LEMPAR GELANG", (0, .55, 3.9), .33, "ffd84d", 0)
for x in (-1.5, 1.5):
    box(x, .65, 3.55, .08, .08, .2, kayu)
# papan harga, digantung dengan tali supaya tidak melayang
for x in (.3, 1.2):
    box(x, 1.2, 3.27, .015, .015, .3, krem)
box(.75, 1.22, 2.9, 1.2, .07, .46, mat("kuning", "f2b714", rough=.5), .04)
tulis("Rp5.000\n3 GELANG", (.75, 1.17, 2.9), .18, "2a1206")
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

tulis("SABUN\nCOLEK", (HERO.x, HERO.y, .752), .034, "ffffff").rotation_euler.x = 0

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

def oval(cx, cz, rx, rz, n=48, a0=0.0, a1=6.2832):
    return [(cx + rx*math.cos(a0+(a1-a0)*i/n), cz + rz*math.sin(a0+(a1-a0)*i/n)) for i in range(n+(a1-a0 < 6.28))]

def bulat(cx, cz, rx, rz, c, lapis, parent, tepi=.026):
    if tepi: poli(oval(cx, cz, rx+tepi, rz+tepi), INK, lapis, parent)
    return poli(oval(cx, cz, rx, rz), c, lapis+1, parent)

def garis(p0, p1, t, c, lapis, parent):
    d = Vector((p1[0]-p0[0], p1[1]-p0[1])).normalized(); n = Vector((-d.y, d.x))*t/2
    poli([(p0[0]+n.x, p0[1]+n.y), (p0[0]-n.x, p0[1]-n.y), (p1[0]-n.x, p1[1]-n.y), (p1[0]+n.x, p1[1]+n.y)], c, lapis, parent)
    for p in (p0, p1):
        poli(oval(p[0], p[1], t/2, t/2, 14), c, lapis, parent)

def lengkung(p0, p1, p2, t, c, lapis, parent):
    """Garis melengkung halus (tangan, kaki, mulut)."""
    q = [((1-u)**2*p0[0] + 2*(1-u)*u*p1[0] + u*u*p2[0], (1-u)**2*p0[1] + 2*(1-u)*u*p1[1] + u*u*p2[1])
         for u in [i/10 for i in range(11)]]
    for a_, b_ in zip(q, q[1:]):
        garis(a_, b_, t, c, lapis, parent)

def gelap(h, k=.74):
    return "".join("%02x" % int(int(h[i:i+2], 16)*k) for i in (0, 2, 4))

def lembut(pts, n=3):
    """Membulatkan sudut poligon."""
    for _ in range(n):
        q = []
        for i, a_ in enumerate(pts):
            b_ = pts[(i+1) % len(pts)]
            q += [(a_[0]*.75+b_[0]*.25, a_[1]*.75+b_[1]*.25), (a_[0]*.25+b_[0]*.75, a_[1]*.25+b_[1]*.75)]
        pts = q
    return pts

def bentuk(pts, c, lapis, parent, t=.026):
    cx = sum(p[0] for p in pts)/len(pts); cz = sum(p[1] for p in pts)/len(pts)
    luar = []
    for x, z in pts:
        d = math.hypot(x-cx, z-cz) or 1
        luar.append((x + (x-cx)/d*t*1.25, z + (z-cz)/d*t*1.25))
    poli(luar, INK, lapis, parent); poli(pts, c, lapis+1, parent)

def orang(nama, baju, peci=False, kumis=False, kerudung=None, topi=None, rambut="6b4226"):
    r = obj(nama, None)
    HZ = 1.29
    for s in (-1, 1):                                   # kaki lidi melengkung
        lengkung((s*.07, .55), (s*.15, .34), (s*.11, .04), .062, "cfc6da", 0, r)
        lengkung((s*.11, .04), (s*.14, .025), (s*.2, .028), .068, "cfc6da", 0, r)
        lengkung((s*.07, .55), (s*.15, .34), (s*.11, .04), .036, INK, 1, r)
        lengkung((s*.11, .04), (s*.14, .025), (s*.2, .028), .042, INK, 2, r)
    # rambut / kerudung di belakang kepala
    if kerudung:
        bentuk(lembut([(-.48, 1.25), (-.4, 1.66), (0, 1.8), (.4, 1.66), (.48, 1.25), (.34, .82), (-.34, .82)], 2), kerudung, 3, r)
    else:
        for s in (-1, 1):
            bentuk(lembut([(s*.29, 1.56), (s*.47, 1.43), (s*.48, 1.24), (s*.43, 1.13), (s*.3, 1.18)], 2), rambut, 5, r)
    # badan membulat seperti kacang, sisi kanan berbayang
    badan = lembut([(-.12, .98), (.12, .98), (.215, .8), (.245, .5), (.17, .43), (-.17, .43), (-.245, .5), (-.215, .8)], 3)
    bentuk(badan, baju, 8, r)
    poli(lembut([(.07, .96), (.12, .98), (.215, .8), (.245, .5), (.17, .43), (.09, .44), (.14, .6), (.13, .82)], 2), gelap(baju), 10, r)
    for s in (-1, 1):                                   # kerah
        bentuk([(s*.012, .83), (s*.135, .93), (s*.02, .95)], "fbfaf6", 11, r, .012)
    garis((0, .82), (0, .46), .012, gelap(baju, .55), 13, r)
    for z in (.73, .63, .53):
        bulat(.04, z, .016, .016, "ffe8a3", 13, r, .007)
    for s in (-1, 1):                                   # saku
        garis((s*.07, .6), (s*.16, .61), .014, gelap(baju, .55), 13, r)
    tangan = []
    for s in (-1, 1):
        t = obj("t", None, (s*.15, -.004, .86), r); tangan.append(t)
        lengkung((0, 0), (s*.2, -.11), (s*.18, -.33), .036, INK, 36, t)
        bulat(s*.18, -.345, .042, .042, "fbfaf6", 37, t, .018)
    # kepala besar dengan bayangan lembut
    bulat(0, HZ, .415, .40, "fdfcf8", 16, r, .033)
    poli(oval(0, HZ, .413, .398, 24, -1.25, .85) + oval(-.075, HZ+.02, .415, .39, 24, .72, -1.05), "d8d5de", 18, r)
    if kerudung:
        bentuk(lembut([(-.4, HZ+.06), (-.31, HZ+.33), (0, HZ+.43), (.31, HZ+.33), (.4, HZ+.06), (.24, HZ+.2), (0, HZ+.23), (-.24, HZ+.2)], 2), kerudung, 30, r, .014)
    elif peci:
        bentuk([(-.31, 1.56), (.31, 1.56), (.25, 1.88), (0, 1.92), (-.25, 1.88)], "25232b", 30, r)
        poli([(.08, 1.575), (.295, 1.575), (.245, 1.865), (.07, 1.9)], "141318", 32, r)
    elif topi:
        kubah = lembut([(-.37, 1.56), (-.35, 1.78), (-.15, 1.9), (.15, 1.9), (.35, 1.78), (.37, 1.56)], 2)
        bentuk(kubah, topi, 30, r)
        for x in (-.2, 0, .2):
            lengkung((x*.35, 1.885), (x, 1.79), (x*1.25, 1.6), .016, gelap(topi), 32, r)
        bulat(0, 1.905, .035, .025, gelap(topi), 33, r, .012)
        bentuk(lembut([(-.43, 1.56), (-.3, 1.64), (.3, 1.64), (.5, 1.545), (.3, 1.525), (-.3, 1.54)], 2), gelap(topi, .86), 34, r, .022)
    else:
        bentuk(lembut([(-.41, 1.4), (-.38, 1.62), (-.2, 1.76), (.04, 1.8), (.1, 1.88), (.16, 1.76), (.34, 1.66),
                       (.42, 1.4), (.3, 1.55), (.14, 1.59), (.07, 1.53), (-.06, 1.61), (-.28, 1.56)], 1), rambut, 30, r)
    mata, alis, belo = [], [], []
    for s in (-1, 1):
        m = obj("m", None, (s*.135, 0, 1.26), r); mata.append(m)
        poli(oval(0, 0, .047, .062, 20, 3.1416, 6.2832), INK, 24, m)          # mata setengah terpejam
        garis((-.066, .002), (.066, .002), .022, INK, 24, m)
        poli(oval(.014, -.02, .011, .012, 12), "ffffff", 26, m)
        atas = obj("atas", None, (0, 0, 0), m); belo.append(atas)
        poli(oval(0, 0, .047, .062, 20, 0, 3.1416), INK, 27, atas)
        atas.scale = (0, 0, 0)
        b = obj("a", None, (s*.135, 0, 1.36), r); alis.append(b)
        lengkung((-.075, -.004), (0, .022), (.075, -.004), .033, INK, 28, b)
    if kumis:
        for s in (-1, 1):
            lengkung((0, 1.175), (s*.07, 1.19), (s*.145, 1.12), .042, INK, 34, r)
        for _ in range(26):
            poli(oval(random.uniform(-.2, .2), random.uniform(.96, 1.06), .006, .006, 8), "77727a", 20, r)
    mz = 1.085
    mulut = obj("mulut", None, (0, 0, mz), r)
    bulat(0, 0, .068, .05, "7a2323", 28, mulut, .018)
    poli(oval(0, -.022, .042, .02, 16), "e8707a", 30, mulut)
    senyum = obj("senyum", None, (0, 0, mz), r)
    lengkung((-.07, .004), (.01, -.03), (.085, .026), .024, INK, 28, senyum)
    keringat = obj("keringat", None, (.34, 0, 1.45), r)
    bentuk([(-.042, 0), (-.022, .05), (0, .12), (.022, .05), (.042, 0), (.02, -.035), (-.02, -.035)], "6fc3ff", 40, keringat, .014)
    bayang = bola((0, 0, .004), .27, flat("17100d"), (1, .55, .01))
    return dict(r=r, tangan=tangan, mata=mata, alis=alis, mulut=mulut, senyum=senyum, belo=belo, keringat=keringat, bayang=bayang)

dimas = orang("dimas", "1f9d8f", topi="e8a92c")
abang = orang("abang", "d9542b", peci=True, kumis=True, rambut="2b1a12")

# gelang yang dilempar, gelang di tangan, sabun di tangan
gm = mat("gelang", "ff2d55", rough=.25, emit=.35)
gelang = cincin(.21, .02, gm)
stok = [cincin(.12, .014, gm) for _ in range(3)]
pegang = obj("pegang", None)
for o in (box(0, 0, 0, .34, .14, .22, sabun_m, .035), tulis("SABUN\nCOLEK", (0, -.075, 0), .062, "ffffff")):
    o.parent = pegang

# ========== DETAIL: benda sederhana, banyak, dan bergerak ==========
CAT = ["ff4d6d", "ffb703", "3a86ff", "2ec27e", "9b5de5", "ff7b00", "00bbf9", "f15bb5"]
M = [mat("w" + c, c, rough=.55) for c in CAT]
_cache = {}
def bulir(loc, r, m, sc=(1, 1, 1)):          # bola hemat memori
    k = (r, m.name)
    if k not in _cache:
        o = bola(loc, r, m, sc, 12); _cache[k] = o.data; return o
    o = obj("b", _cache[k], loc); o.scale = sc
    return o

def boneka_kecil(x, y, z, m, s=1.0):
    bulir((x, y, z + .08*s), .08*s, m); bulir((x, y - .01, z + .2*s), .065*s, m)
    for k in (-1, 1):
        bulir((x + k*.05*s, y, z + .26*s), .028*s, m)
        bulir((x + k*.022*s, y - .07*s, z + .21*s), .009*s, hitam)

# rak hadiah di kiri dan kanan stan (tengah dibiarkan terbuka)
for sisi in (-1, 1):
    for z in (1.15, 1.65, 2.15, 2.65):
        cx = sisi*1.68
        box(cx, 3.72, z, .9, .3, .04, kayu)
        for i in range(4):
            x = cx - .33 + i*.22; j = random.randrange(4); m = random.choice(M)
            if j == 0: boneka_kecil(x, 3.66, z + .02, m)
            elif j == 1: box(x, 3.66, z + .14, .15, .13, .24, m, .02); box(x, 3.59, z + .14, .1, .01, .08, krem)
            elif j == 2: bulir((x, 3.66, z + .12), .1, m); bulir((x, 3.57, z + .15), .025, krem)
            else: box(x, 3.66, z + .1, .09, .09, .17, m, .03); box(x, 3.66, z + .22, .04, .04, .07, krem)
# boneka menggantung dari atap
gantung = []
for i, x in enumerate((-1.85, -1.45, 1.45, 1.85)):
    g_ = obj("gantung", None, (x, 1.5, 3.35))
    sebelum = set(S.collection.objects)
    box(0, 0, -.14, .012, .012, .28, krem); boneka_kecil(0, 0, -.55, M[i*2], 1.15)
    for o in set(S.collection.objects) - sebelum: o.parent = g_
    gantung.append(g_)
# rumbai segitiga, label, dan pernak-pernik meja
def segitiga(x, y, z, m, l=.09, t=.16):
    return obj("sg", mesh("sg", [(x-l, y, z), (x+l, y, z), (x, y, z-t)], [(0, 1, 2)], m))
for i in range(22):
    segitiga(-2.0 + i*.19, .72, .52, M[i % 8])
for i in range(16):
    box(-1.9 + i*.25, 1.2, .565, .1, .07, .012, M[(i*3) % 8])
for x in (-1.75, 1.9):
    box(x, .45, .18, .45, .4, .36, kayu, .02)
    for k in range(9):
        cincin_ = cincin(.11, .014, M[k % 8]); cincin_.location = (x, .45, .38 + k*.028)

# untaian bendera warna-warni melintang
for y, z, lebar in [(.4, 4.55, 4), (5.5, 4.2, 7), (10, 5.2, 10)]:
    for i in range(int(lebar*5)):
        x = -lebar + i*.4; t_ = (x + lebar)/(2*lebar)
        segitiga(x, y, z - math.sin(t_*math.pi)*.45, M[i % 8], .13, .26)
# lampion bergoyang
lampion = []
for i, x in enumerate((-4.2, -3.1, -1.6, -.5, .6, 1.7, 3.0, 4.3)):
    mm = mat("lp" + CAT[i], CAT[i], emit=1.6)
    o = obj("lp", None, (x, 5.2, 3.9))
    for d in (bulir((0, 0, -.35), .19, mm, (1, 1, .85)), box(0, 0, -.16, .1, .1, .05, hitam),
              box(0, 0, -.55, .1, .1, .05, hitam), box(0, 0, -.68, .02, .02, .22, M[1])):
        d.parent = o
    lampion.append(o)

# warung kanan-kiri lengkap dengan dagangan dan uap
uap = []
def warung(x, y, nama, c):
    box(x, y, .5, 1.9, .8, 1.0, M[c], .06)
    for k in (-1, 1):
        box(x + k*.9, y, 1.35, .07, .07, 1.7, kayu)
        cincin_ = cincin(.2, .035, hitam); cincin_.location = (x + k*.65, y - .44, .22); cincin_.rotation_euler.x = math.pi/2
    for i in range(8):
        xx = x - .91 + i*.26
        box(xx, y, 2.3, .26, 1.15, .1, krem if i % 2 else M[c])
        bulir((xx, y - .57, 2.24), .13, krem if i % 2 else M[c], (1, .3, 1))
    box(x, y - .6, 2.6, 1.6, .06, .4, mat("sg_w", "2a1a4a"), .04)
    tulis(nama, (x, y - .65, 2.6), .22, "ffe066", 0)
    for i in range(7):
        xx = x - .72 + i*.24
        box(xx, y - .25, 1.14, .1, .1, .2 + (i % 3)*.05, M[(i + c + 1) % 8], .03)
        bulir((xx, y + .05, 1.08), .09, M[(i + c + 3) % 8], (1, 1, .7))
    for i in range(5):
        uap.append((bulir((x + .5, y, 1.3), .09, mat("uap", "e8e4f0")), x + .5 + random.uniform(-.1, .1), y, i/5))
    lampu((x, y - .9, 2.0), "ffc27a", 45)
warung(-3.5, 3.4, "BAKSO", 0)
warung(3.5, 3.6, "ES TEH", 2)
warung(-3.0, 8.0, "MARTABAK", 5)
warung(3.2, 8.8, "ARUM MANIS", 7)

# komidi putar di belakang stan (terlihat lewat bagian terbuka)
KP = Vector((.3, 14, 0))
box(KP.x, KP.y, .2, 4.4, 4.4, .4, M[4], 1.2)
box(KP.x, KP.y, 1.9, .3, .3, 3.4, M[1])
for i in range(16):
    a0, a1 = i/16*6.283, (i+1)/16*6.283
    obj("at", mesh("at", [(KP.x, KP.y, 4.9), (KP.x+2.6*math.cos(a0), KP.y+2.6*math.sin(a0), 3.6),
                          (KP.x+2.6*math.cos(a1), KP.y+2.6*math.sin(a1), 3.6)], [(0, 1, 2)], M[0] if i % 2 else krem))
    bulir((KP.x+2.6*math.cos(a0), KP.y+2.6*math.sin(a0), 3.55), .12, bohlam[i % 4])
kuda = []
for i in range(8):
    o = obj("kuda", None); sebelum = set(S.collection.objects)
    box(0, 0, 1.6, .06, .06, 2.4, krem); bulir((0, 0, 1.1), .28, M[i], (1.4, .7, .8))
    bulir((.36, 0, 1.42), .17, M[i], (1, .8, 1.1))
    for k in (-.2, .2): box(k, 0, .8, .08, .08, .4, M[i], .02)
    for d in set(S.collection.objects) - sebelum: d.parent = o
    kuda.append(o)
# roda bianglala: gondola tambahan yang berputar
roda = []
for i in range(12):
    o = obj("gd", None)
    for d in (box(0, -.3, 0, .62, .2, .5, M[i % 8], .14), bulir((0, -.45, .12), .12, bohlam[i % 4])): d.parent = o
    roda.append(o)

# penjual balon
balon = []
for bx_, by_ in [(-2.9, 1.2), (3.0, 1.5)]:
    for i in range(11):
        p_ = Vector((bx_ + random.uniform(-.45, .45), by_ + random.uniform(-.2, .2), 2.2 + random.uniform(0, .9)))
        o = bulir(p_, .19, M[i % 8], (1, 1, 1.2))
        tl = batang((bx_, by_, 1.0), p_, .007, krem)
        balon.append((o, p_, i))

# motor parkir, bangku, tempat sampah, kucing, sampah konfeti
def roda_(x, y, z, r):
    o = cincin(r, r*.3, hitam); o.location = (x, y, z); o.rotation_euler.x = math.pi/2
for x, y, c in [(-2.9, .1, 0), (3.1, .4, 6)]:
    roda_(x-.4, y, .23, .18); roda_(x+.4, y, .23, .18)
    box(x, y, .42, .75, .2, .22, M[c], .09); box(x-.12, y, .58, .42, .18, .09, hitam, .04)
    box(x+.38, y, .66, .06, .06, .45, hitam); box(x+.38, y, .9, .05, .4, .05, hitam)
    bulir((x+.47, y, .7), .08, bohlam[0])
for x, y, c in [(-2.6, -1.4, 1), (2.7, -1.0, 3), (-3.9, 5.5, 4), (3.9, 6.0, 0), (2.4, 5.0, 2)]:
    box(x, y, .42, .4, .4, .07, M[c], .03)
    for k in (-.14, .14):
        for l_ in (-.14, .14): box(x+k, y+l_, .2, .05, .05, .4, M[c])
box(2.55, 2.4, .35, .4, .4, .7, M[3], .08); box(2.55, 2.4, .73, .46, .46, .06, hitam, .02)
oren = M[5]
bulir((-2.3, -.9, .17), .17, oren, (1.3, .8, 1)); bulir((-2.1, -.98, .36), .11, oren)
for k in (-.06, .06): segitiga(-2.1+k, -1.03, .53, oren, .04, -.1)
for i in range(320):
    x, y = random.uniform(-5, 5), random.uniform(-6, 12)
    box(x, y, .006, .07, .04, .004, M[i % 8]).rotation_euler.z = random.uniform(0, 3.14)

# pengunjung berjalan
ramai = []
for i in range(16):
    c = CAT[i % 8]
    o = orang("warga%d" % i, c, peci=i % 5 == 1, kerudung=CAT[(i+3) % 8] if i % 3 == 0 else None,
              topi=CAT[(i+5) % 8] if i % 4 == 2 else None, rambut=["6b4226", "2b1a12", "a0622d"][i % 3])
    y = [4.6, 5.8, 6.9, 10.0, 11.2][i % 5]
    s_ = random.uniform(.75, 1.0); o["r"].scale = (s_, s_, s_)
    ramai.append((o, random.uniform(-7, 7), y, random.choice([-1, 1])*random.uniform(.25, .6), i))

def hidup(t, pos_cam):
    for o, x0, y, v, i in ramai:
        x = (x0 + v*t + 7) % 14 - 7
        o["r"].location = (x, y, abs(math.sin(t*6 + i))*.05)
        o["r"].rotation_euler.z = math.atan2(pos_cam.x - x, -(pos_cam.y - y))
        o["keringat"].scale = (0, 0, 0)
        o["bayang"].location = (x, y, .004)
        for k, tg in enumerate(o["tangan"]): tg.rotation_euler.y = math.sin(t*6 + i + k*3.14)*.35
    for i, o in enumerate(gantung): o.rotation_euler.y = math.sin(t*1.8 + i)*.12
    for i, o in enumerate(lampion): o.rotation_euler.y = math.sin(t*2.2 + i*.8)*.16
    for i, o in enumerate(kuda):
        a_ = i/8*6.283 + t*.7
        o.location = (KP.x + 1.75*math.cos(a_), KP.y + 1.75*math.sin(a_), .1 + math.sin(t*3 + i)*.18)
        o.rotation_euler.z = a_ + math.pi/2
    for i, o in enumerate(roda):
        a_ = i/12*6.283 + t*.35
        o.location = (pusat.x + 5*math.cos(a_), pusat.y - .1, pusat.z + 5*math.sin(a_))
    for o, p_, i in balon: o.location = (p_.x, p_.y, p_.z + math.sin(t*2 + i)*.03)
    for o, x, y, fase in uap:
        k = (t*.6 + fase) % 1
        o.location = (x + math.sin(k*5)*.08, y, 1.3 + k*1.0); o.scale = [(.3 + k)*(1 - k)*2.2]*3
    for i, m in enumerate(bohlam):
        m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 7 if (int(t*3) + i) % 3 else 2.5

# ---------- adegan (detik, dari jeda suara) ----------
ADEGAN = [("buka", 0), ("stan", 4.55), ("boneka", 6.6), ("yakin", 11.0), ("lempar1", 13.1),
          ("lempar2", 15.5), ("boros", 18.6), ("rahasia", 22.6), ("miring", 27.0),
          ("menang", 30.0), ("sabun", 32.3)]
STILL = [1.3, 3.5, 5.6, 7.8, 9.9, 12.0, 13.8, 14.7, 16.1, 17.4, 19.6, 21.5, 23.8, 26.0, 28.4, 30.5, 31.6, 33.0, 34.3]

# (mulai, posisi awal, posisi akhir, target awal, target akhir, lensa awal, lensa akhir, miring derajat)
SHOT = [
 (0.0,  (3.5,-11,6),   (.3,-7.2,2.5),  (-1,3,3.8),   (-.2,1.2,2.4), 28,32, 0),   # turun dari atas
 (2.6,  (-3.2,-6,2.1), (-.8,-6.4,2.2), (0,1,2.3),    (0,1,2.3),     34,34, 0),   # memutar stan
 (4.55, (1.4,-5.2,1.5),(.7,-3.3,1.7),  (1,1,1.5),    (.8,1,1.7),    38,44, 0),   # dorong ke penjual
 (6.6,  (-.2,-2.2,.8), (.3,-1.8,1.5),  (1,3,1),      (1,3,2.1),     40,40, 0),   # dongak ke boneka
 (8.8,  (.9,-.8,1.9),  (-.3,-4.4,2.6), (.6,2.6,1.3), (0,2,1.3),     36,30, 0),   # mundur, hadiah terlihat
 (11.0, (-.3,-4.4,.6), (-.75,-3.4,.75),(-.85,-.3,1.15),(-.85,-.3,1.2),38,44,-4),
 (13.1, (2.3,-3.0,2.2),(.6,-4.0,2.0),  (-.3,.4,1.0), (-.2,.6,1.0),  33,35, 0),
 (14.2, (.9,-.5,1.7),  (.6,-.1,1.4),   (.3,1.2,.7),  (.4,1.2,.5),   40,46, 6),
 (15.5, (1.9,-2.6,2.9),  (1.0,-3.5,2.5),(-.3,.5,1.0),(-.1,.7,1.0),  34,34, 0),
 (16.7, (-1,-.3,1.8),  (-.5,.1,1.4),   (-.2,1.2,.6), (-.3,1.2,.5),  40,46,-6),
 (18.6, (-.85,-4.4,2.6),(-.85,-3.6,2.3),(-.85,-.3,1.1),(-.85,-.3,1.1),40,42, 0),  # dari atas, terlihat kecil
 (20.6, (-.55,-2.7,1.3),(-.8,-2.4,1.3),(-.85,-.3,1.2),(-.85,-.3,1.25),40,46, 3),  # wajah dekat
 (22.6, (1,0,1.9),     (-.5,.3,1.65),  (0,1.35,.68), (0,1.35,.68),  46,48, 0),   # memutar gelang
 (25.0, (0,.75,2.6),   (0,1.0,2.1),    (0,1.36,.6),  (0,1.36,.6),   44,50, 0),   # dari atas lurus
 (27.0, (-.8,-.1,1.55),(-.3,.5,1.25),  (0,1.35,.68), (0,1.35,.65),  44,48, 5),
 (30.0, (.3,0,2.0),    (.15,.45,1.5),  (0,1.35,.7),  (0,1.35,.6),   42,50, 0),
 (30.9, (-2.5,-3.8,1.1),(.4,-4.4,1.6), (-.85,-.3,1.3),(-.85,-.3,1.3),38,38, 0),  # memutar saat menang
 (32.3, (-.85,-4.5,1.4),(-.85,-3.8,1.25),(-.85,-.3,1.1),(-.85,-.3,1.1),40,42, 0),
 (33.6, (-.85,-3.4,1.0),(-.85,-3.1,.95),(-.85,-.4,1.1),(-.85,-.4,1.08), 40,43,-3),  # sentakan ke sabun
]
HANTAM = (14.3, 16.7, 30.6)

def kamera(t):
    i = max(k for k, sh in enumerate(SHOT) if sh[0] <= t + 1e-6)
    m, p0, p1, t0, t1, l0, l1, miring = SHOT[i]
    akhir = SHOT[i+1][0] if i+1 < len(SHOT) else FRAMES/30
    u = t - m; k = clamp(u/(akhir - m))
    halus = .5*(k*k*(3 - 2*k)) + .5*ease(k)           # berangkat cepat, mendarat halus
    pos = Vector(p0).lerp(Vector(p1), halus); tgt = Vector(t0).lerp(Vector(t1), halus)
    lens = l0 + (l1 - l0)*halus
    # busur: kamera mengitari objek, arah bergantian
    busur = math.radians(20 if i % 2 else -20) * (halus - .5)
    d = pos - tgt; c, sn = math.cos(busur), math.sin(busur)
    pos = tgt + Vector((d.x*c - d.y*sn, d.x*sn + d.y*c, d.z))
    # tanpa getaran dan sentakan: kamera hanya meluncur halus
    miring = miring * .5
    return pos, tgt, lens, math.radians(miring)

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
        m.scale.z = .12 if kedip else {"kaget": 1.15, "senang": .6, "datar": .7}.get(ekspresi, 1)
    for s, b in zip((-1, 1), o["alis"]):
        b.location.z = {"kaget": 1.42, "datar": 1.34}.get(ekspresi, 1.36)
        b.rotation_euler.y = {"yakin": -s*.3, "sedih": s*.35, "datar": 0, "kaget": 0}.get(ekspresi, -s*.12)
    buka = bicara or ekspresi in ("kaget", "senang")
    o["mulut"].scale = (1, 1, .3 + abs(math.sin(t*14))*.9 if bicara else 1.3) if buka else (0, 0, 0)
    o["senyum"].scale = (0, 0, 0) if buka else (1, 1, -1 if ekspresi == "sedih" else 1)
    for bl in o["belo"]:
        bl.scale = (1, 1, 1) if ekspresi == "kaget" else (0, 0, 0)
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
    lens, fstop, fokus = 35, 5.6, None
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
            gpos = terbang(k, atas, V((sisi*.4, 1.32, .578)), .45)
            grot = (math.sin(k*9)*(1-k)*.9, math.cos(k*7)*(1-k)*.6, 0)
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

    pos, tgt, lens, miring = kamera(t)
    if fokus is None and nama in ("rahasia", "miring"): fokus = HERO
    if nama in ("lempar1", "lempar2") and .35 < u < 1.5:
        ikut = math.sin((u - .35)/1.15*math.pi)
        tgt = tgt.lerp(gpos, .6*ikut); lens *= 1 + .12*ikut
    bicara = nama in ("yakin",) and u < 1.2
    atur(dimas, pos, dx, dy, dz, t, ex, bicara)
    atur(abang, pos, 2.9 if 6.6 <= t < 11 else 1.62, 1.05, .1, t + 1.3, ab_ex, nama == "stan")
    for tng, a_ in zip(dimas["tangan"], angkat):
        tng.rotation_euler.y = a_
    abang["tangan"][0].rotation_euler.y = 1.6 if nama == "stan" else 0
    gelang.location = gpos; gelang.rotation_euler = grot
    for i, s in enumerate(stok):
        s.location = (dx - .52 - i*.015, dy - .09 - i*.015, .80 + i*.03) if i < stok_n else (0, 0, -5)
        s.rotation_euler = (math.pi/2 - .3, i*.2, 0)
    pegang.location = (dx, dy - .16, .56 + dz) if sabun else (0, 0, -5)
    pegang.rotation_euler.z = dimas["r"].rotation_euler.z
    co.location = pos; cam.lens = lens
    hidup(t, pos)
    co.rotation_euler = ((tgt - pos).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), miring)).to_euler()
    cam.dof.focus_distance = ((fokus or tgt) - pos).length
    cam.dof.aperture_fstop = fstop

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co; cam.dof.use_dof = True
# ---------- render ----------
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = a.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = .05
S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.max_bounces = 3
S.cycles.sample_clamp_indirect = 8
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

frames = ([int(s*30) for s in STILL] if a.mode == "stills" else list(range(0, FRAMES, a.step)))[a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f in frames:
    pose(f)
    S.render.filepath = os.path.abspath(f"{a.out}/f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
