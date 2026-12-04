export const typography = {
  fontFamily: {
    sans: '"MuseoSans", "Nunito Sans", "Helvetica Neue", Helvetica, Arial, sans-serif',
    sansList: ["MuseoSans", "Nunito Sans", "Helvetica Neue", "Helvetica", "Arial", "sans-serif"],
    mono: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
  },
  fontWeight: {
    thin: 100,
    light: 300,
    regular: 400,
    medium: 500,
    bold: 700,
  },
  lineHeight: {
    brand: 1.1,
    display: 1.2,
    headingTight: 1.3,
    heading: 1.4,
    subheading: 1.5,
    ui: 1.6,
    body: 1.8,
  },
  letterSpacing: {
    tight: "-0.01em",
    normal: "0em",
    buttonSm: "0.5px",
    buttonLg: "1px",
  },
  scale: {
    tiny: { base: "0.8125rem", sm: "0.875rem" },
    small: { base: "0.875rem", sm: "1rem" },
    medium: { base: "1rem", lg: "1.25rem" },
    regular: { base: "1.125rem", sm: "1.25rem" },
    large: { base: "1.125rem", sm: "1.25rem", lg: "1.5rem" },
    smallerBig: { base: "1.25rem", sm: "1.5rem" },
    big: { base: "1.25rem", sm: "1.5rem", lg: "1.75rem" },
    biggerBig: { base: "1.5rem", sm: "1.75rem", lg: "2rem", xl: "2.5rem" },
    smallerHuge: { base: "1.75rem", sm: "2rem", lg: "2.5rem", xl: "3rem" },
    huge: { base: "2rem", sm: "2.5rem", lg: "3rem", xl: "4rem" },
    brand: { base: "2rem", sm: "2.5rem", lg: "3rem", xl: "4rem" },
    campaign: { base: "2rem", sm: "3rem", lg: "4.5rem", xl: "5rem", xxl: "6rem" },
  },
} as const;

export type Typography = typeof typography;
