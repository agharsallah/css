/**
 * CSS Insurance Switzerland — Tailwind CSS v3 Preset
 *
 * Usage in tailwind.config.js / tailwind.config.ts:
 *   import cssPreset from "../ui-design-token/tailwind/preset.js";
 *   export default { presets: [cssPreset], content: [...] };
 */

/** @type {import('tailwindcss').Config} */
const cssPreset = {
  theme: {
    extend: {
      fontFamily: {
        sans: ["MuseoSans", "Nunito Sans", "Helvetica Neue", "Helvetica", "Arial", "sans-serif"],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Monaco", "Consolas", "monospace"],
      },
      colors: {
        css: {
          blue: {
            DEFAULT: "#00327d",
            deep: "#0d358c",
            100: "#00327d",
            70: "#4d70a4",
            60: "#6684b1",
            50: "#8098be",
            40: "#99adcb",
            30: "#b3c2d8",
            20: "#ccd6e5",
            15: "#d9e0ec",
            10: "#e6ebf2",
            5: "#f2f5f9",
          },
          cyan: {
            DEFAULT: "#00a4e0",
            aa: "#0078bb",
            active: "#008bca",
            100: "#00a4e0",
            40: "#99dbf3",
            30: "#b3e4f6",
            20: "#d5edfa",
            10: "#e6f6fc",
          },
          purple: {
            DEFAULT: "#9b50c8",
            dark: "#462564",
            deep: "#5b317c",
            indigo: "#454f9a",
            orchid: "#8c439d",
            bright: "#9b50c8",
            active: "#b44ccc",
            20: "#ebdcf4",
            10: "#f5eefa",
            5: "#faf6fc",
          },
          magenta: {
            DEFAULT: "#a40664",
            vivid: "#c91b82",
            bright: "#ff548c",
            10: "#ffeef4",
          },
          green: {
            DEFAULT: "#009467",
            aa: "#007d57",
            bright: "#00e09d",
            10: "#e6f4f0",
            5: "#f2faf7",
          },
          red: {
            DEFAULT: "#d53419",
            dark: "#bd2d14",
            10: "#fee9e7",
          },
          orange: {
            DEFAULT: "#bb4d00",
            20: "#f6e9e1",
            10: "#fcf6f2",
          },
          yellow: "#ffc015",
          surface: {
            page: "#f7f7f4",
            card: "#ffffff",
            subtle: "#f2f2ed",
          },
          border: {
            card: "#e8e9e7",
            warm: "#dededc",
          },
        },
      },
      backgroundImage: {
        "css-primary": "linear-gradient(140deg, #00327d 0%, #00a4e0 100%)",
        "css-tricolor": "linear-gradient(to bottom right, #00327d 20%, #0078bb 70%, #00a4e0 100%)",
        "css-ai": "linear-gradient(to top right, #454f9a 0%, #8c439d 100%)",
        "css-purple": "linear-gradient(207.35deg, #8c439d -17.28%, #454f9a 86.39%)",
      },
      borderRadius: {
        "css-xs": "2px",
        "css-sm": "4px",
        "css-md": "8px",
        "css-lg": "12px",
        "css-xl": "16px",
        "css-btn-sm": "1.5rem",
        "css-btn": "2rem",
      },
      boxShadow: {
        "css-sm": "0 8px 24px -12px rgba(0, 0, 0, 0.08)",
        "css-lg": "0 12px 24px -8px rgba(0, 0, 0, 0.08)",
        "css-xl": "0 12px 48px -8px rgba(0, 0, 0, 0.12)",
        "css-nav":
          "0 0 2px 0 rgba(0, 0, 0, 0.04), 0 2px 4px 0 rgba(0, 0, 0, 0.06), 0 8px 12px 0 rgba(0, 0, 0, 0.04)",
        "css-card":
          "0 1rem 4rem rgba(98, 104, 116, 0.08), 0 0.5rem 1rem rgba(98, 104, 116, 0.04), 0 0.25rem 0.5rem rgba(98, 104, 116, 0.02), 0 0.125rem 0.125rem rgba(98, 104, 116, 0.01)",
      },
      screens: {
        "css-xs": "360px",
        "css-sm": "600px",
        "css-md": "840px",
        "css-lg": "1024px",
        "css-xl": "1280px",
        "css-2xl": "1440px",
      },
    },
  },
};

export default cssPreset;
