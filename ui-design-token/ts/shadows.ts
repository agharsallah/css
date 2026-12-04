export const shadows = {
  none: "none",
  sm: "0 8px 24px -12px rgba(0, 0, 0, 0.08)",
  lg: "0 12px 24px -8px rgba(0, 0, 0, 0.08)",
  xl: "0 12px 48px -8px rgba(0, 0, 0, 0.12)",
  xlUp: "0 12px 48px 8px rgba(0, 0, 0, 0.12)",
  navItem:
    "0 0 2px 0 rgba(0, 0, 0, 0.04), 0 2px 4px 0 rgba(0, 0, 0, 0.06), 0 8px 12px 0 rgba(0, 0, 0, 0.04)",
  card:
    "0 1rem 4rem rgba(98, 104, 116, 0.08), 0 0.5rem 1rem rgba(98, 104, 116, 0.04), 0 0.25rem 0.5rem rgba(98, 104, 116, 0.02), 0 0.125rem 0.125rem rgba(98, 104, 116, 0.01)",
  cardHover:
    "0 1rem 1rem rgba(98, 104, 116, 0.01), 0 0.5rem 0.5rem rgba(98, 104, 116, 0.02), 0 0.25rem 0.25rem rgba(98, 104, 116, 0.04), 0 0.125rem 0.125rem rgba(98, 104, 116, 0.06)",
  cardPressed:
    "0 0.5rem 0.5rem rgba(98, 104, 116, 0.01), 0 0.25rem 0.25rem rgba(98, 104, 116, 0.04), 0 0.125rem 0.125rem rgba(98, 104, 116, 0.12)",
  focusRingPrimary: "0 0 0 0.125rem #ffffff, 0 0 0 0.25rem #00327d",
  focusRingCyan: "0 0 0 0.125rem #0078bb",
  focusRingAi: "0 0 0 0.125rem #9b50c8",
  focusRingError: "inset 0 0 0 1px #d53419",
} as const;

export type Shadows = typeof shadows;
