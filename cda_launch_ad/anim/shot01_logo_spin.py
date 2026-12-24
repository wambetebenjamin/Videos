"""Shot 1 (ad frames 0-35, 1.5 s): CDA logo tile spins in with overshoot, settles, then spins away.
Logo face = exact crop from the poster (assets/cda_logo_badge_from_poster.png). Transparent background
(composited over deep red in build_ad.py). Resumable: existing frames are skipped."""
import bpy, math, os
B = '/home/user/Videos/cda_launch_ad/'
OUT = B + 'anim/shot01/'
os.makedirs(OUT, exist_ok=True)
N = 36
RES = int(os.environ.get('ANIM_RES', '540'))
SAMPLES = int(os.environ.get('ANIM_SAMPLES', '24'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = False
sc.render.resolution_x = RES; sc.render.resolution_y = int(RES * 16 / 9)
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_mode = 'RGBA'
sc.render.film_transparent = True
sc.view_settings.view_transform = 'Standard'
sc.frame_start = 1; sc.frame_end = N; sc.render.fps = 24

# ---- tile: rounded red body with gold rim ----
def red_mat(name, color, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1); b.inputs['Roughness'].default_value = rough
    return m
body_m = red_mat('Red', (0.55, 0.0, 0.0), 0.35)
gold_m = red_mat('Gold', (1.0, 0.78, 0.17), 0.22)
bpy.ops.mesh.primitive_cube_add(size=1)
body = bpy.context.active_object; body.name = 'Tile'
body.scale = (0.5, 0.5, 0.06)
bpy.ops.object.transform_apply(scale=True)
bv = body.modifiers.new('bev', 'BEVEL'); bv.width = 0.035; bv.segments = 6
bpy.ops.object.shade_smooth(); body.data.materials.append(red_mat('Red', (0.55, 0.0, 0.0), 0.35))
bpy.ops.object.modifier_apply(modifier='bev')
bpy.ops.object.shade_smooth()

# ---- logo decal on the front face (exact poster crop, alpha from its circle) ----
bpy.ops.mesh.primitive_plane_add(size=0.56, location=(0, 0, 0.066))
logo = bpy.context.active_object; logo.name = 'LogoFace'
lm = bpy.data.materials.new('Logo'); lm.use_nodes = True; lm.blend_method = 'BLEND'
nt = lm.node_tree; bs = nt.nodes['Principled BSDF']
img = nt.nodes.new('ShaderNodeTexImage'); img.image = bpy.data.images.load(B + 'assets/cda_logo_badge_from_poster.png')
nt.links.new(img.outputs['Color'], bs.inputs['Base Color'])
nt.links.new(img.outputs['Alpha'], bs.inputs['Alpha'])
bs.inputs['Roughness'].default_value = 0.2
logo.data.materials.append(lm)

# ---- group everything under one pivot so the spin is around the tile centre ----
pivot = bpy.data.objects.new('Pivot', None); bpy.context.scene.collection.objects.link(pivot)
for o in [body, logo]:
    o.parent = pivot
# tile face is built on Z; turn it to face the camera (-Y) and put the logo decal on that face
for o in [body]:
    o.rotation_euler = (math.radians(90), 0, 0)
logo.rotation_euler = (math.radians(90), 0, 0)
logo.location = (0, -0.066, 0)
body.location = (0, 0, 0)

# ---- light: large softbox key + warm rim, no fill noise ----
def area(loc, rot, energy, size, col):
    l = bpy.data.lights.new('A', 'AREA'); l.energy = energy; l.size = size; l.color = col
    o = bpy.data.objects.new('A', l); bpy.context.scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
area((0.6, -1.0, 1.2), (math.radians(45), 0, math.radians(30)), 90, 1.2, (1, 0.96, 0.9))
area((-0.8, 0.6, 0.5), (math.radians(70), 0, math.radians(-120)), 40, 0.8, (1, 0.8, 0.6))

# ---- camera: 50 mm, locked, straight on ----
cam = bpy.data.cameras.new('Cam'); cam.lens = 50
co = bpy.data.objects.new('Cam', cam); bpy.context.scene.collection.objects.link(co)
co.location = (0, -3.0, 0.0); co.rotation_euler = (math.radians(90), 0, 0)
bpy.context.scene.camera = co

def back(t):
    t = min(max(t, 0.0), 1.0); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2

for f in range(N):
    fr = f + 1
    # spin in: -540 deg to 0 with overshoot (frames 0-22), hold, then spin out (frames 26-35)
    if f <= 22:
        a = -540 * (1 - back(f / 22.0))
    elif f < 26:
        a = 0.0
    else:
        t = (f - 26) / 9.0
        a = 360 * (t * t)
    pivot.rotation_euler = (0, 0, math.radians(a))
    pivot.keyframe_insert('rotation_euler', frame=fr)
    # scale: 0.6 -> 1.0 with overshoot, then shrink as it leaves
    s = 0.6 + 0.4 * back(min(f / 16.0, 1.0)) if f < 26 else 1.0 - 0.3 * ((f - 26) / 9.0)
    pivot.scale = (s, s, s)
    pivot.keyframe_insert('scale', frame=fr)

todo = 0
for f in range(1, N + 1):
    out = OUT + f'{f - 1:04d}.png'
    if os.path.exists(out):
        continue
    sc.frame_set(f); sc.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print('rendered', f - 1, flush=True)
print('shot01 done', flush=True)
