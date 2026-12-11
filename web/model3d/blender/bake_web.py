"""
Bake the Cycles look (lighting, shadows, heat tint, grime) of gasifier.blend into textures, so the website shows the
same image quality as the renders. Run after build_gasifier.py (from web/):

  /Applications/Blender.app/Contents/MacOS/Blender -b model3d/blender/gasifier.blend -P model3d/blender/bake_web.py -- [--samples N] [--only g1,g2] [--scale 0.5]

Output: public/models/gasifier.glb  (device + lab shell; baked parts use materials named "baked_*",
which the viewer shows unlit, exactly as baked; zones/lamp/glass/hoses stay live materials).
"""
import sys, os, math
from math import radians
import bpy, bmesh
from mathutils import Vector, Matrix

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(k, d=None): return ARGS[ARGS.index(k) + 1] if k in ARGS else d
SAMPLES = int(arg("--samples", 256))
SCALE = float(arg("--scale", 1.0))
ONLY = arg("--only").split(",") if arg("--only") else None
HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.abspath(os.path.join(HERE, "..", ".."))
TEX = os.path.join(HERE, "baked"); os.makedirs(TEX, exist_ok=True)
D = bpy.data; scene = bpy.context.scene

# ---------------------------------------------------------------- web state: reactor cut open, lid open, lamp shown
for o in D.objects:
    for m in o.modifiers:
        if m.type == "BOOLEAN": m.show_viewport = True; m.show_render = True
        if m.type == "BEVEL": m.show_viewport = False          # light geometry; the Bevel shader still rounds edges in the bake
for n in ("zone_drying", "zone_pyrolysis", "zone_oxidation", "zone_reduction", "cable", "load_box", "lamp_post", "lamp"):
    D.objects[n].hide_render = False
D.objects["reactor_cover"].rotation_euler = (radians(-78), 0, 0)

dev = [o for o in D.collections["device"].objects if o.type == "MESH"]
labc = {o.name: o for o in D.collections["lab"].objects if o.type == "MESH"}

LIVE = {"zone_drying", "zone_pyrolysis", "zone_oxidation", "zone_reduction", "hose", "lamp", "sight_tube", "funnel"}
LIVE |= {n for n in labc if n.startswith("lab_hose_")}
SOLO = {"side_box": 1024, "pipe_ab": 256, "washer": 2048, "washer_trough": 1024, "pipe_bc": 512, "filter_box": 2048,
        "pipe_cd": 512, "fine_filter": 1024, "fine_boxes": 512}
GROUPS = {
    "g_gasifier": (["reactor", "reactor_lining", "reactor_weld", "reactor_base", "reactor_rim", "lid_bracket", "reactor_cover", "grate",
                    "ash_port", "air_inlet", "air_valve", "side_box_top", "side_crank", "side_hatch"], 2048),
    "g_washer_parts": (["washer_lid", "washer_feet", "washer_grille", "washer_grille_back", "washer_frame", "fan", "fan_outlet", "fan_motor",
                        "fan_shelf", "sight_glass", "ctrl_box", "ctrl_buttons", "ctrl_rings", "valves_brass", "valves_red"], 2048),
    "g_filter_parts": (["filter_lid", "filter_feet", "pump_disk", "pump_outlet", "pump_motor", "pump_bracket", "filter_access", "gauge_filter",
                        "gauge_filter_face", "gauge_needle", "funnel_stand", "pipe_cd_valve", "fine_top", "fine_base", "fine_legs", "hose_clamps"], 2048),
    "g_genset": ([o.name for o in dev if o.name.startswith(("genset", "panel", "led_", "estop", "warning", "exhaust", "gas_inlet"))], 2048),
    "g_misc": ([], 1024),   # filled with leftovers
    "lab_floor": (["lab_floor_plane"], 2048),
    "lab_hoods": ([n for n in labc if n.startswith("hood_")], 2048),
    "lab_props": (["bucket", "bucket_water", "drain_hose", "jerrycan_a", "jerrycan_b", "basin", "basin_fill", "basin_chips", "floor_chips",
                   "wall_box", "wall_box_btn", "wall_box_btn_red", "conduit", "wall_cable", "cove"], 2048),
}
used = set(LIVE) | set(SOLO) | {n for g in GROUPS.values() for n in g[0]}
GROUPS["g_misc"] = ([o.name for o in dev if o.name not in used], 1024)
print("misc:", GROUPS["g_misc"][0])

# one-sided wall planes for the website (back + left), baked separately; the real wall boxes stay for the lighting
def plane(name, verts):
    me = D.meshes.new(name); me.from_pydata(verts, [], [(0, 1, 2, 3)]); me.update()
    o = D.objects.new(name, me); scene.collection.objects.link(o); me.materials.append(D.materials["wall_paint"])
    return o
X0, X1, Y0, Y1, H = -1.9, 7.3, -5.5, 1.5, 3.0
plane("lab_wall_back", [(X0, Y1 - 0.002, 0), (X1, Y1 - 0.002, 0), (X1, Y1 - 0.002, H), (X0, Y1 - 0.002, H)])   # faces -y
plane("lab_wall_left", [(X0 + 0.002, Y0, 0), (X0 + 0.002, Y0, H), (X0 + 0.002, Y1, H), (X0 + 0.002, Y1, 0)])   # faces +x
_fp = plane("lab_floor_plane", [(X0, Y0, 0.0005), (X1, Y0, 0.0005), (X1, Y1, 0.0005), (X0, Y1, 0.0005)])   # faces +z, no black edges
_fp.data.materials[0] = D.materials["epoxy_floor"]
for n in ("lab_wall_back", "lab_wall_left", "lab_floor_plane"):
    D.objects[n].data.polygons[0].use_smooth = False
    # subdivide so the UV unwrap gives a sane texel layout
    bm = bmesh.new(); bm.from_mesh(D.objects[n].data); bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=8, use_grid_fill=True); bm.to_mesh(D.objects[n].data); bm.free()
WALLS = {"lab_wall_back": 2048, "lab_wall_left": 1024}

# ---------------------------------------------------------------- build bake targets (evaluated, joined, unwrapped)
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
def make_target(name, srcs):
    srcs = [D.objects[s] for s in srcs if s in D.objects]
    if not srcs: return None
    me_all = []
    for s in srcs:
        me = D.meshes.new_from_object(s.evaluated_get(dg)); me.transform(s.matrix_world); me_all.append((s, me))
    objs = []
    for s, me in me_all:
        first = next((m for m in me.materials if m is not None), None) or s.active_material
        for i, m in enumerate(list(me.materials)):   # private copies: bake image nodes must not leak to other groups
            me.materials[i] = (m or first).copy()
        o = D.objects.new(name + "__" + s.name, me); scene.collection.objects.link(o); objs.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    t = bpy.context.view_layer.objects.active; t.name = name; t.data.name = name
    for s in srcs: s.hide_render = True                    # originals out of the way of the bake rays
    return t

targets = {}
for n, size in SOLO.items(): targets[n] = (make_target(n, [n]), size)
for g, (names, size) in GROUPS.items(): targets[g] = (make_target(g, names), size)
for n, size in WALLS.items():
    o = D.objects[n]; me = o.data
    me.materials[0] = me.materials[0].copy(); targets[n] = (o, size)
targets = {k: v for k, v in targets.items() if v[0] is not None}

def unwrap(o):
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=radians(60), island_margin=0.003, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")

# ---------------------------------------------------------------- bake
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "METAL"; prefs.get_devices()
for d in prefs.devices: d.use = True
scene.cycles.device = "GPU"
print("devices", [(d.name, d.type) for d in prefs.devices if d.use], flush=True)
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.render.bake.margin = 6
scene.render.bake.view_from = "ACTIVE_CAMERA"
scene.camera = D.objects["cam_real_wide"]
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_depth = "8"

def bake(name, o, size):
    size = max(128, int(size * SCALE))
    unwrap(o)
    img = D.images.new("bake_" + name, size, size, float_buffer=True, alpha=False)
    for m in o.data.materials:
        nt = m.node_tree; node = nt.nodes.new("ShaderNodeTexImage"); node.image = img
        for nd in nt.nodes: nd.select = False
        node.select = True; nt.nodes.active = node
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type="COMBINED", use_clear=True, margin=6)
    path = os.path.join(TEX, name + ".png")
    img.save_render(filepath=path, scene=scene)          # applies the AgX view transform + exposure, like the renders
    tex = D.images.load(path, check_existing=False); tex.colorspace_settings.name = "sRGB"
    bm_ = D.materials.new("baked_" + name); bm_.use_nodes = True
    nt = bm_.node_tree; p = nt.nodes["Principled BSDF"]; tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = tex
    nt.links.new(tn.outputs["Color"], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 1.0; p.inputs["Metallic"].default_value = 0.0
    o.data.materials.clear(); o.data.materials.append(bm_)
    print("baked", name, size, flush=True)

for name, (o, size) in targets.items():
    if ONLY and name not in ONLY: continue
    bake(name, o, size)

# ---------------------------------------------------------------- export
for m in D.materials:                         # live materials: plain factors for glTF
    if m.name.startswith("baked_") or not m.use_nodes: continue
    p = m.node_tree.nodes.get("Principled BSDF")
    if p is None: continue
    for k in ("Normal", "Roughness", "Base Color", "Metallic", "Emission Color"):
        for l in list(p.inputs[k].links): m.node_tree.links.remove(l)
bpy.ops.object.select_all(action="DESELECT")
export = [o for _, (o, _) in targets.items() if not ONLY or True]
export += [D.objects[n] for n in LIVE if n in D.objects]
for o in export:
    o.hide_render = False; o.hide_set(False); o.select_set(True)
out = os.path.join(WEB, "public", "models", "gasifier.glb")
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_apply=True, export_cameras=False,
                          export_lights=False, export_image_format="WEBP", export_image_quality=85,
                          export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
print("exported", out, os.path.getsize(out))
