"""
Mufakkik — photoreal Blender model of the team's small biomass gasifier power unit, modelled after photos of the
real unit in the lab: tall painted-steel gasifier with heat-tinted weld seam, cooling/washing box with a teal
centrifugal blower on a blue motor, filter box with a second blower, fine-filter column, open-frame gas
engine-generator with a white control cabinet, all under stainless exhaust hoods.

Object names and the overall layout match src/viewer3d.ts (flows, labels, camera tour), so the same file feeds the
website. Dimensions are approximate (read off photos), not a manufacturer drawing.

Run (from web/):
  /Applications/Blender.app/Contents/MacOS/Blender -b -P model3d/blender/build_gasifier.py -- --render --glb
  extra flags: --preview (48 samples, half size)  --out DIR  --only real_hero,cutaway
Outputs:
  model3d/blender/gasifier.blend   editable scene (lab, lights, cameras; reactor closed — see set_cut())
  model3d/renders/*.png            (--render) Cycles stills
  public/models/gasifier.glb       (--glb) device only, cut open, for the website
"""
import sys, os, math, random
from math import pi, cos, sin, radians
import bpy, bmesh
from mathutils import Vector, Matrix, Euler

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = ARGS[ARGS.index("--out") + 1] if "--out" in ARGS else os.path.join(WEB, "model3d", "renders")
ONLY = ARGS[ARGS.index("--only") + 1].split(",") if "--only" in ARGS else None
PREVIEW = "--preview" in ARGS
random.seed(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
D = bpy.data
scene = bpy.context.scene
DEV = D.collections.new("device"); scene.collection.children.link(DEV)
LAB = D.collections.new("lab"); scene.collection.children.link(LAB)
CUT = D.collections.new("cutters"); scene.collection.children.link(CUT)
WEB_ONLY = []          # shown on the website, hidden in renders
CUT_MODS = []          # boolean modifiers that open the reactor

# =================================================================== materials
def sock(node, key, out=False):
    for s in (node.outputs if out else node.inputs):
        if s.identifier == key or s.name == key:
            return s
    raise KeyError(key)

def mixc(nt, a, b, fac, blend="MIX"):
    m = nt.nodes.new("ShaderNodeMix"); m.data_type = "RGBA"; m.blend_type = blend
    for key, v in (("Factor_Float", fac), ("A_Color", a), ("B_Color", b)):
        s = sock(m, key)
        if isinstance(v, bpy.types.NodeSocket): nt.links.new(v, s)
        elif isinstance(v, (int, float)): s.default_value = v
        else: s.default_value = (*v, 1) if len(v) == 3 else v
    return sock(m, "Result_Color", True)

def math_node(nt, op, a, b=None, c=None, clamp=False):
    m = nt.nodes.new("ShaderNodeMath"); m.operation = op; m.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None: continue
        if isinstance(v, bpy.types.NodeSocket): nt.links.new(v, m.inputs[i])
        else: m.inputs[i].default_value = v
    return m.outputs[0]

def maprange(nt, v, a, b, c, d):
    m = nt.nodes.new("ShaderNodeMapRange"); m.clamp = True
    nt.links.new(v, m.inputs["Value"])
    m.inputs["From Min"].default_value, m.inputs["From Max"].default_value = a, b
    m.inputs["To Min"].default_value, m.inputs["To Max"].default_value = c, d
    return m.outputs["Result"]

def noise(nt, co, scale, detail=6, rough=0.55):
    n = nt.nodes.new("ShaderNodeTexNoise"); nt.links.new(co, n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale; n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough
    return n.outputs["Fac"]

def ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB"); nt.links.new(fac, r.inputs["Fac"])
    els = r.color_ramp.elements
    while len(els) < len(stops): els.new(0.5)
    for e, (pos, col) in zip(els, stops):
        e.position = pos; e.color = (*col, 1) if len(col) == 3 else col
    return r.outputs["Color"]

def material(name, color, metallic=0.0, rough=0.5, *, var=0.08, var_scale=3.0, grime=0.3, bevel=0.003,
             wavy=0.0, flakes=0.0, bump=0.0, bump_scale=60, emission=None, strength=0.0, coat=0.0,
             transmission=0.0, ior=1.45, sss=0.0, heat=None, chips=None, stain=None, wave=0.0, spec=0.5):
    m = D.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    p = N["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = rough
    p.inputs["IOR"].default_value = ior
    p.inputs["Specular IOR Level"].default_value = spec
    if coat: p.inputs["Coat Weight"].default_value = coat; p.inputs["Coat Roughness"].default_value = 0.08
    if transmission: p.inputs["Transmission Weight"].default_value = transmission
    if sss: p.inputs["Subsurface Weight"].default_value = sss; p.inputs["Subsurface Radius"].default_value = (0.02, 0.02, 0.02)
    if emission:
        p.inputs["Emission Color"].default_value = (*emission, 1)
        p.inputs["Emission Strength"].default_value = strength
    co = N.new("ShaderNodeTexCoord").outputs["Object"]

    if var:   # roughness variation (smudges, wear)
        L.new(maprange(nt, noise(nt, co, var_scale, 8, 0.6), 0.3, 0.7, max(0.03, rough - var), min(1, rough + var)), p.inputs["Roughness"])

    base = (*color, 1)
    if heat is not None:   # temper colours around the weld seam and the hot bottom
        sep = N.new("ShaderNodeSeparateXYZ"); L.new(co, sep.inputs["Vector"])
        z = math_node(nt, "MULTIPLY_ADD", noise(nt, co, 2.5, 4), 0.16, sep.outputs["Z"])
        z = math_node(nt, "SUBTRACT", z, 0.08)
        seam = maprange(nt, math_node(nt, "ABSOLUTE", math_node(nt, "SUBTRACT", z, heat)), 0.0, 0.3, 1.0, 0.0)
        low = maprange(nt, z, 0.02, heat + 0.05, 0.5, 0.0)
        f = math_node(nt, "MAXIMUM", seam, low)
        f = math_node(nt, "MULTIPLY", f, maprange(nt, noise(nt, co, 9, 6), 0.35, 0.65, 0.8, 1.1))
        base = ramp(nt, f, [(0.0, color), (0.28, (0.58, 0.54, 0.44)), (0.55, (0.52, 0.4, 0.24)),
                            (0.82, (0.36, 0.2, 0.08)), (0.98, (0.2, 0.12, 0.07))])
    if chips is not None:  # wood-chip / char colour variation
        v = N.new("ShaderNodeTexVoronoi"); L.new(co, v.inputs["Vector"]); v.inputs["Scale"].default_value = chips[2]
        base = ramp(nt, sock(v, "Color", True), [(0.2, chips[0]), (0.8, chips[1])])
    if stain is not None:  # floor stains, water marks
        s = maprange(nt, noise(nt, co, stain[1], 5, 0.6), 0.5, 0.75, 0.0, stain[2])
        base = mixc(nt, base, stain[0], s)
    if grime:              # dirt in crevices and near the floor
        ao = N.new("ShaderNodeAmbientOcclusion"); ao.samples = 8; ao.inputs["Distance"].default_value = 0.2
        fa = maprange(nt, sock(ao, "AO", True), 0.35, 1.0, grime, 0.0)
        sep2 = N.new("ShaderNodeSeparateXYZ"); L.new(co, sep2.inputs["Vector"])
        fb = maprange(nt, sep2.outputs["Z"], 0.0, 0.18, grime * 0.8, 0.0)
        fac = math_node(nt, "MULTIPLY", math_node(nt, "MAXIMUM", fa, fb), maprange(nt, noise(nt, co, 14, 6), 0.3, 0.7, 0.4, 1.3))
        base = mixc(nt, base, (0.42, 0.38, 0.32), fac, "MULTIPLY")
    if isinstance(base, bpy.types.NodeSocket):
        L.new(base, p.inputs["Base Color"])

    # normals: rounded render edges -> panel waviness -> fine bump -> metallic flakes
    nrm = None
    if bevel:
        bv = N.new("ShaderNodeBevel"); bv.samples = 6; bv.inputs["Radius"].default_value = bevel; nrm = bv.outputs["Normal"]
    for st, sc, dist in ((wavy, 1.6, 0.01), (bump, bump_scale, 0.002), (flakes, 900, 0.0004)):
        if not st: continue
        b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = st; b.inputs["Distance"].default_value = dist
        L.new(noise(nt, co, sc, 4 if sc < 100 else 2), b.inputs["Height"])
        if nrm is not None: L.new(nrm, b.inputs["Normal"])
        nrm = b.outputs["Normal"]
    if wave:               # corrugated flex duct
        w = N.new("ShaderNodeTexWave"); w.wave_type = "BANDS"; w.bands_direction = "Z"; L.new(co, w.inputs["Vector"])
        w.inputs["Scale"].default_value = wave
        b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.8; b.inputs["Distance"].default_value = 0.006
        L.new(w.outputs["Fac"], b.inputs["Height"])
        if nrm is not None: L.new(nrm, b.inputs["Normal"])
        nrm = b.outputs["Normal"]
    if nrm is not None:
        L.new(nrm, p.inputs["Normal"])
    return m

M = dict(
    paint=material("silver_paint", (0.5, 0.52, 0.53), 0.55, 0.36, wavy=0.25, flakes=0.08, grime=0.35),
    reactor=material("reactor_paint", (0.56, 0.57, 0.57), 0.6, 0.33, wavy=0.3, flakes=0.08, grime=0.3, heat=0.5),
    weld=material("weld_bead", (0.4, 0.3, 0.18), 0.7, 0.5, bump=1.0, bump_scale=160, grime=0.5, heat=0.5),
    tan_steel=material("heat_tinted_steel", (0.5, 0.45, 0.37), 0.65, 0.45, bump=0.15, bump_scale=40, grime=0.5),
    bronze=material("bronze_lid", (0.5, 0.36, 0.2), 0.85, 0.42, var=0.15, bump=0.25, bump_scale=30, grime=0.45),
    dark_steel=material("dark_steel", (0.2, 0.2, 0.21), 0.7, 0.45, grime=0.4),
    stainless=material("stainless", (0.75, 0.75, 0.74), 1.0, 0.22, var=0.1, var_scale=6, wavy=0.2, grime=0.15),
    teal=material("teal_paint", (0.03, 0.42, 0.42), 0.0, 0.32, var=0.1, coat=0.3, grime=0.35),
    blue=material("motor_blue", (0.02, 0.13, 0.45), 0.1, 0.34, var=0.1, coat=0.2, grime=0.4),
    brass=material("brass", (0.72, 0.52, 0.22), 1.0, 0.3, var=0.12, grime=0.45),
    red=material("red_handwheel", (0.55, 0.03, 0.03), 0.0, 0.35, coat=0.3, grime=0.3),
    black=material("black_steel", (0.03, 0.03, 0.035), 0.4, 0.5, grime=0.25),
    rubber=material("rubber", (0.025, 0.025, 0.028), 0.0, 0.7, grime=0.15, bevel=0),
    chrome=material("chrome", (0.85, 0.85, 0.86), 1.0, 0.12, var=0.05, grime=0.2),
    gauge=material("gauge_face", (0.92, 0.92, 0.9), 0.0, 0.25, grime=0.1),
    glass=material("glass", (0.95, 0.97, 0.97), 0.0, 0.02, var=0.01, transmission=1.0, ior=1.5, grime=0, bevel=0),
    hose=material("clear_hose", (0.92, 0.93, 0.9), 0.0, 0.18, var=0.06, transmission=0.85, ior=1.45, grime=0, bevel=0),
    copper_hose=material("amber_hose", (0.55, 0.3, 0.15), 0.0, 0.25, transmission=0.6, ior=1.45, grime=0, bevel=0),
    red_frame=material("red_frame", (0.5, 0.06, 0.03), 0.1, 0.38, coat=0.2, grime=0.4),
    engine=material("engine_grey", (0.12, 0.13, 0.14), 0.3, 0.45, grime=0.5),
    white_cab=material("white_powdercoat", (0.82, 0.83, 0.8), 0.0, 0.45, var=0.08, bump=0.15, bump_scale=300, grime=0.3),
    display=material("display", (0.01, 0.01, 0.012), 0.0, 0.05, var=0.02, emission=(0.1, 0.5, 0.25), strength=0.6, grime=0, bevel=0),
    green_btn=material("green_button", (0.05, 0.45, 0.12), 0.0, 0.25, emission=(0.1, 0.8, 0.2), strength=0.6, coat=0.5, grime=0.1),
    yellow=material("yellow_label", (0.95, 0.75, 0.05), 0.0, 0.35, grime=0.2),
    led_green=material("led_green", (0.1, 0.9, 0.3), 0.0, 0.3, emission=(0.1, 1.0, 0.3), strength=5, grime=0),
    led_amber=material("led_amber", (1.0, 0.6, 0.1), 0.0, 0.3, emission=(1.0, 0.6, 0.1), strength=5, grime=0),
    lamp=material("lamp", (1.0, 0.9, 0.6), 0.0, 0.3, emission=(1.0, 0.85, 0.5), strength=8, grime=0),
    refractory=material("refractory", (0.7, 0.62, 0.52), 0.0, 0.92, bump=0.6, bump_scale=120, grime=0.4),
    drying=material("drying", (0.62, 0.46, 0.24), 0.0, 0.85, chips=((0.55, 0.38, 0.18), (0.78, 0.62, 0.38), 260), bump=1.0, bump_scale=60, grime=0.3),
    pyrolysis=material("pyrolysis", (0.22, 0.12, 0.05), 0.0, 0.8, chips=((0.1, 0.05, 0.02), (0.35, 0.2, 0.08), 260), bump=1.0, bump_scale=60, grime=0.3),
    oxidation=material("oxidation", (1.0, 0.45, 0.08), 0.0, 0.6, emission=(1.0, 0.33, 0.03), strength=12, bump=0.8, bump_scale=40, grime=0),
    reduction=material("reduction", (0.08, 0.06, 0.05), 0.0, 0.8, chips=((0.03, 0.02, 0.02), (0.12, 0.08, 0.06), 260), emission=(0.7, 0.12, 0.01), strength=2.5, bump=1.0, bump_scale=60, grime=0),
    grate=material("grate", (0.25, 0.24, 0.24), 0.8, 0.5, grime=0.5),
)
L_M = dict(
    floor=material("epoxy_floor", (0.26, 0.28, 0.29), 0.0, 0.22, var=0.14, var_scale=1.2, grime=0, bevel=0,
                   stain=((0.17, 0.18, 0.18), 1.8, 0.7), bump=0.08, bump_scale=30),
    wall=material("wall_paint", (0.72, 0.69, 0.6), 0.0, 0.82, var=0.05, grime=0.25, bevel=0, bump=0.05, bump_scale=200),
    ceiling=material("ceiling_tile", (0.85, 0.85, 0.83), 0.0, 0.9, var=0.03, grime=0, bevel=0, bump=0.3, bump_scale=300),
    tbar=material("ceiling_grid", (0.9, 0.9, 0.88), 0.2, 0.4, grime=0, bevel=0),
    panel_led=material("led_panel", (1, 1, 1), 0.0, 0.5, emission=(1.0, 0.98, 0.94), strength=5, grime=0, bevel=0),
    hood=material("hood_stainless", (0.72, 0.72, 0.7), 1.0, 0.28, var=0.12, var_scale=4, wavy=0.4, grime=0.15, bevel=0),
    flex=material("flex_duct", (0.8, 0.8, 0.8), 1.0, 0.3, var=0.1, wave=45, grime=0, bevel=0),
    bucket=material("blue_bucket", (0.06, 0.28, 0.62), 0.0, 0.42, var=0.08, sss=0.1, grime=0.35),
    water=material("dirty_water", (0.12, 0.07, 0.03), 0.0, 0.05, var=0.02, grime=0, bevel=0),
    can=material("hdpe_white", (0.86, 0.86, 0.83), 0.0, 0.48, var=0.08, sss=0.25, grime=0.3, bump=0.1, bump_scale=120),
    basin=material("red_plastic", (0.62, 0.04, 0.03), 0.0, 0.38, sss=0.1, grime=0.3),
    chips=material("wood_chips", (0.66, 0.5, 0.3), 0.0, 0.85, chips=((0.55, 0.4, 0.22), (0.82, 0.68, 0.46), 90), grime=0.25, bump=0.6, bump_scale=200),
    cable=material("cable_black", (0.02, 0.02, 0.022), 0.0, 0.55, grime=0, bevel=0),
    cove=material("cove_strip", (0.85, 0.85, 0.83), 0.0, 0.5, grime=0.3, bevel=0),
    window=material("window_glass", (0.9, 0.95, 0.95), 0.0, 0.03, transmission=1.0, ior=1.5, grime=0, bevel=0),
    alu=material("aluminium", (0.78, 0.78, 0.78), 1.0, 0.35, grime=0.1),
    backdrop=material("next_room", (0.9, 0.9, 0.88), 0.0, 0.8, emission=(1, 1, 1), strength=0.8, grime=0, bevel=0),
)

# =================================================================== mesh helpers (geometry baked in world space)
AX = {"x": (0, pi / 2, 0), "y": (pi / 2, 0, 0), "z": (0, 0, 0)}

def xf(bm, loc=(0, 0, 0), rot=(0, 0, 0), scale=None):
    mat = Matrix.Translation(Vector(loc)) @ Euler(rot).to_matrix().to_4x4()
    if scale: mat = mat @ Matrix.Diagonal((*scale, 1))
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)
    return bm

def place(bms, loc, rot=(0, 0, 0)):
    for b in bms: xf(b, loc, rot)
    return bms

def cyl(r, h, loc, axis="z", segs=48, r2=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r if r2 is None else r2, depth=h)
    return xf(bm, loc, AX[axis])

def box(size, loc, rot=(0, 0, 0)):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    return xf(bm, loc, rot, size)

def sphere(r, loc, segs=32, scale=(1, 1, 1)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=segs // 2, radius=r)
    return xf(bm, loc, (0, 0, 0), scale)

def tube(ro, ri, h, loc, axis="z", segs=48, ro2=None, ri2=None):
    bm = bmesh.new(); rings = []
    ro2 = ro if ro2 is None else ro2; ri2 = ri if ri2 is None else ri2
    for r, z in [(ro, -h / 2), (ro2, h / 2), (ri2, h / 2), (ri, -h / 2)]:
        rings.append([bm.verts.new((r * cos(2 * pi * i / segs), r * sin(2 * pi * i / segs), z)) for i in range(segs)])
    for k in range(4):
        a, b = rings[k], rings[(k + 1) % 4]
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return xf(bm, loc, AX[axis])

def torus(R, r, loc, axis="z", segs=48, rings=12):
    bm = bmesh.new(); grid = []
    for i in range(segs):
        a = 2 * pi * i / segs; row = []
        for j in range(rings):
            b = 2 * pi * j / rings
            row.append(bm.verts.new(((R + r * cos(b)) * cos(a), (R + r * cos(b)) * sin(a), r * sin(b))))
        grid.append(row)
    for i in range(segs):
        for j in range(rings):
            bm.faces.new((grid[i][j], grid[(i + 1) % segs][j], grid[(i + 1) % segs][(j + 1) % rings], grid[i][(j + 1) % rings]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return xf(bm, loc, AX[axis])

def merge(bms):
    out = bmesh.new(); tmp = D.meshes.new("_tmp")
    for b in bms:
        b.to_mesh(tmp); out.from_mesh(tmp); b.free()
    D.meshes.remove(tmp)
    return out

def ring_pts(center, axis, R, n, phase=0.0):
    c = Vector(center); pts = []
    for i in range(n):
        a = phase + 2 * pi * i / n
        off = {"x": Vector((0, R * cos(a), R * sin(a))), "y": Vector((R * cos(a), 0, R * sin(a))), "z": Vector((R * cos(a), R * sin(a), 0))}[axis]
        pts.append(c + off)
    return pts

def bolts(center, axis, R, n, h, rh=0.011, phase=pi / 12):
    return [cyl(rh, h, p, axis, segs=6) for p in ring_pts(center, axis, R, n, phase)]

def flange(center, axis, r, t, n=6, rb=None):
    return [cyl(r, t, center, axis)] + bolts(center, axis, rb or r * 0.8, n, t + 0.022)

def obj(name, bm, mat, bevel=0.0, segs=3, angle=35, cut=None, coll=None):
    me = D.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    me.set_sharp_from_angle(angle=radians(angle))
    o = D.objects.new(name, me); (coll or DEV).objects.link(o); me.materials.append(mat)
    if cut is not None:
        b = o.modifiers.new("cut", "BOOLEAN"); b.operation = "DIFFERENCE"; b.object = cut; CUT_MODS.append(b)
    if bevel:
        bv = o.modifiers.new("bevel", "BEVEL"); bv.width = bevel; bv.segments = segs
        bv.limit_method = "ANGLE"; bv.angle_limit = radians(40)
    return o

def lab(name, bm, mat, bevel=0.0, segs=3, angle=35):
    return obj(name, bm, mat, bevel, segs, angle, coll=LAB)

def cutter(name, bm):
    me = D.meshes.new(name); bm.to_mesh(me); bm.free()
    o = D.objects.new(name, me); CUT.objects.link(o)
    o.hide_render = True; o.hide_viewport = True; o.display_type = "WIRE"
    return o

def pipe(name, pts, r, mat, bend=0.12, coll=None):
    """swept round pipe/hose along a polyline with rounded elbows, converted to a mesh"""
    pts = [Vector(p) for p in pts]; out = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        rr = min(bend, (a - b).length * 0.45, (c - b).length * 0.45)
        p1 = b + (a - b).normalized() * rr; p2 = b + (c - b).normalized() * rr
        for k in range(13):
            t = k / 12; out.append((1 - t) ** 2 * p1 + 2 * (1 - t) * t * b + t * t * p2)
    out.append(pts[-1])
    cu = D.curves.new(name + "_c", "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("POLY"); sp.points.add(len(out) - 1)
    for p, v in zip(sp.points, out): p.co = (v.x, v.y, v.z, 1)
    cu.bevel_depth = r; cu.bevel_resolution = 6; cu.use_fill_caps = True; cu.twist_mode = "MINIMUM"
    co = D.objects.new(name + "_c", cu); scene.collection.objects.link(co)
    bpy.context.view_layer.update()
    me = D.meshes.new_from_object(co.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    D.objects.remove(co); D.curves.remove(cu)
    me.name = name
    for p in me.polygons: p.use_smooth = True
    o = D.objects.new(name, me); (coll or DEV).objects.link(o); me.materials.clear(); me.materials.append(mat)
    return o

def smooth_path(ctrl, n=60):
    """Catmull-Rom through control points (hoses lying on the floor)"""
    P = [Vector(p) for p in ctrl]; P = [P[0]] + P + [P[-1]]; out = []
    seg = max(2, n // (len(P) - 3))
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(seg):
            t = k / seg
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2])
    return out

def volute(center, r0, thick, out_h, rot=(0, 0, 0)):
    """centrifugal blower scroll, axis along y, outlet along +z before rotation"""
    pts = []
    for i in range(0, 61):
        th = 2 * pi * i / 60; r = r0 * (1 + 0.35 * th / (2 * pi))
        pts.append((r * cos(th), r * sin(th)))
    pts += [(1.35 * r0, out_h), (r0 * 0.98, out_h)]
    bm = bmesh.new()
    vs = [bm.verts.new((x, -thick / 2, z)) for x, z in pts]
    f = bm.faces.new(vs)
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    bmesh.ops.translate(bm, vec=(0, thick, 0), verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=[x for x in bm.faces if len(x.verts) > 4])
    return xf(bm, center, rot)

def motor_local(r, L):
    """IEC-style electric motor along local +x (shaft at +x, fan cover at -x), centred at origin"""
    bms = [cyl(r, L, (0, 0, 0), "x", 40)]
    for i in range(18):
        a = 2 * pi * i / 18; rr = r + 0.009
        if cos(a) < -0.75: continue          # under side (feet)
        bms.append(box((L * 0.9, 0.005, 0.02), (0, -rr * sin(a), rr * cos(a)), (a, 0, 0)))
    bms += [cyl(r * 1.03, 0.03, (L / 2, 0, 0), "x", 40), cyl(r * 1.03, 0.03, (-L / 2, 0, 0), "x", 40),
            cyl(r * 0.92, 0.13, (-(L / 2 + 0.07), 0, 0), "x", 40, r2=r * 1.0),
            cyl(0.014, 0.06, (L / 2 + 0.045, 0, 0), "x", 16),
            box((0.11, 0.1, 0.06), (0.02, 0, r + 0.035)), box((0.13, 0.11, 0.012), (0.02, 0, r + 0.068)),
            box((L * 0.7, r * 2.2, 0.014), (0, 0, -r - 0.03)), box((L * 0.5, r * 1.2, 0.03), (0, 0, -r - 0.012))]
    return bms

def valve_wheel(loc, axis="y", sign=-1, wheel=True):
    """small globe valve on a nipple out of a wall, red handwheel on top. returns (brass, red)"""
    c = Vector(loc); d = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0))}[axis] * sign
    br = [cyl(0.012, 0.06, c - d * 0.0 + d * 0.0, axis, 16), cyl(0.02, 0.07, c + d * 0.035, axis, 20),
          cyl(0.024, 0.014, c + d * 0.003, axis, 6), cyl(0.024, 0.014, c + d * 0.07, axis, 6),
          cyl(0.014, 0.04, c + d * 0.035 + Vector((0, 0, 0.03)), "z", 16), cyl(0.005, 0.04, c + d * 0.035 + Vector((0, 0, 0.06)), "z", 8)]
    rd = []
    if wheel:
        w = c + d * 0.035 + Vector((0, 0, 0.078))
        rd = [torus(0.028, 0.0055, w, "z", 28, 8), cyl(0.008, 0.012, w, "z", 12)]
        rd += [box((0.056, 0.006, 0.005), w, (0, 0, a)) for a in (0, pi / 3, 2 * pi / 3)]
    return br, rd

def clamp_door(r, stub=0.0):
    """round inspection door with hinged arm and eye-bolt, local normal +z (outward), centred at origin"""
    bms = [cyl(r, 0.016, (0, 0, 0.008), "z", 40), cyl(r * 0.55, 0.01, (0, 0, 0.02), "z", 32)]
    bms += bolts((0, 0, 0.012), "z", r * 0.82, 8, 0.024, 0.008)
    bms += [box((0.026, 2.5 * r, 0.02), (0, 0, 0.035)),
            box((0.05, 0.03, 0.05), (0, -1.25 * r - 0.015, 0.0)), cyl(0.007, 0.07, (0, -1.25 * r - 0.015, 0.02), "x", 12),
            box((0.05, 0.03, 0.04), (0, 1.25 * r + 0.015, -0.005)),
            cyl(0.007, 0.08, (0, 1.25 * r, 0.04), "z", 12), torus(0.016, 0.004, (0, 1.25 * r, 0.09), "x", 20, 8)]
    if stub:
        bms.append(cyl(r * 0.85, stub, (0, 0, -stub / 2), "z", 40))
        bms.append(cyl(r * 1.05, 0.012, (0, 0, -0.006), "z", 40))
    return bms

def bolted_plate(w, h, t=0.012, step=0.06):
    """rectangular cover plate, local normal +z, bolts round the edge"""
    bms = [box((w, h, t), (0, 0, t / 2))]
    nx, ny = max(2, int(w / step)), max(2, int(h / step))
    pts = [(-w / 2 + 0.02 + (w - 0.04) * i / nx, sy * (h / 2 - 0.02)) for i in range(nx + 1) for sy in (-1, 1)]
    pts += [(sx * (w / 2 - 0.02), -h / 2 + 0.02 + (h - 0.04) * j / ny) for j in range(1, ny) for sx in (-1, 1)]
    bms += [cyl(0.0085, 0.008, (x, y, t + 0.004), "z", 6) for x, y in pts]
    return bms

def top_flange(cx, cy, w, d, z, step=0.085):
    """bolted lid flange on top of a box"""
    bms = [box((w + 0.05, d + 0.05, 0.012), (cx, cy, z + 0.006))]
    nx, ny = int((w + 0.01) / step), int((d + 0.01) / step)
    pts = [(cx - w / 2 + w * i / nx, cy + sy * (d / 2 + 0.008)) for i in range(nx + 1) for sy in (-1, 1)]
    pts += [(cx + sx * (w / 2 + 0.008), cy - d / 2 + d * j / ny) for j in range(1, ny) for sx in (-1, 1)]
    bms += [cyl(0.009, 0.014, (x, y, z + 0.018), "z", 6) for x, y in pts]
    bms += [cyl(0.014, 0.003, (x, y, z + 0.013), "z", 16) for x, y in pts]
    return bms

BRASS, RED = [], []

# =================================================================== 1. GASIFIER
SEAM = 0.5
CUTTER = cutter("cut_reactor", box((1.0, 1.0, 2.6), (-0.5, -0.5, 0.06 + 1.3)))
obj("reactor", tube(0.38, 0.372, 1.92, (0, 0, 0.03 + 0.96), segs=96), M["reactor"], cut=CUTTER)
obj("reactor_lining", tube(0.372, 0.35, 1.92, (0, 0, 0.03 + 0.96), segs=96), M["refractory"], cut=CUTTER)
weld = [torus(0.381, 0.0055, (0, 0, SEAM), segs=128, rings=8)]
weld += [box((0.009, 0.004, 1.9), (0.381 * cos(radians(115)), 0.381 * sin(radians(115)), 0.99), (0, 0, radians(115)))]
obj("reactor_weld", merge(weld), M["weld"], cut=CUTTER)
obj("reactor_base", merge([tube(0.43, 0.3, 0.025, (0, 0, 0.0125), segs=96), torus(0.383, 0.007, (0, 0, 0.03), segs=96, rings=8)]), M["reactor"])
obj("reactor_rim", torus(0.377, 0.009, (0, 0, 1.95), segs=96, rings=10), M["bronze"], cut=CUTTER)
obj("lid_bracket", merge([box((0.12, 0.05, 0.14), (0, 0.4, 1.9)), box((0.14, 0.03, 0.03), (0, 0.41, 1.97))]), M["paint"], bevel=0.004)
lid_bm = merge([cyl(0.372, 0.012, (0, -0.39, 0.006), "z", 96), cyl(0.31, 0.006, (0, -0.39, 0.015), "z", 96),
                box((0.12, 0.03, 0.02), (0, -0.39 * 2 + 0.05, 0.03)), box((0.02, 0.03, 0.03), (-0.05, -0.39 * 2 + 0.05, 0.018)),
                box((0.02, 0.03, 0.03), (0.05, -0.39 * 2 + 0.05, 0.018)), cyl(0.012, 0.1, (0, 0.0, 0.01), "x", 16)])
lid = obj("reactor_cover", lid_bm, M["bronze"], bevel=0.002)
lid.location = (0, 0.39, 1.96)
LID_REST, LID_OPEN = -3.0, -78.0
lid.rotation_euler = (radians(LID_REST), 0, 0)
obj("zone_drying", cyl(0.345, 0.45, (0, 0, 1.45 + 0.225), segs=64), M["drying"], cut=CUTTER)
obj("zone_pyrolysis", cyl(0.345, 0.4, (0, 0, 1.05 + 0.2), segs=64), M["pyrolysis"], cut=CUTTER)
obj("zone_oxidation", cyl(0.22, 0.3, (0, 0, 0.75 + 0.15), segs=64, r2=0.345), M["oxidation"], cut=CUTTER)
obj("zone_reduction", cyl(0.33, 0.35, (0, 0, 0.4 + 0.175), segs=64, r2=0.22), M["reduction"], cut=CUTTER)
GRATE_CUT = cutter("cut_grate", merge([box((1.0, 1.0, 2.6), (-0.5, -0.5, 1.36))] + [cyl(0.026, 0.2, p, segs=12) for p in ring_pts((0, 0, 0.36), "z", 0.17, 8)] + [cyl(0.026, 0.2, (0, 0, 0.36), segs=12)]))
obj("grate", cyl(0.345, 0.03, (0, 0, 0.365), segs=64), M["grate"], cut=GRATE_CUT)
obj("ash_port", merge(place(clamp_door(0.085, stub=0.15), (-0.53, 0, 0.2), (0, -pi / 2, 0))), M["tan_steel"], bevel=0.002)
air = place(bolted_plate(0.13, 0.13, 0.012, 0.1), (-0.384, 0.12, 0.9), (0, -pi / 2, 0))
air += [cyl(0.024, 0.16, (-0.47, 0.12, 0.9), "x", 24), cyl(0.03, 0.016, (-0.555, 0.12, 0.9), "x", 6)]
obj("air_inlet", merge(air), M["tan_steel"], bevel=0.002)
obj("air_valve", merge([cyl(0.032, 0.07, (-0.6, 0.12, 0.9), "x", 24), sphere(0.034, (-0.6, 0.12, 0.9), 24),
                        cyl(0.028, 0.012, (-0.64, 0.12, 0.9), "x", 6), cyl(0.007, 0.04, (-0.6, 0.12, 0.94), "z", 12)]), M["brass"])
RED.append(box((0.03, 0.15, 0.01), (-0.6, 0.18, 0.962)))
obj("side_box", box((1.0, 0.54, 0.69), (0.8, 0, 0.375)), M["paint"], bevel=0.008)
obj("side_box_top", merge(top_flange(0.8, 0, 1.0, 0.54, 0.72)), M["paint"], bevel=0.002)
crank = bolted_plate(0.36, 0.17, 0.012, 0.055)
crank += [cyl(0.034, 0.02, (0.02, 0, 0.022), "z", 32)] + bolts((0.02, 0, 0.034), "z", 0.026, 4, 0.012, 0.007)
crank += [cyl(0.009, 0.07, (0.02, 0, 0.06), "z", 12), box((0.15, 0.02, 0.018), (-0.04, 0, 0.1), (0, 0, radians(-25))), cyl(0.011, 0.06, (-0.105, 0.03, 0.125), "z", 16)]
obj("side_crank", merge(place(crank, (0.5, -0.272, 0.47), (pi / 2, 0, 0))), M["tan_steel"], bevel=0.002)
obj("side_hatch", merge(place(clamp_door(0.075), (1.05, -0.272, 0.25), (pi / 2, 0, 0))), M["tan_steel"], bevel=0.002)
obj("pipe_ab", merge(flange((1.29, 0, 0.62), "x", 0.09, 0.02, 6)), M["paint"])

# =================================================================== 2. COOLING / WASHING BOX + BLOWER
WX, WW, WD, WZ0, WZ1 = 1.8, 1.0, 0.8, 0.06, 1.26
obj("washer", box((WW, WD, WZ1 - WZ0), (WX, 0, (WZ0 + WZ1) / 2)), M["paint"], bevel=0.008)
obj("washer_lid", merge(top_flange(WX, 0, WW, WD, WZ1)), M["paint"], bevel=0.002)
obj("washer_feet", merge([box((WW, 0.06, 0.06), (WX, y, 0.03)) for y in (-0.36, 0.36)] + [box((0.06, WD, 0.06), (x, 0, 0.03)) for x in (1.33, 2.27)]), M["dark_steel"], bevel=0.004)
GR_CUT = cutter("cut_grille", merge([box((0.007, 0.2, 0.11), (WX - 0.4 + 0.0125 * i, -0.43, 1.135)) for i in range(65)]))
obj("washer_grille", box((0.88, 0.06, 0.17), (WX, -0.43, 1.135)), M["paint"], bevel=0.004, cut=GR_CUT)
obj("washer_grille_back", box((0.82, 0.01, 0.12), (WX, -0.404, 1.135)), M["black"])
frame = [box((0.88, 0.045, 0.045), (WX, -0.422, 1.0)), box((0.045, 0.045, 0.82), (1.38, -0.422, 0.6)), box((0.045, 0.045, 0.82), (2.22, -0.422, 0.6))]
obj("washer_frame", merge(frame), M["paint"], bevel=0.004)
TROUGH_CUT = cutter("cut_trough", box((0.74, 0.18, 0.2), (WX, -0.53, 0.6)))
obj("washer_trough", box((0.78, 0.24, 0.2), (WX, -0.52, 0.5)), M["paint"], bevel=0.005, cut=TROUGH_CUT)
FAN_C = Vector((1.85, -0.5, 0.79))
obj("fan", merge([volute(FAN_C, 0.1, 0.12, 0.15, (0, pi / 2, 0)), cyl(0.06, 0.06, FAN_C + Vector((0, 0.085, 0)), "y", 32),
                  cyl(0.075, 0.012, FAN_C + Vector((0, 0.11, 0)), "y", 32), cyl(0.04, 0.02, FAN_C + Vector((0.15, 0, -0.1165)), "x", 24)]),
    M["teal"], bevel=0.004, angle=50)
pipe("fan_outlet", [FAN_C + Vector((0.15, 0, -0.1165)), FAN_C + Vector((0.27, 0, -0.1165)), Vector((FAN_C.x + 0.27, -0.4, FAN_C.z - 0.1165))], 0.034, M["paint"], bend=0.07)
obj("fan_motor", merge(place(motor_local(0.07, 0.22), FAN_C + Vector((0, -0.215, 0.0)), (0, 0, pi / 2))), M["blue"], bevel=0.003)
obj("fan_shelf", merge([box((0.3, 0.26, 0.012), (FAN_C.x, -0.58, 0.606)), box((0.02, 0.2, 0.08), (FAN_C.x - 0.06, -0.55, 0.65)),
                        box((0.02, 0.2, 0.08), (FAN_C.x + 0.06, -0.55, 0.65))]), M["paint"], bevel=0.002)
for x in (1.52, 2.08):
    b, r_ = valve_wheel((x, -0.4, 0.16), "y", -1); BRASS.extend(b); RED.extend(r_)
b, r_ = valve_wheel((2.0, -0.64, 0.46), "y", -1); BRASS.extend(b); RED.extend(r_)
obj("sight_glass", merge([cyl(0.022, 0.03, (2.27, -0.43, 0.28), "z", 16), cyl(0.022, 0.03, (2.27, -0.43, 0.84), "z", 16),
                          box((0.03, 0.03, 0.03), (2.27, -0.415, 0.28)), box((0.03, 0.03, 0.03), (2.27, -0.415, 0.84))]), M["chrome"])
obj("sight_tube", cyl(0.012, 0.53, (2.27, -0.43, 0.56), "z", 16), M["glass"])
obj("ctrl_box", box((0.32, 0.12, 0.13), (1.5, 0.15, 1.345)), M["white_cab"], bevel=0.008)
obj("ctrl_buttons", merge([cyl(0.014, 0.016, (1.39 + 0.07 * i, 0.088, 1.35), "y", 20) for i in range(4)]), M["green_btn"])
obj("ctrl_rings", merge([cyl(0.019, 0.008, (1.39 + 0.07 * i, 0.091, 1.35), "y", 20) for i in range(4)]), M["chrome"])

# =================================================================== 3. FILTER BOX + SECOND BLOWER
FX, FW, FD = 2.98, 0.95, 0.75
obj("pipe_bc", merge([cyl(0.055, 0.21, (2.4, 0, 0.6), "x", 32)] + flange((2.315, 0, 0.6), "x", 0.09, 0.02, 6) + flange((2.49, 0, 0.6), "x", 0.09, 0.02, 6)), M["paint"], bevel=0.002)
obj("filter_box", box((FW, FD, 1.3), (FX, 0, 0.75)), M["paint"], bevel=0.008)
obj("filter_lid", merge(top_flange(FX, 0, FW, FD, 1.4)), M["paint"], bevel=0.002)
obj("filter_feet", merge([box((0.05, 0.05, 0.1), (FX + sx * 0.42, sy * 0.32, 0.05)) for sx in (-1, 1) for sy in (-1, 1)]), M["dark_steel"], bevel=0.003)
PUMP_C = Vector((3.12, -0.455, 0.88))
obj("pump_disk", merge([volute(PUMP_C, 0.1, 0.12, 0.15, (0, pi / 2, 0)), cyl(0.06, 0.06, PUMP_C + Vector((0, 0.07, 0)), "y", 32),
                        cyl(0.04, 0.02, PUMP_C + Vector((0.15, 0, -0.1165)), "x", 24)]), M["teal"], bevel=0.004, angle=50)
pipe("pump_outlet", [PUMP_C + Vector((0.15, 0, -0.1165)), PUMP_C + Vector((0.24, 0, -0.1165)), Vector((PUMP_C.x + 0.24, -0.375, PUMP_C.z - 0.1165))], 0.034, M["paint"], bend=0.06)
obj("pump_motor", merge(place(motor_local(0.07, 0.22), PUMP_C + Vector((0, -0.215, 0)), (0, 0, pi / 2))), M["blue"], bevel=0.003)
obj("pump_bracket", merge([box((0.04, 0.3, 0.012), (PUMP_C.x + sx * 0.08, -0.52, PUMP_C.z - 0.11)) for sx in (-1, 1)]), M["paint"], bevel=0.002)
obj("filter_access", merge(place(bolted_plate(0.42, 0.26, 0.012, 0.06), (2.78, -0.376, 0.33), (pi / 2, 0, 0))), M["tan_steel"], bevel=0.002)
b, r_ = valve_wheel((2.62, -0.375, 0.16), "y", -1); BRASS.extend(b); RED.extend(r_)
obj("gauge_filter", merge([cyl(0.052, 0.03, (2.68, -0.395, 1.2), "y", 40), cyl(0.008, 0.04, (2.68, -0.395, 1.135), "z", 12)]), M["chrome"])
obj("gauge_filter_face", cyl(0.046, 0.004, (2.68, -0.411, 1.2), "y", 40), M["gauge"])
obj("gauge_needle", box((0.003, 0.002, 0.036), (2.674, -0.414, 1.208), (0, radians(30), 0)), M["black"])
for y in (-0.2, 0.2):
    b, _ = valve_wheel((2.7, y, 1.42), "y", 1, wheel=False); BRASS.extend(b)
obj("funnel_stand", merge([cyl(0.006, 0.4, (3.2, 0.22, 1.62), "z", 12), box((0.14, 0.1, 0.01), (3.2, 0.22, 1.42)), torus(0.05, 0.004, (3.2, 0.16, 1.7), "z", 24, 6)]), M["chrome"])
obj("funnel", merge([sphere(0.06, (3.2, 0.16, 1.77), 32, (1, 1, 1.4)), cyl(0.006, 0.18, (3.2, 0.16, 1.6), "z", 12), cyl(0.012, 0.05, (3.2, 0.16, 1.87), "z", 16)]), M["glass"])
pipe("pipe_cd", [(3.455, 0, 1.25), (3.55, 0, 1.25), (3.55, 0, 0.4), (3.67, 0, 0.4)], 0.032, M["stainless"], bend=0.07)
obj("pipe_cd_valve", merge([cyl(0.04, 0.08, (3.55, 0, 0.8), "z", 24), sphere(0.042, (3.55, 0, 0.8), 24), cyl(0.007, 0.05, (3.55, -0.05, 0.8), "y", 12)]), M["brass"])
RED.append(box((0.012, 0.14, 0.02), (3.55, -0.13, 0.8)))

# =================================================================== 4. FINE-FILTER COLUMN (stainless)
obj("fine_filter", cyl(0.21, 0.98, (3.88, 0, 0.57), segs=96), M["stainless"])
obj("fine_top", merge([sphere(0.21, (3.88, 0, 1.06), 64, (1, 1, 0.35)), cyl(0.04, 0.06, (3.88, 0, 1.15), segs=24)]), M["stainless"])
obj("fine_base", merge([tube(0.27, 0.15, 0.05, (3.88, 0, 0.055), segs=64)] + bolts((3.88, 0, 0.085), "z", 0.245, 8, 0.02)), M["stainless"])
bands = []
for z in (0.95, 0.6, 0.25):
    bands += [torus(0.214, 0.008, (3.88, 0, z), segs=96, rings=8), box((0.03, 0.03, 0.04), (3.88, -0.225, z)), cyl(0.006, 0.07, (3.88, -0.235, z), "x", 8)]
obj("fine_boxes", merge(bands), M["chrome"])
obj("fine_legs", merge([cyl(0.02, 0.08, p, segs=12) for p in ring_pts((3.88, 0, 0.04), "z", 0.22, 3)]), M["stainless"])

# =================================================================== 5. GAS ENGINE-GENERATOR (open frame) + CONTROL CABINET
pipe("hose", [(3.88, 0, 1.12), (3.88, 0, 1.3), (4.3, 0, 1.3), (4.48, 0, 0.8), (4.62, 0, 0.62)], 0.032, M["hose"], bend=0.16)
obj("hose_clamps", merge([cyl(0.04, 0.02, (3.88, 0, 1.16), "z", 32), cyl(0.04, 0.02, (4.47, 0, 0.83), "z", 32)]), M["chrome"])
GX = 5.05
FORK = cutter("cut_fork", merge([box((0.18, 1.0, 0.06), (x, 0, 0.05)) for x in (4.75, 5.35)]))
obj("genset_frame", merge([box((1.2, 0.08, 0.1), (GX, y, 0.05)) for y in (-0.36, 0.36)] + [box((0.08, 0.8, 0.1), (x, 0, 0.05)) for x in (4.49, 5.61)]
                          + [box((1.1, 0.7, 0.006), (GX, 0, 0.097))]), M["black"], bevel=0.004, cut=FORK)
cage = []
for x in (4.5, 5.6):
    for y in (-0.36, 0.36):
        cage.append(box((0.04, 0.04, 0.9), (x, y, 0.55)))
cage += [box((1.14, 0.04, 0.04), (GX, y, 1.0)) for y in (-0.36, 0.36)] + [box((0.04, 0.76, 0.04), (x, 0, 1.0)) for x in (4.5, 5.6)]
cage += [box((0.04, 0.76, 0.04), (GX, 0, 1.0)), torus(0.035, 0.009, (GX, 0, 1.06), "x", 24, 8)]
obj("genset_cage", merge(cage), M["red_frame"], bevel=0.004)
obj("genset", merge([box((0.42, 0.38, 0.36), (5.2, 0.06, 0.4)), box((0.36, 0.3, 0.12), (5.2, 0.06, 0.64)),
                     cyl(0.2, 0.12, (4.94, 0.06, 0.38), "x", 48), cyl(0.04, 0.12, (5.2, -0.16, 0.52), "y", 20)]), M["engine"], bevel=0.008)
obj("genset_rocker", box((0.38, 0.22, 0.07), (5.2, 0.06, 0.735)), M["red_frame"], bevel=0.015)
obj("genset_oilfilter", cyl(0.045, 0.1, (5.34, -0.16, 0.34), "y", 32), M["yellow"], bevel=0.003)
alt = [cyl(0.18, 0.34, (4.7, 0.06, 0.38), "x", 48)]
alt += [box((0.3, 0.006, 0.02), (4.7, 0.06 - 0.188 * sin(a), 0.38 + 0.188 * cos(a)), (a, 0, 0)) for a in [2 * pi * i / 24 for i in range(24)]]
alt += [box((0.06, 0.3, 0.05), (4.7, 0.06, 0.18))]
obj("genset_alternator", merge(alt), M["engine"], bevel=0.003)
RAD_CUT = cutter("cut_radiator", merge([box((0.2, 0.006, 0.5), (5.56, -0.25 + 0.0125 * i, 0.5)) for i in range(41)]))
obj("genset_radiator", box((0.07, 0.62, 0.62), (5.56, 0, 0.5)), M["black"], bevel=0.004, cut=RAD_CUT)
obj("genset_rad_core", box((0.02, 0.56, 0.52), (5.55, 0, 0.5)), M["dark_steel"])
obj("exhaust", merge([cyl(0.07, 0.36, (5.3, 0.18, 1.08), "x", 40), cyl(0.035, 0.28, (5.4, 0.18, 1.14), "z", 24), cyl(0.045, 0.015, (5.4, 0.18, 1.275), "z", 24),
                      cyl(0.02, 0.32, (5.2, 0.18, 0.88), "z", 16)]), M["dark_steel"], bevel=0.003)
obj("gas_inlet", merge(flange((4.6, 0, 0.62), "x", 0.05, 0.016, 4)), M["brass"])
CABX, CABY, CABZ = 4.75, -0.25, 0.78
obj("panel", box((0.5, 0.28, 0.75), (CABX, CABY, CABZ)), M["white_cab"], bevel=0.008)
obj("panel_legs", merge([box((0.04, 0.04, 0.32), (x, CABY, 0.25)) for x in (4.55, 4.95)]), M["white_cab"], bevel=0.003)
disp_img = os.path.join(HERE, "display.png")
if os.path.exists(disp_img):   # controller screen image, mapped with generated coords (x across, z up)
    nt = M["display"].node_tree; pr = nt.nodes["Principled BSDF"]
    gco = nt.nodes.new("ShaderNodeTexCoord").outputs["Generated"]
    sxyz = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(gco, sxyz.inputs[0])
    cxyz = nt.nodes.new("ShaderNodeCombineXYZ"); nt.links.new(sxyz.outputs["X"], cxyz.inputs["X"]); nt.links.new(sxyz.outputs["Z"], cxyz.inputs["Y"])
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = D.images.load(disp_img); nt.links.new(cxyz.outputs[0], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], pr.inputs["Emission Color"]); pr.inputs["Emission Strength"].default_value = 1.6
obj("panel_display", box((0.32, 0.006, 0.21), (CABX, -0.392, 0.92)), M["display"])
obj("panel_bezel", box((0.35, 0.004, 0.24), (CABX, -0.3905, 0.92)), M["black"])
obj("panel_buttons", merge([cyl(0.014, 0.018, (4.6 + 0.06 * i, -0.395, 0.72), "y", 20) for i in (0, 2)]), M["green_btn"])
RED.append(merge([cyl(0.014, 0.018, (4.66, -0.395, 0.72), "y", 20), cyl(0.026, 0.025, (4.9, -0.405, 0.6), "y", 32), sphere(0.026, (4.9, -0.415, 0.6), 24, (1, 0.5, 1))]))
obj("estop_plate", box((0.08, 0.004, 0.08), (4.9, -0.391, 0.6)), M["yellow"])
obj("led_green", sphere(0.009, (4.6, -0.392, 0.79), 16), M["led_green"])
obj("led_amber", sphere(0.009, (4.66, -0.392, 0.79), 16), M["led_amber"])
tri = bmesh.new(); vs = [tri.verts.new(v) for v in ((-0.045, 0, -0.035), (0.045, 0, -0.035), (0, 0, 0.042))]; tri.faces.new(vs)
xf(tri, (4.62, -0.3915, 0.54)); obj("warning_label", tri, M["yellow"])
obj("panel_handle", merge([box((0.016, 0.02, 0.11), (4.97, -0.402, 0.82)), cyl(0.016, 0.012, (4.97, -0.396, 0.9), "y", 16)]), M["chrome"], bevel=0.003)
obj("panel_hinges", merge([cyl(0.01, 0.05, (4.505, -0.392, z), "z", 12) for z in (0.55, 1.0)]), M["chrome"])

obj("valves_brass", merge(BRASS), M["brass"], bevel=0.0015)
obj("valves_red", merge(RED), M["red"], bevel=0.0015)

# ------------------------------------------------- electricity out (website only)
WEB_ONLY.append(pipe("cable", [(5.6, 0.25, 0.3), (6.1, 0.25, 0.3), (6.1, 0.25, 0.05)], 0.02, M["rubber"], bend=0.06))
WEB_ONLY.append(obj("load_box", box((0.3, 0.22, 0.42), (6.25, 0.25, 0.23)), M["white_cab"], bevel=0.01))
WEB_ONLY.append(obj("lamp_post", merge([cyl(0.025, 0.7, (6.25, 0.25, 0.79), segs=24), cyl(0.06, 0.03, (6.25, 0.25, 1.32), segs=32, r2=0.03)]), M["black"]))
WEB_ONLY.append(obj("lamp", sphere(0.1, (6.25, 0.25, 1.2), 32), M["lamp"]))

# =================================================================== THE LAB
X0, X1, Y0, Y1, H = -1.9, 7.3, -5.5, 1.5, 3.0
lab("floor", box((X1 - X0 + 0.4, Y1 - Y0 + 0.4, 0.02), ((X0 + X1) / 2, (Y0 + Y1) / 2, -0.01)), L_M["floor"])
lab("walls", merge([box((X1 - X0, 0.1, H), ((X0 + X1) / 2, Y1 + 0.05, H / 2)), box((0.1, Y1 - Y0, H), (X0 - 0.05, (Y0 + Y1) / 2, H / 2)),
                    box((X1 - X0, 0.1, H), ((X0 + X1) / 2, Y0 - 0.05, H / 2)), box((0.1, Y1 - Y0, 1.0), (X1 + 0.05, (Y0 + Y1) / 2, 0.5)),
                    box((0.1, Y1 - Y0, 0.25), (X1 + 0.05, (Y0 + Y1) / 2, H - 0.125))]), L_M["wall"])
lab("cove", merge([box((X1 - X0, 0.03, 0.1), ((X0 + X1) / 2, Y1 - 0.015, 0.05)), box((0.03, Y1 - Y0, 0.1), (X0 + 0.015, (Y0 + Y1) / 2, 0.05))]), L_M["cove"])
glass = lab("partition_glass", box((0.012, Y1 - Y0, H - 1.25), (X1 + 0.02, (Y0 + Y1) / 2, 1.0 + (H - 1.25) / 2)), L_M["window"])
glass.visible_shadow = False
lab("partition_frame", merge([box((0.06, 0.05, H - 1.25), (X1, y, 1.0 + (H - 1.25) / 2)) for y in [Y0 + i * 1.4 for i in range(6)]]
                             + [box((0.06, Y1 - Y0, 0.05), (X1, (Y0 + Y1) / 2, z)) for z in (1.0, H - 0.25)]), L_M["alu"])
nr = lab("next_room", box((0.05, 12, 4), (X1 + 2.5, (Y0 + Y1) / 2, 2)), L_M["backdrop"])
nr.visible_diffuse = False
lab("ceiling", box((X1 - X0 + 0.4, Y1 - Y0 + 0.4, 0.02), ((X0 + X1) / 2, (Y0 + Y1) / 2, H + 0.01)), L_M["ceiling"])
grid = [box((0.024, Y1 - Y0, 0.012), (x, (Y0 + Y1) / 2, H - 0.006)) for x in [X0 + 0.6 * i for i in range(1, 16)]]
grid += [box((X1 - X0, 0.024, 0.012), ((X0 + X1) / 2, y, H - 0.006)) for y in [Y0 + 0.6 * i for i in range(1, 12)]]
lab("ceiling_grid", merge(grid), L_M["tbar"])
PANELS = [(x, y) for x in (-0.8, 1.6, 4.0, 6.4) for y in (-2.9, -0.5)]
for i, (x, y) in enumerate(PANELS):
    pnl = lab(f"led_panel_{i}", box((0.58, 1.18, 0.012), (x, y, H - 0.014)), L_M["panel_led"])
    pnl.visible_diffuse = False; pnl.visible_shadow = False; pnl.visible_transmission = False
lab("ac_diffuser", merge([box((0.58, 0.58, 0.012), (2.8, -1.7, H - 0.012))] + [box((0.5 - 0.12 * k, 0.5 - 0.12 * k, 0.006), (2.8, -1.7, H - 0.02 - 0.012 * k)) for k in range(4)]), L_M["tbar"], bevel=0.002)
lab("smoke_detector", cyl(0.06, 0.035, (1.0, -1.9, H - 0.018), "z", 32), L_M["tbar"], bevel=0.004)

def hood(name, cx, cy, w, d, z0=2.32, skirt=0.14, tw=0.42, td=0.36, z1=2.62):
    bm = bmesh.new()
    def rect(w_, d_, z): return [bm.verts.new((cx + sx * w_ / 2, cy + sy * d_ / 2, z)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    a = rect(w, d, z0); b = rect(w, d, z0 + skirt); c = rect(tw, td, z1)
    for r1, r2 in ((a, b), (b, c)):
        for i in range(4): bm.faces.new((r1[i], r1[(i + 1) % 4], r2[(i + 1) % 4], r2[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = lab(name, bm, L_M["hood"], angle=20)
    s = o.modifiers.new("thick", "SOLIDIFY"); s.thickness = 0.004; s.offset = 0
    lab(name + "_collar", merge([box((tw + 0.01, td + 0.01, 0.05), (cx, cy, z1 + 0.025)), cyl(0.11, 0.06, (cx, cy, z1 + 0.08), "z", 40)]), L_M["hood"], bevel=0.002)
    pipe(name + "_duct", [(cx, cy, z1 + 0.1), (cx, cy, 2.84), (cx + 0.25, cy + 0.35, 2.93), (cx + 0.25, cy + 0.35, H)], 0.105, L_M["flex"], bend=0.1, coll=LAB)
    lab(name + "_rods", merge([cyl(0.005, H - z1, (cx + sx * (tw / 2 - 0.02), cy + sy * (td / 2 - 0.02), (H + z1) / 2), "z", 8) for sx in (-1, 1) for sy in (-1, 1)]), L_M["alu"])
hood("hood_gasifier", 0.55, 0.05, 1.5, 1.15)
hood("hood_washer", 2.2, 0.05, 1.45, 1.1)
hood("hood_filter", 3.75, 0.05, 1.3, 1.05)
hood("hood_genset", 5.25, 0.05, 1.4, 1.1)
lab("wall_box", box((0.36, 0.16, 0.48), (-0.9, Y1 - 0.08, 1.62)), M["white_cab"], bevel=0.01)
lab("wall_box_btn", merge([cyl(0.013, 0.015, (-1.0, Y1 - 0.165, 1.75 - 0.06 * i), "y", 16) for i in range(4)]), M["green_btn"])
lab("wall_box_btn_red", merge([cyl(0.013, 0.015, (-0.94, Y1 - 0.165, 1.75 - 0.06 * i), "y", 16) for i in range(4)]), M["red"])
pipe("conduit", [(-0.82, Y1 - 0.04, 1.86), (-0.82, Y1 - 0.04, H)], 0.012, L_M["alu"], coll=LAB)
pipe("wall_cable", [(-0.96, Y1 - 0.05, 1.38), (-0.96, Y1 - 0.05, 0.4), (-0.96, Y1 - 0.25, 0.02), (0.3, 0.9, 0.02), (1.4, 0.55, 0.02), (1.45, 0.41, 0.12)], 0.018, L_M["cable"], bend=0.25, coll=LAB)

def bucket(name, cx, cy):
    bms = [tube(0.165, 0.158, 0.42, (0, 0, 0.21), segs=64, ro2=0.205, ri2=0.198), cyl(0.165, 0.008, (0, 0, 0.004), "z", 64),
           torus(0.207, 0.009, (0, 0, 0.418), segs=64, rings=10), torus(0.201, 0.006, (0, 0, 0.36), segs=64, rings=8)]
    bms += [box((0.03, 0.03, 0.05), (sx * 0.2, 0, 0.38)) for sx in (-1, 1)]
    lab(name, merge(place(bms, (cx, cy, 0))), L_M["bucket"])
    lab(name + "_water", cyl(0.19, 0.004, (cx, cy, 0.31), "z", 64), L_M["water"])
bucket("bucket", 1.45, -1.0)
pipe("drain_hose", [(1.52, -0.47, 0.16), (1.52, -0.62, 0.08), (1.48, -0.78, 0.03), (1.42, -0.92, 0.25), (1.43, -0.98, 0.44), (1.45, -1.02, 0.3)], 0.016, M["rubber"], bend=0.08, coll=LAB)

def jerrycan(name, cx, cy, rz):
    bms = [box((0.25, 0.16, 0.31), (0, 0, 0.155)), box((0.03, 0.03, 0.05), (-0.06, 0, 0.33)), box((0.03, 0.03, 0.05), (0.04, 0, 0.33)),
           box((0.13, 0.03, 0.025), (-0.01, 0, 0.36)), cyl(0.024, 0.03, (0.085, 0, 0.325), "z", 24), cyl(0.028, 0.02, (0.085, 0, 0.345), "z", 24)]
    lab(name, merge(place(bms, (cx, cy, 0), (0, 0, rz))), L_M["can"], bevel=0.02, segs=4)
jerrycan("jerrycan_a", 0.55, -1.2, 0.3)
jerrycan("jerrycan_b", 0.85, -1.42, -0.2)

def chip_pile(name, cx, cy, R, h, n, z0=0.0):
    bm = bmesh.new()
    for _ in range(n):
        rr = R * math.sqrt(random.random()); a = random.random() * 2 * pi
        z = z0 + h * (1 - (rr / R) ** 2) + random.uniform(-0.004, 0.004)
        res = bmesh.ops.create_cube(bm, size=1)
        sx, sy, sz = random.uniform(0.012, 0.03), random.uniform(0.006, 0.014), random.uniform(0.002, 0.004)
        mat = Matrix.Translation((cx + rr * cos(a), cy + rr * sin(a), z)) @ Euler((random.uniform(-0.6, 0.6), random.uniform(-0.6, 0.6), random.uniform(0, pi))).to_matrix().to_4x4() @ Matrix.Diagonal((sx, sy, sz, 1))
        bmesh.ops.transform(bm, matrix=mat, verts=res["verts"])
    lab(name, bm, L_M["chips"], angle=20)
lab("basin", merge([tube(0.2, 0.193, 0.15, (-0.6, -1.3, 0.075), segs=64, ro2=0.27, ri2=0.263), cyl(0.2, 0.008, (-0.6, -1.3, 0.004), "z", 64),
                    torus(0.272, 0.01, (-0.6, -1.3, 0.15), segs=64, rings=10)]), L_M["basin"])
lab("basin_fill", cyl(0.245, 0.1, (-0.6, -1.3, 0.07), "z", 64), L_M["chips"])
chip_pile("basin_chips", -0.6, -1.3, 0.245, 0.05, 1400, z0=0.12)
chip_pile("floor_chips", -0.35, -1.0, 0.25, 0.0, 60, z0=0.003)
for k, (pts, rad, mt) in enumerate([
    ([(2.65, -0.38, 1.3), (2.6, -0.6, 1.0), (2.75, -0.8, 0.3), (3.0, -0.95, 0.025), (3.7, -1.1, 0.025), (4.3, -0.9, 0.025), (4.4, -0.55, 0.025), (3.9, -0.6, 0.025), (3.6, -0.85, 0.025), (4.1, -1.2, 0.025), (4.8, -1.3, 0.025)], 0.022, M["hose"]),
    ([(3.45, -0.3, 1.0), (3.6, -0.5, 0.6), (3.5, -0.7, 0.02), (3.2, -1.2, 0.02), (3.8, -1.45, 0.02), (4.5, -1.1, 0.02), (4.6, -0.7, 0.02), (5.2, -0.75, 0.02)], 0.018, M["copper_hose"]),
    ([(2.9, 0.38, 1.1), (2.95, 0.55, 0.6), (3.2, 0.7, 0.025), (4.0, 0.75, 0.025), (4.6, 0.55, 0.025), (4.55, 0.4, 0.3)], 0.02, M["hose"])]):
    pipe(f"lab_hose_{k}", smooth_path(pts, 90), rad, mt, bend=0.02, coll=LAB)

# =================================================================== lights, world, cameras
world = D.worlds.new("world"); scene.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.6, 0.62, 0.65, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.05

def light(name, kind, loc, energy, size=1.0, size_y=None, rot=(0, 0, 0), target=None, color=(1, 1, 1)):
    ld = D.lights.new(name, kind); ld.energy = energy; ld.color = color
    if kind == "AREA":
        ld.shape = "RECTANGLE"; ld.size = size; ld.size_y = size_y or size
    o = D.objects.new(name, ld); LAB.objects.link(o); o.location = loc
    if target is not None:
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    else:
        o.rotation_euler = rot
    return o

for i, (x, y) in enumerate(PANELS):
    light(f"panel_light_{i}", "AREA", (x, y, H - 0.03), 95, 0.58, 1.18, color=(1.0, 0.97, 0.92))
light("window_light", "AREA", (X1 + 1.6, -2.0, 1.9), 900, 6.5, 2.2, target=(0, -2.0, 1.0), color=(1.0, 0.98, 0.95))
light("bounce_front", "AREA", (2.7, Y0 + 0.3, 1.6), 250, 6, 2, target=(2.7, 0, 1.2), color=(1.0, 0.96, 0.9))

def camera(name, loc, target, lens=26, fstop=None, focus=None):
    cd = D.cameras.new(name); cd.lens = lens; cd.sensor_width = 36
    o = D.objects.new(name, cd); LAB.objects.link(o); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if fstop:
        cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop
        cd.dof.focus_distance = (Vector(focus or target) - Vector(loc)).length
    return o

SHOTS = [   # (name, camera, cutaway?)
    ("real_hero", camera("cam_real_hero", (-1.35, -1.45, 1.52), (2.7, 0.45, 0.82), 22, 5.6, (0, -0.2, 0.9)), False),
    ("real_wide", camera("cam_real_wide", (2.4, -5.15, 1.62), (2.4, 0, 1.0), 20), False),
    ("real_detail", camera("cam_real_detail", (-0.62, -1.12, 0.78), (0.2, -0.25, 0.36), 30, 3.2, (0.35, -0.27, 0.42)), False),
    ("real_cleaning", camera("cam_real_cleaning", (4.9, -2.5, 1.55), (2.3, 0.1, 0.8), 24, 6.0, (3.1, -0.45, 0.88)), False),
    ("real_genset", camera("cam_real_genset", (3.75, -2.15, 1.35), (5.05, 0, 0.7), 26, 5.6, (4.75, -0.4, 0.85)), False),
    ("cutaway", camera("cam_cutaway", (-1.55, -2.25, 1.6), (0.0, 0, 0.95), 36), True),
]
scene.camera = SHOTS[0][1]

def set_cut(on):
    for b in CUT_MODS:
        b.show_viewport = on; b.show_render = on
    for n in ("zone_drying", "zone_pyrolysis", "zone_oxidation", "zone_reduction"):
        D.objects[n].hide_render = not on

# the opening cutters also cut the grate/grille etc. — only the reactor parts use CUTTER/GRATE_CUT; keep the others always on
for b in list(CUT_MODS):
    if b.object not in (CUTTER, GRATE_CUT):
        CUT_MODS.remove(b)
set_cut(False)
for o in WEB_ONLY: o.hide_render = True

r = scene.render
scene.view_settings.view_transform = "AgX"
try: scene.view_settings.look = "AgX - Medium High Contrast"
except Exception as e: print("look", e)
scene.view_settings.exposure = -1.1
r.engine = "CYCLES"; r.resolution_x = 1920; r.resolution_y = 1080; r.film_transparent = False
scene.cycles.samples = 256; scene.cycles.adaptive_threshold = 0.008; scene.cycles.use_denoising = True
scene.cycles.max_bounces = 10; scene.cycles.glossy_bounces = 6; scene.cycles.transmission_bounces = 10
scene.cycles.caustics_reflective = False; scene.cycles.caustics_refractive = False
scene.cycles.sample_clamp_indirect = 8
try:
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"; prefs.get_devices()
    for d in prefs.devices: d.use = True
    scene.cycles.device = "GPU"
except Exception as e:
    print("GPU setup failed, CPU render:", e)

out_blend = os.path.join(HERE, "gasifier.blend")
bpy.ops.wm.save_as_mainfile(filepath=out_blend, compress=True)
print("saved", out_blend)

if "--render" in ARGS:
    os.makedirs(OUT, exist_ok=True)
    if PREVIEW:
        scene.cycles.samples = 48; r.resolution_percentage = 50
    for key, cam, cut in SHOTS:
        if ONLY and key not in ONLY: continue
        set_cut(cut)
        lid.rotation_euler = (radians(-20 if cut else LID_REST), 0, 0)
        scene.camera = cam
        r.filepath = os.path.join(OUT, f"{key}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", r.filepath)
    set_cut(False); lid.rotation_euler = (radians(LID_REST), 0, 0)

if "--glb" in ARGS:
    # website: device only, reactor cut open, lid swung open, plain material factors (procedural nodes are render-only)
    set_cut(True)
    lid.rotation_euler = (radians(LID_OPEN), 0, 0)
    for m in D.materials:
        if not m.use_nodes: continue
        p = m.node_tree.nodes.get("Principled BSDF")
        if p is None: continue
        for name in ("Normal", "Roughness", "Base Color", "Metallic", "Emission Color"):
            for l in list(p.inputs[name].links): m.node_tree.links.remove(l)
    bpy.ops.object.select_all(action="DESELECT")
    for o in DEV.objects:
        o.hide_render = False
        o.select_set(True)
        for mod in o.modifiers:            # edge bevels are for close-up renders; too heavy for the browser
            if mod.type == "BEVEL": mod.show_viewport = False
    out = os.path.join(WEB, "public", "models", "gasifier.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_apply=True,
                              export_cameras=False, export_lights=False)
    print("exported", out, os.path.getsize(out))
