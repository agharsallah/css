// The three 2D characters: one per language region (`lang`: where they are from). Each speaks every language;
// `greetings[lang]` is shown before the first question. Colours are illustration colours (skin, hair) and the CSS
// palette for the clothes. Drawn after the character sheet (cartoon line, cel shading, full body).

export const CHARACTERS2D = {
  lea: {
    id: "lea", name: "Lea", gender: "female", region: "Deutschschweiz", lang: "de",
    skin: "#f4cfb6", skinShade: "#e2a98c", blush: "#ee9c8c",
    hair: "#9a5833", hairLight: "#bd7742", hairDark: "#6a3a1f", hairStyle: "bun",
    brow: "#7a4426", iris: "#6d879e", lips: "#d98f84", lipsDark: "#b06a62",
    jacket: "#5876a8", jacketLight: "#7590c0", jacketDark: "#40598a", lapel: "#1f3f8f",
    shirt: "#ffffff", shirtShade: "#dde4ef", top: "crew",
    lower: "trousers", legwear: "#2c3d63", shoes: "#2b2220",
    accent: "#19c3e6", lashes: true, earrings: "stud",
  },
  chloe: {
    id: "chloe", name: "Chloé", gender: "female", region: "Romandie", lang: "fr",
    skin: "#b97b57", skinShade: "#985e40", blush: "#cf7a63",
    hair: "#4b2d1e", hairLight: "#714633", hairDark: "#2c1910", hairStyle: "curls",
    brow: "#3a2116", iris: "#4b2a17", lips: "#b06a5c", lipsDark: "#84473d",
    jacket: "#1b8fd2", jacketLight: "#45abe6", jacketDark: "#0c6ea8", lapel: null,
    shirt: "#f8ecd8", shirtShade: "#e8d8bd", top: "vneck",
    lower: "skirt", legwear: "#24345a", shoes: "#2b2220",
    accent: "#f4f4f4", lashes: true, earrings: "pearl",
  },
  luca: {
    id: "luca", name: "Luca", gender: "male", region: "Ticino", lang: "it",
    skin: "#dcae88", skinShade: "#c08e69", blush: "#d99579",
    hair: "#2f2724", hairLight: "#4d413a", hairDark: "#1c1614", hairStyle: "short",
    brow: "#2a201c", iris: "#7a4a1e", lips: "#c08a78", lipsDark: "#94604f", stubble: "#6e5141",
    jacket: "#5876a8", jacketLight: "#7590c0", jacketDark: "#40598a", lapel: null,
    shirt: "#f7f9fc", shirtShade: "#dce3ee", top: "shirt",
    lower: "trousers", legwear: "#2c3a55", shoes: "#5a3b28",
    accent: "#19c3e6", lashes: false, earrings: null,
  },
};

/** the outline colour of every character (the cartoon line) */
export const OUTLINE = "#2b2220";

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
