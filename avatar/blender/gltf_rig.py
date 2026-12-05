"""Small GLB helpers (runs inside Blender for mathutils): read/write a GLB, world matrices of its nodes, and
copy bone orientations from a reference avatar so TalkingHead's poses and gestures fit.
"""

import json
import struct

from mathutils import Matrix, Quaternion, Vector


def read_glb(path):
    data = open(path, "rb").read()
    n = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + n])
    rest = data[20 + n:]
    binary = rest[8:8 + struct.unpack("<I", rest[:4])[0]] if rest else b""
    return doc, bytearray(binary)


def write_glb(path, doc, binary):
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    binary = bytes(binary) + b"\0" * (-len(binary) % 4)
    total = 12 + 8 + len(js) + 8 + len(binary)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(binary), 0x004E4942) + binary)


def local_matrix(node):
    if "matrix" in node:
        m = node["matrix"]
        return Matrix([m[0:4], m[4:8], m[8:12], m[12:16]]).transposed()
    t = Vector(node.get("translation", (0, 0, 0)))
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    s = node.get("scale", (1, 1, 1))
    return Matrix.Translation(t) @ Quaternion((w, x, y, z)).to_matrix().to_4x4() @ Matrix.Diagonal((*s, 1))


def world_matrices(doc):
    parent = {c: i for i, n in enumerate(doc["nodes"]) for c in n.get("children", [])}
    cache = {}

    def world(i):
        if i not in cache:
            m = local_matrix(doc["nodes"][i])
            cache[i] = world(parent[i]) @ m if i in parent else m
        return cache[i]

    return {i: world(i) for i in range(len(doc["nodes"]))}, parent


def joint_positions(path):
    """World positions of the skin joints by name, in glTF space (Y up, the avatar looks along +Z)."""
    doc, _ = read_glb(path)
    worlds, _ = world_matrices(doc)
    return {doc["nodes"][j]["name"]: worlds[j].translation.copy() for j in doc["skins"][0]["joints"]}


def copy_orientations(path, reference):
    """Give every joint in `path` the world orientation of the same-named joint in `reference`.

    Joint positions and the mesh stay; joints the reference lacks take their parent's orientation.
    Inverse bind matrices are updated so the mesh is bound exactly as before.
    """
    ref_doc, _ = read_glb(reference)
    ref_worlds, _ = world_matrices(ref_doc)
    ref_rot = {ref_doc["nodes"][j]["name"]: ref_worlds[j].to_quaternion()
               for j in ref_doc["skins"][0]["joints"]}

    doc, binary = read_glb(path)
    old, parent = world_matrices(doc)
    skin = doc["skins"][0]
    joints = skin["joints"]
    new = {}

    def new_world(i):
        if i in new:
            return new[i]
        if i not in joints:
            new[i] = old[i]
            return new[i]
        name = doc["nodes"][i]["name"]
        if name in ref_rot:
            rot = ref_rot[name]
        else:
            rot = new_world(parent[i]).to_quaternion() if i in parent else Quaternion()
        new[i] = Matrix.Translation(old[i].translation) @ rot.to_matrix().to_4x4()
        return new[i]

    for j in joints:
        w = new_world(j)
        local = (new_world(parent[j]).inverted() @ w) if j in parent else w
        t, q, _ = local.decompose()
        node = doc["nodes"][j]
        node.pop("matrix", None)
        node["translation"] = list(t)
        node["rotation"] = [q.x, q.y, q.z, q.w]
        node.pop("scale", None)

    acc = doc["accessors"][skin["inverseBindMatrices"]]
    view = doc["bufferViews"][acc["bufferView"]]
    base = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    for k, j in enumerate(joints):
        off = base + 64 * k
        vals = struct.unpack_from("<16f", binary, off)
        ibm = Matrix([vals[0:4], vals[4:8], vals[8:12], vals[12:16]]).transposed()
        ibm = new[j].inverted() @ old[j] @ ibm
        struct.pack_into("<16f", binary, off, *[ibm[r][c] for c in range(4) for r in range(4)])
    write_glb(path, doc, binary)
