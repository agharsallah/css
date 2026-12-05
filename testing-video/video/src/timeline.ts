// One place for every timing in the film (seconds). Scenes read their length from here,
// so re-timing to the final narration means editing this file only.
export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;

export const s = (seconds: number) => Math.round(seconds * FPS);

export type SceneId =
  | "coldOpen"
  | "bill"
  | "phone"
  | "listen"
  | "answer"
  | "speak"
  | "followUp"
  | "recommend"
  | "limit"
  | "hood"
  | "montage"
  | "close";

// Scene lengths in seconds (hard limit for the demo: 2:00). Starts are computed, so re-timing a scene
// shifts everything after it. Matches the recommended script in SCRIPTS.md (version C, 2-minute cut).
const LENGTHS: [SceneId, number][] = [
  ["coldOpen", 3],
  ["bill", 6],
  ["phone", 3],
  ["listen", 12],
  ["answer", 9],
  ["speak", 6],
  ["followUp", 8],
  ["recommend", 12],
  ["limit", 11.5],
  ["hood", 30],
  ["montage", 6],
  ["close", 10],
];

export const SCENES: [SceneId, number, number][] = (() => {
  let at = 0;
  return LENGTHS.map(([id, len]) => {
    const row: [SceneId, number, number] = [id, at, at + len];
    at += len;
    return row;
  });
})();

export const TOTAL_SECONDS = SCENES[SCENES.length - 1][2];
const startOf = (id: SceneId) => SCENES.find((x) => x[0] === id)![1];

// Voice-over lines: [scene, seconds into that scene, text]. Shown as subtitles; the narration audio uses the
// same table (one file per line, see jobs/narration.py).
const VO_LINES: [SceneId, number, string][] = [
  ["bill", 0.4, "Your first medical bill of your own."],
  ["bill", 2.3, "Franchise. Selbstbehalt. What do you actually pay?"],
  ["phone", 0.2, "You could search a website. Or you could simply ask."],
  ["answer", 1.0, "In her own dialect. Step by step. With the source."],
  ["followUp", 1.5, "It remembers the conversation. No need to start again."],
  ["recommend", 7.0, "No sales pitch. It helps you decide, and knows when a person should."],
  ["limit", 6.7, "And when it reaches its limits, it says so, and hands over safely."],
  ["hood", 0.6, "First, the dialect is recognised, personal data is removed, and guardrails decide if we may answer."],
  ["hood", 6.6, "Emergencies always go to a human."],
  ["hood", 9.0, "Apertus explains, grounded in official sources. Code does the maths: the model never invents a number."],
  ["hood", 16.0, "The spoken dialect is checked against the written answer. And Deaf customers can sign."],
  ["hood", 22.0, "Every layer is tested. Every part is open and replaceable. CSS stays in control."],
  ["close", 0.3, "Not a chatbot that can speak."],
  ["close", 2.5, "A better way to be heard, understood and supported."],
];

// Narration file per line (index = position in VO_LINES), from jobs/narration.py. Pick the take per line here.
const TAKES: number[] = [1, 1, 2, 2, 1, 2, 1, 1, 1, 1, 2, 2, 1, 1];

export const VO: { at: number; text: string; file: string }[] = VO_LINES.map(([id, off, text], i) => ({
  at: startOf(id) + off,
  text,
  file: `narration/vo_${String(i).padStart(2, "0")}_take${TAKES[i] ?? 1}.wav`,
}));

// Customer recordings on screen (film seconds), so the music ducks under them too.
export const CUSTOMER_AUDIO: [number, number][] = [
  [startOf("listen") + 1.0, startOf("listen") + 11.2],
  [startOf("recommend") + 0.4, startOf("recommend") + 7.0],
  [startOf("limit") + 0.4, startOf("limit") + 6.5],
];

// Score (jobs/music.py). Empty string = no music yet.
export const MUSIC = "music/score_seed47.wav";
