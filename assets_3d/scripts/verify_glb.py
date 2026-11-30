"""Verify exported BerryTwin .glb against shared/contract.json."""
import json
import os
import bpy

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
GLB_PATH = os.path.join(ROOT_DIR, "frontend", "public", "models", "berrytwin_greenhouse.glb")
CONTRACT_PATH = os.path.join(ROOT_DIR, "shared", "contract.json")

with open(CONTRACT_PATH, "r", encoding="utf-8") as f:
    contract = json.load(f)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB_PATH)

objs = {o.name: o for o in bpy.data.objects}
mats = {m.name: m for m in bpy.data.materials}

total_tris = 0
for o in bpy.data.objects:
    if o.type == "MESH":
        o.data.calc_loop_triangles()
        total_tris += len(o.data.loop_triangles)

print(f"GLB_SIZE_MB={os.path.getsize(GLB_PATH) / (1024 * 1024):.3f}")
print(f"TOTAL_OBJECTS={len(objs)} TOTAL_TRIS={total_tris}")

for dev_id, spec in contract["devices"].items():
    p = spec["gltf_parent"]
    assert p in objs, f"Missing parent {p}"
    for node in spec["gltf_nodes"]:
        assert node in objs, f"Missing node {node}"
    mat_name = spec.get("material_name")
    if mat_name:
        assert mat_name in mats, f"Missing material {mat_name}"
    print(f"DEVICE_OK {dev_id}: parent={p}, nodes={len(spec['gltf_nodes'])}, mat={mat_name}")

for extra in ["sign_screen", "cabinet_screen", "greenhouse_sign", "control_cabinet", "rural_terrain", "rural_river", "rural_bridge", "rural_village", "rural_trees", "farm_accessories"]:
    assert extra in objs, f"Missing showcase prop {extra}"
print("PROPS_OK sign_screen, control_cabinet & 06_Rural_Environment present")

sign_obj = objs["sign_screen"]
uv_layer = sign_obj.data.uv_layers.active
assert uv_layer is not None and len(uv_layer.data) >= 4, "sign_screen missing UVs"
print("SIGN_UV_SAMPLE:", [(round(d.uv[0], 2), round(d.uv[1], 2)) for d in uv_layer.data[:4]])

for check_name in [
    "exhaust_fan_blades_1",
    "exhaust_fan_blades_2",
    "roof_vent_left_1",
    "roof_vent_left_2",
    "roof_vent_right_1",
    "roof_vent_right_2",
]:
    o = objs[check_name]
    loc = tuple(round(v, 3) for v in o.matrix_world.translation)
    rot = tuple(round(v, 4) for v in o.rotation_euler)
    print(f"ORIGIN {check_name}: three_world_loc={loc}, rot={rot}")
