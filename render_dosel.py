"""Se ejecuta DENTRO de Blender:  blender -b -P render_dosel.py -- params.json
Altura del dosel como relieve (columnas de 10-30 m exageradas), cámara ortográfica oblicua, sol bajo y sombra larga sobre suelo que solo recibe sombra."""
import sys, json, math, numpy as np, bpy
from mathutils import Vector
P = json.load(open(sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else sys.argv[1]))
out, RW, SAMP = P["salida"], P["ancho"], P["muestras"]
AZ, EL, EX, SUN, AMB = P["azimut"], P["elevacion"], P["exageracion"], P["sol"], P["ambiente"]
cs = json.load(open(P["carpeta"] + "/meta.json"))["cs"]
z = np.load(P["carpeta"] + "/height.npy") * EX; h, w = z.shape
Wm, Hm = (w - 1) * cs, (h - 1) * cs
bpy.ops.wm.read_factory_settings(use_empty=True)
xs = np.arange(w, dtype=np.float32) * cs; ys = (h - 1 - np.arange(h, dtype=np.float32)) * cs
X, Y = np.meshgrid(xs, ys)
verts = np.stack([X, Y, z], -1).reshape(-1, 3).astype(np.float32)
idx = np.arange(h * w).reshape(h, w)
quads = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4).astype(np.int32)
me = bpy.data.meshes.new("t"); me.vertices.add(len(verts)); me.vertices.foreach_set("co", verts.ravel())
me.loops.add(len(quads) * 4); me.loops.foreach_set("vertex_index", quads.ravel())
me.polygons.add(len(quads)); me.polygons.foreach_set("loop_start", np.arange(0, len(quads) * 4, 4, dtype=np.int32))
me.polygons.foreach_set("loop_total", np.full(len(quads), 4, np.int32)); me.update(calc_edges=True)
me.polygons.foreach_set("use_smooth", np.ones(len(quads), bool))
ob = bpy.data.objects.new("dosel", me); bpy.context.scene.collection.objects.link(ob)
mat = bpy.data.materials.new("m"); mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
tc = nt.nodes.new("ShaderNodeTexCoord"); im = nt.nodes.new("ShaderNodeTexImage")
im.image = bpy.data.images.load(P["carpeta"] + "/color.png"); im.interpolation = "Linear"; im.extension = "EXTEND"
pb = nt.nodes.new("ShaderNodeBsdfPrincipled"); pb.inputs["Roughness"].default_value = 0.92
for nombre in ("Specular IOR Level", "Specular"):
    if nombre in pb.inputs: pb.inputs[nombre].default_value = 0.04; break
tp = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader"); o = nt.nodes.new("ShaderNodeOutputMaterial")
nt.links.new(tc.outputs["Generated"], im.inputs["Vector"]); nt.links.new(im.outputs["Color"], pb.inputs["Base Color"])
nt.links.new(im.outputs["Alpha"], mx.inputs["Fac"]); nt.links.new(tp.outputs[0], mx.inputs[1]); nt.links.new(pb.outputs[0], mx.inputs[2])
nt.links.new(mx.outputs[0], o.inputs["Surface"]); ob.data.materials.append(mat)
bpy.ops.mesh.primitive_plane_add(size=1, location=(Wm / 2, Hm / 2, -2)); pl = bpy.context.object; pl.scale = (Wm * 6, Hm * 6, 1); pl.is_shadow_catcher = True
sun = bpy.data.lights.new("sol", "SUN"); sun.energy = SUN; sun.angle = math.radians(P.get("sol_ang", 3))
so = bpy.data.objects.new("sol", sun); bpy.context.scene.collection.objects.link(so)
a, e = math.radians(AZ), math.radians(EL)
so.rotation_euler = (-Vector((math.cos(e) * math.sin(a), math.cos(e) * math.cos(a), math.sin(e)))).to_track_quat("-Z", "Y").to_euler()
# cámara ortográfica oblicua mirando al norte (depresión P["inclinacion"] desde la horizontal)
p = math.radians(P.get("inclinacion", 42)); d = Vector((0, math.cos(p), -math.sin(p)))
cam = bpy.data.cameras.new("c"); cam.type = "ORTHO"; cam.ortho_scale = P.get("marco", 1.7) * max(Wm, Hm); cam.clip_start = 10; cam.clip_end = 200000
co = bpy.data.objects.new("c", cam); bpy.context.scene.collection.objects.link(co)
cen = Vector((Wm / 2 + P.get("desplaza", 0.12) * Wm, Hm / 2, 0)); co.location = cen - 60000 * d
co.rotation_euler = (math.radians(90) - p, 0, 0)
sc = bpy.context.scene; sc.camera = co
sc.render.engine = "CYCLES"; sc.cycles.samples = SAMP; sc.cycles.use_denoising = True
try: sc.cycles.denoiser = "OPENIMAGEDENOISE"
except Exception: pass
sc.cycles.device = "CPU"
if P.get("gpu"):
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for tipo in ("OPTIX", "CUDA"):
            try:
                pr.compute_device_type = tipo; pr.get_devices()
                gp = [dv for dv in pr.devices if dv.type == tipo]
                if gp:
                    for dv in pr.devices: dv.use = dv.type == tipo
                    sc.cycles.device = "GPU"; print("GPU:", tipo); break
            except Exception: pass
    except Exception as ex: print("sin GPU:", ex)
sc.render.film_transparent = True
sc.render.resolution_x = RW; sc.render.resolution_y = int(round(RW * P.get("aspecto", 0.85))); sc.render.resolution_percentage = 100; sc.render.threads = 0
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
wd = bpy.data.worlds.new("w"); wd.use_nodes = True; bg = wd.node_tree.nodes["Background"]
bg.inputs["Color"].default_value = (1, 1, 1, 1); bg.inputs["Strength"].default_value = AMB; sc.world = wd
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"; sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print("RENDER OK", sc.render.resolution_x, sc.render.resolution_y)
