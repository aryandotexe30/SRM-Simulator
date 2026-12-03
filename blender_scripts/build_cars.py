"""
Builds every car in blender_scripts/cars (high detail + LOD1) and exports web/assets/cars.glb.
Usage: Blender -b --factory-startup --python build_cars.py -- <game_dir>
"""
import bpy, sys, os, importlib
GAME = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Documents/Game")
sys.path.insert(0, os.path.join(GAME, "blender_scripts"))
import cars
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
built = []
for k, mid in enumerate(cars.MODELS):
    from cars import fleet, builder
    if mid in fleet.SPECS:
        car = builder.Car(fleet.SPECS[mid])
        make = car.build
    else:
        make = importlib.import_module(f"cars.{mid}").build
    for detail in ("high", "low"):
        ob = make(detail)
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        print("CAR", ob.name, "tris", tris)
        built.append(ob)
os.makedirs(os.path.join(GAME, "blender"), exist_ok=True)
for i, ob in enumerate(built):
    ob.location = ((i // 2) * 6.0, (i % 2) * 3.0, 0)   # line them up in the .blend for viewing
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(GAME, "blender", "cars.blend"))
for ob in built:
    ob.location = (0, 0, 0)
bpy.ops.object.select_all(action="DESELECT")
for ob in built:
    ob.select_set(True)
bpy.ops.export_scene.gltf(filepath=os.path.join(GAME, "web", "assets", "cars.glb"), export_format="GLB",
                          use_selection=True, export_extras=True, export_image_format="NONE",
                          export_apply=True, export_yup=True, export_normals=True)
print("CARS DONE", len(built))
