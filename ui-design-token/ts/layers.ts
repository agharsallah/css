export const layers = {
  base: 0,
  raised: 1,
  nav: 9,
  flyout: 99,
  sticky: 999,
  overlay: 9999,
  aboveOverlay: 99999,
} as const;

export type Layers = typeof layers;
