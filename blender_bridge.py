"""Executed inside Blender 4.x in background; no automatic embedded scripts."""
import bpy, sys
from pathlib import Path
src,dst=map(Path,sys.argv[sys.argv.index('--')+1:]); s=src.suffix.lower(); d=dst.suffix.lower()
bpy.ops.wm.read_factory_settings(use_empty=True)
if s=='.blend': bpy.ops.wm.open_mainfile(filepath=str(src),load_ui=False,use_scripts=False)
elif s=='.fbx': bpy.ops.import_scene.fbx(filepath=str(src))
elif s in {'.gltf','.glb'}: bpy.ops.import_scene.gltf(filepath=str(src))
elif s=='.obj': bpy.ops.wm.obj_import(filepath=str(src))
elif s=='.stl': bpy.ops.wm.stl_import(filepath=str(src))
elif s=='.ply': bpy.ops.wm.ply_import(filepath=str(src))
else: raise ValueError('Unsupported Blender import: '+s)
if d=='.blend': bpy.ops.wm.save_as_mainfile(filepath=str(dst))
elif d=='.fbx': bpy.ops.export_scene.fbx(filepath=str(dst),path_mode='COPY',embed_textures=True)
elif d=='.glb': bpy.ops.export_scene.gltf(filepath=str(dst),export_format='GLB')
elif d=='.stl': bpy.ops.wm.stl_export(filepath=str(dst))
elif d=='.ply': bpy.ops.wm.ply_export(filepath=str(dst))
elif d=='.obj': bpy.ops.wm.obj_export(filepath=str(dst),export_materials=False)
else: raise ValueError('Unsupported Blender export: '+d)
