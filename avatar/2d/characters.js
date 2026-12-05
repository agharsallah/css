// The three 2D characters: one per language region (`lang`: where they are from). Each speaks every language;
// `greetings[lang]` is shown before the first question. The art is the character sheet's own drawing (art/,
// prepared by art/prepare.py); `new URL(..., import.meta.url)` keeps the files next to this module (Vite copies them).

const files = {
  lea: [new URL("./art/lea.webp", import.meta.url), new URL("./art/lea-brow-l.webp", import.meta.url),
        new URL("./art/lea-brow-r.webp", import.meta.url)],
  chloe: [new URL("./art/chloe.webp", import.meta.url), new URL("./art/chloe-brow-l.webp", import.meta.url),
          new URL("./art/chloe-brow-r.webp", import.meta.url)],
  luca: [new URL("./art/luca.webp", import.meta.url), new URL("./art/luca-brow-l.webp", import.meta.url),
         new URL("./art/luca-brow-r.webp", import.meta.url)],
};
const art = (id) => ({ base: files[id][0].href, browL: files[id][1].href, browR: files[id][2].href });

export const CHARACTERS2D = {
  lea: { id: "lea", name: "Lea", gender: "female", region: "Deutschschweiz", lang: "de", art: art("lea") },
  chloe: { id: "chloe", name: "Chloé", gender: "female", region: "Romandie", lang: "fr", art: art("chloe") },
  luca: { id: "luca", name: "Luca", gender: "male", region: "Ticino", lang: "it", art: art("luca") },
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
