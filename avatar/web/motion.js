// Body language of a customer adviser at a counter: upright and calm, small movements only.
//   - Base: Mixamo's "Breathing Idle" (web/animations/idle.fbx, see README), looping, with its hip sway damped
//     and without its head and neck (TalkingHead keeps the head: eye contact, emphasis nods).
//   - Stance: the hands rest loosely together in front of the waist, while listening and while speaking.
//   - Beats: on the stressed syllables of an answer one hand opens a little forward and settles back, as people
//     do while explaining (the same stresses that lift the brows, lipsync.js stressPeaks).
//   - Wave: the greeting; the right hand up beside the shoulder, the forearm swinging gently.
//   - TalkingHead's hand gestures (handup, side, ...) still work: the stance fades out while one plays.
// Mixamo's talking, thinking, greeting and nod clips were tried and dropped: they are game motion (arms flung
// wide, leaning forward, a hand on the hip) and their arms cut through the bulky Rocketbox suit.
// All poses are small rotations added to the bones every frame, just before TalkingHead renders.

const HIP_SWAY = 0.35;   // keep this share of the idle's hip rotation (Mixamo's sways ~10 degrees)
const HIP_SHIFT = 0.12;  // and of its sideways weight shift (~18 cm: the head moved ~10 cm across the frame)
const SPINE_SWAY = 0.6;  // and of its spine lean (~3 degrees per spine bone)
// TalkingHead's moods turn the whole upper body and head around (up to +-17 degrees while waiting): a character
// looking about. Keep this share of the turn and the side tilt, so the adviser faces the customer.
const BODY_TURN = 0.35;
// TalkingHead's body poses the avatar may take; the others (hands behind the back, on the hip, ...) are mapped to "side".
const CALM_POSES = ["side", "straight"];

// The poses, as rotations (local Euler x, y, z, radians) added to the right arm's bones; the left arm mirrors them
// (x, -y, -z). Found by trying on both Rocketbox avatars, which share the skeleton. "fingers" is added to each
// joint of the four fingers, "thumb" to each thumb joint. Tunable live in the console: motion.pose.
export const POSE = {
  stance: {  // hands loosely clasped in front of the belt, the fingers curled around the other hand
    Arm: [0, 0, 0], ForeArm: [0.7, 0, -1.05], Hand: [0, 0, 0], fingers: [0, 0, 0.35], thumb: [0, 0, 0],
  },
  beat: {    // one hand opened a little outward and up, the palm turning up, the fingers relaxing
    Arm: [0, 0, 0], ForeArm: [-0.3, 0, -1.35], Hand: [0, -0.5, 0], fingers: [0, 0, 0.12], thumb: [0, 0, 0],
  },
};
const PARTS = ["Arm", "ForeArm", "Hand"];
const FINGERS = ["Index", "Middle", "Ring", "Pinky"];

const ease = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));

export function makeMotion(head, anims) {
  const natural = !!anims.idle;  // ?anim=off (no files): TalkingHead's own body movement only
  let beats = [], waveStart = 0, waveUntil = 0, stance = 0, last = performance.now();

  const motion = {
    anims,
    canTalk: natural,
    pose: POSE,

    // Load the idle clip once (TalkingHead caches it), calm it down, and start it.
    async preload() {
      // TalkingHead's moods switch now and then to a random body pose; some put the hands behind the back
      // ("back"), on the hip, spread wide, or kneel. An adviser stands calmly: every such pose becomes "side".
      // Aliasing the templates covers every mood, the gender variants and any later playPose("back").
      for (const name of Object.keys(head.poseTemplates)) {
        if (!CALM_POSES.includes(name)) head.poseTemplates[name] = head.poseTemplates.side;
      }
      if (!natural) return;
      for (const mood of Object.values(head.animMoods)) {
        for (const a of mood.anims || []) {
          if (a.name !== "head") continue;
          for (const state of [a.idle, a.speaking]) {
            for (const k of ["bodyRotateY", "bodyRotateZ"]) {
              const r = state?.vs?.[k]?.[0];
              if (Array.isArray(r)) state.vs[k] = [[r[0] * BODY_TURN, r[1] * BODY_TURN, ...r.slice(2)]];
            }
          }
        }
      }
      await head.playAnimation(anims.idle, null, 0.01);
      head.stopAnimation();
      const item = head.animClips.find((c) => c.url === `${anims.idle}-0`);
      if (item) {
        const clip = item.clip;
        clip.tracks = clip.tracks.filter((t) => !/^(Head|Neck)\./.test(t.name));
        for (const p of Object.keys(item.pose.props)) if (/^(Head|Neck)\./.test(p)) delete item.pose.props[p];
        // Damp the weight shift towards the first frame: the hips and the legs (TalkingHead re-centres the hips
        // over the feet every frame, so leg movement alone would slide the whole body sideways).
        // The spine keeps more (SPINE_SWAY), so the breathing stays visible.
        // The arms are held at the first frame: the clip swings them ~15 cm apart and together, which pulled the
        // clasped hands open every few seconds.
        for (const t of clip.tracks) {
          const keep = /^(Hips|(Left|Right)(UpLeg|Leg|Foot|ToeBase))\.quaternion$/.test(t.name) ? HIP_SWAY
            : /^Spine\d?\.quaternion$/.test(t.name) ? SPINE_SWAY
            : /^(Left|Right)(Shoulder|Arm|ForeArm|Hand)\.quaternion$/.test(t.name) ? 0 : null;
          if (keep !== null) {
            const Q = head.camera.quaternion.constructor, q0 = new Q().fromArray(t.values, 0), q = new Q();
            for (let i = 0; i < t.values.length; i += 4) q.fromArray(t.values, i).slerp(q0, 1 - keep).toArray(t.values, i);
          } else if (t.name === "Hips.position") {
            const x0 = t.values[0], z0 = t.values[2];
            for (let i = 0; i < t.values.length; i += 3) {
              t.values[i] = x0 + (t.values[i] - x0) * HIP_SHIFT;
              t.values[i + 2] = z0 + (t.values[i + 2] - z0) * HIP_SHIFT;
            }
          }
        }
      }
      motion.idle();
    },

    // Back to rest: the idle loop (restarted if a new avatar stopped it), no beats, no wave.
    idle() {
      beats = [];
      waveUntil = 0;
      if (natural && !head.mixer) head.playAnimation(anims.idle, null, 3600);
    },

    // Beats for an answer that starts now. peaks: [{t ms, v}] from stressPeaks. Returns false without them.
    talk(peaks) {
      if (!natural) return false;
      const now = performance.now();
      // alternate the hands, and leave out every third stress, so it doesn't look mechanical
      beats = peaks.filter((_, k) => k % 3 !== 2).map((p, k) => ({
        at: now + p.t, side: k % 2 ? "L" : "R", a: Math.min(1, Math.max(0.4, (p.v - 0.6) * 1.6)),
      }));
      return true;
    },

    // After an answer: rest, with TalkingHead's own head nod if wanted (it moves only the head).
    done(nod) {
      motion.idle();
      if (nod) head.playGesture("yes", 1.6);
    },

    // TalkingHead's hand gestures (handup, index, side, ...). The idle clip keeps running (stopping or switching
    // it let TalkingHead's standing pose take over for a moment, and the feet stepped); while a gesture plays the
    // arms follow TalkingHead's pose instead of the clip (see the frame loop below).
    gesture(name, seconds = 3, mirror = false) {
      head.playGesture(name, seconds, mirror);
    },

    // The greeting wave.
    wave(seconds = 2.8) {
      motion.gesture("handup", seconds, true);
      waveStart = performance.now();
      waveUntil = waveStart + seconds * 1000;
    },
  };

  // --- every frame -------------------------------------------------------------------------------------------
  let armature = null, bones = {};
  const Q = head.camera.quaternion.constructor, E = head.camera.rotation.constructor;
  const Z = new head.camera.up.constructor(0, 0, 1);
  const q = new Q(), e = new E();
  const turn = (bone, x, y, z) => { if (bone) bone.quaternion.multiply(q.setFromEuler(e.set(x, y, z))); };

  // How far each hand is into a beat right now (0..1): up in 0.35 s to the stress, held, down in 0.7 s.
  function beatLevel(now, side) {
    let level = 0;
    for (const b of beats) {
      if (b.side !== side) continue;
      const d = now - b.at;
      const v = d < -350 ? 0 : d < 0 ? ease((d + 350) / 350) : d < 150 ? 1 : ease(1 - (d - 150) / 700);
      level = Math.max(level, v * b.a);
    }
    return level;
  }

  // TalkingHead writes its own pose (with a hand gesture, if one plays) to the bones, then the idle clip overwrites
  // them. Keep a copy of TalkingHead's arm pose from in between, for while a gesture plays.
  let armBones = [];
  const own = new Map();  // bone -> TalkingHead's rotation this frame
  const updatePoseBase = head.updatePoseBase.bind(head);
  head.updatePoseBase = (t) => {
    updatePoseBase(t);
    if (stance < 1) for (const b of armBones) (own.get(b) || own.set(b, new Q()).get(b)).copy(b.quaternion);
  };

  const render = head.render.bind(head);
  head.render = () => {
    const now = performance.now(), dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    if (armature !== head.armature) {
      armature = head.armature;
      bones = {};
      armature?.traverse((o) => { if (o.isBone) bones[o.name] = o; });
      armBones = Object.values(bones).filter((b) => /^(Left|Right)(Shoulder|Arm|ForeArm|Hand)/.test(b.name));
      own.clear();
    }
    if (natural && armature) {
      // stance in and out over ~0.6 s; out while a TalkingHead hand gesture (or the wave) plays
      const target = head.gesture ? 0 : 1;
      stance += Math.sign(target - stance) * Math.min(Math.abs(target - stance), dt / 0.6);
      const s = ease(stance);
      // while a gesture plays, the arms follow TalkingHead (the gesture) instead of the idle clip
      if (s < 1 && head.mixer) for (const b of armBones) if (own.has(b)) b.quaternion.slerp(own.get(b), 1 - s);
      if (s > 0) {
        for (const [side, name] of [["R", "Right"], ["L", "Left"]]) {
          const b = beatLevel(now, side), m = side === "R" ? 1 : -1;  // the left side mirrors y and z
          const mix = (key) => POSE.stance[key].map((v, i) => s * (v + (POSE.beat[key][i] - v) * b) * (i ? m : 1));
          for (const part of PARTS) turn(bones[name + part], ...mix(part));
          const f = mix("fingers"), th = mix("thumb");
          for (const finger of FINGERS) for (let j = 1; j <= 3; j++) turn(bones[`${name}Hand${finger}${j}`], ...f);
          for (let j = 1; j <= 3; j++) turn(bones[`${name}HandThumb${j}`], ...th);
        }
      }
    }
    if (now < waveUntil && bones.RightForeArm && bones.RightHand) {
      const t = (now - waveStart) / 1000, left = (waveUntil - now) / 1000;
      const env = Math.min(1, Math.max(0, (t - 0.5) / 0.3), Math.max(0, left / 0.4));  // after the raise, before the drop
      const phase = t * 2 * Math.PI * 1.8;  // ~1.8 swings a second
      bones.RightForeArm.quaternion.multiply(q.setFromAxisAngle(Z, env * (0.05 + 0.2 * Math.sin(phase))));
      bones.RightHand.quaternion.multiply(q.setFromAxisAngle(Z, env * 0.12 * Math.sin(phase - 0.8)));  // the wrist lags
    }
    render();
  };
  return motion;
}
