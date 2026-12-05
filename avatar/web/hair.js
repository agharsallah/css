// More real hair for the Rocketbox characters, whose hair is painted on the scalp (plus a few see-through strips):
//   1. Shine: hair reflects light as a soft band across the strands, not as a round spot (Kajiya-Kay model,
//      two highlights: a white one and a coloured one shifted towards the tips).
//   2. (in blender/rocketbox_rig.py: the scalp is subdivided, so the outline has no corners)
//   3. Depth: thin see-through layers ("shells") above the painted hair, each with fine strands; fewer strands
//      the further out, darker near the roots. Gives volume and a soft, slightly fuzzy edge.
// Where the hair is: the dark parts of the head texture, above the brows or behind the face.
// The strands run backwards over the top (combed back) and downwards at the back and the ponytail.
import * as THREE from "three";
import { addShaderPatch } from "./patch.js";

const SETTINGS = {
  // strands: clumps around the head (about 2 mm each)
  f: { length: 0.0015, layers: 8, strands: 280 },   // slicked back: lies flat
  m: { length: 0.004, layers: 12, strands: 320 },   // short hair: a bit more volume
};

const COMMON = /* glsl */`
  uniform vec3 hairKeyDir, hairKeyColor, hairRimDir, hairRimColor;
  uniform float hairShine;
  varying float vHairRegion;
  varying vec3 vHairTan, vHairRest, vHairAcross;
  float hairHash(float n) { return fract(sin(n * 12.9898) * 43758.5453); }
  vec3 hairSpec(vec3 T, vec3 N, vec3 V, vec3 L, vec3 base) {
    vec3 H = normalize(L + V);
    vec3 t1 = normalize(T + N * 0.08), t2 = normalize(T - N * 0.12);
    float d1 = dot(t1, H), d2 = dot(t2, H);
    float s1 = pow(sqrt(max(0.0, 1.0 - d1 * d1)), 160.0) * 0.35;
    float s2 = pow(sqrt(max(0.0, 1.0 - d2 * d2)), 36.0) * 0.18;
    float facing = smoothstep(-0.15, 0.35, dot(N, L));
    return (vec3(s1) + s2 * normalize(base + 1e-4) * 0.9) * facing;
  }
`;

const VERTEX_PARS = /* glsl */`
  attribute float hairRegion;
  attribute float hairLayer;
  uniform float hairLength, hairEyeY;
  varying float vHairRegion, vHairLayer;
  varying vec3 vHairTan, vHairRest, vHairAcross;
`;

// After skinnormal_vertex: the strand direction from the rest-pose normal, then skinned like the normal.
const VERTEX_TAN = /* glsl */`
  vec3 hN = normalize(normal);
  vec3 comb = position.y > hairEyeY ? vec3(0.0, -0.35, -1.0) : vec3(0.0, -1.0, -0.2);
  vec3 hT = comb - hN * dot(comb, hN);
  hT = length(hT) < 1e-3 ? vec3(0.0, -1.0, 0.0) : normalize(hT);
  vHairRest = position;
  vHairAcross = normalize(cross(hN, hT));
  #ifdef USE_SKINNING
    hT = (skinMatrix * vec4(hT, 0.0)).xyz;
  #endif
  vHairTan = normalize(normalMatrix * hT);
  vHairRegion = hairRegion;
  vHairLayer = hairLayer;
`;

// Soft strand edges with alpha-to-coverage, without punching holes into the see-through canvas: colour replaces
// what is there, but alpha only adds (over the head it stays 1; past the outline the page shows through softly).
function strandEdges(material, alphaTest) {
  Object.assign(material, {
    transparent: false, alphaTest, alphaToCoverage: true, depthWrite: true,  // glTF "BLEND" had turned it off
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
    blendSrc: THREE.OneFactor, blendDst: THREE.ZeroFactor,
    blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneFactor,
  });
}

function patch(material, { shell = false, cards = false, uniforms }) {
  addShaderPatch(material, shell ? "hair-shell" : cards ? "hair-cards" : "hair-base", (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\n" + VERTEX_PARS)
      .replace("#include <skinnormal_vertex>", "#include <skinnormal_vertex>\n" + VERTEX_TAN)
      .replace("#include <begin_vertex>",
        "#include <begin_vertex>\n" + (shell ? "transformed += normalize(normal) * hairLayer * hairLength;" : ""));
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\n" + COMMON + "varying float vHairLayer;\nuniform float hairStrands;\nuniform vec3 hairCenter;")
      .replace("#include <map_fragment>", `#include <map_fragment>
        float hairLum = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));
        // dark = hair; up to 0.13 so the highlights painted into the texture count as hair too (skin is ~0.3)
        float hairM = vHairRegion * smoothstep(0.13, 0.05, hairLum);
        ${cards ? "diffuseColor.rgb *= smoothstep(0.0, 0.6, diffuseColor.a);  // the strips' faint edges are pale in the texture" : ""}
        ${shell ? `
        // Strands combed back: lines of equal angle around the front-back axis through the head (on top they
        // run backwards, on the sides backwards too, all meeting at the back), cut into pieces of random length.
        vec3 hq = vHairRest - hairCenter;
        float hs = atan(hq.y, hq.x) * hairStrands / 6.2832;
        float hid = floor(hs);
        float hseg = floor(hairHash(hid) * 3.0 - hq.z * 7.0);  // long pieces (~14 cm): strands, not stubble
        float hr = hairHash(hid * 1.37 + hseg * 7.13);
        float hkeep = step(pow(vHairLayer, 0.8) * 0.9 + 0.05, hr);
        float hw = fwidth(hs);  // strand width in pixels: thinner than ~1 px, use its average cover (no flicker)
        float hprof = 1.0 - abs(fract(hs) - 0.5) * 2.0;
        float hline = smoothstep(0.35 - hw, 0.35 + hw, hprof);
        float hcover = (1.0 - pow(vHairLayer, 0.8) * 0.9 - 0.05) * 0.65;
        // towards the edge of the hair (hairline, temples) the outer layers fade first: hair gets thinner there
        float hedge = smoothstep(0.5 + 0.45 * vHairLayer, 1.0, hairM);
        // layers seen edge-on (the outline) would show bristles: fade the outer ones there, keep a soft fringe
        float hface = abs(dot(normalize(vNormal), normalize(vViewPosition)));
        float hgraze = mix(1.0, smoothstep(0.05, 0.45, hface), pow(vHairLayer, 0.6));
        diffuseColor.a = hedge * hgraze * mix(hkeep * hline, hcover, smoothstep(0.4, 1.2, hw));
        diffuseColor.rgb *= mix(0.6, 1.0, vHairLayer) * mix(0.85, 1.15, hairHash(hid * 3.1));
        ` : ""}`)
      // Hair is not skin: rougher, much weaker plain reflection, no skin sheen (look.js sets those for the whole
      // head material). The strand shine below replaces the reflection.
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.85, hairM);")
      .replace("#include <lights_physical_fragment>", `#include <lights_physical_fragment>
        material.specularColor *= 1.0 - 0.8 * hairM;
        material.specularColorBlended *= 1.0 - 0.8 * hairM;
        material.specularF90 *= 1.0 - 0.9 * hairM;  // else grazing angles still reflect white (Fresnel)
        #ifdef USE_SHEEN
          material.sheenColor *= 1.0 - hairM;
        #endif`)
      .replace("#include <opaque_fragment>", `
        {
          vec3 hV = normalize(vViewPosition);
          vec3 hT = normalize(vHairTan);
          vec3 hs = hairSpec(hT, normal, hV, hairKeyDir, diffuseColor.rgb) * hairKeyColor
                  + hairSpec(hT, normal, hV, hairRimDir, diffuseColor.rgb) * hairRimColor * 0.6;
          outgoingLight += hs * hairShine * hairM;
        }
        #include <opaque_fragment>`);
  });
}

// Rest-pose position of a bone in the mesh's space (glTF: Y up, the face looks along +Z).
function restPos(mesh, name) {
  const i = mesh.skeleton.bones.findIndex((b) => b.name === name);
  return new THREE.Vector3().setFromMatrixPosition(mesh.skeleton.boneInverses[i].clone().invert());
}

// 1 above the brows or behind the face, 0 on the face (eyebrows, eyelashes, pupils and lips are dark too).
function regionAttr(geo, eye) {
  const p = geo.attributes.position, out = new Float32Array(p.count);
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i), z = p.getZ(i);
    const above = THREE.MathUtils.smoothstep(y, eye.y + 0.03, eye.y + 0.045);
    const behind = THREE.MathUtils.smoothstep(-z, -eye.z + 0.06, -eye.z + 0.08);
    out[i] = Math.max(above, behind);
  }
  geo.setAttribute("hairRegion", new THREE.BufferAttribute(out, 1));
  if (!geo.attributes.hairLayer) geo.setAttribute("hairLayer", new THREE.BufferAttribute(new Float32Array(p.count), 1));
  return out;
}

// The hair area of the head mesh, repeated `layers` times, as a skinned mesh that shares the head's skeleton
// and face-shape weights (so it follows the head and the brows).
function makeShells(mesh, region, cfg) {
  const g = mesh.geometry, idx = g.index.array;
  const tris = [];
  for (let t = 0; t < idx.length; t += 3) {
    if (region[idx[t]] > 0.5 && region[idx[t + 1]] > 0.5 && region[idx[t + 2]] > 0.5) tris.push(idx[t], idx[t + 1], idx[t + 2]);
  }
  const used = [...new Set(tris)];
  const remap = new Map(used.map((v, k) => [v, k]));
  const n = used.length, L = cfg.layers;
  const geo = new THREE.BufferGeometry();
  const copy = (attr) => {
    const s = attr.itemSize, src = attr.array, dst = new src.constructor(n * L * s);
    for (let l = 0; l < L; l++) for (let k = 0; k < n; k++) for (let c = 0; c < s; c++) dst[(l * n + k) * s + c] = src[used[k] * s + c];
    return new THREE.BufferAttribute(dst, s, attr.normalized);
  };
  for (const name of ["position", "normal", "uv", "skinIndex", "skinWeight", "hairRegion"]) geo.setAttribute(name, copy(g.attributes[name]));
  const layer = new Float32Array(n * L);
  for (let l = 0; l < L; l++) layer.fill((l + 1) / L, l * n, (l + 1) * n);
  geo.setAttribute("hairLayer", new THREE.BufferAttribute(layer, 1));
  const index = new Uint32Array(tris.length * L);
  for (let l = 0; l < L; l++) for (let t = 0; t < tris.length; t++) index[l * tris.length + t] = l * n + remap.get(tris[t]);
  geo.setIndex(new THREE.BufferAttribute(index, 1));
  if (g.morphAttributes.position) {
    geo.morphAttributes.position = g.morphAttributes.position.map(copy);
    geo.morphTargetsRelative = g.morphTargetsRelative;
  }
  const mat = mesh.material.clone();
  strandEdges(mat, 0.5);
  Object.assign(mat, { side: THREE.FrontSide, normalMap: null });
  if ("sheen" in mat) mat.sheen = 0;
  const shell = new THREE.SkinnedMesh(geo, mat);
  shell.name = "hair-shells";
  shell.bind(mesh.skeleton, mesh.bindMatrix);
  shell.morphTargetDictionary = mesh.morphTargetDictionary;
  shell.morphTargetInfluences = mesh.morphTargetInfluences;  // same array: follows every face shape
  shell.position.copy(mesh.position);
  shell.quaternion.copy(mesh.quaternion);
  shell.scale.copy(mesh.scale);
  shell.frustumCulled = false;
  shell.receiveShadow = true;
  shell.castShadow = false;
  mesh.parent.add(shell);
  return shell;
}

// Call after applyLook(head). `who` is "f" or "m". Returns the uniforms (to tune live: window.hair).
export function applyHair(head, who, lights) {
  const cfg = SETTINGS[who] || SETTINGS.f;
  const meshes = [];
  head.armature.traverse((o) => { if (o.isSkinnedMesh && o.name !== "hair-shells") meshes.push(o); });
  const headMesh = meshes.find((o) => /_head$/.test(o.material.name));
  if (!headMesh) return null;
  const eyeL = restPos(headMesh, "LeftEye"), eyeR = restPos(headMesh, "RightEye");
  const eye = eyeL.add(eyeR).multiplyScalar(0.5);
  const uniforms = {
    hairKeyDir: { value: new THREE.Vector3() }, hairKeyColor: { value: new THREE.Color() },
    hairRimDir: { value: new THREE.Vector3() }, hairRimColor: { value: new THREE.Color() },
    hairShine: { value: 0.05 }, hairLength: { value: cfg.length }, hairStrands: { value: cfg.strands },
    hairEyeY: { value: eye.y },
    hairCenter: { value: new THREE.Vector3(eye.x, eye.y + 0.01, eye.z - 0.09) },
  };
  // Light directions in view space, every frame (the camera can move).
  const v = new THREE.Vector3(), t = new THREE.Vector3();
  const update = (camera) => {
    for (const [light, dir, col] of [[lights.key, "hairKeyDir", "hairKeyColor"], [lights.rim, "hairRimDir", "hairRimColor"]]) {
      light.getWorldPosition(v).sub(light.target.getWorldPosition(t)).transformDirection(camera.matrixWorldInverse);
      uniforms[dir].value.copy(v);
      uniforms[col].value.copy(light.color).multiplyScalar(light.intensity);
    }
  };

  for (const m of meshes) {
    const name = m.material.name;
    if (!/_head$|_opacity$/.test(name)) continue;
    const region = regionAttr(m.geometry, eye);
    if (/_opacity$/.test(name)) {  // see-through hair strips (ponytail, the man's top): no harsh sorting edges
      strandEdges(m.material, 0.12);  // low: the strips' soft edges stay soft (0.4 gave stair steps)
    }
    patch(m.material, { uniforms, cards: /_opacity$/.test(name) });
    m.onBeforeRender = (r, s, camera) => update(camera);
    if (m === headMesh) {
      const shell = makeShells(m, region, cfg);
      patch(shell.material, { shell: true, uniforms });
    }
  }
  return uniforms;
}
