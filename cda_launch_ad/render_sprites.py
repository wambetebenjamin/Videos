"""Render Blender/CC0 objects to transparent PNG sprites (3/4 view, soft studio light, contact-ready)."""
import bpy, math, sys, mathutils
from mathutils import Vector
B='/home/user/Videos/cda_launch_ad/'
ITEMS=[('assets/models_blender/laptop.glb','laptop'),('assets/models_blender/smartphone.glb','phone'),
       ('assets/models_blender/tablet.glb','tablet'),('assets/models_blender/gift_box.glb','giftbox'),
       ('assets/models_blender/mug.glb','mug'),('assets/models_blender/graduation_cap.glb','cap'),
       ('assets/models_blender/gold_coin.glb','coin'),('assets/models_blender/desk_lamp.glb','lamp'),
       ('assets/models_cc0/snowy-decorated-christmas-tree.glb','tree'),('assets/models_cc0/christmas-pine-wreath.glb','wreath')]
only = sys.argv[-1].split(',') if len(sys.argv)>1 and sys.argv[-1]!='all' else None
for path,name in ITEMS:
    if only and name not in only: continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=B+path)
    objs=[o for o in bpy.context.scene.objects if o.type=='MESH']
    # bounding box in world space
    mn=Vector((1e9,1e9,1e9)); mx=Vector((-1e9,-1e9,-1e9))
    for o in objs:
        for c in o.bound_box:
            w=o.matrix_world@Vector(c)
            mn=Vector((min(mn.x,w.x),min(mn.y,w.y),min(mn.z,w.z))); mx=Vector((max(mx.x,w.x),max(mx.y,w.y),max(mx.z,w.z)))
    ctr=(mn+mx)/2; size=max(mx-mn)
    # normalize: centre at origin, scale to 1.0 m max dimension
    k=1.0/size
    for o in objs:
        if o.parent is None:
            o.location=(o.location-ctr)*k
            o.scale=o.scale*k
    bpy.context.view_layer.update()
    # ground for contact shadow (shadow catcher)
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0,0,-0.5))
    gnd=bpy.context.active_object; gnd.is_shadow_catcher=True
    # studio: big softbox key, warm fill, rim
    def area(loc,energy,size_,col,rot):
        l=bpy.data.lights.new('a','AREA'); l.energy=energy; l.size=size_; l.color=col
        o=bpy.data.objects.new('a',l); bpy.context.scene.collection.objects.link(o); o.location=loc
        o.rotation_euler=rot
    area((1.2,-1.2,1.6),350,1.2,(1,0.97,0.92),(math.radians(50),0,math.radians(45)))
    area((-1.4,-0.6,0.8),90,1.0,(1,0.85,0.7),(math.radians(70),0,math.radians(-60)))
    area((0.2,1.6,1.2),160,0.8,(1,0.9,0.8),(math.radians(-130),0,0))
    # camera: 3/4 view, orthographic framing
    cam=bpy.data.cameras.new('cam'); cam.type='PERSP'; cam.lens=50; cam.clip_start=0.01; cam.clip_end=50
    co=bpy.data.objects.new('cam',cam); bpy.context.scene.collection.objects.link(co)
    d=Vector((math.sin(math.radians(35))*2.2, -math.cos(math.radians(35))*2.2, 1.3))
    co.location=d
    co.rotation_euler=(Vector((0,0,0.02))-co.location).to_track_quat('-Z','Y').to_euler()
    bpy.context.scene.camera=co
    sc=bpy.context.scene; sc.render.engine='CYCLES'; sc.cycles.device='CPU'
    sc.cycles.samples=int(__import__('os').environ.get('SPR_SAMPLES','96')); sc.cycles.use_denoising=True
    sc.render.film_transparent=True
    R=int(__import__('os').environ.get('SPR_RES','800')); sc.render.resolution_x=R; sc.render.resolution_y=R
    sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_mode='RGBA'
    sc.view_settings.view_transform='Standard'; sc.view_settings.look='None'
    sc.render.filepath=B+f'sprites/{name}.png'
    bpy.ops.render.render(write_still=True)
    print('rendered', name, flush=True)
