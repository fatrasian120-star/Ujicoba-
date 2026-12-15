"""PR yang Ketinggalan (56 dtk, 9:16), kamera kontinu. Blender (bpy 4.5) + Cycles CPU."""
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
    m.diffuse_color = lin(c2 or c1)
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
    m.diffuse_color = lin(h)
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

# ========== DUNIA: kelas, pintu, halaman, gerbang ==========
CAT = ["e63946", "ffb703", "3a86ff", "2ec27e", "9b5de5", "ff7b00", "00bbf9", "f15bb5"]
M = [mat("w" + c, c, rough=.6) for c in CAT]
def W(c): return mat("c" + c, c, rough=.7)
kayu, kayu_t, putih, hitam, krem = W("b8793f"), W("8a5528"), W("f4f1ea"), W("1c1a22"), W("f6e3b4")
hijau_p, biru_l, abu, daun1, daun2 = W("1f5c46"), W("9fd0ee"), W("9aa0a8"), W("3f9b3a"), W("63bd45")

def datar(x0, x1, y0, y1, z, m):
    return obj("d", mesh("d", [(x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z)], [(0,1,2,3)], m))
def sg(pts, m):
    return obj("s", mesh("s", pts, [tuple(range(len(pts)))], m))
def grup(nama, loc, buat):
    g_ = obj(nama, None, loc); lama = set(S.collection.objects)
    buat()
    for o in set(S.collection.objects) - lama:
        if o.parent is None and o is not g_: o.parent = g_
    return g_

# ---------- kelas ----------
for i in range(10):                                    # lantai kotak-kotak
    for j in range(12):
        datar(-5+i, -4+i, -7+j, -6+j, 0, W("d9b98a") if (i+j) % 2 else W("cfa972"))
box(0, 5.1, 1.9, 10.2, .2, 3.8, W("f3d98b"))
box(0, 4.98, .55, 10.1, .06, 1.1, W("e07a3f"))
box(-5.1, -1, 1.9, .2, 12.2, 3.8, W("f3d98b"))
box(-4.98, -1, .55, .06, 12, 1.1, W("e07a3f"))
box(5.1, 3.2, 1.9, .2, 3.8, 3.8, W("f3d98b"))          # dinding kanan hanya sebagian: jalan kamera
for y in (-3.6, -.6, 2.4):                             # jendela dan tirai
    box(-4.96, y, 2.15, .06, 1.9, 1.5, biru_l); box(-4.92, y, 2.15, .05, .08, 1.5, putih)
    box(-4.92, y, 2.15, .05, 1.9, .08, putih)
    for k in (-1, 1): box(-4.86, y + k*1.05, 2.15, .08, .3, 1.7, M[3], .05)
    bola((-4.9, y-.4, 2.5), .22, putih, (.1, 1.6, .7))
# plafon, balok, dan lampu neon (tidak menghalangi cahaya matahari)
plafon = mat("plafon", "f6f1e4", emit=.18)
def atap(x, y, z, sx, sy, sz, m):
    o = box(x, y, z, sx, sy, sz, m); o.visible_shadow = False
    return o
atap(0, -1, 3.92, 10.4, 12.4, .1, plafon)
for y in (-4.6, -1.6, 1.4, 4.4):
    atap(0, y, 3.82, 10.2, .14, .1, kayu)
neon = mat("neon", "fffbe8", emit=2.5)
for x in (-2.8, 0, 2.8):
    for y in (-3.1, -.1, 2.9):
        atap(x, y, 3.83, 1.3, .3, .06, abu); atap(x, y, 3.79, 1.2, .2, .03, neon)

# papan tulis
box(.3, 4.93, 2.05, 4.3, .08, 1.75, kayu_t, .02); box(.3, 4.87, 2.05, 4.05, .05, 1.55, hijau_p)
tulis("MATEMATIKA", (.3, 4.82, 2.55), .3, "f4f1ea", 0)
tulis("Kumpulkan PR hari ini!", (.3, 4.82, 2.1), .21, "ffe066", 0)
tulis("7 x 8 = ?     12 : 4 = ?", (.3, 4.82, 1.7), .17, "bfe8ff", 0)
for i in range(6): box(-1.2 + i*.16, 4.82, 1.24, .1, .05, .03, M[i])
# poster, jam, kalender, rak buku, bola dunia
for i, (x, t_) in enumerate([(-4.3, "A B C"), (-3.3, "1 2 3"), (-2.45, "PANCA\nSILA"), (4.3, "JADWAL")]):
    box(x, 4.95, 2.2 + (i % 2)*.15, .8, .05, 1.0, M[(i*2+1) % 8], .02); box(x, 4.91, 2.2 + (i % 2)*.15, .66, .03, .84, putih)
    tulis(t_, (x, 4.88, 2.3 + (i % 2)*.15), .16, "1c1a22", 0)
    for k in range(3): box(x, 4.89, 1.95 + (i % 2)*.15 + k*.08, .5, .02, .025, M[(i+k) % 8])
for z in (.35, .85, 1.35):
    box(3.9, 4.7, z, 1.7, .45, .05, kayu)
    x = 3.12
    while x < 4.65:
        lb, tg = random.uniform(.07, .12), random.uniform(.26, .4)
        box(x, 4.66, z + tg/2 + .02, lb, .3, tg, random.choice(M), .008); x += lb + .012
bola((3.55, 4.6, 1.62), .2, M[2]); bola((3.5, 4.45, 1.66), .09, daun2, (1, .5, 1))
for k in range(26):                                    # bendera gantung
    x = -4.9 + k*.39; z = 3.45 - math.sin(k/25*math.pi)*.3
    sg([(x-.14, 4.8, z), (x+.14, 4.8, z), (x, 4.8, z-.26)], M[k % 8])
kipas = []
for x in (-2.2, 2.4):
    box(x, 2.6, 3.55, .08, .08, .7, abu)
    kipas.append(grup("kipas", (x, 2.6, 3.15), lambda: [box(0, 0, 0, 1.5, .18, .04, M[2], .02), box(0, 0, 0, .18, 1.5, .04, M[2], .02), bola((0, 0, 0), .14, abu)]))

# meja murid
def meja(x, y, isi=True):
    box(x, y, .62, 1.0, .6, .08, kayu, .02); box(x, y - .27, .45, .9, .03, .22, kayu_t)
    for i in (-.44, .44):
        for j in (-.24, .24): box(x+i, y+j, .3, .06, .06, .6, abu)
    if isi:
        box(x - .25, y, .675, .26, .2, .03, random.choice(M)); box(x + .25, y - .05, .67, .22, .03, .025, M[1])
        box(x + .3, y + .12, .72, .09, .09, .12, random.choice(M), .02)
    box(x + .52, y + .1, .38, .14, .3, .36, random.choice(M), .05)
DIMAS, BU, RIO, IBU = Vector((.55, 0, 0)), Vector((-1.35, 1.25, 0)), Vector((1.85, .25, 0)), Vector((13, 2.0, 0))
meja(.55, -.55, False); meja(1.85, -.4); meja(-4.0, -2.2); meja(3.8, -2.4)
for y in (1.7, 3.2):
    for x in (-.1, 1.35, 2.8, 4.1): meja(x, y)
meja(-3.9, 1.0)
# meja guru
box(-3.0, 2.3, .4, 1.4, .7, .8, kayu_t, .03); box(-3.0, 2.3, .83, 1.5, .8, .06, kayu, .02)
for i in range(5): box(-3.4, 2.3, .89 + i*.04, .4 - i*.02, .3, .035, M[(i*3) % 8])
bola((-2.65, 2.2, .97), .12, M[0]); box(-2.65, 2.2, 1.11, .02, .02, .08, kayu_t)
box(-2.95, 2.45, .97, .14, .14, .2, M[6], .03)
for k in range(3): box(-2.99 + k*.05, 2.45, 1.13, .02, .02, .2, M[k])
# tanaman, sapu, tempat sampah, sampah kertas
for x, y in [(-4.6, 4.5), (4.6, 1.6), (-4.6, -5.0)]:
    box(x, y, .22, .4, .4, .44, M[5], .08)
    for i in range(9): bola((x + random.uniform(-.2, .2), y + random.uniform(-.15, .15), .55 + random.uniform(0, .35)), .16, daun1 if i % 2 else daun2, n=10)
box(2.2, 4.8, .7, .05, .05, 1.3, kayu); box(2.2, 4.8, .12, .35, .1, .24, M[1], .02)
box(-4.6, 3.6, .25, .36, .36, .5, M[2], .08)
for i in range(70):
    box(random.uniform(-4.6, 4.6), random.uniform(-5, 4.4), .006, .08, .05, .006, putih if i % 2 else M[i % 8])

# murid
dasar = dict(baju="f4f1ea")
def murid(nama, x, y, i):
    o = orang(nama, "f4f1ea", kerudung="f4f1ea" if i % 3 == 0 else None,
              topi="e63946" if i % 4 == 2 else None, rambut=["6b4226", "2b1a12", "8a4b1f"][i % 3])
    return o, x, y, i
kelas = [murid("m%d" % i, x, y, i) for i, (x, y) in enumerate(
    [(-.1, 2.1), (1.35, 2.1), (2.8, 2.1), (4.1, 2.1), (-.1, 3.6), (2.8, 3.6), (4.1, 3.6), (-3.9, 1.4)])]

def dasi(o, c="e63946"):
    r = o["r"]
    poli([(-.03, .9), (.03, .9), (.045, .7), (0, .64), (-.045, .7)], c, 15, r)
def rok(o, c, motif=None):
    r = o["r"]
    bentuk([(-.2, .56), (.2, .56), (.34, .14), (-.34, .14)], c, 9, r)
    if motif:
        for x, z in [(-.2, .22), (0, .27), (.2, .2), (-.1, .42), (.12, .4), (-.12, .7), (.1, .62), (0, .5), (.14, .82), (-.16, .85)]:
            bulat(x, z, .028, .028, motif, 14, r, 0); bulat(x, z, .01, .01, "fbfaf6", 16, r, 0)

dimas = orang("dimas", "f4f1ea", topi="e63946", rambut="2b1a12"); dasi(dimas)
rio = orang("rio", "f4f1ea", rambut="8a4b1f"); dasi(rio)
bu = orang("bu", "6a3d9a", kerudung="2a9d8f"); rok(bu, "3d2b56")
for s in (-1, 1):                                      # kacamata
    q = oval(s*.135, 1.255, .095, .085, 20)
    for a_, b_ in zip(q, q[1:] + q[:1]): garis(a_, b_, .016, "8a5528", 29, bu["r"])
garis((-.04, 1.27), (.04, 1.27), .016, "8a5528", 29, bu["r"])
ibu = orang("ibu", "f15bb5", rambut="2b1a12"); rok(ibu, "f15bb5", "ffb703")
bentuk(lembut([(-.44, 1.46), (-.4, 1.75), (-.18, 1.9), (.18, 1.9), (.4, 1.75), (.44, 1.46), (.2, 1.52), (-.2, 1.52)], 2), "3a86ff", 31, ibu["r"])
garis((-.4, 1.46), (-.2, .94), .028, INK, 33, ibu["r"]); garis((.4, 1.46), (.2, .94), .028, INK, 33, ibu["r"])
bentuk([(-.06, 1.6), (.06, 1.6), (.06, 1.86), (-.06, 1.86)], "f4f1ea", 34, ibu["r"], .012)

# ---------- barang cerita ----------
tas = grup("tas", (.3, -.62, .66), lambda: [box(0, 0, .17, .42, .24, .34, M[2], .08), box(0, -.13, .12, .28, .04, .16, M[6], .03), box(0, 0, .36, .2, .04, .06, hitam, .02)])
botol = grup("botol", (0, 0, -5), lambda: [box(0, 0, 0, .12, .12, .3, M[6], .05), box(0, 0, .18, .07, .07, .06, M[0], .02)])
bekal = grup("bekal", (0, 0, -5), lambda: [box(0, 0, 0, .3, .2, .14, M[1], .05), box(0, -.11, 0, .12, .02, .08, M[0])])
kaus = grup("kaus", (0, 0, -5), lambda: [box(0, 0, .06, .1, .05, .24, putih, .04), box(.07, 0, -.07, .2, .05, .11, putih, .04), box(0, -.03, .15, .11, .02, .03, M[0]), box(0, -.03, .1, .11, .02, .02, M[2])])
def buku_buat():
    box(0, 0, 0, .28, .05, .34, M[0], .012); box(0, -.03, .06, .2, .01, .08, putih)
    tulis("PR", (0, -.038, .06), .065, "1c1a22", 0)
buku_ibu = grup("bukuibu", (0, 0, -5), buku_buat)
buku_bu = grup("bukubu", (0, 0, -5), buku_buat)
hp = grup("hp", (0, 0, -5), lambda: [box(0, 0, 0, .12, .05, .22, hitam, .03), box(0, -.03, 0, .09, .01, .16, biru_l)])

def gelembung(isi, lebar, tinggi, latar):
    def buat():
        bola((0, .03, 0), .5, W("1c1a22"), (lebar*1.04, .1, tinggi*1.07))
        bola((0, -.03, 0), .5, latar, (lebar, .1, tinggi))
        for k, (x, z, r) in enumerate([(-.2, -tinggi*.56, .09), (-.3, -tinggi*.72, .055)]): bola((x, 0, z), r, latar)
        isi()
    return grup("gelembung", (0, 0, -5), buat)
def isi_malam():
    bola((.3, -.12, .2), .1, W("fff1c9"))
    for x, z in [(-.35, .22), (-.15, .3), (.08, .27), (.42, -.02)]: bola((x, -.11, z), .022, putih, n=8)
    tulis("23.00", (-.18, -.14, .06), .2, "ffe066", 0)
    box(.05, -.11, -.2, .7, .04, .05, kayu); box(-.05, -.12, -.14, .24, .03, .06, putih)
    box(.28, -.12, -.1, .03, .03, .16, abu); bola((.28, -.12, .0), .08, M[1], (1, .5, .6))
malam = gelembung(isi_malam, 1.25, .85, W("243a73"))
lapor = gelembung(lambda: tulis("Bu, anterin\nbuku PR-ku!", (0, -.12, 0), .14, "1c1a22", 0), 1.2, .6, putih)
tanya = gelembung(lambda: tulis("?!", (0, -.12, 0), .34, "e63946", 0), .55, .5, putih)
teriak = gelembung(lambda: tulis("DIMAS!\nINI BUKUNYA,\nSAYANG!", (0, -.12, 0), .155, "e63946", 0), 1.35, .8, W("ffe066"))

# jam menempel di dinding belakang
JX, JZ = 3.3, 2.5
bola((JX, 4.96, JZ), .46, hitam, (1, .14, 1)); bola((JX, 4.91, JZ), .41, putih, (1, .12, 1))
for k in range(12):
    a_ = k/12*6.283; box(JX + .32*math.sin(a_), 4.85, JZ + .32*math.cos(a_), .03, .02, .03, hitam)
jarum_p = grup("jp", (JX, 4.83, JZ), lambda: box(0, 0, .14, .035, .02, .28, M[0]))
jarum_j = grup("jj", (JX, 4.82, JZ), lambda: box(0, 0, .09, .05, .02, .18, hitam))

# ---------- halaman dan gerbang ----------
datar(5.0, 26, -14, 9, -.005, W("b9b2a6"))
datar(-30, 40, -30, 40, -.02, W("7fae55"))
for i in range(5): box(8.0 + i*.55, -1.5, .004, .45, .45, .006, putih)
box(12, 8.6, 2.2, 13, .6, 4.4, W("f6e3b4")); box(12, 8.25, 4.55, 13.6, .5, .4, W("c0392b"), .05)
box(12, 8.2, 2.25, 13.2, .25, .14, W("c0392b"))
tulis("SD HARAPAN JAYA", (12, 8.0, 4.55), .32, "f4f1ea", 0)
jendela = []
for z in (1.35, 3.25):
    for i in range(8):
        x = 6.5 + i*1.57
        box(x, 8.27, z, 1.05, .06, 1.1, kayu_t); box(x, 8.22, z, .92, .05, .97, W("35507a"))
        o = orang("j%d%d" % (i, int(z)), "f4f1ea", kerudung="f4f1ea" if i % 3 == 1 else None, rambut=["6b4226", "2b1a12"][i % 2])
        jendela.append((o, x, z - 1.28, i))
# gerbang
for x in (11.4, 14.6):
    box(x, 2.9, 1.25, .5, .5, 2.5, W("c0392b"), .06); bola((x, 2.9, 2.68), .22, W("ffb703"))
box(13, 2.9, 2.95, 3.9, .18, .5, W("1f5c46"), .06)
tulis("GERBANG SEKOLAH", (13, 2.78, 2.95), .24, "ffe066", 0)
for sisi in (-1, 1):
    for i in range(12):
        x = 13 + sisi*(1.95 + i*.36)
        box(x, 2.9, .7, .07, .07, 1.4, hitam); bola((x, 2.9, 1.45), .065, W("ffb703"), n=8)
    box(13 + sisi*3.93, 2.9, 1.0, 4.0, .05, .07, hitam)
# motor ibu
def roda(x, y): o = cincin(.19, .06, hitam); o.location = (x, y, .24); o.rotation_euler.x = math.pi/2
roda(13.75, 2.15); roda(14.55, 2.15)
box(14.15, 2.15, .45, .75, .24, .24, M[0], .09); box(14.02, 2.15, .61, .42, .2, .1, hitam, .04)
box(14.5, 2.15, .7, .07, .07, .48, hitam); box(14.5, 2.15, .95, .06, .42, .05, hitam); bola((14.6, 2.15, .76), .09, W("fff1c9"))
# pohon, semak, bunga, bangku, sepeda, bola, tiang bendera
for x, y, s_ in [(7.0, 5.5, 1.0), (18.5, 4.0, 1.2), (21, 8, 1.3), (-9, 9, 1.4), (6.4, -9, .9), (19, -6, 1.1)]:
    box(x, y, 1.0*s_, .3*s_, .3*s_, 2.0*s_, kayu_t, .08)
    for i in range(16): bola((x + random.uniform(-.9, .9)*s_, y + random.uniform(-.6, .6)*s_, (2.3 + random.uniform(-.35, .7))*s_), .5*s_, daun1 if i % 2 else daun2, n=12)
for i in range(70):
    x = 6 + i*.2; y = 7.6 + random.uniform(-.15, .15)
    bola((x, y, .18), .2, daun1 if i % 2 else daun2, n=8); bola((x, y - .18, .28), .06, M[i % 8], n=8)
for x, y in [(8.2, 3.6), (17.0, 1.0)]:
    box(x, y, .42, 1.3, .4, .08, kayu, .02); box(x, y + .2, .75, 1.3, .06, .3, kayu, .02)
    for k in (-.55, .55): box(x + k, y, .2, .08, .35, .4, abu)
box(9.6, 5.2, 1.9, .09, .09, 3.8, abu); bola((9.6, 5.2, 3.85), .1, W("ffb703"))
bendera = [box(9.85 + i*.3, 5.2, 3.5, .31, .03, .55, M[0]) for i in range(4)]
bendera_p = [box(9.85 + i*.3, 5.2, 3.1, .31, .03, .25, putih) for i in range(4)]
bola_m = bola((9.5, .5, .2), .2, M[5])
awan = [grup("awan", (x, 20, z), lambda: [bola((k*.9, 0, (k % 2)*.35), .8, putih, (1.3, .6, .8), 12) for k in range(4)]) for x, z in [(-8, 9), (6, 11), (18, 10), (28, 8)]]
burung = [grup("burung", (0, 0, -5), lambda: [sg([(0, 0, 0), (-.28, 0, .14), (-.1, 0, -.02)], hitam), sg([(0, 0, 0), (.28, 0, .14), (.1, 0, -.02)], hitam)]) for _ in range(5)]
pesawat = grup("pesawat", (0, 0, -5), lambda: [sg([(.25, 0, 0), (-.2, 0, .09), (-.12, 0, 0)], putih), sg([(.25, 0, 0), (-.2, -.1, -.07), (-.12, 0, 0)], krem)])

# ---------- langit dan cahaya ----------
w_ = bpy.data.worlds.new("siang"); S.world = w_; w_.use_nodes = True
bg = w_.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = lin("a9d8f5"); bg.inputs["Strength"].default_value = .85
sun = bpy.data.lights.new("matahari", "SUN"); sun.energy = 2.4; sun.color = (1.0, .92, .8); sun.angle = math.radians(3)
obj("matahari", sun).rotation_euler = (math.radians(48), 0, math.radians(-28))
for x, y, e_ in [(-2, 0, 45), (2.5, 2.5, 40)]:
    lampu((x, y, 3.0), "fff0d0", e_, .8)

# ========== KAMERA KONTINU ==========
# (detik, posisi, target, lensa). Satu jalur tanpa potongan.
JALUR = [
 (0.0, (-1.5,-8.6,3.1), (0,2,1.6), 30),      (3.2, (-1.7,-4.8,2.1), (-1.1,1.4,1.3), 36),
 (5.4, (-1.6,-3.2,1.65), (-1.3,1.25,1.25), 40),
 (6.6, (.3,-3.5,1.5), (.55,0,1.15), 40),     (8.0, (.8,-3.2,1.5), (.55,0,1.25), 40),
 (9.0, (.7,-4.3,1.8), (.6,0,1.7), 37),       (11.0, (.2,-4.1,1.8), (.6,0,1.7), 37),
 (12.2, (1.0,-4.2,2.8), (.45,-.5,.95), 40),  (16.0, (-.1,-3.9,2.9), (.45,-.5,1.0), 40),
 (17.2, (.8,-3.2,1.6), (.6,0,1.35), 41),     (19.0, (1.0,-3.0,1.55), (.6,0,1.35), 42),
 (20.0, (1.5,-4.5,1.75), (-.4,.6,1.15), 35), (22.1, (1.3,-4.4,1.75), (-.4,.6,1.15), 35),
 (23.3, (.3,-2.3,1.5), (-1.35,1.25,1.25), 42), (27.6, (-.7,-1.2,1.35), (-1.35,1.25,1.28), 50),
 (29.8, (.3,-6.2,3.2), (.4,1.5,1.0), 32),
 (31.4, (2.2,-4.5,1.65), (1.2,.1,1.2), 37),  (33.4, (1.8,-4.3,1.6), (1.2,.1,1.2), 38),
 (34.6, (-.1,-3.2,1.6), (.65,0,1.4), 39),    (37.4, (.7,-3.3,1.65), (.75,.1,1.45), 39),
 (38.2, (1.3,-2.2,2.9), (2.4,3.0,2.0), 42),
 (39.0, (3.0,.2,2.5), (3.3,4.9,2.45), 46),    (39.8, (3.2,.6,2.5), (3.3,4.9,2.45), 48),
 (41.2, (11.4,-5.4,2.1), (13,2,1.3), 34),    (42.8, (12.3,-3.6,1.5), (13,2,1.15), 40),
 (44.8, (12.7,-2.4,1.5), (13,2,1.35), 42),   (45.6, (13.0,-2.0,1.5), (13,2,1.55), 40),
 (47.4, (13.3,-2.2,1.55), (13,2,1.55), 40),
 (48.9, (11.0,-11.0,5.6), (11.8,6,2.0), 30), (49.5, (10.0,-10.2,5.0), (10.8,5,2.0), 30),
 (50.4, (5.6,-7.6,2.7), (3.5,1,1.4), 35),
 (51.2, (-.5,-3.3,1.65), (-1.3,1.2,1.2), 40),(52.6, (-.8,-2.5,1.5), (-1.3,1.2,1.25), 43),
 (53.8, (.1,-4.4,1.65), (-.35,.6,1.15), 35), (54.8, (.3,-3.6,1.55), (.1,.3,1.2), 37),
 (56.2, (.55,-2.5,1.4), (.55,0,1.25), 40),
]
def mentah(t):
    if t <= JALUR[0][0]: a_ = b_ = JALUR[0]; k = 0
    elif t >= JALUR[-1][0]: a_ = b_ = JALUR[-1]; k = 0
    else:
        i = max(j for j, q in enumerate(JALUR) if q[0] <= t)
        a_, b_ = JALUR[i], JALUR[i+1]; k = (t - a_[0])/(b_[0] - a_[0])
    return [x + (y - x)*k for x, y in zip((*a_[1], *a_[2], a_[3]), (*b_[1], *b_[2], b_[3]))]
BOBOT = [math.exp(-.5*(i/4.0)**2) for i in range(-10, 11)]
def kamera(t):
    """Rata-rata berbobot di sekitar waktu t: gerak selalu halus, tanpa hentakan."""
    jml = [0]*7
    for i, b_ in zip(range(-10, 11), BOBOT):
        for k, v in enumerate(mentah(t + i*.07)): jml[k] += v*b_
    v = [x/sum(BOBOT) for x in jml]
    return Vector(v[0:3]), Vector(v[3:6]), v[6]

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co; cam.dof.use_dof = True

def clamp(x): return max(0.0, min(1.0, x))
def ease(x): x = clamp(x); return x*x*(3 - 2*x)
def muncul(t, a_, b_):
    """0..1..0 untuk benda yang muncul antara detik a_ dan b_."""
    return ease((t - a_)/.35) * (1 - ease((t - b_)/.35))

def atur(o, pos, p, t, ekspresi="biasa", bicara=False, tangan=(0, 0), s_=1.0):
    r = o["r"]; r.location = (p[0], p[1], p[2])
    r.rotation_euler.z = math.atan2(pos.x - p[0], -(pos.y - p[1]))
    r.scale = (s_, s_, s_*(1 + math.sin(t*3 + p[0])*.008))
    o["bayang"].location = (p[0], p[1] + .02, .004)
    kedip = ((t + p[0]) % 3.1) < .12
    for m in o["mata"]:
        m.scale.z = .12 if kedip else {"kaget": 1.15, "senang": .6, "datar": .7}.get(ekspresi, 1)
    for k, b_ in zip((-1, 1), o["alis"]):
        b_.location.z = {"kaget": 1.42, "datar": 1.34}.get(ekspresi, 1.36)
        b_.rotation_euler.y = {"yakin": -k*.3, "sedih": k*.35, "datar": 0, "kaget": 0}.get(ekspresi, -k*.12)
    buka = bicara or ekspresi == "kaget"
    o["mulut"].scale = (1, 1, .3 + abs(math.sin(t*13))*.9 if bicara else 1.3) if buka else (0, 0, 0)
    o["senyum"].scale = (0, 0, 0) if buka else (1, 1, -1 if ekspresi == "sedih" else 1)
    for bl in o["belo"]: bl.scale = (1, 1, 1) if ekspresi == "kaget" else (0, 0, 0)
    o["keringat"].scale = (1, 1, 1) if ekspresi == "sedih" else (0, 0, 0)
    for tg, a_ in zip(o["tangan"], tangan): tg.rotation_euler.y = a_

def taruh(g_, p, s_=1.0, pos=None):
    g_.location = p if s_ > .001 else (0, 0, -5); g_.scale = (s_, s_, s_)
    if pos is not None: g_.rotation_euler.z = math.atan2(pos.x - p[0], -(pos.y - p[1]))

def pose(f):
    global CAM
    t = f/30
    pos, tgt, lens = kamera(t); CAM = (pos, tgt, lens)
    # ----- Dimas -----
    ex, bic, tg = "biasa", False, (0, 0)
    if 5.9 <= t < 11.2: ex = "senang"
    if 12.0 <= t < 16.2: tg = (-.5, .5)
    if 16.3 <= t < 19.2: ex = "kaget" if t > 17.7 else "sedih"
    if 19.2 <= t < 22.3: ex, bic, tg = "sedih", True, (0, -1.0 - math.sin(t*5)*.15)
    if 22.3 <= t < 33.6: ex = "sedih"
    if 33.6 <= t < 38.0: ex, bic, tg = ("kaget" if t < 35 else "sedih"), t > 34.6, (0, -2.2 if t > 34.4 else 0)
    if 45.1 <= t < 53: ex = "sedih"
    if t >= 54.6: ex, tg = "kaget", (2.2, -2.2)
    atur(dimas, pos, DIMAS, t, ex, bic, tg)
    atur(rio, pos, RIO, t + 1, "senang" if t > 30.6 and t < 34 else "datar", False,
         (0, -2.4) if 31.2 < t < 33.6 else (0, 0), .97)
    if 31.2 < t < 33.6: rio["r"].location.z = abs(math.sin(t*12))*.035      # menahan tawa
    # ----- Bu Ratna -----
    ex, bic, tg = "datar", False, (0, 0)
    if 3.6 <= t < 5.5: ex, bic, tg = "biasa", True, (0, -1.9)
    if 25.0 <= t < 29.3: ex, bic = "yakin", True
    if 50.0 <= t < 56.2:
        tg = (-.6, .6)
        ex = "senang" if t < 54 else "yakin"
        bic = t > 53.0
    atur(bu, pos, BU, t + 2, ex, bic, tg, 1.08)
    taruh(buku_bu, (BU.x, BU.y - .3, .72 + math.sin(t*2)*.01), 1.0 if t > 48 else 0, pos)
    # ----- Ibu -----
    ex, bic, tg = "senang", False, (0, 0)
    if t >= 45.0 and t < 47.6: ex, bic, tg = "kaget", True, (2.1, -2.3)
    else: tg = (0, -1.3)
    lompat = abs(math.sin((t - 45)*9))*.07 if 45 <= t < 47.4 else 0
    atur(ibu, pos, (IBU.x, IBU.y, lompat), t + 3, ex, bic, tg, 1.1)
    punya = 40 < t < 48
    taruh(buku_ibu, (IBU.x + .52, IBU.y - .25, 1.05 + (.75 if 45 <= t < 47.6 else 0) + lompat), 1.0 if punya else 0, pos)
    # ----- murid menoleh -----
    for o, x, y, i in kelas:
        noleh = ease((t - 29.5 - i*.07)/.3)*(1 - ease((t - 33.6)/.4))
        ex = "kaget" if noleh > .5 else ("senang" if i % 2 else "biasa")
        atur(o, pos, (x, y, noleh*.14 + abs(math.sin(t*1.6 + i))*.015), t + i*.7, ex, False,
             (0, -2.6) if 3.8 < t < 6 and i % 3 else (0, 0), .9)
    for o, x, z, i in jendela:
        k = ease((t - 47.6 - i*.05)/.3)
        atur(o, pos, (x, 8.12, z + k*.28), t + i, "kaget" if 47.6 < t < 49.6 else "biasa", False, (2.3, -2.3) if i % 3 == 0 else (0, 0), .55*k)
        o["bayang"].location = (0, 0, -5)
    # ----- barang -----
    buka = ease((t - 11.5)/.4)
    tas.location = (.3, -.62, .66) if t < 41 else (1.2, -.6, .02)
    tas.rotation_euler.y = math.sin(t*16)*.1*muncul(t, 11.5, 12.6)
    for g_, mulai, akhir in [(botol, 12.6, (-.02, -.66, .83)), (bekal, 13.7, (.92, -.68, .74)), (kaus, 14.8, (.66, -.72, .78))]:
        k = clamp((t - mulai)/.75)
        p = Vector((.3, -.62, .95)).lerp(Vector(akhir), ease(k)); p.z += math.sin(k*math.pi)*.35
        taruh(g_, (p.x, p.y, p.z), 1.0 if t >= mulai and t < 30 else 0)
        g_.rotation_euler.y = (1 - k)*6.28
    taruh(tanya, (.88, -.3, 2.02 + math.sin(t*4)*.02), muncul(t, 17.8, 19.0), pos)
    taruh(malam, (.55, -.05, 2.42 + math.sin(t*2)*.025), muncul(t, 8.1, 10.9), pos)
    taruh(hp, (DIMAS.x + .36, DIMAS.y - .2, 1.22), 1.0 if 34.4 < t < 38 else 0, pos)
    taruh(lapor, (.75, -.1, 2.3 + math.sin(t*3)*.02), muncul(t, 35.0, 37.5), pos)
    taruh(teriak, (12.75, 1.5, 2.55 + math.sin(t*14)*.02), muncul(t, 45.1, 47.3), pos)
    # jam berputar cepat saat "dua puluh menit kemudian"
    j = ease((t - 38.0)/2.3)
    jarum_p.rotation_euler.y = j*math.tau*4 + t*.1; jarum_j.rotation_euler.y = 2.0 + j*2.1
    # ----- kehidupan latar -----
    for k_ in kipas: k_.rotation_euler.z = t*5
    for i, (a_, b_) in enumerate(zip(bendera, bendera_p)):
        g_ = math.sin(t*5 - i*1.1)*.06*(i + 1)/2
        a_.location.y = 5.2 + g_; b_.location.y = 5.2 + g_
    for i, a_ in enumerate(awan): a_.location.x = [-8, 6, 18, 28][i] + t*.12
    for i, b_ in enumerate(burung):
        taruh(b_, (6 + ((t*1.3 + i*1.7) % 18), 7 - i*.3, 5.3 + math.sin(t*2 + i)*.25 + i*.22))
        b_.scale.z = .4 + abs(math.sin(t*8 + i))
    bola_m.location = (8.8 + (t*.7) % 2.6, .5, .2 + abs(math.sin(t*4))*.35)
    k = clamp((t - 29.8)/3.4)
    taruh(pesawat, (3.8 - k*7.5, .9 + k, 2.3 - k*.7 + math.sin(k*9)*.15), 1.0 if 0 < k < 1 else 0)
    co.location = pos; cam.lens = lens
    co.rotation_euler = ((tgt - pos).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), 0)).to_euler()
    cam.dof.focus_distance = (tgt - pos).length
    cam.dof.aperture_fstop = 4.0

ADEGAN = []
STILL = [1.0, 4.5, 7.2, 10.0, 14.0, 15.8, 18.3, 21.0, 26.5, 30.6, 32.5, 36.0, 39.6, 43.0, 46.0, 48.8, 52.0, 55.8]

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
