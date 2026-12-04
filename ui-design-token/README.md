# CSS Switzerland — UI Design Tokens

Modular, reusable design tokens, webfonts (`MuseoSans`), color scales, gradients, responsive typography curves, layout/grid tokens, elevations, motion curves, and brand assets extracted directly from **CSS Insurance Switzerland** (`css.ch` and the `my.css.ch` customer portal).

## Structure

```text
ui-design-token/
├── tokens/                  # Source-of-truth W3C DTCG JSON modules
│   ├── index.json
│   ├── colors.json          # Primitive palette + semantic roles (brand, text, surface, border, action, ai, status)
│   ├── gradients.json       # Brand blue, SIA AI purple, and status gradients
│   ├── typography.json      # MuseoSans weights & responsive css.ch type curves
│   ├── spacing.json         # 4px static scale + responsive size curves
│   ├── layout.json          # Breakpoints, 4/8/12 grid, container & myCSS app widths
│   ├── radii.json           # Border radii (2px..16px + pill buttons)
│   ├── shadows.json         # myCSS elevations, css.ch layered card shadows & focus rings
│   ├── motion.json          # Durations, easing curves, reduced-motion tokens
│   └── layers.json          # Z-index stack (nav -> above-overlay)
├── css/                     # Modular CSS Custom Properties (zero side-effects in index.css)
│   ├── index.css            # Master entrypoint importing all token sheets
│   ├── fonts.css            # @font-face rules for MuseoSans (100, 300, 300i, 400, 500, 500i, 700)
│   ├── colors.css           # --css-primitive-* and --css-color-* tokens
│   ├── gradients.css        # --css-gradient-* tokens
│   ├── typography.css       # --css-font-*, --css-typo-*, --css-btn-* responsive curves
│   ├── spacing.css          # --css-space-* and --css-size-curve-*
│   ├── layout.css           # --css-grid-*, --css-container-*, --css-app-*, --css-header-*
│   ├── radii.css            # --css-radius-*
│   ├── shadows.css          # --css-shadow-* and --css-focus-ring-*
│   ├── motion.css           # --css-duration-*, --css-easing-* (+ prefers-reduced-motion)
│   ├── layers.css           # --css-layer-*
│   ├── base.css             # Optional CSS brand defaults (MuseoSans, #00327d text, #f7f7f4 canvas)
│   ├── components.css       # Optional token-driven primitives (.css-btn, .css-card, .css-input, .css-badge, .css-alert)
│   └── mycss-compat.css     # Optional 1:1 aliases for original --mycss_* variable names
├── ts/                      # Typed TypeScript modules (barrel + per-category imports)
├── tailwind/
│   ├── theme.css            # Tailwind CSS v4 @theme adapter
│   └── preset.js            # Tailwind CSS v3 preset
├── assets/
│   ├── fonts/               # MuseoSans .woff2 files (100, 300, 300-Italic, 500, 500-Italic, 700)
│   └── brand/               # Official CSS wordmark SVGs (cyan, white, dark blue, adaptive favicon)
├── preview.html             # Live visual design token catalog (open in browser)
└── package.json             # Workspace package (@css-voicebot/ui-design-token)
```

## Quick Start

### 1. Plain HTML / CSS or Any Frontend Framework

Import the master token sheet (all tokens, zero global resets):

```css
@import "../ui-design-token/css/index.css";
/* Optional: brand base defaults & reusable primitives */
@import "../ui-design-token/css/base.css";
@import "../ui-design-token/css/components.css";
```

Or cherry-pick only the modules you need:

```css
@import "../ui-design-token/css/fonts.css";
@import "../ui-design-token/css/colors.css";
@import "../ui-design-token/css/radii.css";
```

### 2. TypeScript / React / Vue / Next.js

Add as a local workspace dependency with `pnpm`:

```json
{
  "dependencies": {
    "@css-voicebot/ui-design-token": "workspace:*"
  }
}
```

```ts
import "@css-voicebot/ui-design-token/css";
import { colors, gradients, typography } from "@css-voicebot/ui-design-token";
```

### 3. Tailwind CSS

**Tailwind v4:**

```css
@import "tailwindcss";
@import "@css-voicebot/ui-design-token/css";
@import "@css-voicebot/ui-design-token/tailwind/theme.css";
```

**Tailwind v3 (`tailwind.config.js`):**

```js
import cssPreset from "@css-voicebot/ui-design-token/tailwind/preset";

export default {
  presets: [cssPreset],
  content: ["./src/**/*.{ts,tsx,html}"],
};
```

## Brand Snapshot

| Role | Token | Value |
|---|---|---|
| Primary Brand Blue (Text & CTAs) | `--css-color-brand-primary` | `#00327d` |
| Brand Cyan (Wordmark & Highlights) | `--css-color-brand-accent` | `#00a4e0` |
| Action Blue (WCAG AA Hover/Links) | `--css-color-brand-interactive` | `#0078bb` |
| Secondary Blue Text | `--css-color-text-secondary` | `#4d70a4` |
| AI / Voicebot Primary (CSS SIA) | `--css-gradient-ai-sia` | `#454f9a -> #8c439d` |
| Warm Page Canvas | `--css-color-surface-page` | `#f7f7f4` |
| Warm Stone Surface | `--css-color-surface-subtle` | `#f2f2ed` |
| Card Border | `--css-color-border-default` | `#e8e9e7` |
| Primary Typeface | `--css-font-family-sans` | `MuseoSans` (weights 100, 300, 500, 700) |

## Live Preview

Open [preview.html](./preview.html) in a browser (or serve this directory locally with `python3 -m http.server`) to inspect all fonts, color ramps, gradients, shadows, radii, and interactive UI components.
