// Film-like image on top of TalkingHead's renderer:
//   - a soft studio backdrop in the scene (instead of the page showing through the canvas)
//   - ambient occlusion (GTAO): the soft contact shadows in the corners of the eyes, under the nose and lips,
//     between collar and neck, which plain real-time lighting misses and which make CG look "floating"
//   - very light film grain and vignette, as from a camera
// TalkingHead keeps calling renderer.render(scene, camera); that call is routed through the effect chain.
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { GTAOPass } from "three/addons/postprocessing/GTAOPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

const CameraLook = {
  uniforms: { tDiffuse: { value: null }, time: { value: 0 }, grain: { value: 0.025 }, vignette: { value: 0.22 } },
  vertexShader: /* glsl */`
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: /* glsl */`
    uniform sampler2D tDiffuse; uniform float time, grain, vignette;
    varying vec2 vUv;
    float rnd(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233)) + time) * 43758.5453); }
    void main() {
      vec4 c = texture2D(tDiffuse, vUv);
      vec2 d = vUv - 0.5;
      c.rgb *= 1.0 - vignette * smoothstep(0.25, 0.85, dot(d, d) * 2.2);
      c.rgb += (rnd(vUv * 1000.0) - 0.5) * grain * c.rgb;  // grain in linear light, stronger in brighter parts
      gl_FragColor = c;
    }`,
};

function backdrop() {
  // Studio paper: light grey-blue, brighter behind the head, darker at the edges and the floor.
  const c = document.createElement("canvas");
  c.width = c.height = 512;
  const g = c.getContext("2d");
  const grad = g.createRadialGradient(256, 190, 20, 256, 230, 420);
  grad.addColorStop(0, "#eef1f5");
  grad.addColorStop(0.55, "#d5dbe3");
  grad.addColorStop(1, "#9aa3ae");
  g.fillStyle = grad;
  g.fillRect(0, 0, 512, 512);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

export function applyRender(head) {
  const r = head.renderer;
  // ACES (TalkingHead's default) stays: compared live with AgX and PBR Neutral, it looked the most like a
  // photo (depth, natural warmth); the other two washed the face out.
  r.toneMapping = THREE.ACESFilmicToneMapping;
  r.toneMappingExposure = 1.0;
  if (r.userData?.composer) return r.userData.composer;
  head.scene.background = backdrop();

  const size = r.getSize(new THREE.Vector2()).multiplyScalar(r.getPixelRatio());
  const target = new THREE.WebGLRenderTarget(size.x, size.y, { type: THREE.HalfFloatType, samples: 4 });
  const composer = new EffectComposer(r, target);
  const pass = new RenderPass(head.scene, head.camera);
  const ao = new GTAOPass(head.scene, head.camera, size.x, size.y);
  ao.output = GTAOPass.OUTPUT.Default;
  ao.blendIntensity = 0.85;
  // small radius and thickness: contact shadows only, no grey halo where the head meets the backdrop
  ao.updateGtaoMaterial({ radius: 0.025, distanceExponent: 1.6, thickness: 0.15, distanceFallOff: 0.5, scale: 1.0, samples: 16 });
  ao.updatePdMaterial({ lumaPhi: 10, depthPhi: 2, normalPhi: 3, radius: 6, rings: 2, samples: 16 });
  const look = new ShaderPass(CameraLook);
  composer.addPass(pass);
  composer.addPass(ao);
  composer.addPass(look);
  composer.addPass(new OutputPass());

  const render = r.render.bind(r);
  let inside = false;
  r.render = (scene, camera) => {
    if (inside || scene !== head.scene) return render(scene, camera);
    inside = true;
    const s = r.getSize(new THREE.Vector2());
    if (s.x !== composer._w || s.y !== composer._h) {
      composer._w = s.x; composer._h = s.y;
      composer.setPixelRatio(r.getPixelRatio());
      composer.setSize(s.x, s.y);
    }
    look.uniforms.time.value = (performance.now() / 1000) % 100;
    composer.render();
    inside = false;
  };
  r.userData = { ...(r.userData || {}), composer, ao, look };
  return composer;
}
