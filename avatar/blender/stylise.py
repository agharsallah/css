"""Stylised ("animated film") version of a converted avatar: bigger eyes, a slightly bigger head, smooth skin.

    uv run --no-project --with numpy --with opencv-python-headless python blender/stylise.py web/avatars/female.glb web/avatars/female_toon.glb

Works on the GLB directly (no Blender): the vertices and every face shape go through the same smooth warp, so
lip sync, blinking and expressions keep working; the eye and head-top joints move with the mesh. The skeleton
orientations, the weights and the other materials stay as they are.
"""

import json
import struct
import sys

import cv2
import numpy as np

EYE_SCALE = 0.25     # eyes and lids this much bigger
EYE_R = (0.016, 0.034)  # full effect inside, none outside (m)
HEAD_SCALE = 0.07    # head this much bigger, faded in over the neck
NECK = (-0.10, -0.03)  # y from the Head joint: no scaling below, full above
SKIN_SMOOTH = 0.6    # 0 = texture as is, 1 = fully smoothed
NORMAL_FLAT = 0.75   # how much of the skin normal map (pores, wrinkles) to remove


def read_glb(path):
    data = open(path, "rb").read()
    n = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + n])
    rest = data[20 + n:]
    return doc, bytearray(rest[8:8 + struct.unpack("<I", rest[:4])[0]])


def write_glb(path, doc, views):
    """Rebuild the binary chunk from the buffer views' bytes (some replaced)."""
    binary = bytearray()
    for v, b in zip(doc["bufferViews"], views):
        binary += b"\0" * (-len(binary) % 4)
        v["byteOffset"], v["byteLength"] = len(binary), len(b)
        binary += b
    binary += b"\0" * (-len(binary) % 4)
    doc["buffers"][0]["byteLength"] = len(binary)
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binary)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(binary), 0x004E4942) + binary)


def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def local(node):
    m = np.eye(4)
    if "matrix" in node:
        return np.array(node["matrix"]).reshape(4, 4).T
    m[:3, :3] = quat_mat(node.get("rotation", (0, 0, 0, 1))) * np.array(node.get("scale", (1, 1, 1)))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def worlds(doc):
    parent = {c: i for i, n in enumerate(doc["nodes"]) for c in n.get("children", [])}
    out = {}

    def w(i):
        if i not in out:
            out[i] = (w(parent[i]) @ local(doc["nodes"][i])) if i in parent else local(doc["nodes"][i])
        return out[i]

    for i in range(len(doc["nodes"])):
        w(i)
    return out, parent


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def make_warp(eyes, head, neck_y):
    def warp(p):
        p = p.copy()
        # head: scale about the Head joint, faded in over the neck
        k = HEAD_SCALE * smoothstep(neck_y + NECK[0], neck_y + NECK[1], p[:, 1])
        p = head + (p - head) * (1 + k[:, None])
        # eyes: scale about each eyeball centre (after the head scale, so use the moved centres)
        out = p.copy()
        for c in eyes:
            c = head + (c - head) * (1 + HEAD_SCALE)
            d = np.linalg.norm(p - c, axis=1)
            k = EYE_SCALE * (1 - smoothstep(EYE_R[0], EYE_R[1], d))
            out += (p - c) * k[:, None]
        return out
    return warp


def accessor(doc, views, i):
    a = doc["accessors"][i]
    assert a["componentType"] == 5126 and a["type"] == "VEC3" and "sparse" not in a
    v = doc["bufferViews"][a["bufferView"]]
    stride = v.get("byteStride", 12)
    raw = np.frombuffer(bytes(views[a["bufferView"]]), np.uint8)
    off = a.get("byteOffset", 0)
    idx = off + np.arange(a["count"])[:, None] * stride + np.arange(12)[None, :]
    return raw[idx].copy().view("<f4").reshape(-1, 3).astype(np.float64), idx


def read_target(doc, views, i):
    """A morph target's POSITION deltas, dense (Blender writes most of them sparse)."""
    a = doc["accessors"][i]
    if "sparse" not in a:
        return accessor(doc, views, i)[0]
    out = np.zeros((a["count"], 3))
    if "bufferView" in a:
        out = accessor(doc, views, i)[0]
    sp = a["sparse"]
    itype = {5121: "<u1", 5123: "<u2", 5125: "<u4"}[sp["indices"]["componentType"]]
    ib, vb = sp["indices"], sp["values"]
    ids = np.frombuffer(bytes(views[ib["bufferView"]]), itype, count=sp["count"], offset=ib.get("byteOffset", 0))
    vals = np.frombuffer(bytes(views[vb["bufferView"]]), "<f4", count=3 * sp["count"],
                         offset=vb.get("byteOffset", 0)).reshape(-1, 3)
    out[ids] = vals
    return out


def write_dense(doc, views, i, values):
    """Store values as a new dense buffer view (the old sparse data stays, unused)."""
    a = doc["accessors"][i]
    a.pop("sparse", None)
    a.pop("byteOffset", None)
    doc["bufferViews"].append({"buffer": 0, "byteLength": values.size * 4})
    views.append(bytearray(values.astype("<f4").tobytes()))
    a["bufferView"] = len(doc["bufferViews"]) - 1
    a["min"], a["max"] = values.min(0).tolist(), values.max(0).tolist()


def put(doc, views, i, values, idx):
    buf = np.frombuffer(bytes(views[doc["accessors"][i]["bufferView"]]), np.uint8).copy()
    buf[idx] = values.astype("<f4").view(np.uint8).reshape(-1, 12)
    views[doc["accessors"][i]["bufferView"]] = bytearray(buf.tobytes())
    doc["accessors"][i]["min"] = values.min(0).tolist()
    doc["accessors"][i]["max"] = values.max(0).tolist()


def image(doc, views, tex):
    im = doc["images"][doc["textures"][tex]["source"]]
    return im, cv2.imdecode(np.frombuffer(bytes(views[im["bufferView"]]), np.uint8), cv2.IMREAD_UNCHANGED)


def set_image(doc, views, im, img):
    ok, png = cv2.imencode(".png", img)
    views[im["bufferView"]] = bytearray(png.tobytes())
    im["mimeType"] = "image/png"


def smooth_skin(img):
    """Smooth pores and blotches, keep edges (brows, lips, eyes). Colours stay, so the neck seam stays invisible."""
    rgb, alpha = img[..., :3], (img[..., 3:] if img.shape[2] == 4 else None)
    soft = rgb
    for _ in range(3):
        soft = cv2.bilateralFilter(soft, 9, 30, 9)
    out = cv2.addWeighted(soft, SKIN_SMOOTH, rgb, 1 - SKIN_SMOOTH, 0)
    return np.concatenate([out, alpha], axis=2) if alpha is not None else out


def flatten_normals(img):
    flat = np.zeros_like(img)
    flat[..., 0], flat[..., 1], flat[..., 2] = 255, 128, 128  # BGR of (0.5, 0.5, 1)
    if img.shape[2] == 4:
        flat[..., 3] = img[..., 3]
    return cv2.addWeighted(flat, NORMAL_FLAT, img, 1 - NORMAL_FLAT, 0)


def main(src, dst):
    doc, binary = read_glb(src)
    views = [bytearray(binary[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])
             for v in doc["bufferViews"]]
    W, parent = worlds(doc)
    name = {n.get("name"): i for i, n in enumerate(doc["nodes"])}
    head = W[name["Head"]][:3, 3]
    eyes = [W[name[n]][:3, 3] for n in ("LeftEye", "RightEye")]
    warp = make_warp(eyes, head, head[1])

    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            base, idx = accessor(doc, views, prim["attributes"]["POSITION"])
            moved = warp(base)
            for t in prim.get("targets", []):
                if "POSITION" in t:
                    d = read_target(doc, views, t["POSITION"])
                    write_dense(doc, views, t["POSITION"], warp(base + d) - moved)
            put(doc, views, prim["attributes"]["POSITION"], moved, idx)

    # joints inside the warped region move with it (eyes rotate about the new eyeball centres)
    skin = doc["skins"][0]
    ibm_view = doc["accessors"][skin["inverseBindMatrices"]]
    ibm = np.frombuffer(bytes(views[ibm_view["bufferView"]]), "<f4",
                        offset=ibm_view.get("byteOffset", 0), count=16 * len(skin["joints"])).reshape(-1, 4, 4).copy()
    for k, j in enumerate(skin["joints"]):
        nd = doc["nodes"][j]
        if nd["name"] not in ("LeftEye", "RightEye", "HeadTop_End"):
            continue
        pos = warp(W[j][:3, 3][None])[0]
        pw = W[parent[j]]
        nd["translation"] = (np.linalg.inv(pw) @ np.append(pos, 1))[:3].tolist()
        wm = W[j].copy()
        wm[:3, 3] = pos
        ibm[k] = np.linalg.inv(wm).T  # stored column-major
    buf = bytearray(views[ibm_view["bufferView"]])
    off = ibm_view.get("byteOffset", 0)
    buf[off:off + ibm.nbytes] = ibm.astype("<f4").tobytes()
    views[ibm_view["bufferView"]] = buf

    for mt in doc["materials"]:
        if not mt["name"].endswith("_head"):
            continue
        im, img = image(doc, views, mt["pbrMetallicRoughness"]["baseColorTexture"]["index"])
        set_image(doc, views, im, smooth_skin(img))
        if "normalTexture" in mt:
            im, img = image(doc, views, mt["normalTexture"]["index"])
            set_image(doc, views, im, flatten_normals(img))

    write_glb(dst, doc, views)
    print("OK", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
