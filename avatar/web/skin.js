// Skin and eyes, on top of look.js:
//   - Light under the skin (subsurface scattering, approximated): light that enters skin comes out a little
//     further on, reddened. So the shadow edge on the face is soft and warm instead of a grey cut, and thin parts
//     (ears, nostrils, edges) glow slightly red when the rim light is behind them. Only on skin-coloured pixels
//     (the body texture also holds the suit and shirt).
//   - Wet eyes: the eyeballs get a smooth, glossy surface, so the key light and the studio show as small
//     catchlights, the main sign of a living eye.
import * as THREE from "three";
import { addShaderPatch } from "./patch.js";

const COMMON = /* glsl */`
  uniform vec3 skinKeyDir, skinKeyColor, skinRimDir, skinRimColor, skinEyeL, skinEyeR;
  uniform float skinSSS, skinEyeR2;
  varying vec3 vSkinRest;
  float skinness(vec3 c) {  // linear RGB: reddish, not too dark, clearly saturated
    float sat = (c.r - c.b) / max(c.r, 1e-3);
    return smoothstep(0.03, 0.08, c.r) * smoothstep(0.25, 0.45, sat) * step(c.b, c.g) * step(c.g, c.r);
  }
`;

function patchSkin(material, uniforms, eyes) {
  addShaderPatch(material, eyes ? "skin-eyes" : "skin", (sh) => {
    Object.assign(sh.uniforms, uniforms);
    sh.vertexShader = sh.vertexShader
      .replace("#include <common>", "#include <common>\nvarying vec3 vSkinRest;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvSkinRest = position;");
    sh.fragmentShader = sh.fragmentShader
      .replace("#include <common>", "#include <common>\n" + COMMON)
      .replace("#include <map_fragment>", `#include <map_fragment>
        float skinM = skinness(diffuseColor.rgb);
        float eyeM = ${eyes ? "max(smoothstep(skinEyeR2 * 1.02, skinEyeR2 * 0.9, dot(vSkinRest - skinEyeL, vSkinRest - skinEyeL)), smoothstep(skinEyeR2 * 1.02, skinEyeR2 * 0.9, dot(vSkinRest - skinEyeR, vSkinRest - skinEyeR)))" : "0.0"};
        skinM *= 1.0 - eyeM;`)
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.06, eyeM);")
      .replace("#include <lights_physical_fragment>", `#include <lights_physical_fragment>
        material.specularColor = mix(material.specularColor, vec3(0.05), eyeM);
        material.specularColorBlended = mix(material.specularColorBlended, vec3(0.05), eyeM);
        material.specularF90 = mix(material.specularF90, 1.0, eyeM);
        #ifdef USE_SHEEN
          material.sheenColor *= 1.0 - eyeM;
        #endif`)
      .replace("#include <opaque_fragment>", `
        {
          vec3 sV = normalize(vViewPosition);
          float ndl = dot(normal, skinKeyDir);
          float wrap = max(0.0, (ndl + 0.45) / 1.45) - max(0.0, ndl);
          vec3 scatter = vec3(1.0, 0.3, 0.14) * wrap * skinKeyColor;
          float back = pow(clamp(dot(sV, -normalize(skinRimDir + normal * 0.35)), 0.0, 1.0), 5.0);
          vec3 through = vec3(1.0, 0.25, 0.1) * back * skinRimColor * 0.35;
          outgoingLight += diffuseColor.rgb * (scatter + through) * skinM * skinSSS * RECIPROCAL_PI;
        }
        #include <opaque_fragment>`);
  });
}

// Eyeball centre and radius (rest pose, mesh space) from the vertices bound to an eye bone.
function eyeball(mesh, name) {
  const bones = mesh.skeleton.bones, bi = bones.findIndex((b) => b.name === name);
  const c = new THREE.Vector3().setFromMatrixPosition(mesh.skeleton.boneInverses[bi].clone().invert());
  const g = mesh.geometry, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, p = g.attributes.position;
  let r = 0;
  const v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    for (let k = 0; k < 4; k++) {
      if (si.getComponent(i, k) === bi && sw.getComponent(i, k) > 0.9) r = Math.max(r, v.fromBufferAttribute(p, i).distanceTo(c));
    }
  }
  return { c, r };
}

export function applySkin(head, lights) {
  const meshes = [];
  head.armature.traverse((o) => { if (o.isSkinnedMesh && /_head$|_body$/.test(o.material?.name || "")) meshes.push(o); });
  const headMesh = meshes.find((o) => /_head$/.test(o.material.name));
  if (!headMesh) return null;
  const L = eyeball(headMesh, "LeftEye"), R = eyeball(headMesh, "RightEye");
  const r = Math.max(L.r, R.r) || 0.012;
  const uniforms = {
    skinKeyDir: { value: new THREE.Vector3() }, skinKeyColor: { value: new THREE.Color() },
    skinRimDir: { value: new THREE.Vector3() }, skinRimColor: { value: new THREE.Color() },
    skinEyeL: { value: L.c }, skinEyeR: { value: R.c }, skinEyeR2: { value: r * r }, skinSSS: { value: 0.5 },  // 1.0 made the face orange
  };
  const v = new THREE.Vector3(), t = new THREE.Vector3();
  const update = (camera) => {
    for (const [light, dir, col] of [[lights.key, "skinKeyDir", "skinKeyColor"], [lights.rim, "skinRimDir", "skinRimColor"]]) {
      light.getWorldPosition(v).sub(light.target.getWorldPosition(t)).transformDirection(camera.matrixWorldInverse);
      uniforms[dir].value.copy(v);
      uniforms[col].value.copy(light.color).multiplyScalar(light.intensity);
    }
  };
  for (const m of meshes) {
    patchSkin(m.material, uniforms, m === headMesh);
    const prev = m.onBeforeRender;
    m.onBeforeRender = (...a) => { prev?.(...a); update(a[2]); };
  }
  return { uniforms, eyeRadius: r };
}
