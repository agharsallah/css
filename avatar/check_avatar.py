"""Check that a GLB avatar has what TalkingHead needs, before trying it in the page.

    python check_avatar.py web/avatars/female.glb web/avatars/male.glb

Checks: a Mixamo-style rig (Hips ... Head, arms, hands), the 52 ARKit face shapes, the 15 Oculus visemes
(mouth shapes for lip sync; TalkingHead can derive them from ARKit if missing), and the file size.
Standard library only.
"""

import json
import struct
import sys
from pathlib import Path

ARKIT = """eyeBlinkLeft eyeBlinkRight eyeLookDownLeft eyeLookDownRight eyeLookInLeft eyeLookInRight eyeLookOutLeft
eyeLookOutRight eyeLookUpLeft eyeLookUpRight eyeSquintLeft eyeSquintRight eyeWideLeft eyeWideRight jawForward jawLeft
jawRight jawOpen mouthClose mouthFunnel mouthPucker mouthLeft mouthRight mouthSmileLeft mouthSmileRight mouthFrownLeft
mouthFrownRight mouthDimpleLeft mouthDimpleRight mouthStretchLeft mouthStretchRight mouthRollLower mouthRollUpper
mouthShrugLower mouthShrugUpper mouthPressLeft mouthPressRight mouthLowerDownLeft mouthLowerDownRight mouthUpperUpLeft
mouthUpperUpRight browDownLeft browDownRight browInnerUp browOuterUpLeft browOuterUpRight cheekPuff cheekSquintLeft
cheekSquintRight noseSneerLeft noseSneerRight tongueOut""".split()
VISEMES = [f"viseme_{v}" for v in "sil PP FF TH DD kk CH SS nn RR aa E I O U".split()]
BONES = """Hips Spine Spine1 Spine2 Neck Head LeftEye RightEye LeftShoulder LeftArm LeftForeArm LeftHand
RightShoulder RightArm RightForeArm RightHand LeftUpLeg LeftLeg LeftFoot RightUpLeg RightLeg RightFoot""".split()


def read_gltf(path: Path) -> dict:
    data = path.read_bytes()
    magic, _, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a GLB file")
    length, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON":
        raise ValueError("first chunk is not JSON")
    return json.loads(data[20:20 + length])


def check(path: Path) -> bool:
    print(f"\n== {path}  ({path.stat().st_size / 1e6:.1f} MB)")
    g = read_gltf(path)
    shapes = set()
    for mesh in g.get("meshes", []):
        shapes.update((mesh.get("extras") or {}).get("targetNames", []))
    bones = {n.get("name", "").removeprefix("mixamorig").lstrip(":") for n in g.get("nodes", [])}
    roots = [g["nodes"][i].get("name") for i in g.get("scenes", [{}])[0].get("nodes", [])] if g.get("scenes") else []

    miss_arkit = [s for s in ARKIT if s not in shapes]
    miss_vis = [s for s in VISEMES if s not in shapes]
    miss_bones = [b for b in BONES if b not in bones]
    ok = not miss_arkit and not miss_bones
    print(f"  rig (Mixamo bones)   {len(BONES) - len(miss_bones)}/{len(BONES)}" + (f"  missing: {miss_bones}" if miss_bones else ""))
    print(f"  ARKit face shapes    {len(ARKIT) - len(miss_arkit)}/52" + (f"  missing: {miss_arkit[:8]}{' ...' if len(miss_arkit) > 8 else ''}" if miss_arkit else ""))
    print(f"  Oculus visemes       {len(VISEMES) - len(miss_vis)}/15" + ("  (TalkingHead derives them from ARKit)" if miss_vis else ""))
    print(f"  scene root           {roots}  {'ok' if 'Armature' in roots else '(no Armature root: TalkingHead falls back to the scene)'}")
    print(f"  meshes {len(g.get('meshes', []))}, materials {len(g.get('materials', []))}, textures {len(g.get('textures', []))}")
    if path.stat().st_size > 40e6:
        print("  large file: consider  npx @gltf-transform/cli optimize in.glb out.glb --compress meshopt")
    print("  -> OK for TalkingHead" if ok else "  -> NOT ready: see what is missing above")
    return ok


if __name__ == "__main__":
    paths = [Path(p) for p in sys.argv[1:]] or sorted(Path(__file__).parent.joinpath("web", "avatars").glob("*.glb"))
    results = [check(p) for p in paths]
    sys.exit(0 if all(results) else 1)
