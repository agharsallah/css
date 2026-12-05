// Body language of a customer adviser at a counter: upright and calm, small movements only.
//   - Base: Mixamo's "Breathing Idle" (web/animations/idle.fbx, see README), looping, with its hip sway damped
//     and without its head and neck (TalkingHead keeps the head: eye contact, emphasis nods).
//   - Stance: the hands rest loosely together in front of the waist, while listening and while speaking.
//   - Beats: on the stressed syllables of an answer one hand opens a little forward and settles back, as people
//     do while explaining (the same stresses that lift the brows, lipsync.js stressPeaks).
//   - Wave: the greeting; the right hand up beside the shoulder, the forearm swinging gently.
//   - TalkingHead's hand gestures (handup, side, ...) still work: the stance fades out while one plays.
//   - Signing (sign): the answer to a signed question, as a demo: two-handed shapes in front of the chest (two of
//     TalkingHead's gestures each, templates "sign-N") with small wrist movements in between. Not DSGS.
//   - Dancing (dance, the app's /hidden page): bounce, sway and head bob on the beat, an arm move every two bars.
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

// Signing (a demo stand-in, not DSGS): the answer to a signed question is shown as text, and the avatar "signs"
// alongside it: two-handed hand shapes, one after the other, with small wrist and forearm movements in between.
// Each shape is two of TalkingHead's one-handed gestures ([left, right]; the right one mirrored), registered as
// gesture templates "sign-0", "sign-1", ...
const SIGN_SHAPES = [
  ["index", "ok"], ["handup", "index"], ["ok", "thumbup"], ["thumbup", "handup"], ["index", "index"],
  ["handup", "ok"], ["ok", "index"], ["index", "handup"],
];
// The hands in the signing space: the gesture hand (raised beside the head) brought in front of the chest (added to
// the gesture's rotations, left arm; the right mirrors). Found by trying on both characters; tunable live:
// motion.signPose, then motion.buildTemplates().
export const SIGN_POSE = { Arm: [0, 0.5, 0], ForeArm: [0, 0, 0], Hand: [0, 0, 0] };
const SIGN_STEP_MS = [420, 760];  // how long each hand shape is held (random in between)
const SIGN_MOVE_MS = 260;         // TalkingHead's blend from one shape to the next

// Dancing (the hidden fun page): a groove on the beat, with arm moves that change every two bars. All of it is
// added per frame like the stance, so it stops at once with idle().
export const DANCE = {
  bpm: 118,
  bounce: 0.035,    // hips down on every beat (metres)
  sway: 0.09,       // hips side to side over two beats (radians)
  twist: 0.14,      // shoulders turning against the hips
  nod: 0.12,        // head bob on the beat
};
// The arm moves, in order (two bars each): gestures of TalkingHead held for the move, or the stance with beats.
const DANCE_MOVES = ["groove", "up", "point", "clap", "groove", "wave", "point", "up"];

const ease = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));

export function makeMotion(head, anims) {
  const natural = !!anims.idle;  // ?anim=off (no files): TalkingHead's own body movement only
  let beats = [], waveStart = 0, waveUntil = 0, stance = 0, last = performance.now();
  let signing = null;  // { start, until, timer, resolve } while the avatar signs
  let dancing = null;  // { clock() -> ms since beat 0, bpm, move } while it dances

  // Two of TalkingHead's one-handed gestures as one two-handed template ("X.quaternion" values, which
  // TalkingHead's propsToThreeObjects reads as they are). The right hand is the mirror image of `right`.
  function twoHands(left, right, lower = SIGN_POSE) {
    const Q = head.camera.quaternion.constructor, E = head.camera.rotation.constructor;
    const l = head.propsToThreeObjects(head.gestureTemplates[left]);
    const r = head.mirrorPose(head.propsToThreeObjects(head.gestureTemplates[right]));
    const out = {};
    const put = (k, q) => { out[k] = { x: q.x, y: q.y, z: q.z, w: q.w }; };
    for (const [k, q] of Object.entries(l)) if (k.startsWith("Left")) put(k, q);
    for (const [k, q] of Object.entries(r)) if (k.startsWith("Right")) put(k, q);
    for (const part of PARTS) {
      const [x, y, z] = lower[part];
      if (!x && !y && !z) continue;
      for (const [side, m] of [["Left", 1], ["Right", -1]]) {
        const k = `${side}${part}.quaternion`;
        if (!out[k]) continue;
        const q = new Q(out[k].x, out[k].y, out[k].z, out[k].w).multiply(new Q().setFromEuler(new E(x, y * m, z * m)));
        put(k, q);
      }
    }
    return out;
  }

  // (Re)build the signing and dancing gesture templates (after a new avatar, or after motion.signPose changed).
  function buildTemplates() {
    SIGN_SHAPES.forEach(([l, r], i) => { head.gestureTemplates[`sign-${i}`] = twoHands(l, r); });
    const none = { Arm: [0, 0, 0], ForeArm: [0, 0, 0], Hand: [0, 0, 0] };
    head.gestureTemplates["dance-up"] = twoHands("handup", "handup", none);
    head.gestureTemplates["dance-wave"] = twoHands("side", "side", none);
    head.gestureTemplates["dance-clap"] = head.gestureTemplates.namaste;
  }

  function endSigning() {
    if (!signing) return;
    clearTimeout(signing.timer);
    const done = signing.resolve;
    signing = null;
    done();
  }

  const motion = {
    anims,
    canTalk: natural,
    pose: POSE,
    signPose: SIGN_POSE,
    dancePose: DANCE,
    get signing() { return !!signing; },
    get dancing() { return !!dancing; },
    buildTemplates,

    // Load the idle clip once (TalkingHead caches it), calm it down, and start it.
    async preload() {
      // TalkingHead's moods switch now and then to a random body pose; some put the hands behind the back
      // ("back"), on the hip, spread wide, or kneel. An adviser stands calmly: every such pose becomes "side".
      // Aliasing the templates covers every mood, the gender variants and any later playPose("back").
      for (const name of Object.keys(head.poseTemplates)) {
        if (!CALM_POSES.includes(name)) head.poseTemplates[name] = head.poseTemplates.side;
      }
      buildTemplates();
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

    // Back to rest: the idle loop (restarted if a new avatar stopped it), no beats, no wave, no signing, no dance.
    idle() {
      beats = [];
      waveUntil = 0;
      endSigning();
      if (dancing) head.stopGesture(400);  // a dance move's gesture is held until the next move
      dancing = null;
      if (natural && !head.mixer) head.playAnimation(anims.idle, null, 3600);
    },

    // "Sign" for about `ms`: two-handed shapes one after the other (a demo, not real signs). Resolves when done,
    // or at once when idle() (stop, barge-in) ends it.
    sign(ms) {
      motion.idle();
      return new Promise((resolve) => {
        const now = performance.now();
        const me = { start: now, until: now + Math.max(1500, ms), timer: 0, resolve };
        signing = me;
        let last = -1;
        const step = () => {
          if (signing !== me) return;
          const left = me.until - performance.now();
          if (left < SIGN_STEP_MS[0]) {
            head.stopGesture(500);
            me.timer = setTimeout(endSigning, 500);
            return;
          }
          let k;
          do k = Math.floor(Math.random() * SIGN_SHAPES.length); while (k === last);
          last = k;
          const hold = SIGN_STEP_MS[0] + Math.random() * (SIGN_STEP_MS[1] - SIGN_STEP_MS[0]);
          // the gesture lasts past the next step (TalkingHead would drop it back to rest in between)
          head.playGesture(`sign-${k}`, (hold + 1500) / 1000, false, SIGN_MOVE_MS);
          me.timer = setTimeout(step, hold);
        };
        step();
      });
    },

    // Dance until idle(). clock: ms since a beat (e.g. the music's), default: from now.
    dance({ bpm = DANCE.bpm, clock } = {}) {
      motion.idle();
      const t0 = performance.now();
      dancing = { bpm, clock: clock || (() => performance.now() - t0), move: null };
      lastBeat = -1;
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

  // While signing: the wrists and forearms keep moving a little between the hand shapes (small circles and
  // flicks, the hands out of phase), faded in and out with the signing.
  function signFrame(now) {
    const t = (now - signing.start) / 1000, left = (signing.until - now) / 1000;
    const env = Math.min(1, t / 0.5, Math.max(0, left / 0.6));
    for (const [name, m, ph] of [["Right", 1, 0], ["Left", -1, 1.9]]) {
      const w = 2 * Math.PI * t;
      turn(bones[`${name}ForeArm`], 0, env * 0.18 * Math.sin(1.3 * w + ph) * m, 0);
      turn(bones[`${name}Hand`], env * 0.28 * Math.sin(1.9 * w + ph), 0, env * 0.16 * Math.sin(1.1 * w + ph + 0.7) * m);
    }
  }

  // Dancing: the body on the beat (bounce, sway, shoulders against the hips, head bob) and an arm move that
  // changes every two bars (DANCE_MOVES): gestures blend in through TalkingHead, the beat is added here.
  let lastBeat = -1;
  function danceFrame(now) {
    const b = dancing.clock() / (60000 / dancing.bpm);
    if (b < 0) return;
    const beat = Math.floor(b), dip = (1 + Math.cos(2 * Math.PI * b)) / 2, half = Math.sin(Math.PI * b);
    const move = DANCE_MOVES[Math.floor(b / 8) % DANCE_MOVES.length];
    if (move !== dancing.move) {
      dancing.move = move;
      if (move === "groove") head.stopGesture(250);
      else if (move === "up") head.playGesture("dance-up", 3600, false, 300);
      else if (move === "clap") head.playGesture("dance-clap", 3600, false, 300);
      else if (move === "wave") head.playGesture("dance-wave", 3600, false, 300);
    }
    if (beat !== lastBeat) {
      lastBeat = beat;
      if (move === "point") head.playGesture("index", 3600, beat % 4 >= 2, 180);  // the other hand every two beats
      if (move === "groove") {
        beats = beats.filter((x) => now - x.at < 1500);
        beats.push({ at: now + 60, side: beat % 2 ? "L" : "R", a: 1 });
      }
    }
    const D = DANCE;
    if (bones.Hips) {
      bones.Hips.position.y -= D.bounce * dip;
      turn(bones.Hips, 0, 0, D.sway * half);
    }
    turn(bones.Spine1, 0, D.twist * half, -0.6 * D.sway * half);
    turn(bones.Spine2, 0, 0.5 * D.twist * half, 0);
    turn(bones.Neck, D.nod * dip, 0, 0.4 * D.sway * half);
    if (move === "up" || move === "wave") {  // pump the raised hands on the beat
      for (const [name, m] of [["Right", 1], ["Left", -1]]) {
        turn(bones[`${name}ForeArm`], 0, 0, 0.35 * dip * m);
        turn(bones[`${name}Hand`], 0.3 * dip, 0, 0);
      }
    }
    if (move === "clap") {  // the hands part and meet again on every beat
      turn(bones.RightArm, 0, 0, -0.25 * (1 - dip));
      turn(bones.LeftArm, 0, 0, 0.25 * (1 - dip));
    }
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
    if (signing && armature) signFrame(now);
    if (dancing && armature) danceFrame(now);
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
