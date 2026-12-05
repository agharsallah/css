// The three 2D characters: one per language region (`lang`: where they are from). Each speaks every language;
// `greetings[lang]` is shown before the first question. Colours are illustration colours (skin, hair) and the CSS
// palette for the clothes (ui-design-token primitives: blue-100 #00327d, cyan-aa #0078bb, blue-70 #4d70a4).

export const CHARACTERS2D = {
  lea: {
    id: "lea", name: "Lea", gender: "female", region: "Deutschschweiz", lang: "de",
    skin: "#f5d0b5", skinShade: "#e3ad8d", blush: "#f19a8e",
    hair: "#7a4630", hairLight: "#9c6043", hairDark: "#55301f", hairStyle: "bun",
    brow: "#5a3322", iris: "#4f7d8f", lips: "#cf6f72", lipsDark: "#a94f56",
    jacket: "#00327d", jacketLight: "#1a4a92", jacketDark: "#002460",
    shirt: "#ffffff", shirtShade: "#dfe6f0", accent: "#00a4e0", lashes: true, earrings: true,
  },
  chloe: {
    id: "chloe", name: "Chloé", gender: "female", region: "Romandie", lang: "fr",
    skin: "#c58b67", skinShade: "#a56e4e", blush: "#d77a6a",
    hair: "#2c1c16", hairLight: "#4a3026", hairDark: "#1a100c", hairStyle: "curls",
    brow: "#24160f", iris: "#4a2d1c", lips: "#a64e57", lipsDark: "#7e343e",
    jacket: "#0078bb", jacketLight: "#1a8ccc", jacketDark: "#005f95",
    shirt: "#fbf3e8", shirtShade: "#eadfce", accent: "#ffffff", lashes: true, earrings: true,
  },
  luca: {
    id: "luca", name: "Luca", gender: "male", region: "Ticino", lang: "it",
    skin: "#ebc19d", skinShade: "#d29f7a", blush: "#e6987f",
    hair: "#3b2a20", hairLight: "#5a4133", hairDark: "#271b14", hairStyle: "short",
    brow: "#2e2018", iris: "#5b3e2b", lips: "#c47f72", lipsDark: "#9c5d52", stubble: "#8a6a55",
    jacket: "#4d70a4", jacketLight: "#6684b1", jacketDark: "#3b5a8a",
    shirt: "#ffffff", shirtShade: "#dfe6f0", tie: "#00327d", accent: "#00a4e0", lashes: false, earrings: false,
  },
};

// The greeting before the first question, per UI language (shown, never spoken).
const GREETING = {
  de: (n, f) => `Grüezi! Ich bin ${n}, ${f ? "die digitale Assistentin" : "der digitale Assistent"} der CSS. Ich erkläre ` +
                "Ihnen Franchise, Selbstbehalt und Prämien. Wie kann ich Ihnen helfen?",
  fr: (n, f) => `Bonjour ! Je suis ${n}, ${f ? "l'assistante numérique" : "l'assistant numérique"} de la CSS. Je vous ` +
                "explique la franchise, la quote-part et les primes. Comment puis-je vous aider ?",
  it: (n) => `Buongiorno! Sono ${n}, l'assistente digitale della CSS. Le spiego ` +
                "franchigia, aliquota percentuale e premi. Come posso aiutarla?",
  en: (n) => `Hello! I'm ${n}, the CSS digital assistant. I can explain your deductible, cost sharing and premiums. ` +
             "How can I help?",
};
for (const c of Object.values(CHARACTERS2D)) {
  c.greetings = Object.fromEntries(Object.entries(GREETING).map(([l, g]) => [l, g(c.name, c.gender === "female")]));
}

export const CHARACTER_IDS = Object.keys(CHARACTERS2D);
