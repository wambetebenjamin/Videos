"""Shot 3 (frames 84-120 of the ad, 36 frames): 3D desk drop in Blender.
Objects fall with gravity + bounce (computed per frame and keyframed), the desk jolts at frame 26,
then the objects settle. Resumable: frames that already exist are skipped."""
import bpy, math, os, sys
from mathutils import Vector
os.environ.setdefault('LD_LIBRARY_PATH', '/home/user/.localstubs')
B = '/home/user/Videos/cda_launch_ad/'
OUT = B + 'anim/shot03/'
os.makedirs(OUT, exist_ok=True)
N = 36
RES = int(os.environ.get('ANIM_RES', '540'))
SAMPLES = int(os.environ.get('ANIM_SAMPLES', '24'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = False
sc.world = bpy.data.worlds.new('W'); sc.world.use_nodes = True; sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.4
sc.render.resolution_x = RES; sc.render.resolution_y = int(RES * 16 / 9)
sc.render.image_settings.file_format = 'PNG'
sc.view_settings.view_transform = 'Standard'
sc.frame_start = 1; sc.frame_end = N
sc.render.fps = 24

def mat(name, color, rough=0.5, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    return m

# ---- desk: wood texture plane (CC0 Poly Haven wood_table_large) ----
bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, 0, 0))
desk = bpy.context.active_object; desk.name = 'Desk'; desk.scale = (1.4, 0.9, 1)  # 2.8 m x 1.8 m desk
dm = bpy.data.materials.new('Wood'); dm.use_nodes = True
nt = dm.node_tree; bsdf = nt.nodes['Principled BSDF']
tex = nt.nodes.new('ShaderNodeTexImage')
tex.image = bpy.data.images.load(B + 'assets/textures_cc0/wood_table_large_diff_1k.jpg')
nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
bsdf.inputs['Roughness'].default_value = 0.55
desk.data.materials.append(dm)

# ---- props from the Blender-modelled GLBs ----
def load(path, name):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=B + path)
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    root = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(root)
    for o in new:
        o.parent = root
    return root, new

def fit_root(root, objs, longest):
    mn = Vector((1e9,)*3); mx = Vector((-1e9,)*3)
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mn = Vector(map(min, mn, w)); mx = Vector(map(max, mx, w))
    size = max(mx - mn); ctr = (mn + mx) / 2
    k = longest / size
    root.scale = (k, k, k)
    for o in objs:
        o.location = o.location - ctr / 1.0 * 0  # keep local; centre via root offset below
    root.location = (-ctr * k)
    bpy.context.view_layer.update()

PROPS = [
    ('assets/models_blender/laptop.glb', 'Laptop', 0.36, (0.00, 0.00), 0.0),
    ('assets/models_blender/smartphone.glb', 'Phone', 0.16, (-0.22, 0.10), 6),
    ('assets/models_blender/tablet.glb', 'Tablet', 0.26, (0.24, -0.08), 8),
    ('assets/models_blender/mug.glb', 'Mug', 0.09, (0.30, 0.12), 4),
    ('assets/models_blender/gift_box.glb', 'GiftA', 0.14, (-0.16, -0.16), 12),
    ('assets/models_blender/gift_box.glb', 'GiftB', 0.14, (0.10, -0.20), 14),
]
objs_all = []
for path, name, longest, (x, y), delay in PROPS:
    root, objs = load(path, name)
    fit_root(root, objs, longest)
    objs_all.append((root, x, y, delay))

# ---- per-frame physics: drop from height, bounce, desk jolt at frame 26 ----
def drop_track(z0, floor, delay, frames=N, g=9.8, e=0.38):
    zs = []; z = z0; v = 0.0; dt = 1 / 24.0
    for f in range(frames):
        if f < delay:
            zs.append(z0); continue
        v -= g * dt * 6.0          # scaled for animation feel
        z += v * dt * 2.0
        if z <= floor:
            z = floor; v = -v * e
            if abs(v) < 0.05: v = 0.0
        zs.append(z)
    return zs

for root, x, y, delay in objs_all:
    z_track = drop_track(0.9, 0.06, delay)
    for f in range(N):
        fr = f + 1
        jolt = 0.0
        if f >= 26:
            t = (f - 26) / 6.0
            jolt = 0.035 * math.exp(-5 * t) * math.cos(9 * t)
        root.location = (x, y, z_track[f] + jolt) if f >= delay else (x, y, z_track[f])
        root.keyframe_insert('location', frame=fr)
        root.rotation_euler = (0, 0, math.radians(6 * math.sin(f * 0.25)))
        root.keyframe_insert('rotation_euler', frame=fr)

# desk jolt keyframes
desk.location = (0, 0, 0)
for f in range(N):
    fr = f + 1
    t = max(0, (f - 26) / 6.0)
    desk.location.z = 0.03 * math.exp(-5 * t) * math.cos(9 * t) if f >= 26 else 0.0
    desk.keyframe_insert('location', index=2, frame=fr)

# ---- lighting: large softbox key, warm lamp fill, rim, contact shadows from area light ----
def light(kind, loc, rot, energy, size, color):
    l = bpy.data.lights.new('L', kind); l.energy = energy; l.color = color
    if kind == 'AREA': l.size = size
    o = bpy.data.objects.new('L', l); bpy.context.scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
light('AREA', (0.6, -0.8, 2.4), (math.radians(20), 0, math.radians(20)), 120, 1.2, (1, 0.97, 0.92))
light('AREA', (-1.0, -0.4, 1.2), (math.radians(60), 0, math.radians(-60)), 30, 0.9, (1, 0.8, 0.6))
light('AREA', (0.0, 1.2, 1.8), (math.radians(-120), 0, 0), 40, 0.8, (1, 0.9, 0.8))

# ---- camera: overhead 50 mm, slow push-in across the shot ----
cam = bpy.data.cameras.new('Cam'); cam.lens = 50
co = bpy.data.objects.new('Cam', cam); bpy.context.scene.collection.objects.link(co)
bpy.context.scene.camera = co
co.location = (0, -0.1, 3.0); co.rotation_euler = (0, 0, 0)
for f in range(N):
    fr = f + 1
    co.location.z = 3.0 - 0.1 * (f / (N - 1))
    co.keyframe_insert('location', frame=fr)

# ---- render, skipping frames that already exist (resumable) ----
todo = 0
for f in range(1, N + 1):
    out = OUT + f'{f - 1:04d}.png'
    if os.path.exists(out):
        continue
    sc.frame_set(f)
    sc.render.filepath = out
    bpy.ops.render.render(write_still=True)
    todo += 1
    print('rendered', f - 1, flush=True)
print('shot03 done', flush=True)
