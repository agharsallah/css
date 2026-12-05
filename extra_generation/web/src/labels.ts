// The renderer's own words (buttons, screen-reader labels). German for the prototype.
// TODO when the module is wired in: take them from config/responses.yaml per locale, like web/ does.
export const LABELS = {
  deck: "Folien",
  slide: "Folie",
  back: "Vorherige Folie",
  next: "Nächste Folie",
  sources: "Quellen",
  total: "Total",
  value: "Wert",
  slideOf: (i: number, n: number) => `Folie ${i} von ${n}`,
};
