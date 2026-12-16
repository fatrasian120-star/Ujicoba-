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
    o = obj("t", c, loc); o.rotation_euler.x = math.pi/2; o.visible_shadow = False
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

# ========== BAHAN, TEKSTUR RINGAN, CAHAYA ==========
EKSPOSUR = -.2          # naikkan jika hasil render terlalu gelap, turunkan jika silau
MATAHARI_E, ISI_E = 3.4, 1.0
ARAH = Vector((.72, .38, -.58)).normalized()          # arah sinar matahari sore (masuk lewat jendela kiri)

CAT = ["e63946", "ffb703", "3a86ff", "2ec27e", "9b5de5", "ff7b00", "00bbf9", "f15bb5"]
M = [mat("w" + c, c, rough=.55) for c in CAT]
def W(c): return mat("c" + c, c, rough=.7)

def mat_tex(name, c1, c2, jenis="noise", skala=4.0, rough=.7, awal=.35):
    """Warna dasar + tekstur prosedural halus (tanpa gambar). Jika node gagal, tetap memakai warna polos."""
    m = mat(name, c1, rough=rough); m.diffuse_color = lin(c1)
    try:
        N, L = m.node_tree.nodes, m.node_tree.links
        p = N["Principled BSDF"]; tc = N.new("ShaderNodeTexCoord")
        rp = N.new("ShaderNodeValToRGB"); e = rp.color_ramp.elements
        e[0].position, e[0].color = awal, lin(c1); e[1].position, e[1].color = awal + .3, lin(c2)
        if jenis == "noise":
            t = N.new("ShaderNodeTexNoise"); t.inputs["Scale"].default_value = skala; t.inputs["Detail"].default_value = 6
            L.new(tc.outputs["Object"], t.inputs["Vector"]); L.new(t.outputs["Fac"], rp.inputs["Fac"])
        elif jenis == "serat":
            t = N.new("ShaderNodeTexWave"); t.wave_type = "BANDS"; t.bands_direction = "Y"
            t.inputs["Scale"].default_value = skala; t.inputs["Distortion"].default_value = 5; t.inputs["Detail"].default_value = 3
            L.new(tc.outputs["Object"], t.inputs["Vector"]); L.new(t.outputs["Fac"], rp.inputs["Fac"])
        elif jenis == "kotor":                       # gelap di bawah, bersih di atas
            sp = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sp.inputs[0])
            e[0].position, e[1].position = .0, .4; L.new(sp.outputs["Z"], rp.inputs["Fac"])
        elif jenis == "bata":
            t = N.new("ShaderNodeTexBrick"); t.inputs["Color1"].default_value = lin(c1); t.inputs["Color2"].default_value = lin(c2)
            t.inputs["Mortar"].default_value = lin("efe3d0"); t.inputs["Scale"].default_value = skala
            L.new(tc.outputs["Object"], t.inputs["Vector"]); L.new(t.outputs["Color"], p.inputs["Base Color"])
            return m
        L.new(rp.outputs["Color"], p.inputs["Base Color"])
    except Exception as ex:
        print("tekstur dilewati:", name, ex)
    return m

def mat_kabut(name, warna, kuat, alfa):
    """Sinar atau debu: memancarkan cahaya, hampir transparan."""
    m = bpy.data.materials.new(name); m.use_nodes = True; m.diffuse_color = lin(warna)
    try:
        N, L = m.node_tree.nodes, m.node_tree.links
        N.remove(N["Principled BSDF"])
        em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = lin(warna); em.inputs["Strength"].default_value = kuat
        tr = N.new("ShaderNodeBsdfTransparent"); mx = N.new("ShaderNodeMixShader"); mx.inputs["Fac"].default_value = alfa
        L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2]); L.new(mx.outputs[0], N["Material Output"].inputs["Surface"])
    except Exception as ex:
        print("kabut dilewati:", name, ex)
    return m

kayu = mat_tex("kayu", "b8793f", "a56a34", "serat", 16, .5)
kayu_t = mat_tex("kayu_t", "8a5528", "744520", "serat", 12, .55)
putih, hitam, krem = W("f4f1ea"), W("1c1a22"), W("f6e3b4")
hijau_p = mat_tex("papan", "1f5c46", "2d7059", "noise", 7, .9, .4)
biru_l, abu, daun1, daun2 = W("9fd0ee"), W("9aa0a8"), W("3f9b3a"), W("63bd45")
tembok = mat_tex("tembok", "e0b865", "f6dc95", "kotor", 1, .9)
tembok_o = mat_tex("tembok_o", "d9692f", "e57f3f", "noise", 5, .8)
ubin = [mat_tex("ubin%d" % i, c1, c2, "noise", 9, .32) for i, (c1, c2) in enumerate(
        [("d9b98a", "e6cda3"), ("cfa972", "dcbb88"), ("dcc095", "e8d3ad"), ("c9a36c", "d6b681")])]
plafon = mat_tex("plafon", "f3eee0", "e4dcc8", "noise", 3, .9)
rumput_t = mat_tex("rumput_t", "6faa3e", "8bc24d", "noise", 2.2, .95)
aspal = mat_tex("aspal", "6e6f78", "7e7f89", "noise", 30, .85)
paving = mat_tex("paving", "b9b2a6", "cfc7b8", "noise", 10, .8)
fasad = mat_tex("fasad", "efd9a6", "f7e8c0", "kotor", 1, .9)
neon = mat("neon", "fffbe8", emit=3.0)
sinar_m = mat_kabut("sinar", "ffd08a", 1.0, .07)
debu_m = mat_kabut("debu", "fff2cf", 5.0, 1.0)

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
_cache = {}
def bulir(loc, r, m, sc=(1, 1, 1)):
    k = (r, m.name)
    if k not in _cache: o = bola(loc, r, m, sc, 12); _cache[k] = o.data; return o
    o = obj("b", _cache[k], loc); o.scale = sc
    return o
def tanpa_bayang(o): o.visible_shadow = False; return o

# ========== KELAS ==========
for i in range(10):
    for j in range(12):
        datar(-5+i, -4+i, -7+j, -6+j, 0, ubin[(i*3 + j*5 + (i*j) % 3) % 4])
box(0, 5.1, 1.9, 10.2, .2, 3.8, tembok)
box(0, 4.98, .55, 10.1, .06, 1.1, tembok_o)
# dinding kiri berlubang untuk jendela
JY = (-3.6, -.6, 2.4)
box(-5.1, -1, .7, .2, 12.2, 1.4, tembok); box(-5.1, -1, 3.35, .2, 12.2, .9, tembok)
for a_, b_ in [(-7, -4.55), (-2.65, -1.55), (.35, 1.45), (3.35, 5.1)]:
    box(-5.1, (a_+b_)/2, 2.15, .2, b_-a_, 1.5, tembok)
box(-4.98, -1, .55, .06, 12, 1.1, tembok_o)
for y in JY:
    for z in (1.4, 2.9): box(-5.0, y, z, .08, 2.1, .09, putih)
    for k in (-1, 0, 1): box(-5.0, y + k*.95, 2.15, .08, .09, 1.5, putih)
    box(-4.93, y, 1.4, .3, 2.2, .06, putih)
    for k in (-1, 1): box(-4.84, y + k*1.12, 2.15, .1, .3, 1.7, M[3 if y > -1 else 2], .05)
    bola((-4.9, y-.4, 2.5), .22, putih, (.1, 1.6, .7))
box(5.1, 3.2, 1.9, .2, 3.8, 3.8, tembok)
for z in (.4, 1.4): box(4.99, 1.3, z + .5, .06, .1, 1.0, tembok_o)
# plafon: balok, neon, kipas
def atap(x, y, z, sx, sy, sz, m): return box(x, y, z, sx, sy, sz, m)
atap(0, -1, 3.92, 10.4, 12.4, .1, plafon)
for y in (-4.6, -1.6, 1.4, 4.4): atap(0, y, 3.82, 10.2, .14, .1, kayu_t)
for x in (-2.8, 0, 2.8):
    for y in (-3.1, -.1, 2.9):
        atap(x, y, 3.83, 1.3, .3, .06, abu); tanpa_bayang(atap(x, y, 3.79, 1.2, .2, .03, neon))
kipas = []
for x in (-2.2, 2.4):
    box(x, 2.6, 3.55, .08, .08, .7, abu)
    kipas.append(grup("kipas", (x, 2.6, 3.15), lambda: [box(0, 0, 0, 1.5, .18, .04, M[2], .02), box(0, 0, 0, .18, 1.5, .04, M[2], .02), bola((0, 0, 0), .14, abu)]))
for k in range(26):
    x = -4.9 + k*.39; z = 3.45 - math.sin(k/25*math.pi)*.3
    sg([(x-.14, 4.8, z), (x+.14, 4.8, z), (x, 4.8, z-.26)], M[k % 8])
# hiasan gantung: bintang kertas dan rantai
gantungan = []
for i, (x, y) in enumerate([(-3.6, -1.5), (-1.2, -4.0), (1.5, -2.0), (3.6, -4.2), (-3.2, 2.8), (4.2, 2.2), (0, -5.5)]):
    def _b(i=i):
        box(0, 0, .3, .012, .012, .6, krem); bola((0, 0, -.02), .16, M[i % 8], (1, .25, 1), 10); bola((0, 0, -.02), .09, M[(i+3) % 8], (1, .3, 1), 10)
    gantungan.append(grup("gantung", (x, y, 3.78), _b))
# papan tulis
box(.3, 4.93, 2.05, 4.3, .08, 1.75, kayu_t, .02); box(.3, 4.87, 2.05, 4.05, .05, 1.55, hijau_p)
tulis("MATEMATIKA", (.3, 4.82, 2.55), .3, "f4f1ea", 0)
tulis("Kumpulkan PR hari ini!", (.3, 4.82, 2.1), .21, "ffe066", 0)
tulis("7 x 8 = ?     12 : 4 = ?", (.3, 4.82, 1.7), .17, "bfe8ff", 0)
for i in range(6): box(-1.2 + i*.16, 4.82, 1.24, .1, .05, .03, M[i])
bola((1.9, 4.8, 1.3), .09, putih, (1.6, .5, .6), 10)
# lambang, foto, poster, kalender, peta
box(-.3, 4.95, 3.3, .5, .05, .6, W("c9a227"), .02); tulis("PANCASILA", (-.3, 4.9, 3.3), .075, "7a1512", 0)
for x in (-.95, .35): box(x, 4.95, 3.3, .4, .05, .5, kayu_t, .02); bola((x, 4.9, 3.3), .15, W("e6b89c"), (1, .2, 1), 10)
poster = [(-4.3, "A B C"), (-3.3, "1 2 3"), (-2.45, "PANCA\nSILA"), (4.3, "JADWAL")]
for i, (x, t_) in enumerate(poster):
    z0 = 2.2 + (i % 2)*.15
    box(x, 4.95, z0, .8, .05, 1.0, M[(i*2+1) % 8], .02); box(x, 4.91, z0, .66, .03, .84, putih)
    tulis(t_, (x, 4.88, z0 + .1), .16, "1c1a22", 0)
    for k in range(3): box(x, 4.89, z0 - .25 + k*.08, .5, .02, .025, M[(i+k) % 8])
box(-3.4, 4.95, 1.55, .9, .05, .6, W("3a86ff")); box(-3.4, 4.9, 1.55, .8, .03, .5, W("8fd3a8"))
for k in range(5): bola((-3.4 + random.uniform(-.3, .3), 4.86, 1.55 + random.uniform(-.17, .17)), .07, M[k], (1.4, .2, 1), 8)
tulis("PETA", (-3.4, 4.84, 1.9), .09, "1c1a22", 0)
box(-4.97, 3.3, 2.2, .04, .8, .6, putih); tulis("PIKET", (-4.93, 3.3, 2.28), .1, "1c1a22", 0).rotation_euler.z = math.pi/2
# papan buletin dinding kiri penuh karya
box(-4.97, 0.5, 2.1, .06, 2.2, 1.3, W("c8955a")); 
for i in range(14):
    box(-4.93, -.45 + (i % 7)*.32, 1.7 + (i // 7)*.55, .03, .24, .3, M[i % 8]); 
    bola((-4.9, -.45 + (i % 7)*.32, 1.84 + (i // 7)*.55), .02, W("e63946"), n=6)
# lemari, rak buku, bola dunia
for z in (.35, .85, 1.35):
    box(3.9, 4.7, z, 1.7, .45, .05, kayu)
    x = 3.12
    while x < 4.65:
        lb, tg = random.uniform(.07, .12), random.uniform(.26, .4)
        box(x, 4.66, z + tg/2 + .02, lb, .3, tg, random.choice(M), .008); x += lb + .012
bola((3.55, 4.6, 1.62), .2, M[2]); bola((3.5, 4.45, 1.66), .09, daun2, (1, .5, 1))
box(-4.6, 4.6, .8, .6, .6, 1.6, kayu_t, .02)                  # lemari kecil kiri belakang
for z in (.35, .8, 1.25):
    box(-4.6, 4.28, z, .5, .02, .38, kayu); 
    for k in range(3): box(-4.7 + k*.14, 4.35, z - .04, .1, .1, .22, M[(k+int(z*3)) % 8], .02)
jam_x, jam_z = 3.3, 2.5

# ----- meja, kursi, isi meja -----
def meja(x, y, lebar=1.0, isi=True):
    box(x, y, .62, lebar, .6, .08, kayu, .02); box(x, y - .27, .45, lebar - .1, .03, .22, kayu_t)
    for i in (-lebar/2 + .06, lebar/2 - .06):
        for j in (-.24, .24): box(x+i, y+j, .3, .06, .06, .6, abu)
    if isi:
        for k in range(int(lebar + .5)):
            xx = x - lebar/2 + .3 + k*.95
            box(xx, y, .675, .26, .2, .03, random.choice(M)); box(xx + .3, y - .05, .67, .22, .03, .025, M[1])
            box(xx + .3, y + .12, .72, .09, .09, .12, random.choice(M), .02)
            box(xx - .08, y + .16, .66, .22, .035, .035, W("ffd84d"), .01); bola((xx + .1, y - .1, .66), .035, W("f08080"), (1.5, 1, .5), 8)
    box(x + lebar/2 + .02, y + .1, .38, .14, .3, .36, random.choice(M), .05)
    box(x, y + .48, .26, .45, .4, .04, kayu_t, .01); box(x, y + .68, .5, .45, .04, .44, kayu_t, .01)   # kursi
    for i in (-.18, .18):
        for j in (.3, .66): box(x + i, y + j, .13, .04, .04, .26, abu)
DIMAS, BU, RIO, IBU = Vector((.55, 0, 0)), Vector((-1.35, 1.25, 0)), Vector((1.55, 0, 0)), Vector((13, 2.0, 0))
meja(1.02, -.55, 2.1, False)                                           # meja Dimas dan Rio (sebangku)
for x in (-4.0, -2.6): meja(x, -3.6); meja(x, -5.6)
for x in (3.6, 4.4): meja(x, -3.7)
meja(-3.9, -1.2); meja(3.8, -2.3)
for y in (1.7, 3.2):
    for x in (-.1, 1.35, 2.8, 4.1): meja(x, y)
meja(-3.9, 1.0)
# meja guru
box(-3.0, 2.3, .4, 1.4, .7, .8, kayu_t, .03); box(-3.0, 2.3, .83, 1.5, .8, .06, kayu, .02)
for i in range(5): box(-3.4, 2.3, .89 + i*.04, .4 - i*.02, .3, .035, M[(i*3) % 8])
bola((-2.65, 2.2, .97), .12, M[0]); box(-2.65, 2.2, 1.11, .02, .02, .08, kayu_t)
box(-2.95, 2.45, .97, .14, .14, .2, M[6], .03)
for k in range(3): box(-2.99 + k*.05, 2.45, 1.13, .02, .02, .2, M[k])
box(-2.3, 2.1, .95, .3, .22, .08, W("3a86ff"), .02)
# tanaman, sapu, tempat sampah, sampah kertas, tas di lantai
for x, y in [(-4.6, 4.5), (4.6, 1.6), (-4.6, -5.0), (4.6, -6.0), (-2.0, 4.6)]:
    box(x, y, .22, .4, .4, .44, M[5], .08)
    for i in range(9): bulir((x + random.uniform(-.2, .2), y + random.uniform(-.15, .15), .55 + random.uniform(0, .35)), .16, daun1 if i % 2 else daun2)
box(2.2, 4.8, .7, .05, .05, 1.3, kayu); box(2.2, 4.8, .12, .35, .1, .24, M[1], .02)
box(-4.6, 3.6, .25, .36, .36, .5, M[2], .08)
for i in range(110):
    box(random.uniform(-4.6, 4.6), random.uniform(-6.5, 4.4), .006, .08, .05, .006, putih if i % 2 else M[i % 8])
for x, y in [(-1.8, -2.3), (3.0, -1.2), (-3.2, .2), (2.6, 3.9), (-.8, 4.2)]:
    box(x, y, .17, .3, .2, .34, random.choice(M), .07); box(x, y - .11, .15, .2, .03, .16, W("ffd84d"), .02)
for x, y in [(-1.2, -1.4), (-.7, -1.3), (2.9, -2.0), (4.3, .8)]:
    box(x, y, .05, .16, .09, .1, random.choice(M), .03); box(x + .2, y + .04, .05, .16, .09, .1, random.choice(M), .03)   # sepatu
bola((-4.5, -6.3, .17), .17, M[5]); bola((-4.0, -6.4, .12), .12, putih)

# ----- murid -----
def murid(nama, x, y, i):
    o = orang(nama, "f4f1ea", kerudung="f4f1ea" if i % 3 == 0 else None,
              topi="e63946" if i % 4 == 2 else None, rambut=["6b4226", "2b1a12", "8a4b1f"][i % 3])
    return o, x, y, i
POSISI_KELAS = [(-.1, 2.1), (1.35, 2.1), (2.8, 2.1), (4.1, 2.1), (-.1, 3.6), (2.8, 3.6), (4.1, 3.6), (-3.9, 1.4),
                (-4.0, -3.6), (-2.6, -3.6), (-4.0, -5.6), (-2.6, -5.6), (3.6, -3.7), (4.4, -3.7), (-3.9, -1.2), (3.8, -2.3), (1.35, 3.6)]
kelas = [murid("m%d" % i, x, y, i) for i, (x, y) in enumerate(POSISI_KELAS)]

def dasi(o, c="e63946"):
    r = o["r"]; poli([(-.03, .9), (.03, .9), (.045, .7), (0, .64), (-.045, .7)], c, 15, r)
def rok(o, c, motif=None):
    r = o["r"]; bentuk([(-.2, .56), (.2, .56), (.34, .14), (-.34, .14)], c, 9, r)
    if motif:
        for x, z in [(-.2, .22), (0, .27), (.2, .2), (-.1, .42), (.12, .4), (-.12, .7), (.1, .62), (0, .5), (.14, .82), (-.16, .85)]:
            bulat(x, z, .028, .028, motif, 14, r, 0); bulat(x, z, .01, .01, "fbfaf6", 16, r, 0)
def kilau(o, x, z):
    k = obj("kilau", None, (x, 0, z), o["r"])
    poli(oval(0, 0, .03, .03, 10), "ffffff", 44, k)
    poli([(-.012, 0), (0, .09), (.012, 0), (0, -.09)], "ffffff", 44, k); poli([(0, .012), (.09, 0), (0, -.012), (-.09, 0)], "ffffff", 44, k)
    k.scale = (0, 0, 0); return k

dimas = orang("dimas", "f4f1ea", topi="e63946", rambut="2b1a12"); dasi(dimas); kilau_d = kilau(dimas, .09, 1.1)
rio = orang("rio", "f4f1ea", rambut="8a4b1f"); dasi(rio)
bu = orang("bu", "6a3d9a", kerudung="2a9d8f"); rok(bu, "3d2b56")
for s in (-1, 1):
    q = oval(s*.135, 1.255, .095, .085, 20)
    for a_, b_ in zip(q, q[1:] + q[:1]): garis(a_, b_, .016, "8a5528", 29, bu["r"])
garis((-.04, 1.27), (.04, 1.27), .016, "8a5528", 29, bu["r"]); kilau_b = kilau(bu, -.14, 1.27)
ibu = orang("ibu", "f15bb5", rambut="2b1a12"); rok(ibu, "f15bb5", "ffb703")
bentuk(lembut([(-.44, 1.46), (-.4, 1.75), (-.18, 1.9), (.18, 1.9), (.4, 1.75), (.44, 1.46), (.2, 1.52), (-.2, 1.52)], 2), "3a86ff", 31, ibu["r"])
garis((-.4, 1.46), (-.2, .94), .028, INK, 33, ibu["r"]); garis((.4, 1.46), (.2, .94), .028, INK, 33, ibu["r"])
bentuk([(-.06, 1.6), (.06, 1.6), (.06, 1.86), (-.06, 1.86)], "f4f1ea", 34, ibu["r"], .012)

# ----- barang cerita -----
tas = grup("tas", (.3, -.62, .66), lambda: [box(0, 0, .17, .42, .24, .34, M[2], .08), box(0, -.13, .12, .28, .04, .16, M[6], .03), box(0, 0, .36, .2, .04, .06, hitam, .02)])
botol = grup("botol", (0, 0, -5), lambda: [box(0, 0, 0, .12, .12, .3, M[6], .05), box(0, 0, .18, .07, .07, .06, M[0], .02)])
bekal = grup("bekal", (0, 0, -5), lambda: [box(0, 0, 0, .3, .2, .14, M[1], .05), box(0, -.11, 0, .12, .02, .08, M[0])])
kaus = grup("kaus", (0, 0, -5), lambda: [box(0, 0, .06, .1, .05, .24, putih, .04), box(.07, 0, -.07, .2, .05, .11, putih, .04), box(0, -.03, .15, .11, .02, .03, M[0]), box(0, -.03, .1, .11, .02, .02, M[2])])
def buku_buat():
    box(0, 0, 0, .28, .05, .34, M[0], .012); box(0, -.03, .06, .2, .01, .08, putih)
    tulis("PR", (0, -.038, .06), .065, "1c1a22", 0)
buku_ibu = grup("bukuibu", (0, 0, -5), buku_buat)
buku_bu = grup("bukubu", (0, 0, -5), buku_buat)
def buka_buat():
    box(-.18, 0, 0, .34, .04, .42, M[0], .012); box(.18, 0, 0, .34, .04, .42, M[0], .012)
    box(-.17, -.03, 0, .3, .015, .38, putih); box(.17, -.03, 0, .3, .015, .38, putih)
    for k in range(4): box(-.17, -.04, .12 - k*.07, .22, .005, .012, W("8aa0c0"))
    tulis("PR MINGGU\nDEPAN", (.17, -.05, .03), .06, "e63946", 0)
buku_buka = grup("bukubuka", (0, 0, -5), buka_buat)
hp = grup("hp", (0, 0, -5), lambda: [box(0, 0, 0, .12, .05, .22, hitam, .03), box(0, -.03, 0, .09, .01, .16, biru_l)])
buku_terbang = [grup("bt%d" % i, (0, 0, -5), lambda i=i: [box(0, 0, 0, .26, .05, .32, M[i % 8], .012), box(0, -.03, .04, .18, .01, .08, putih)]) for i in range(8)]

def gelembung(isi, lebar, tinggi, latar, tepi="1c1a22"):
    def buat():
        bola((0, .03, 0), .5, W(tepi), (lebar*1.04, .1, tinggi*1.07))
        bola((0, -.03, 0), .5, latar, (lebar, .1, tinggi))
        for x, z, r in [(-.2, -tinggi*.56, .09), (-.3, -tinggi*.72, .055)]: bola((x, 0, z), r, latar)
        isi()
    g_ = grup("gelembung", (0, 0, -5), buat)
    for o in S.collection.objects:
        if o.parent is g_: o.visible_shadow = False
    return g_

def mini(o, loc, skala, mata=1.0, mulut=False):
    r = o["r"]; r.location = loc; r.scale = (skala, skala, skala)
    o["bayang"].scale = (0, 0, 0)
    for m_ in o["mata"]: m_.scale.z = mata
    o["mulut"].scale = (1, 1, .8) if mulut else (0, 0, 0)
    o["senyum"].scale = (0, 0, 0) if mulut else (1, 1, 1)
    o["keringat"].scale = (0, 0, 0)
    for bl in o["belo"]: bl.scale = (0, 0, 0)

def isi_malam():
    md = orang("mini_dimas", "f4f1ea", topi=None, rambut="2b1a12"); dasi(md); mini(md, (.12, -.12, -.5), .27, .45)
    bola((.58, -.1, .2), .1, W("fff1c9"), n=12)
    for x, z in [(-.58, .3), (-.3, .36), (.2, .32), (.62, -.05), (-.45, .05)]: bola((x, -.1, z), .02, putih, n=6)
    tulis("23.00", (-.38, -.12, .24), .17, "ffe066", 0)
    tulis("Zzz", (.45, -.12, -.02), .11, "bfe8ff", 0)
    box(0, -.1, -.5, 1.0, .02, .05, W("c8955a")); box(0, -.09, -.46, .5, .02, .05, kayu_t)          # meja belajar
    box(-.3, -.13, -.4, .02, .02, .22, abu); sg([(-.4, -.14, -.28), (-.2, -.14, -.28), (-.26, -.14, -.19), (-.34, -.14, -.19)], W("ffcf3a"))
    box(-.3, -.14, -.37, .16, .01, .12, W("ffe9a0")).rotation_euler.x = 0
    box(.0, -.14, -.46, .26, .015, .03, putih); box(.34, -.15, -.45, .1, .01, .02, M[1])
malam = gelembung(isi_malam, 1.7, 1.1, W("243a73"))
lapor = gelembung(lambda: tulis("Bu, anterin\nbuku PR-ku!", (0, -.12, 0), .14, "1c1a22", 0), 1.2, .6, putih)
tanya = gelembung(lambda: tulis("?!", (0, -.12, 0), .34, "e63946", 0), .55, .5, putih)
atau = gelembung(lambda: tulis("Atau BELUM\ndikerjakan?", (0, -.12, 0), .13, "e63946", 0), 1.15, .6, putih)
teriak = gelembung(lambda: tulis("DIMAS!\nINI BUKUNYA,\nSAYANG!", (0, -.12, 0), .155, "e63946", 0), 1.35, .8, W("ffe066"))
def isi_ibu():
    mi = orang("mini_ibu", "f15bb5", rambut="2b1a12"); mini(mi, (-.32, -.12, -.46), .22, 1.0, True)
    tulis("Halo,\nNak?", (.22, -.12, 0), .14, "1c1a22", 0)
    box(-.12, -.12, -.1, .06, .02, .11, hitam, .01)
telp = gelembung(isi_ibu, 1.1, .75, putih)
tanda = grup("tanda", (3.3, 4.2, 3.0), lambda: [
    box(0, 0, 0, 1.7, .06, .55, W("ffe066"), .04), box(-.7, 0, .42, .012, .012, .42, krem), box(.7, 0, .42, .012, .012, .42, krem),
    tulis("20 MENIT\nKEMUDIAN", (0, -.05, 0), .17, "e63946", 0)])
tanda.scale = (0, 0, 0)

# awan petir dan kilat (adegan "paling ditakuti")
petir = grup("petir", (.4, 1.2, 3.0), lambda: [bola((k*.38, 0, (k % 2)*.12), .34, W("4a4f5c"), (1.3, .8, .8), 12) for k in (-2, -1, 0, 1, 2)])
kilat = grup("kilat", (.4, 1.1, 2.6), lambda: sg([(0, 0, .3), (-.12, 0, 0), (.02, 0, -.02), (-.14, 0, -.45), (.12, 0, -.05), (-.01, 0, -.03), (.1, 0, .3)], W("ffe44d")))
kilat.scale = (0, 0, 0)
ngengat = grup("ngengat", (0, 0, -5), lambda: [sg([(0, 0, 0), (-.13, 0, .08), (-.09, 0, -.05)], W("b9a98a")), sg([(0, 0, 0), (.13, 0, .08), (.09, 0, -.05)], W("b9a98a"))])
ring_m = mat("ringkuning", "ffe066", emit=3.0)
def ring_buat():
    o = cincin(1.0, .022, ring_m); o.rotation_euler = (math.pi/2, 0, 0)
ring = [grup("ring%d" % i, (0, 0, -5), ring_buat) for i in range(3)]

# jam dinding
bola((jam_x, 4.96, jam_z), .46, hitam, (1, .14, 1)); bola((jam_x, 4.91, jam_z), .41, putih, (1, .12, 1))
for k in range(12):
    a_ = k/12*6.283; box(jam_x + .32*math.sin(a_), 4.85, jam_z + .32*math.cos(a_), .03, .02, .03, hitam)
jarum_p = grup("jp", (jam_x, 4.83, jam_z), lambda: box(0, 0, .14, .035, .02, .28, M[0]))
jarum_j = grup("jj", (jam_x, 4.82, jam_z), lambda: box(0, 0, .09, .05, .02, .18, hitam))

# ========== HALAMAN SEKOLAH ==========
datar(5.0, 30, -14, 9, -.005, paving)
datar(-40, 50, -40, 50, -.02, rumput_t)
datar(5.0, 30, .5, 2.6, .004, aspal)
for i in range(6): box(8.0 + i*.55, -1.5, .004, .45, .45, .006, putih)
for x in range(6, 30, 3): box(x, 1.55, .008, 1.2, .08, .006, putih)
box(12, 8.6, 2.2, 13, .6, 4.4, fasad); box(12, 8.25, 4.55, 13.6, .5, .4, W("c0392b"), .05)
box(12, 8.2, 2.25, 13.2, .25, .14, W("c0392b"))
tulis("SD HARAPAN JAYA", (12, 8.0, 4.55), .32, "f4f1ea", 0)
for i in range(8):   # mural warna-warni di dinding bawah
    box(6.5 + i*1.57, 8.22, .5, 1.0, .03, .7, M[i % 8]); bola((6.5 + i*1.57, 8.19, .55), .22, M[(i+3) % 8], (1, .1, 1), 8)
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
        box(x, 2.9, .7, .07, .07, 1.4, hitam); bulir((x, 2.9, 1.45), .065, W("ffb703"))
    box(13 + sisi*3.93, 2.9, 1.0, 4.0, .05, .07, hitam)
for i in range(9): bulir((11.3 + (i % 3)*.12, 2.5 + (i // 3)*.1, 3.25 + (i // 3)*.18), .16, M[i % 8], (1, 1, 1.2))   # balon gerbang
# motor ibu (bergerak)
def motor_buat(m_body):
    for dx in (-.4, .4):
        o = cincin(.19, .06, hitam); o.location = (dx, 0, .24); o.rotation_euler.x = math.pi/2
    box(0, 0, .45, .75, .24, .24, m_body, .09); box(-.13, 0, .61, .42, .2, .1, hitam, .04)
    box(.36, 0, .7, .07, .07, .48, hitam); box(.36, 0, .95, .06, .42, .05, hitam); bulir((.46, 0, .76), .09, W("fff1c9"))
motor = grup("motor", (14.15, 2.15, 0), lambda: motor_buat(M[0]))
debu_motor = [bulir((0, 0, -5), .22, W("e8dcc6")) for _ in range(6)]
def motor_parkir(x, y, c):
    grup("mp", (x, y, 0), lambda: motor_buat(M[c]))
for i, (x, y) in enumerate([(19.5, 6.0), (20.4, 6.0), (21.3, 6.0), (22.2, 6.0), (7.2, -7.0), (8.2, -7.0)]): motor_parkir(x, y, (i*3 + 1) % 8)
# pohon dan taman
for x, y, s_ in [(7.0, 5.5, 1.0), (18.5, 4.0, 1.2), (21, 8, 1.3), (-9, 9, 1.4), (6.4, -9, .9), (19, -6, 1.1), (-9, -2, 1.3), (-8.5, 4, 1.1), (-11, 1, 1.5), (24, 0, 1.2), (24, -8, 1.0)]:
    box(x, y, 1.0*s_, .3*s_, .3*s_, 2.0*s_, kayu_t, .08)
    for i in range(16): bulir((x + random.uniform(-.9, .9)*s_, y + random.uniform(-.6, .6)*s_, (2.3 + random.uniform(-.35, .7))*s_), .5*s_, daun1 if i % 2 else daun2)
for i in range(70):
    x = 6 + i*.2; y = 7.6 + random.uniform(-.15, .15)
    bulir((x, y, .18), .2, daun1 if i % 2 else daun2); bulir((x, y - .18, .28), .06, M[i % 8])
for x, y in [(8.2, 3.6), (17.0, 1.0), (22, -1), (10, -5)]:
    box(x, y, .42, 1.3, .4, .08, kayu, .02); box(x, y + .2, .75, 1.3, .06, .3, kayu, .02)
    for k in (-.55, .55): box(x + k, y, .2, .08, .35, .4, abu)
for x, y in [(9.2, 1.0), (15.5, -3.0), (19.5, -1.5)]:        # tiang lampu taman
    box(x, y, 1.7, .08, .08, 3.4, hitam); bulir((x, y, 3.45), .22, W("fff1c9")); box(x, y, 3.3, .45, .45, .08, hitam)
for x, y in [(8.9, -3.0), (10.4, -3.0), (11.9, -3.0), (13.4, -3.0)]:       # pot bunga berjajar
    box(x, y, .2, .4, .4, .4, M[int(x) % 8], .08)
    for k in range(5): bulir((x + random.uniform(-.14, .14), y + random.uniform(-.14, .14), .5 + random.uniform(0, .2)), .12, M[(k + 2) % 8])
# tiang bendera, bola, awan, burung
box(9.6, 5.2, 1.9, .09, .09, 3.8, abu); bulir((9.6, 5.2, 3.85), .1, W("ffb703"))
bendera = [box(9.85 + i*.3, 5.2, 3.5, .31, .03, .55, M[0]) for i in range(4)]
bendera_p = [box(9.85 + i*.3, 5.2, 3.1, .31, .03, .25, putih) for i in range(4)]
bola_m = bola((9.5, .5, .2), .2, M[5], n=14)
awan = [grup("awan", (x, 20, z), lambda: [bola((k*.9, 0, (k % 2)*.35), .8, W("fff5e6"), (1.3, .6, .8), 12) for k in range(4)]) for x, z in [(-8, 9), (6, 11), (18, 10), (28, 8), (40, 12)]]
burung = [grup("burung", (0, 0, -5), lambda: [sg([(0, 0, 0), (-.28, 0, .14), (-.1, 0, -.02)], hitam), sg([(0, 0, 0), (.28, 0, .14), (.1, 0, -.02)], hitam)]) for _ in range(14)]
pesawat = grup("pesawat", (0, 0, -5), lambda: [sg([(.25, 0, 0), (-.2, 0, .09), (-.12, 0, 0)], putih), sg([(.25, 0, 0), (-.2, -.1, -.07), (-.12, 0, 0)], krem)])
# bermain: perosotan, ayunan, ring basket, kantin
box(19.5, -9, 1.0, .08, .08, 2.0, M[0]); box(20.5, -9, 1.0, .08, .08, 2.0, M[0]); box(20, -9, 2.0, 1.2, .08, .08, M[0])
ayun = [grup("ayun", (x, -9, 2.0), lambda: [box(0, 0, -.8, .015, .015, 1.6, abu), box(0, 0, -1.6, .35, .2, .05, M[2], .02)]) for x in (19.75, 20.25)]
box(24, -7, 1.05, 1.0, .9, .2, M[1]); box(24, -8.2, .55, 1.0, 1.6, .06, M[4]).rotation_euler.x = .5
for k in range(5): box(24 + (k - 2)*.2, -7.0, 1.2, .04, .04, .8, abu)
box(22.5, -3.5, 1.7, .08, .08, 3.4, abu); box(22.5, -4.2, 3.2, .06, 1.4, .06, abu); box(22.5, -4.8, 3.3, .08, .9, .6, putih, .03); cincin(.2, .015, M[5]).location = (22.5, -5.0, 3.1)
def kantin(x, y):
    box(x, y, .5, 2.2, .8, 1.0, M[4], .06)
    for k in (-1, 1): box(x + k*1.0, y - .35, 1.5, .07, .07, 3.0, kayu)
    for i in range(8):
        box(x - .95 + i*.27, y - .3, 3.0, .27, 1.3, .08, M[0] if i % 2 else putih); bulir((x - .95 + i*.27, y - .98, 2.93), .13, M[0] if i % 2 else putih, (1, .3, 1))
    box(x, y - .35, 2.6, 1.8, .06, .3, W("2a1a4a"), .03); tulis("KANTIN", (x, y - .4, 2.6), .2, "ffe066", 0)
    for i in range(8): box(x - .8 + i*.23, y - .2, 1.1, .1, .1, .22 + (i % 3)*.06, M[(i + 2) % 8], .03)
    for i in range(6): bulir((x - .6 + i*.24, y + .1, 1.08), .09, M[(i + 4) % 8], (1, 1, .7))
kantin(21.5, 4.2); kantin(24.5, 2.0)
# anak-anak bermain di halaman
halaman = [(orang("h%d" % i, "f4f1ea", kerudung="f4f1ea" if i % 3 == 0 else None, topi="e63946" if i % 2 else None,
                  rambut=["6b4226", "2b1a12"][i % 2]), x, y, i)
           for i, (x, y) in enumerate([(7.4, 3.2), (8.6, 4.8), (9.3, 3.9), (16.4, 3.6), (17.6, 5.0), (10.2, 6.4), (20.0, -6.5), (21.3, -6.2), (6.6, .3), (7.8, -.7), (17.4, .3)])]

# ========== LANGIT, CAHAYA SORE, SINAR, DEBU ==========
w_ = bpy.data.worlds.new("sore"); S.world = w_; w_.use_nodes = True
try:
    N, L = w_.node_tree.nodes, w_.node_tree.links
    tc_ = N.new("ShaderNodeTexCoord"); sp_ = N.new("ShaderNodeSeparateXYZ"); L.new(tc_.outputs["Generated"], sp_.inputs[0])
    gr = N.new("ShaderNodeValToRGB"); e = gr.color_ramp.elements
    e[0].position, e[0].color = .47, lin("ffcf98"); e[1].position, e[1].color = 1.0, lin("3f8fdc")
    e2 = e.new(.58); e2.color = lin("9fd0f0")
    L.new(sp_.outputs["Z"], gr.inputs["Fac"]); L.new(gr.outputs["Color"], N["Background"].inputs["Color"])
    N["Background"].inputs["Strength"].default_value = 1.0
except Exception as ex:
    print("langit dilewati:", ex)
sun = bpy.data.lights.new("matahari", "SUN"); sun.energy = MATAHARI_E; sun.color = (1.0, .78, .5); sun.angle = math.radians(2.5)
obj("matahari", sun).rotation_euler = ARAH.to_track_quat("-Z", "Y").to_euler()
def area(loc, rot, w, h, e_, warna):
    l = bpy.data.lights.new("area", "AREA"); l.shape = "RECTANGLE"; l.energy = e_; l.size = w; l.size_y = h; l.color = lin(warna)[:3]
    o = obj("area", l, loc); o.rotation_euler = rot; return o
for y in JY: area((-4.9, y, 2.15), (0, -math.pi/2, 0), 1.9, 1.4, 260*ISI_E, "b8d8ff")      # langit masuk lewat jendela
area((5.4, -3.0, 2.0), (0, math.pi/2, 0), 3.0, 3.0, 380*ISI_E, "cfe2ff")                    # dari pintu kanan
for x, y in [(-2.8, -1.0), (0, 1.5), (2.8, -1.5), (0, -4.5)]: lampu((x, y, 3.5), "ffe2b0", 130*ISI_E, .5)
for x, y in [(1.5, -7.0), (-3.0, -7.0)]: lampu((x, y, 2.5), "ffe8c8", 160*ISI_E, .6)         # pengisi depan kelas
lampu((11, -2, 3.0), "fff0d0", 80, .8)

# sinar matahari tembus jendela (kabut tipis berpendar)
def sinar(yc):
    v, f = [], []
    sudut = [(yc-.95, 1.4), (yc+.95, 1.4), (yc+.95, 2.9), (yc-.95, 2.9)]
    for y, z in sudut: v.append((-5.0, y, z))
    for y, z in sudut:
        s_ = z/-ARAH.z; v.append((-5.0 + ARAH.x*s_, y + ARAH.y*s_, 0.0))
    for i in range(4):
        j = (i+1) % 4; f.append((i, j, 4+j, 4+i))
    o = obj("sinar", mesh("sinar", v, f, sinar_m)); o.visible_shadow = False
for y in JY: sinar(y)
# debu melayang di dalam sinar
debu = [(bulir((random.uniform(-4.5, -.5), random.uniform(-5, 3), random.uniform(.4, 3.2)), .012, debu_m), random.random()*6.28) for _ in range(70)]
for o, _ in debu: o.visible_shadow = False

# ========== KAMERA KONTINU ==========
# (detik, posisi, target, lensa). Satu jalur tanpa potongan.
JALUR = [
 (0.0, (-1.5,-8.6,3.1), (0,2,1.6), 30),      (3.2, (-1.7,-4.8,2.1), (-1.1,1.4,1.3), 36),
 (5.4, (-1.6,-3.2,1.65), (-1.3,1.25,1.25), 40),
 (6.6, (.3,-3.5,1.5), (.55,0,1.15), 40),     (8.0, (.8,-3.2,1.5), (.55,0,1.25), 40),
 (9.0, (.7,-4.5,1.8), (.6,0,1.75), 36),      (11.0, (.2,-4.3,1.8), (.6,0,1.75), 36),
 (12.2, (1.0,-4.2,2.8), (.45,-.5,.95), 40),  (16.0, (-.1,-3.9,2.9), (.45,-.5,1.0), 40),
 (17.2, (.8,-3.4,1.65), (.6,0,1.4), 40),     (19.0, (1.0,-3.2,1.6), (.7,0,1.4), 41),
 (20.0, (1.5,-4.6,1.75), (-.2,.6,1.15), 35), (22.1, (1.3,-4.5,1.75), (-.2,.6,1.15), 35),
 (23.3, (.3,-2.3,1.5), (-1.35,1.25,1.25), 42), (27.6, (-.7,-1.2,1.35), (-1.35,1.25,1.28), 50),
 (29.8, (.3,-6.2,3.2), (.4,1.5,1.0), 32),
 (31.4, (1.9,-5.0,1.7), (1.05,.1,1.2), 36),  (33.4, (1.6,-4.8,1.65), (1.05,.1,1.2), 37),
 (34.6, (-.1,-3.2,1.6), (.65,0,1.4), 39),    (37.4, (.7,-3.3,1.65), (.75,.1,1.45), 39),
 (38.2, (1.3,-2.2,2.9), (2.4,3.0,2.0), 42),  (39.0, (3.0,.2,2.5), (3.3,4.9,2.6), 46),
 (39.9, (3.2,.6,2.5), (3.3,4.9,2.6), 46),
 (41.0, (9.5,-3.6,1.9), (17.5,1.8,.9), 32),  (41.9, (11.6,-4.2,1.6), (14.4,2,.95), 36),
 (42.9, (12.2,-3.5,1.5), (13,2,1.15), 40),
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
    return ease((t - a_)/.35) * (1 - ease((t - b_)/.35))

def atur(o, pos, p, t, ekspresi="biasa", bicara=False, tangan=(0, 0), s_=1.0, gemetar=0.0):
    r = o["r"]; r.location = (p[0], p[1], p[2])
    r.rotation_euler.z = math.atan2(pos.x - p[0], -(pos.y - p[1])) + math.sin(t*38)*.035*gemetar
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

def busur(a, b_, k, tinggi):
    p = Vector(a).lerp(Vector(b_), ease(k)); p.z += math.sin(clamp(k)*math.pi)*tinggi; return p

def pose(f):
    global CAM
    t = f/30
    pos, tgt, lens = kamera(t); CAM = (pos, tgt, lens)
    # ======= Dimas (sesuai narasi) =======
    ex, bic, tg = "biasa", False, (0, 0)
    if 5.9 <= t < 11.2: ex = "senang"                       # tersenyum yakin
    if 12.0 <= t < 16.2: tg = (-.5, .5)                      # merogoh tas
    if 16.3 <= t < 17.7: ex, tg = "sedih", (1.45, -1.45)     # "tapi bukunya..." mengangkat bahu
    if 17.7 <= t < 19.2: ex, tg = "kaget", (1.45, -1.45)     # "tidak ada."
    if 19.2 <= t < 22.3: ex, bic, tg = "sedih", True, (.35 + math.sin(t*5)*.15, -1.0 - math.sin(t*5)*.15)
    if 22.3 <= t < 33.6: ex = "sedih"
    if 33.6 <= t < 38.0: ex, bic, tg = ("kaget" if t < 35 else "sedih"), t > 34.6, (0, -2.2 if t > 34.4 else 0)
    if 45.1 <= t < 53: ex = "sedih"
    if t >= 54.6: ex, tg = "kaget", (2.2, -2.2)
    atur(dimas, pos, DIMAS, t, ex, bic, tg, 1.0, 1.0 if 38 < t < 0 else 0)
    kilau_d.scale = (1, 1, 1) if 6.5 < t < 7.3 and int(t*10) % 2 == 0 else (0, 0, 0)
    # ======= Rio (sebangku) =======
    tawa = 30.6 < t < 34
    atur(rio, pos, RIO, t + 1, "senang" if tawa else "datar", False, (0, -2.9) if 31.2 < t < 33.8 else (0, 0), .97)
    if 31.2 < t < 33.8: rio["r"].location.z = abs(math.sin(t*12))*.035
    # ======= Bu Ratna =======
    ex, bic, tg = "datar", False, (0, 0)
    if 3.6 <= t < 5.5: ex, bic, tg = "biasa", True, (0, -1.9)
    if 25.0 <= t < 29.3: ex, bic = "yakin", True
    if 50.0 <= t < 56.2:
        tg = (-.6, .6); ex = "senang" if t < 54 else "yakin"; bic = t > 53.0
    atur(bu, pos, BU, t + 2, ex, bic, tg, 1.08 + (.05*ease((t - 25)/2) if 25 < t < 29.5 else 0))
    kilau_b.scale = (1, 1, 1) if 23.3 < t < 24.2 else (0, 0, 0)
    if 23.3 < t < 24.2: kilau_b.location.x = -.2 + (t - 23.3)*.4
    taruh(buku_bu, (BU.x, BU.y - .3, .72 + math.sin(t*2)*.01), 1.0 if 49.4 < t < 51.5 else 0, pos)
    taruh(buku_buka, (BU.x, BU.y - .3, .78), 1.0 if t >= 51.5 else 0, pos)
    # ======= Ibu (naik motor, turun, berteriak) =======
    bx = 14.15 + (24 - 14.15)*(1 - ease((t - 40.2)/2.1)) if t >= 40.2 else 24
    taruh(motor, (bx, 2.15, 0), 1.0 if t >= 40.2 else 0)
    for i, d_ in enumerate(debu_motor):
        k = clamp((t - 42.0 - i*.08)/.9)
        d_.location = (bx + 1.0 + i*.25*k, 2.15 + (i - 3)*.2*k, .2 + k*.6) if 0 < k < 1 else (0, 0, -5)
        d_.scale = [.3 + k*1.4]*3 if 0 < k < 1 else [0, 0, 0]
    if t < 40.2: ip, ex, bic, tg, sc = (IBU.x, IBU.y, -5), "senang", False, (0, 0), 0
    elif t < 42.5: ip, ex, bic, tg, sc = (bx - .02, 2.15, .36), "senang", False, (-.8, .8), 1.1
    elif t < 43.3:
        k = ease((t - 42.5)/.8); ip, ex, bic, tg, sc = ((bx - .02) + (IBU.x - bx + .02)*k, 2.1 - .1*k, .36*(1 - k) + abs(math.sin(k*9))*.06), "senang", False, (0, 0), 1.1
    else:
        lompat = abs(math.sin((t - 45)*9))*.07 if 45 <= t < 47.4 else 0
        ip = (IBU.x, IBU.y, lompat); sc = 1.1
        ex, bic, tg = ("kaget", True, (2.1, -2.3)) if 45.0 <= t < 47.6 else ("senang", False, (0, -1.3))
    atur(ibu, pos, ip, t + 3, ex, bic, tg, max(sc, .001))
    taruh(buku_ibu, (IBU.x + .52, IBU.y - .25, 1.05 + (.75 if 45 <= t < 47.6 else 0)), 1.0 if 43.0 < t < 48.5 else 0, pos)
    # gelombang suara dan burung terbang kaget
    for i, r_ in enumerate(ring):
        k = clamp((t - 45.4 - i*.5)/1.3)
        taruh(r_, (IBU.x, IBU.y - .3, 1.55), .3 + k*4.5 if 0 < k < 1 else 0, pos)
    # ======= murid kelas =======
    for o, x, y, i in kelas:
        noleh = ease((t - 29.5 - i*.05)/.3)*(1 - ease((t - 33.6)/.4))
        takut = t < 3.6
        ex = "kaget" if noleh > .5 else ("sedih" if takut else ("senang" if i % 2 else "biasa"))
        atur(o, pos, (x, y, noleh*.14 + abs(math.sin(t*1.6 + i))*.015), t + i*.7, ex, False,
             (0, -2.6) if 3.8 < t < 6 and i % 3 == 0 else (0, 0), .9, 1.0 if takut else 0)
    for o, x, y, i in halaman:
        kaget = 45.3 < t < 50
        lari = i >= 6
        atur(o, pos, (x + math.sin(t*.7 + i)*(.35 + lari*.8), y, abs(math.sin(t*(5 if lari else 3) + i))*(.12 if lari else .04)), t + i,
             "kaget" if kaget else "biasa", False, (math.sin(t*5 + i)*.8, -math.sin(t*5 + i)*.8) if lari and not kaget else (0, 0), .85)
    for o, x, z, i in jendela:
        k = ease((t - 47.6 - i*.05)/.3)
        atur(o, pos, (x, 8.12, z + k*.28), t + i, "kaget" if 47.6 < t < 49.6 else "biasa", False, (2.3, -2.3) if i % 3 == 0 else (0, 0), .55*k)
        o["bayang"].location = (0, 0, -5)
    # ======= PR dikumpulkan: buku terbang ke meja guru (4.0 - 6.2) =======
    sumber = [(x, y, .8) for _, x, y, _ in kelas[:8]]
    for i, bk in enumerate(buku_terbang):
        k = (t - 4.0 - i*.22)/.9
        p = busur(sumber[i], (-3.0 + (i % 3)*.12, 2.3, .98 + (i // 3)*.05), k, 1.1)
        taruh(bk, (p.x, p.y, p.z), 1.0 if k > 0 else 0, pos); bk.rotation_euler.y = k*6.28 if 0 < k < 1 else 0
    # ======= awan petir "ditakuti" (0 - 3.6) =======
    taruh(petir, (.4, 1.2, 3.0 + math.sin(t*3)*.03), muncul(t, 0.2, 3.6), pos)
    k_ = muncul(t, 1.0, 1.25) + muncul(t, 2.2, 2.45)
    taruh(kilat, (.4, 1.1, 2.5), clamp(k_), pos)
    # ======= barang dari tas, dan ngengat (tidak ada buku) =======
    tas.rotation_euler.y = math.sin(t*16)*.1*muncul(t, 11.5, 12.6)
    if t >= 41: tas.location = (1.5, -.6, .02)
    for g_, mulai, akhir in [(botol, 12.6, (-.02, -.66, .83)), (bekal, 13.7, (.92, -.68, .74)), (kaus, 14.8, (.66, -.72, .78))]:
        k = clamp((t - mulai)/.75)
        p = Vector((.3, -.62, .95)).lerp(Vector(akhir), ease(k)); p.z += math.sin(k*math.pi)*.35
        taruh(g_, (p.x, p.y, p.z), 1.0 if mulai <= t < 30 else 0)
        g_.rotation_euler.y = (1 - k)*6.28
    k = clamp((t - 17.4)/2.0)
    taruh(ngengat, (.3 + k*1.9 + math.sin(k*11)*.08, -.7, .95 + k*.8 + math.sin(k*9)*.12), 1.0 if 0 < k < 1 else 0, pos)
    ngengat.scale.z = .4 + abs(math.sin(t*22))
    taruh(tanya, (.88, -.3, 2.02 + math.sin(t*4)*.02), muncul(t, 17.8, 19.0), pos)
    taruh(malam, (.55, -.05, 2.5 + math.sin(t*2)*.025), muncul(t, 8.1, 10.9), pos)
    taruh(atau, (-.85, .9, 2.4), muncul(t, 27.9, 29.4), pos)
    taruh(hp, (DIMAS.x + .36, DIMAS.y - .2, 1.22), 1.0 if 34.4 < t < 38 else 0, pos)
    taruh(lapor, (.85, -.1, 2.2 + math.sin(t*3)*.02), muncul(t, 35.0, 37.5), pos)
    taruh(telp, (-.1, -.1, 2.8 + math.sin(t*3 + 1)*.02), .8*muncul(t, 36.0, 37.8), pos)
    taruh(teriak, (12.75, 1.5, 2.55 + math.sin(t*14)*.02), muncul(t, 45.1, 47.3), pos)
    taruh(tanda, (3.3, 4.2, 3.0), muncul(t, 38.4, 40.4), pos)
    j = ease((t - 38.0)/2.3)
    jarum_p.rotation_euler.y = j*math.tau*4 + t*.1; jarum_j.rotation_euler.y = 2.0 + j*2.1
    # ======= kehidupan latar =======
    for k_ in kipas: k_.rotation_euler.z = t*5
    for i, g_ in enumerate(gantungan): g_.rotation_euler.y = math.sin(t*1.5 + i)*.15
    for i, (a_, b_) in enumerate(zip(bendera, bendera_p)):
        g_ = math.sin(t*5 - i*1.1)*.06*(i + 1)/2
        a_.location.y = 5.2 + g_; b_.location.y = 5.2 + g_
    for i, a_ in enumerate(awan): a_.location.x = [-8, 6, 18, 28, 40][i] + t*.12
    for i, a_ in enumerate(ayun): a_.rotation_euler.x = math.sin(t*2 + i*1.5)*.45
    for i, b_ in enumerate(burung):
        if i < 5: taruh(b_, (6 + ((t*1.3 + i*1.7) % 18), 7 - i*.3, 5.3 + math.sin(t*2 + i)*.25 + i*.22))
        else:
            k = t - 47.8
            taruh(b_, (17 + i*.6 + k*3, 6.0 + i*.2, 3.0 + k*2.4), 1.0 if k > 0 else 0)
        b_.scale.z = .4 + abs(math.sin(t*8 + i))
    bola_m.location = (8.8 + (t*.7) % 2.6, .5, .2 + abs(math.sin(t*4))*.35)
    k = clamp((t - 29.8)/3.4)
    taruh(pesawat, (3.8 - k*7.5, .9 + k, 2.3 - k*.7 + math.sin(k*9)*.15), 1.0 if 0 < k < 1 else 0)
    for i, (o, ph) in enumerate(debu):
        o.location.z += math.sin(t*.8 + ph)*.0015; o.location.x += math.cos(t*.6 + ph)*.001
    co.location = pos; cam.lens = lens
    co.rotation_euler = ((tgt - pos).to_track_quat("-Z", "Y") @ Quaternion((0, 0, 1), 0)).to_euler()
    cam.dof.focus_distance = (tgt - pos).length
    cam.dof.aperture_fstop = 2.8 if lens >= 40 else 4.5

ADEGAN = []
STILL = [1.2, 4.8, 7.2, 9.8, 13.2, 17.9, 20.5, 24.0, 28.4, 31.8, 36.0, 39.6, 41.8, 46.0, 48.8, 52.5, 55.0]

# ========== EFEK LAYAR: bloom, warna hangat, vinyet ==========
S.view_settings.exposure = EKSPOSUR
try:
    S.use_nodes = True
    nt = S.node_tree; nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    gl = nt.nodes.new("CompositorNodeGlare"); gl.glare_type = "FOG_GLOW"; gl.quality = "MEDIUM"; gl.threshold = 1.0; gl.size = 7
    cb = nt.nodes.new("CompositorNodeColorBalance"); cb.correction_method = "LIFT_GAMMA_GAIN"
    cb.lift = (.97, .97, 1.04, 1.0); cb.gain = (1.08, 1.0, .9, 1.0)
    hs = nt.nodes.new("CompositorNodeHueSat"); hs.inputs["Saturation"].default_value = 1.14; hs.inputs["Value"].default_value = 1.0
    em = nt.nodes.new("CompositorNodeEllipseMask"); em.width = .95; em.height = .95
    bl = nt.nodes.new("CompositorNodeBlur"); bl.filter_type = "FAST_GAUSS"; bl.size_x = 160; bl.size_y = 160
    mx = nt.nodes.new("CompositorNodeMixRGB"); mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = .45
    cp = nt.nodes.new("CompositorNodeComposite")
    lk = nt.links.new
    lk(rl.outputs["Image"], gl.inputs["Image"]); lk(gl.outputs["Image"], cb.inputs["Image"]); lk(cb.outputs["Image"], hs.inputs["Image"])
    lk(em.outputs["Mask"], bl.inputs["Image"]); lk(hs.outputs["Image"], mx.inputs[1]); lk(bl.outputs["Image"], mx.inputs[2])
    lk(mx.outputs["Image"], cp.inputs["Image"])
except Exception as ex:
    print("efek layar dilewati:", ex)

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
