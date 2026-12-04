export const spacing = {
  scale: {
    0: "0rem",
    1: "0.25rem",
    2: "0.5rem",
    3: "0.75rem",
    4: "1rem",
    5: "1.25rem",
    6: "1.5rem",
    7: "1.75rem",
    8: "2rem",
    10: "2.5rem",
    12: "3rem",
    14: "3.5rem",
    16: "4rem",
    20: "5rem",
    24: "6rem",
  },
  curve: {
    tiny: { base: "0.25rem" },
    small: { base: "0.5rem" },
    smallerRegular: { base: "1rem", sm: "1.5rem", lg: "2rem" },
    regular: { base: "1.5rem", md: "2rem" },
    smallerMedium: { base: "1rem", sm: "1.5rem", lg: "2rem", xl: "2.5rem" },
    medium: { base: "1.5rem", sm: "2rem", lg: "2.5rem", xl: "3rem" },
    smallerLarge: { base: "2rem", sm: "3rem", lg: "4rem" },
    large: { base: "3rem", sm: "3.5rem", lg: "5rem" },
    big: { base: "3rem", sm: "3.5rem", lg: "5rem", xl: "6rem" },
  },
} as const;

export type Spacing = typeof spacing;
