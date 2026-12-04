export const layout = {
  breakpoints: {
    xs: "360px",
    sm: "600px",
    md: "840px",
    lg: "1024px",
    xl: "1280px",
    xxl: "1440px",
  },
  grid: {
    columns: { base: 4, md: 8, xl: 12 },
    gap: { base: "1rem", lg: "1.5rem" },
  },
  container: {
    content: "78rem",
    wide: "84rem",
    wideExtra: "90rem",
    app: "856px",
    appNarrow: "640px",
    appExtraNarrow: "480px",
  },
  chrome: {
    navWidthDesktop: "296px",
    navHeightMobile: "83px",
    headerHeightMobile: "4rem",
    headerHeightTablet: "5rem",
    headerHeightDesktop: "5.5rem",
    headerHeightWide: "6rem",
    sitePaddingMobile: "16px",
    sitePaddingDesktop: "64px",
    sitePaddingOverlay: "24px",
    logoWidthMobile: "64px",
    logoWidthDesktop: "88px",
    logoWidthLarge: "140px",
  },
} as const;

export type Layout = typeof layout;
