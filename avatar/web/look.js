// Studio lighting, materials and small idle movements on top of TalkingHead.
// TalkingHead already breathes, blinks, shifts its weight and moves its head; this adds a light setup with soft
// shadows, less plastic-looking skin and fabric, and small facial movements while the avatar waits.
import * as THREE from "three";

// TalkingHead's own lights, turned down: the studio lights below do the work.
export const HEAD_LIGHT_OPTIONS = { lightAmbientIntensity: 0.15, lightDirectIntensity: 0, lightSpotIntensity: 0 };

let studio = null;

function makeStudio(head) {
  const g = new THREE.Group();
  g.name = "studio-lights";
  // Key: warm, from the viewer's upper left, casts soft shadows (chin, collar, nose).
  const key = new THREE.DirectionalLight(0xfff1e0, 3.4);
  key.position.set(-2.2, 2.6, 1.3);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  Object.assign(key.shadow.camera, { left: -0.6, right: 0.6, top: 0.6, bottom: -0.6, near: 0.5, far: 6 });
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.02;
  key.shadow.radius = 4;
  // Fill: cool and weak, from the right, keeps the shadow side readable.
  const fill = new THREE.DirectionalLight(0xdfe8ff, 0.45);
  fill.position.set(1.8, 1.4, 1.8);
  // Rim: from behind, separates hair and shoulders from the background.
  const rim = new THREE.DirectionalLight(0xffffff, 2.0);
  rim.position.set(0.9, 1.7, -2.2);
  g.add(key, fill, rim);
  g.userData.key = key;
  g.userData.rim = rim;
  return g;
}

// The key and rim lights (hair.js uses them for the hair shine). Valid after applyLook().
export const studioLights = () => ({ key: studio.userData.key, rim: studio.userData.rim });

// Call after every head.showAvatar(): adds the lights (once) and adjusts the new avatar's materials.
export function applyLook(head) {
  const r = head.renderer;
  r.shadowMap.enabled = true;
  r.shadowMap.type = THREE.PCFSoftShadowMap;
  r.toneMappingExposure = 1.05;
  head.scene.environmentIntensity = 0.3;  // RoomEnvironment reflections: softer, less plastic
  if (!studio) studio = makeStudio(head);
  if (!studio.parent) head.scene.add(studio);
  const target = head.armature.getObjectByName("Head");
  if (target) studio.userData.key.target = target;

  head.armature.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
    for (const m of [].concat(o.material)) {
      if (!m || !("roughness" in m)) continue;
      const skin = /head/i.test(m.name);
      m.metalness = 0;
      m.roughness = skin ? 0.58 : 0.82;  // skin a little glossy, fabric matte
      if (m.normalMap) m.normalScale.set(skin ? 0.6 : 1, skin ? 0.6 : 1);
      if (skin && "sheen" in m) {  // soft velvety sheen at grazing angles, as skin has
        m.sheen = 0.35;
        m.sheenRoughness = 0.7;
        m.sheenColor.set(0xffd8cc);
      }
      m.needsUpdate = true;
    }
  });
}

// Small facial movements while idle: a slight smile, raised brows, a glance away, a "thinking" mouth.
// isBusy() returns true while the avatar speaks or listens; then nothing is added.
const IDLE_MOVES = [
  { mt: { mouthSmileLeft: 0.18, mouthSmileRight: 0.18 }, hold: 1800 },
  { mt: { browInnerUp: 0.25, browOuterUpLeft: 0.12, browOuterUpRight: 0.12 }, hold: 700 },
  { mt: { mouthPressLeft: 0.2, mouthPressRight: 0.2 }, hold: 1200 },
  { mt: { mouthSmileLeft: 0.12, cheekSquintLeft: 0.1 }, hold: 1400 },
  { look: true, hold: 1500 },
];

export function startIdleLife(head, isBusy) {
  let timer = null;
  const next = () => { timer = setTimeout(step, 4000 + Math.random() * 5000); };
  const step = () => {
    if (!isBusy() && !document.hidden) {
      const m = IDLE_MOVES[Math.floor(Math.random() * IDLE_MOVES.length)];
      if (m.look) {
        const s = head.nodeAvatar.getBoundingClientRect();
        head.lookAt(s.left + s.width * (Math.random() < 0.5 ? 0.25 : 0.75), s.top + s.height * 0.3, m.hold);
      } else {
        // Same mechanism as TalkingHead's breathing: ease in 400 ms, hold, ease out 500 ms.
        const vs = Object.fromEntries(Object.entries(m.mt).map(([k, v]) => [k, [v, v, 0]]));
        head.animQueue.push(head.animFactory({ name: "idleface", dt: [400, m.hold, 500], vs }));
      }
    }
    next();
  };
  next();
  return () => clearTimeout(timer);
}
