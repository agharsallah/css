// The avatar characters and their files. No three.js here: an app can check which files exist (cheap HEAD
// requests) before it loads the 3D code at all.

// Rocketbox characters (MIT) converted by blender/rocketbox_rig.py. With the arms down, Rocketbox's suit shoulders
// stay square and high; turning the collar bones down a little (radians) gives a natural slope.
const lowerShoulders = (a) => ({ baseline: {}, retarget: { LeftShoulder: { ry: a }, RightShoulder: { ry: -a } } });

// The first file that exists is used: the Rocketbox character, else the CC0 placeholder.
// base: where the .glb files are served ("/avatars/"); toon: the stylised variants from blender/stylise.py.
export function characters(base = "/avatars/", { toon = false } = {}) {
  const t = toon ? "_toon" : "";
  return {
    f: { label: "Frau", body: "F", candidates: [{ url: `${base}female${t}.glb`, ...lowerShoulders(0.3) },
                                                { url: `${base}mpfb.glb`, baseline: {} }],
         greeting: "Grüezi! Ich bin die digitale Assistentin der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und " +
                   "Prämien. Wie kann ich Ihnen helfen?" },
    // The man's suit is very wide: lowered less (0.4 made a coat-hanger slope) and the arms set 15 % closer in
    // (shoulders: the arm joints move towards the collar bones; avatar.js applies it).
    m: { label: "Mann", body: "M", candidates: [{ url: `${base}male${t}.glb`, ...lowerShoulders(0.25), shoulders: 0.85 }],
         greeting: "Grüezi! Ich bin der digitale Assistent der CSS. Ich erkläre Ihnen Franchise, Selbstbehalt und " +
                   "Prämien. Wie kann ich Ihnen helfen?" },
  };
}

// Body language (motion.js) rests on Mixamo's "Breathing Idle" (FBX, "Without Skin"), see README; used only if the
// file exists. Mixamo's talking, thinking and greeting clips were dropped: game motion, arms through the suit.
export const animations = (base = "/animations/") => ({ idle: `${base}idle.fbx` });

export async function exists(url) {
  try {
    const r = await fetch(url, { method: "HEAD" });
    // a dev server may answer a missing file with its index.html: only a real file counts
    return r.ok && !(r.headers.get("content-type") || "").includes("text/html");
  } catch {
    return false;
  }
}

// { id: the first candidate file that exists } for every character; a character without any file is left out.
export async function findCharacters(chars) {
  const found = {};
  await Promise.all(Object.entries(chars).map(async ([id, c]) => {
    for (const candidate of c.candidates) if (await exists(candidate.url)) { found[id] = candidate; return; }
  }));
  return found;
}

// { name: url } of the animation files that exist.
export async function findAnimations(anims) {
  const found = {};
  await Promise.all(Object.entries(anims).map(async ([name, url]) => { if (await exists(url)) found[name] = url; }));
  return found;
}

// WebGL is needed for the 3D avatar; without it an app shows its fallback.
export function webglAvailable() {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}
