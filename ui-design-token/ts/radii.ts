export const radii = {
  none: "0px",
  xs: "2px",
  sm: "4px",
  md: "8px",
  lg: "12px",
  xl: "16px",
  buttonSm: "1.5rem",
  button: "2rem",
  full: "9999px",
} as const;

export type Radii = typeof radii;
