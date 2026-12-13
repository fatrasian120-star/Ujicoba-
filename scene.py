"""Ulang Tahun di Bawah Pohon Angker: adegan malam 60 detik (1800 frame). Blender (bpy 4.5) + Cycles CPU.
Gerak dan kamera ada di kamera_plan.py (satu folder dengan file ini)."""
import argparse, math, os, random
import bpy
from mathutils import Vector
import kamera_plan as P

ap = argparse.ArgumentParser()
ap.add_argument("--mode", default="stills", choices=["stills", "video"])
ap.add_argument("--res", type=int, default=720)
ap.add_argument("--samples", type=int, default=24)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--out", default="out")
ap.add_argument("--bulan", type=float, default=2.2, help="kuat cahaya bulan (belakang pohon)")
ap.add_argument("--isi", type=float, default=0.7, help="kuat cahaya pengisi dari sisi kamera")
ap.add_argument("--lampu", type=float, default=1800, help="watt lampu jalan")
ap.add_argument("--langkah", type=int, default=1, help="render tiap n frame (2 = gaya animasi on twos, separuh waktu)")
ap.add_argument("--bounce", type=int, default=4, help="max bounce cahaya (2 lebih cepat)")
ap.add_argument("--kabut", type=float, default=0.006, help="kepadatan kabut, 0 untuk mematikan")
a = ap.parse_args()

random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
FRAMES = P.FRAMES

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

FLATS = []   # (node emission, kuat dasar, hex) agar bisa digelapkan saat lampu padam
def flat(h, kuat=1.0):
    """Warna datar (emission) untuk karakter 2D; kuat > 1 untuk bercahaya."""
    key = "flat_%s_%s" % (h, kuat)
    if key in bpy.data.materials:
        return bpy.data.materials[key]
    m = bpy.data.materials.new(key); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    e = N.new("ShaderNodeEmission"); e.inputs["Color"].default_value = lin(h)
    e.inputs["Strength"].default_value = kuat
    FLATS.append((e, kuat, h))
    L.new(e.outputs[0], N["Material Output"].inputs["Surface"])
    return m

def mat_bayangan():
    m = bpy.data.materials.new("bayangan"); m.use_nodes = True
    N, L = m.node_tree.nodes, m.node_tree.links
    N.remove(N["Principled BSDF"])
    tr = N.new("ShaderNodeBsdfTransparent")
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0, 0, 0, 1)
    mx = N.new("ShaderNodeMixShader"); mx.inputs[0].default_value = .62
    L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], N["Material Output"].inputs["Surface"])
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

def bola(loc, r, m, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=24, ring_count=12)
    o = bpy.context.active_object
    o.scale = scale; o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o

# ---------- tanah dan jalan ----------
def plane(x0, x1, y0, y1, z, m):
    obj("plane", mesh("plane", [(x0,y0,z), (x1,y0,z), (x1,y1,z), (x0,y1,z)], [(0,1,2,3)], m))

plane(-150, 150, -30, 250, -0.03, mat("ladang", "34451f", "5d5a30", 0.25, 0.95, 0.6))
plane(-4.5, -0.25, -30, 250, -0.01, mat("kerikil", "4b453d", "857866", 28, 0.95, 1.0))
plane(-4.1, -0.7, -30, 250, 0.0, mat("aspal", "2b2e34", "43464e", 45, 0.75, 0.7))
putih, kuning = mat("cat_putih", "cfcdc4", rough=0.6), mat("cat_kuning", "d9a312", rough=0.6)
for x, m in [(-3.95, putih), (-0.88, putih), (-2.46, kuning), (-2.32, kuning)]:
    plane(x - 0.035, x + 0.035, -30, 250, 0.004, m)

# ---------- rumput (instansi, hemat memori) ----------
def clump(m):
    v, f = [], []
    for _ in range(38):
        cx, cy = random.gauss(0, .09), random.gauss(0, .09)
        ang, h = random.uniform(0, 6.28), random.uniform(.16, .42)
        dx, dy = math.cos(ang) * .012, math.sin(ang) * .012
        lx, ly = random.uniform(-.13, .13), random.uniform(-.13, .13)
        n = len(v)
        v += [(cx-dx, cy-dy, 0), (cx+dx, cy+dy, 0),
              (cx+lx*.4+dx*.7, cy+ly*.4+dy*.7, h*.65), (cx+lx*.4-dx*.7, cy+ly*.4-dy*.7, h*.65),
              (cx+lx, cy+ly, h)]
        f += [(n, n+1, n+2, n+3), (n+3, n+2, n+4)]
    return mesh("rumput", v, f, m)

rumput = [clump(mat(f"r{i}", c, rough=.65)) for i, c in enumerate(["27471a", "35591f", "4a6e26", "5d6a2c"])]
def sebar(n, x0, x1, y0, y1, s=1.0):
    for _ in range(n):
        o = obj("g", random.choice(rumput), (random.uniform(x0, x1), random.triangular(y0, y1, y0), 0))
        o.rotation_euler.z = random.uniform(0, 6.28)
        o.scale = [s * random.uniform(.7, 1.3)] * 3
sebar(7600, -0.2, 7, -17, 28)
sebar(4200, -25, -4.55, -20, 35)
sebar(1500, 7, 25, 5, 70, 1.6)

# ---------- pohon angker ----------
kulit = mat("kulit", "3a2819", "6e513a", 9, .95, 1.0)
def dahan(p0, p1, r0, r1, sisi=14):
    d = (p1 - p0).normalized()
    u = d.orthogonal().normalized(); w = d.cross(u)
    v, f, seg = [], [], 8
    for k in range(seg + 1):
        t = k / seg
        c = p0.lerp(p1, t) + u * math.sin(t * 3.1) * r0 * .35
        r = r0 + (r1 - r0) * t
        for i in range(sisi):
            g = i / sisi * 6.283
            rr = r * random.uniform(.86, 1.14)
            v.append(c + (u * math.cos(g) + w * math.sin(g)) * rr)
    for k in range(seg):
        for i in range(sisi):
            b = k * sisi
            f.append((b+i, b+(i+1)%sisi, b+sisi+(i+1)%sisi, b+sisi+i))
    obj("dahan", mesh("dahan", v, f, kulit))

def gerombol(m):
    v, f = [], []
    for _ in range(420):
        while True:
            c = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1)))
            if c.length <= 1: break
        c *= .55
        u = Vector((random.gauss(0,1), random.gauss(0,1), random.gauss(0,.5))).normalized()
        w = u.orthogonal().normalized()
        n = len(v)
        v += [c + u*.085, c + w*.045, c - u*.085, c - w*.045]
        f.append((n, n+1, n+2, n+3))
    return mesh("daun", v, f, m)

daun = [gerombol(mat(f"d{i}", c, rough=.55)) for i, c in enumerate(["1d3b2a", "2a5a3a", "3d7a4a"])]
DAUN_POHON = []   # dianimasikan bergoyang saat tertawa
def daunkan(pusat, jari, n, s=1.0, simpan=False):
    for _ in range(n):
        p = Vector(pusat) + Vector((random.gauss(0, jari[0]), random.gauss(0, jari[1]), random.gauss(0, jari[2])))
        o = obj("k", random.choice(daun), p)
        o.rotation_euler = [random.uniform(0, 6.28) for _ in range(3)]
        o.scale = [s * random.uniform(.6, 1.15)] * 3
        if simpan: DAUN_POHON.append((o, tuple(o.rotation_euler), o.location.copy()))

pangkal = Vector((P.POHON[0], P.POHON[1], 0)); cabang = Vector((1.75, 3.7, 2.7))
dahan(pangkal, cabang, .52, .34)
bola(tuple(cabang), .40, kulit, (1, 1, .9))     # simpul penyambung batang dan dahan
for ujung, r in [((-.4, 3.2, 4.6), .2), ((1.3, 4.2, 5.8), .24), ((3.9, 3.4, 5.0), .2), ((2.6, 5.0, 4.4), .16)]:
    dahan(cabang, Vector(ujung), r, .06)
    daunkan(ujung, (.55, .5, .38), 38, simpan=True)
daunkan((1.6, 4.1, 5.5), (1.2, .7, .55), 80, simpan=True)
for i in range(7):   # akar
    g = i / 7 * 6.283
    dahan(pangkal + Vector((0, 0, .45)), pangkal + Vector((math.cos(g)*.95, math.sin(g)*.95, -.05)), .2, .03, 8)
for _ in range(90):  # pepohonan jauh
    x = random.choice([-1, 1]) * random.uniform(6, 60); y = random.uniform(45, 110)
    daunkan((x, y, 1.0), (.8, .8, .4), 5, 2.4)

# ---------- properti ----------
kayu = mat("kayu", "49331f", "7c5d3e", 14, .9, .8)
kawat = mat("kawat", "555555", rough=.4, metal=1)
for i in range(30):
    y = -4 + i * 2.2
    box(3.6, y, .5, .11, .11, 1.0, kayu, .015)
for z in (.45, .8):
    box(3.6, 28, z, .012, 64, .012, kawat)

# papan peringatan: dua tiang sampai tanah, papan lebar, teks bebas dari karakter
px, py = P.PAPAN
box(px - .55, py + .06, .85, .12, .12, 1.7, kayu, .012)
box(px + .55, py + .06, .85, .12, .12, 1.7, kayu, .012)
box(px, py + .0, 1.75, 1.5, .08, .78, mat("papan", "e8b81c", "f5cf4a", 6, .5), .045)
def tulis(isi, loc, size, warna="17120d"):
    c = bpy.data.curves.new("t", "FONT"); c.body = isi; c.size = size
    c.align_x = c.align_y = "CENTER"; c.offset = size * .018
    c.materials.append(mat("tinta", warna, rough=.6))
    o = obj("t", c, loc); o.rotation_euler.x = math.pi / 2
    return o
tulis("AWAS\nPOHON ANGKER", (px, py - .05, 1.75), .17)

# lampu jalan di sisi kiri jalan
logam = mat("tiang", "1c1e22", rough=.5, metal=.6)
box(-4.9, -1.5, 2.15, .13, .13, 4.3, logam, .01)
box(-4.5, -1.5, 4.3, .9, .1, .1, logam, .01)
box(-4.1, -1.5, 4.2, .5, .28, .1, logam, .01)
bola((-4.1, -1.5, 4.1), .1, flat("ffd89a", 12))
lamp = bpy.data.lights.new("lampu", "POINT")
lamp.energy = a.lampu; lamp.color = (1.0, .72, .4); lamp.shadow_soft_size = .15
obj("lampu", lamp, (-4.1, -1.5, 4.0))

# bulan
bulan = bola((-35, 130, 60), 7, flat("fff1c4", 5))

# ---------- karakter 2D utama ----------
INK = "15110f"
root = obj("karakter", None)

def poli(pts, warna, lapis, parent, kuat=1.0):
    v = [(x, -lapis * .0025, z) for x, z in pts]
    return obj("p", mesh("p", v, [tuple(range(len(v)))], flat(warna, kuat)), parent=parent)

def oval(cx, cz, rx, rz, n=40):
    return [(cx + rx*math.cos(i/n*6.283), cz + rz*math.sin(i/n*6.283)) for i in range(n)]

def bulat(cx, cz, rx, rz, warna, lapis, parent=None, garis=.028, kuat=1.0):
    parent = parent or root
    if garis: poli(oval(cx, cz, rx+garis, rz+garis), INK, lapis, parent)
    return poli(oval(cx, cz, rx, rz), warna, lapis + 1, parent, kuat)

def garis(p0, p1, tebal, warna, lapis, parent=None):
    parent = parent or root
    d = Vector((p1[0]-p0[0], p1[1]-p0[1])).normalized(); n = Vector((-d.y, d.x)) * tebal / 2
    poli([(p0[0]+n.x, p0[1]+n.y), (p0[0]-n.x, p0[1]-n.y), (p1[0]-n.x, p1[1]-n.y), (p1[0]+n.x, p1[1]+n.y)], warna, lapis, parent)
    for p in (p0, p1):
        poli(oval(p[0], p[1], tebal/2, tebal/2, 16), warna, lapis, parent)

# bayangan kontak di tanah (bukan anak karakter, mengikuti posisinya)
bay = obj("bayangan", mesh("bay", [(.34*math.cos(i/24*6.283), .13*math.sin(i/24*6.283), .012) for i in range(24)],
                           [tuple(range(24))], mat_bayangan()))
# kaki
for s in (-1, 1):
    garis((s*.09, .55), (s*.13, .05), .055, INK, 1)
    bulat(s*.17, .05, .09, .045, "2b2320", 2)
# badan
poli([(-.25,.48), (.25,.48), (.19,1.02), (-.19,1.02)], INK, 4, root)
poli([(-.22,.51), (.22,.51), (.165,.99), (-.165,.99)], "e4572e", 5, root)
for z in (.64, .76, .88):
    bulat(0, z, .018, .018, "ffe8a3", 6, garis=.006)
poli([(.07,.72), (.19,.72), (.19,.9), (.07,.9)], "b8401f", 6, root)               # kantong
poli([(-.12,1.02), (0,.9), (.12,1.02), (.0,1.07)], "f6efe0", 7, root)              # kerah
# tangan kiri diam
garis((-.17, .94), (-.36, .62), .055, INK, 7)
bulat(-.37, .6, .045, .045, "ffffff", 8)
# tangan kanan bisa melambai
lengan = obj("lengan", None, (.17, -.03, .94), root)
garis((0, 0), (.17, -.33), .055, INK, 9, lengan)
bulat(.19, -.36, .048, .048, "ffffff", 10, lengan)
# kepala, rambut di bawah caping
poli(oval(-.31, 1.5, .075, .12, 16), INK, 11, root)
poli(oval(.31, 1.5, .075, .12, 16), INK, 11, root)
bulat(0, 1.38, .36, .34, "fbfaf6", 12)
bulat(-.22, 1.3, .06, .035, "f4b6a8", 14, garis=0)     # pipi
bulat(.22, 1.3, .06, .035, "f4b6a8", 14, garis=0)
# topi caping
poli([(-.53,1.6), (.53,1.6), (0,1.99)], INK, 20, root)
poli([(-.47,1.625), (.47,1.625), (0,1.945)], "d9a441", 21, root)
for x in (-.25, 0, .25):
    garis((0, 1.92), (x, 1.65), .012, "a87924", 22)
# wajah
mata = []
for s in (-1, 1):
    m = obj("mata", None, (s*.12, 0, 1.42), root); mata.append(m)
    bulat(0, 0, .036, .052, INK, 24, m, 0)
    bulat(.011, .018, .011, .013, "ffffff", 26, m, 0)
alis = []
for s in (-1, 1):
    b = obj("alis", None, (s*.12, 0, 1.52), root); alis.append(b)
    garis((-.06, 0), (.06, 0), .026, INK, 24, b)
mulut = obj("mulut", None, (0, 0, 1.26), root)
bulat(0, 0, .075, .045, "6d1f1f", 24, mulut, .014)
keringat = obj("keringat", None, (.33, 0, 1.5), root)
poli(oval(0, 0, .035, .055, 14), INK, 28, keringat)
poli(oval(0, 0, .024, .043, 14), "8fd8ff", 29, keringat)

# ---------- kuntilanak 2D ----------
KI = "0f0c16"; PUCAT = "dfe8ec"
kroot = obj("kuntilanak", None)
poli(oval(0, .15, .42, .98), KI, 1, kroot)                        # rambut belakang
rgantung = poli(oval(0, 1.4, .34, .62), KI, 2, kroot)             # rambut tambahan saat menggantung terbalik
zig = [(.36 - .72 * i / 8, -.95 if i % 2 == 0 else -.74) for i in range(9)]
gaun = [(-.23, .5), (.23, .5)] + zig
poli([(x * 1.1, z + (.04 if z > 0 else -.04)) for x, z in gaun], KI, 4, kroot)
poli(gaun, "f1f5f7", 5, kroot)
poli(oval(-.21, .3, .075, .42, 16), KI, 10, kroot)               # helai rambut depan
poli(oval(.21, .3, .075, .42, 16), KI, 10, kroot)
bulat(0, .78, .24, .26, PUCAT, 12, kroot, .022)
poli(oval(0, .95, .26, .1, 24), KI, 15, kroot)                    # poni
for s in (-1, 1):
    poli(oval(s*.09, .8, .06, .075, 20), KI, 16, kroot)           # mata cekung
    poli(oval(s*.09, .8, .02, .025, 10), "ffffff", 17, kroot)
kalis = []
for s in (-1, 1):
    b = obj("alisK", None, (s*.09, 0, .9), kroot); kalis.append(b)
    garis((-.05, 0), (.05, 0), .02, KI, 16, b)
kmulut = obj("mulutK", None, (0, 0, .66), kroot)
bulat(0, 0, .065, .035, "5a1020", 16, kmulut, .01)
# lengan pemegang HP (sudut -.35 menggantung, -2.45 dekat telinga)
lhp = obj("lenganHP", None, (.2, 0, .45), kroot)
garis((0, 0), (0, -.46), .05, KI, 8, lhp)
bulat(0, -.48, .05, .05, PUCAT, 9, lhp, .015)
hp = obj("hp", None, (0, 0, -.56), lhp)
poli([(-.075,-.12), (.075,-.12), (.075,.12), (-.075,.12)], KI, 30, hp)
poli([(-.058,-.1), (.058,-.1), (.058,.1), (-.058,.1)], "7fd8ff", 31, hp, 4.0)   # layar bercahaya
# lengan lain untuk melambai
llm = obj("lenganLambai", None, (-.2, 0, .45), kroot)
garis((0, 0), (0, -.46), .05, KI, 8, llm)
bulat(0, -.48, .05, .05, PUCAT, 9, llm, .015)

# cahaya biru HP
bl = bpy.data.lights.new("cahayaHP", "POINT")
bl.energy = 90; bl.color = (.45, .8, 1.0); bl.shadow_soft_size = .05
cahaya_hp = obj("cahayaHP", bl)


# ---------- akar gantung tempat kuntilanak menggantung ----------
vine = box(0, 0, 0, .05, .05, 1.0, kulit)

# ---------- pocong ----------
KAIN = "e9e2cf"; KAIN2 = "c9bd9c"
pocroot = obj("pocong", None)
bulat(0, 1.05, .27, 1.0, KAIN, 4, pocroot, .03)
bulat(0, 2.26, .1, .13, KAIN, 4, pocroot, .025)             # simpul kain di atas kepala
for z in (.3, .95, 1.74):                                    # tali pengikat
    poli([(-.27, z-.035), (.27, z-.035), (.27, z+.035), (-.27, z+.035)], KAIN2, 14, pocroot)
po_mata = []
for s in (-1, 1):
    m = obj("pm", None, (s*.1, 0, 1.52), pocroot); po_mata.append(m)
    bulat(0, 0, .055, .07, KI, 16, m, 0)
    bulat(.01, .015, .018, .02, "ffffff", 18, m, 0)
po_mulut = obj("pmu", None, (0, 0, 1.33), pocroot)
bulat(0, 0, .08, .05, "5a1020", 16, po_mulut, .012)

# ---------- tuyul ----------
TY = "b9d7a3"
tyroot = obj("tuyul", None)
for s in (-1, 1):
    garis((s*.13, .34), (s*.27, .17), .05, INK, 1, tyroot)
    bulat(s*.27, .17, .04, .04, TY, 2, tyroot, .012)
    garis((s*.07, .14), (s*.08, .03), .05, INK, 1, tyroot)
    bulat(s*.1, .03, .06, .03, "2b2320", 2, tyroot, .01)
    poli([(s*.22, .7), (s*.46, .9), (s*.25, .56)], INK, 3, tyroot)       # telinga
    poli([(s*.23, .69), (s*.42, .86), (s*.26, .6)], TY, 4, tyroot)
bulat(0, .3, .15, .18, TY, 5, tyroot, .02)
poli([(-.16, .3), (.16, .3), (.13, .12), (-.13, .12)], "f3ead2", 8, tyroot)    # popok
bulat(0, .68, .27, .26, TY, 10, tyroot, .025)
poli([(-.05, .93), (0, 1.02), (.05, .93)], KI, 14, tyroot)                   # jambul
ty_mata = []
for s in (-1, 1):
    m = obj("tm", None, (s*.1, 0, .7), tyroot); ty_mata.append(m)
    bulat(0, 0, .07, .08, "ffffff", 16, m, .012)
    bulat(.01, 0, .032, .04, INK, 18, m, 0)
ty_mulut = obj("tmu", None, (0, 0, .56), tyroot)
bulat(0, 0, .07, .04, "a33a3a", 16, ty_mulut, .01)

# ---------- properti pesta (tersembunyi sampai lampu menyala) ----------
PESTA = []
def tambah(o): PESTA.append(o); return o
def tabung(p0, p1, r, m, sisi=6):
    p0, p1 = Vector(p0), Vector(p1)
    d = (p1 - p0).normalized(); u = d.orthogonal().normalized(); w2 = d.cross(u)
    v, f = [], []
    for c in (p0, p1):
        for i in range(sisi):
            g2 = i / sisi * 6.283
            v.append(c + (u * math.cos(g2) + w2 * math.sin(g2)) * r)
    for i in range(sisi):
        f.append((i, (i+1) % sisi, sisi + (i+1) % sisi, sisi + i))
    return obj("tb", mesh("tb", v, f, m))
def silinder(loc, r, h, m):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, location=loc, vertices=32)
    o = bpy.context.active_object; o.data.materials.append(m)
    return o

bambu = mat("bambu", "8a7a3c", "b3a35a", 12, .8, .6)
tali = mat("tali", "d8d0c0", rough=.9)
# spanduk di antara dua tiang bambu
tambah(tabung((-4.4, 2.6, 0), (-4.4, 2.6, 3.7), .05, bambu))
tambah(tabung((0.4, 2.6, 0), (0.4, 2.6, 3.7), .05, bambu))
tambah(obj("spanduk", mesh("spanduk", [(-4.35, 2.6, 2.7), (.35, 2.6, 2.7), (.35, 2.6, 3.5), (-4.35, 2.6, 3.5)],
                           [(0, 1, 2, 3)], mat("kainmerah", "c9323f", "e0485a", 6, .7))))
tambah(tulis("SELAMAT ULANG TAHUN", (-2.0, 2.55, 3.1), .36, "fff2cf"))
# meja dan kue
mx_, my_ = P.MEJA
kmeja = mat("meja", "7a4b2a", "9a6a40", 10, .8, .5)
tambah(box(mx_, my_, .8, .9, .9, .06, kmeja, .01))
for dx in (-.4, .4):
    for dy in (-.4, .4):
        tambah(box(mx_ + dx, my_ + dy, .4, .06, .06, .8, kmeja))
tambah(silinder((mx_, my_, .93), .26, .2, mat("kue1", "f4d7e3", rough=.5)))
tambah(silinder((mx_, my_, 1.1), .17, .15, mat("kue2", "fff7ea", rough=.5)))
tambah(box(mx_, my_, 1.255, .025, .025, .16, mat("lilin", "e8334a", rough=.5)))
api = tambah(bola((mx_, my_, 1.37), .03, flat("ffb347", 10), (1, 1, 1.7)))
kl = bpy.data.lights.new("lilin", "POINT"); kl.energy = 30; kl.color = (1, .7, .4); kl.shadow_soft_size = .05
tambah(obj("lilinCahaya", kl, (mx_, my_, 1.5)))
# balon
palet = ["e63946", "ffd23f", "3bb2d0", "7bd88f", "ff8fab", "a78bfa"]
klaster = [((.3, 1.6, 1.8), 4), ((1.4, 1.6, 1.8), 3), ((-4.9, -1.0, 1.1), 5),
           ((mx_ - .45, my_ - .3, .83), 3), ((mx_ + .45, my_ - .3, .83), 3)]
for ci, (anc, n) in enumerate(klaster):
    for i in range(n):
        top = Vector((anc[0] + random.uniform(-.35, .35), anc[1] + random.uniform(-.25, .25), anc[2] + random.uniform(.9, 1.7)))
        tambah(bola(tuple(top), .2, mat("bal%d_%d" % (ci, i), random.choice(palet), rough=.25), (1, 1, 1.2)))
        tambah(tabung(anc, (top.x, top.y, top.z - .25), .006, tali, 4))

# ---------- langit, kabut, cahaya, kamera ----------
w = bpy.data.worlds.new("langit"); S.world = w; w.use_nodes = True
N, L = w.node_tree.nodes, w.node_tree.links
tc = N.new("ShaderNodeTexCoord")
sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
g = N.new("ShaderNodeValToRGB"); e = g.color_ramp.elements
e[0].position, e[0].color = 0.46, lin("22355f")
e[1].position, e[1].color = 0.9, lin("03050c")
L.new(sep.outputs["Z"], g.inputs["Fac"])
vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 140
L.new(tc.outputs["Generated"], vo.inputs["Vector"])
bt = N.new("ShaderNodeValToRGB"); e = bt.color_ramp.elements        # titik bintang kecil di tiap sel
e[0].position, e[0].color = 0.0, (1, 1, 1, 1)
e[1].position, e[1].color = 0.09, (0, 0, 0, 1)
L.new(vo.outputs["Distance"], bt.inputs["Fac"])
sc = N.new("ShaderNodeSeparateColor"); L.new(vo.outputs["Color"], sc.inputs["Color"])
ms = N.new("ShaderNodeValToRGB"); e = ms.color_ramp.elements         # hanya sebagian kecil sel yang berbintang
e[0].position, e[0].color = 0.94, (0, 0, 0, 1)
e[1].position, e[1].color = 0.95, (1, 1, 1, 1)
L.new(sc.outputs["Red"], ms.inputs["Fac"])
bk = N.new("ShaderNodeMix"); bk.data_type = "RGBA"; bk.blend_type = "MULTIPLY"; bk.inputs[0].default_value = 1.0
L.new(bt.outputs["Color"], bk.inputs[6]); L.new(ms.outputs["Color"], bk.inputs[7])
mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "ADD"; mx.inputs[0].default_value = 1.0
L.new(g.outputs["Color"], mx.inputs[6]); L.new(bk.outputs[2], mx.inputs[7])
L.new(mx.outputs[2], N["Background"].inputs["Color"])
BG = N["Background"]
BG.inputs["Strength"].default_value = 0.6
if a.kabut > 0:
    vs = N.new("ShaderNodeVolumeScatter")
    vs.inputs["Density"].default_value = a.kabut
    vs.inputs["Color"].default_value = lin("a9b9d9")
    vs.inputs["Anisotropy"].default_value = .3
    L.new(vs.outputs[0], N["World Output"].inputs["Volume"])

# bulan (kontra dari belakang pohon) dan pengisi lembut dari sisi kamera
b1 = bpy.data.lights.new("cahayaBulan", "SUN")
b1.energy = a.bulan; b1.color = (.62, .72, 1.0); b1.angle = math.radians(2)
obj("cahayaBulan", b1).rotation_euler = Vector((35, -130, -60)).to_track_quat("-Z", "Y").to_euler()
b2 = bpy.data.lights.new("isi", "SUN")
b2.energy = a.isi; b2.color = (.5, .62, .95); b2.angle = math.radians(25)
obj("isi", b2).rotation_euler = Vector((.45, .85, -.5)).to_track_quat("-Z", "Y").to_euler()

cam = bpy.data.cameras.new("kamera"); cam.sensor_fit = "VERTICAL"; cam.sensor_height = 36
co = obj("kamera", cam); S.camera = co
cam.dof.use_dof = True

def hadap(o, loc, cpos, tilt=1.0, lean=0.0):
    """Kartu selalu menghadap kamera (putar z, miring ke atas/bawah sebagian), lean = miring searah lari."""
    dx, dy = cpos.x - loc.x, cpos.y - loc.y
    horiz = math.hypot(dx, dy)
    pitch = math.atan2(cpos.z - loc.z, horiz) * tilt
    o.rotation_euler = (-pitch, lean, math.atan2(dx, -dy))

# ---------- animasi per frame ----------
KECUALI = {"7fd8ff"}    # layar HP selalu menyala
def kumpul(r): return [r] + list(r.children_recursive)
GRUP = {id(r): kumpul(r) for r in (kroot, pocroot, tyroot)}
def tampil(r, ya):
    for o in GRUP[id(r)]:
        o.hide_render = not ya
        o.hide_viewport = not ya

def atur_cahaya(f):
    g = P.gelap(f)
    lp = P.lampu(f)
    for e, base, h in FLATS:
        if h in KECUALI: continue
        e.inputs["Strength"].default_value = base * (lp if h == "ffd89a" else (.2 + .8 * g))
    lamp.energy = a.lampu * lp
    b1.energy = a.bulan * (.15 + .85 * g)
    b2.energy = a.isi * (.15 + .85 * g)
    BG.inputs["Strength"].default_value = .6 * (.2 + .8 * g)

def pose(f):
    s = P.adegan(f)
    t = f / float(P.FPS)
    pos, tgt, lens, fstop, foc = P.kamera(f)
    cpos = Vector(pos)
    co.location = cpos; cam.lens = lens
    co.rotation_euler = (Vector(tgt) - cpos).to_track_quat("-Z", "Y").to_euler()
    cam.dof.focus_distance = max(.5, (Vector(foc) - cpos).length)
    cam.dof.aperture_fstop = fstop
    atur_cahaya(f)

    # --- Bayu ---
    x, y, hop, lean = P.bayu(f)
    gem = P.gemetar(f)
    loc = Vector((x + math.sin(f * 2.3) * gem, y, hop))
    root.location = loc
    root.scale = (1, 1, 1 + math.sin(f * .2) * .012)
    hadap(root, loc, cpos, .6, lean)
    bay.location = (x, y, 0)
    bay.scale = (max(.4, 1 - hop * 2.2) * P.bayangan(f),) * 3

    kedip = f % 73 < 4
    mata_s, alis_z, alis_r, mulut_buka = 1.0, 1.515, -.16, .25
    if s == 1 and t >= 7.6: mata_s, alis_z, alis_r = 1.25, 1.55, 0
    elif s == 2:
        mata_s, alis_z, alis_r = 1.3, 1.56, 0
        if t >= 16.3: mata_s, alis_z, mulut_buka = .6, 1.5, .15       # datar: "Kepalamu kelihatan"
    elif s == 3: mata_s, alis_z, alis_r, mulut_buka = 1.45, 1.58, 0, .5
    elif s == 4: mata_s, alis_z, alis_r, mulut_buka = 1.4, 1.58, 0, .3
    elif s == 5: mata_s, alis_z, alis_r, mulut_buka = 1.35, 1.57, 0, .25
    elif s == 6: mata_s, alis_z, alis_r, mulut_buka = 1.3, 1.57, .2, .45
    elif s == 7:
        mata_s, alis_z, alis_r, mulut_buka = 1.15, 1.55, .2, .3
        if t >= 46.9: mata_s, alis_z, alis_r, mulut_buka = 1.5, 1.6, 0, .5
    elif s == 8: mata_s, alis_z, alis_r, mulut_buka = .8, 1.54, .25, .2
    elif s == 9: mata_s, alis_z, alis_r, mulut_buka = .6, 1.5, 0, .12
    for m in mata:
        m.scale.z = .12 if kedip else mata_s
    for sgn, b in zip((-1, 1), alis):
        b.location.z = alis_z
        b.rotation_euler.y = sgn * alis_r
    mulut.scale.z = (.35 + abs(math.sin(f * .75))) if P.bicara(f, "bayu") else mulut_buka
    if 22.5 <= t < 26.5:
        lengan.rotation_euler.y = -2.4 + .2 * math.sin(f * .9)       # tangan terangkat saat menjerit
    elif f >= 1720:
        lengan.rotation_euler.y = math.sin(f * .3) * .5               # ayun lengan saat jalan
    else:
        lengan.rotation_euler.y = 0
    aktif = 7.6 <= t < 37.7 or 43.0 <= t < 56.2
    keringat.scale = (1, 1, 1) if aktif else (0, 0, 0)
    keringat.location.z = 1.55 - ((f * .03) % 1) * .4

    # --- kuntilanak ---
    k = P.kunti(f)
    tampil(kroot, k is not None)
    gantung = bool(k and k["mode"] == "gantung")
    rgantung.hide_render = not gantung
    vine.hide_render = True
    cahaya_hp.hide_render = k is None
    if k:
        kp = Vector(k["pos"])
        kroot.location = kp
        if gantung:
            hadap(kroot, kp, cpos, -1.0, math.pi + k["sway"])      # terbalik: tilt dibalik agar tetap menghadap kamera
        else:
            hadap(kroot, kp, cpos, 1.0, math.sin(f * .12) * .04)
        lhp.rotation_euler.y = k["hp"]
        llm.rotation_euler.y = k["lambai"]
        for b in kalis:
            b.location.z = .9
        kmulut.scale.z = (.4 + abs(math.sin(f * .8))) if k["bicara"] else .3
        cahaya_hp.location = kp + Vector((0, -.3, 0))
        bl.energy = 220 if k["glow"] else 70
        if gantung:
            zbawah = kp.z + .95                      # ujung gaun (di atas, karena terbalik)
            if zbawah < P.VINE_ATAS[2]:
                vine.hide_render = False
                vine.location = (P.VINE_ATAS[0], P.VINE_ATAS[1], (P.VINE_ATAS[2] + zbawah) / 2)
                vine.scale = (1, 1, P.VINE_ATAS[2] - zbawah)

    # --- pocong ---
    p = P.pocong(f)
    tampil(pocroot, p is not None)
    if p:
        pl = Vector(p["pos"])
        pocroot.location = pl
        pocroot.scale = (P.SKALA_POCONG,) * 3
        hadap(pocroot, pl, cpos, .5)
        po_mulut.scale.z = (.4 + abs(math.sin(f * .8))) if P.bicara(f, "pocong") or P.bicara(f, "semua") else .25

    # --- tuyul ---
    ty = P.tuyul(f)
    tampil(tyroot, ty is not None)
    if ty:
        tl = Vector(ty["pos"])
        tyroot.location = tl
        hadap(tyroot, tl, cpos, .8)
        ty_mulut.scale.z = (.4 + abs(math.sin(f * .9))) if P.bicara(f, "tuyul") or P.bicara(f, "semua") else .3

    # --- pesta ---
    on = P.pesta(f)
    for o in PESTA:
        o.hide_render = not on
    if on:
        api.scale.z = 1.7 * (1 + .25 * math.sin(f * 1.7) * P.api(f))
        kl.energy = 30 * (1 + .15 * math.sin(f * 1.3) * P.api(f))

    # --- daun bergoyang saat kuntilanak turun ---
    amp = .14 * P.smooth((f - 530) / 15.0) * (1 - P.smooth((f - 800) / 20.0))
    for o, r0, l0 in DAUN_POHON:
        ph = l0.x * 3 + l0.z * 2
        o.rotation_euler = (r0[0] + amp * math.sin(f * .55 + ph), r0[1], r0[2] + amp * math.cos(f * .5 + ph))

# ---------- render ----------
S.render.engine = "CYCLES"
S.cycles.device = "CPU"
S.cycles.samples = a.samples
S.cycles.use_adaptive_sampling = True
S.cycles.adaptive_threshold = .03
S.cycles.use_denoising = True
S.cycles.denoiser = "OPENIMAGEDENOISE"
S.cycles.max_bounces = a.bounce
S.cycles.volume_bounces = 1
S.render.use_persistent_data = True
S.render.resolution_x, S.render.resolution_y = a.res, a.res * 16 // 9
S.render.image_settings.file_format = "PNG"
S.view_settings.view_transform = "Standard"

frames = P.STILLS if a.mode == "stills" else list(range(0, FRAMES, a.langkah))[a.shard::a.shards]
os.makedirs(a.out, exist_ok=True)
for f in frames:
    pose(f)
    S.render.filepath = os.path.abspath(f"{a.out}/f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("SELESAI frame", f, flush=True)
