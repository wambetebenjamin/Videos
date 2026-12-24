"""Blender-modelled props (bpy 4.2, CPU). Units: metres, real-world scale. Exported as GLB with PBR materials."""
import bpy, math, os
OUT = '/home/user/Videos/cda_launch_ad/assets/models_blender'
os.makedirs(OUT, exist_ok=True)

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def mat(name, color, rough=0.5, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if emit:
        b.inputs['Emission Color'].default_value = (*color, 1)
        b.inputs['Emission Strength'].default_value = emit
    return m

def box(name, size, loc, m, bevel=0.004):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(scale=True)
    bv = o.modifiers.new('bev', 'BEVEL'); bv.width = bevel; bv.segments = 3
    bpy.ops.object.shade_smooth()
    o.data.materials.append(m)
    return o

def cyl(name, r, h, loc, m, verts=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h, location=loc)
    o = bpy.context.active_object; o.name = name
    bpy.ops.object.shade_smooth(); o.data.materials.append(m)
    return o

def export(name, objs):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join() if len(objs) > 1 else None
    bpy.ops.export_scene.gltf(filepath=f'{OUT}/{name}.glb', export_format='GLB', use_selection=True, export_apply=True)

# 1. Laptop: 0.34 x 0.23 base, closed-open angle 110 deg, screen red UI texture-free colour
def laptop():
    reset()
    alu = mat('Aluminium', (0.72, 0.72, 0.74), 0.28, 1.0)
    dark = mat('ScreenBezel', (0.04, 0.04, 0.05), 0.4)
    scr = mat('ScreenRed', (0.55, 0.02, 0.02), 0.35, 0.0, 0.35)
    base = box('Base', (0.34, 0.235, 0.016), (0, 0, 0.008), alu, 0.004)
    hinge = (0, 0.1175, 0.016)
    lid = box('LidBack', (0.34, 0.012, 0.22), (0, 0, 0.11), alu, 0.003)
    lid.parent = None
    lid.location = (0, 0.1175, 0.016)
    bpy.ops.object.select_all(action='DESELECT')
    lid.select_set(True); bpy.context.view_layer.objects.active = lid
    lid.location = (0, 0.1175, 0.016)
    lid.rotation_euler = (math.radians(-20), 0, 0)
    bpy.context.view_layer.update()
    scrn = box('Screen', (0.315, 0.002, 0.2), (0, 0.0, 0.0), scr, 0.0)
    scrn.parent = lid; scrn.location = (0, -0.0075, 0.112)
    keys = box('Keys', (0.30, 0.13, 0.002), (0, 0, 0.018), dark, 0.0)
    export('laptop', [base, lid, keys, scrn])

# 2. Smartphone: 0.072 x 0.148 x 0.008, rounded slab with black glass screen
def phone():
    reset()
    frame = mat('Frame', (0.75, 0.75, 0.78), 0.25, 1.0)
    glass = mat('Glass', (0.02, 0.02, 0.025), 0.05)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0.004))
    body = bpy.context.active_object; body.name = 'PhoneBody'
    body.scale = (0.072, 0.148, 0.008); bpy.ops.object.transform_apply(scale=True)
    bv = body.modifiers.new('bev', 'BEVEL'); bv.width = 0.0035; bv.segments = 4
    bpy.ops.object.shade_smooth(); body.data.materials.append(frame)
    scr = box('Screen', (0.066, 0.142, 0.001), (0, 0, 0.0085), glass, 0.0)
    export('smartphone', [body, scr])

# 3. Tablet: 0.245 x 0.17 x 0.007
def tablet():
    reset()
    frame = mat('Frame', (0.2, 0.2, 0.22), 0.3, 0.6)
    glass = mat('Glass', (0.02, 0.02, 0.025), 0.05)
    body = box('TabletBody', (0.245, 0.17, 0.007), (0, 0, 0.0035), frame, 0.004)
    scr = box('Screen', (0.23, 0.155, 0.001), (0, 0, 0.0075), glass, 0.0)
    export('tablet', [body, scr])

# 4. Gift box with ribbon: 0.14 cube, red with gold ribbon
def gift():
    reset()
    red = mat('GiftRed', (0.55, 0.02, 0.02), 0.45)
    gold = mat('GoldRibbon', (1.0, 0.78, 0.17), 0.22, 1.0)
    body = box('Box', (0.14, 0.14, 0.12), (0, 0, 0.06), red, 0.004)
    rb1 = box('RibbonX', (0.142, 0.018, 0.122), (0, 0, 0.06), gold, 0.002)
    rb2 = box('RibbonY', (0.018, 0.142, 0.122), (0, 0, 0.06), gold, 0.002)
    bow = []
    for s in (-1, 1):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.02, minor_radius=0.006, location=(0.012*s, 0, 0.128))
        t = bpy.context.active_object; t.scale = (1.4, 1, 0.8); bpy.ops.object.transform_apply(scale=True)
        t.data.materials.append(gold); bow.append(t)
    export('gift_box', [body, rb1, rb2] + bow)

# 5. Gold coin: 0.024 dia, 0.003 thick, rim raised
def coin():
    reset()
    gold = mat('Gold', (1.0, 0.72, 0.2), 0.2, 1.0)
    c = cyl('Coin', 0.012, 0.003, (0, 0, 0.0015), gold, 64)
    bpy.ops.object.shade_smooth(); bv = c.modifiers.new('bev', 'BEVEL'); bv.width = 0.0008; bv.segments = 2
    export('gold_coin', [c])

# 6. Graduation cap: board 0.24 square, skull cap, gold tassel
def cap():
    reset()
    dark = mat('CapBlack', (0.03, 0.03, 0.035), 0.45)
    gold = mat('Tassel', (1.0, 0.78, 0.17), 0.25, 1.0)
    board = box('Board', (0.24, 0.24, 0.008), (0, 0, 0.1), dark, 0.002)
    skull = cyl('Skull', 0.08, 0.06, (0, 0, 0.07), dark, 48)
    t = []
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.003, depth=0.12, location=(0.09, 0.0, 0.04))
    cord = bpy.context.active_object; cord.data.materials.append(gold); t.append(cord)
    bpy.ops.mesh.primitive_cube_add(size=0.02, location=(0.09, 0.0, -0.02))
    tb = bpy.context.active_object; tb.scale = (1, 1, 1.4); bpy.ops.object.transform_apply(scale=True); tb.data.materials.append(gold); t.append(tb)
    export('graduation_cap', [board, skull] + t)

# 7. Mug: 0.09 dia, 0.1 tall, cream ceramic with red band, handle
def mug():
    reset()
    cream = mat('Ceramic', (0.95, 0.93, 0.88), 0.18)
    red = mat('RedBand', (0.55, 0.02, 0.02), 0.25)
    body = cyl('Body', 0.045, 0.10, (0, 0, 0.05), cream, 64)
    band = cyl('Band', 0.0455, 0.02, (0, 0, 0.07), red, 64)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.026, minor_radius=0.006, location=(0.05, 0, 0.055))
    h = bpy.context.active_object; h.scale = (1.0, 1.0, 1.4); bpy.ops.object.transform_apply(scale=True); h.data.materials.append(cream)
    export('mug', [body, band, h])

# 8. Desk lamp: 0.55 m tall arm with conical shade
def lamp():
    reset()
    blk = mat('Lamp', (0.05, 0.05, 0.055), 0.35, 0.6)
    gold = mat('Brass', (0.9, 0.7, 0.3), 0.25, 1.0)
    base = cyl('Base', 0.08, 0.02, (0, 0, 0.01), blk, 48)
    arm = cyl('Arm', 0.006, 0.45, (0, 0, 0.24), gold, 16)
    arm2 = cyl('Arm2', 0.006, 0.28, (0.12, 0, 0.46), gold, 16); arm2.rotation_euler = (0, math.radians(-60), 0)
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=0.04, radius2=0.09, depth=0.09, location=(0.22, 0, 0.42))
    sh = bpy.context.active_object; sh.rotation_euler = (0, math.radians(60), 0); sh.data.materials.append(blk)
    bpy.ops.object.shade_smooth()
    export('desk_lamp', [base, arm, arm2, sh])

# 9. Wooden desk: 1.2 x 0.6 x 0.75 table top 0.03 thick, four legs
def desk():
    reset()
    wood = mat('Oak', (0.42, 0.26, 0.14), 0.55)
    top = box('Top', (1.2, 0.6, 0.03), (0, 0, 0.735), wood, 0.006)
    legs = [box(f'Leg{i}', (0.05, 0.05, 0.72), (sx*0.56, sy*0.27, 0.36), wood, 0.004) for i, (sx, sy) in enumerate([(-1,-1),(1,-1),(-1,1),(1,1)])]
    export('wooden_desk', [top] + legs)

for fn in [laptop, phone, tablet, gift, coin, cap, mug, lamp, desk]:
    fn(); print('built', fn.__name__, flush=True)
