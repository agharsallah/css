export { colors, primitiveColors, semanticColors, type Colors } from "./colors";
export { gradients, type Gradients } from "./gradients";
export { typography, type Typography } from "./typography";
export { spacing, type Spacing } from "./spacing";
export { layout, type Layout } from "./layout";
export { radii, type Radii } from "./radii";
export { shadows, type Shadows } from "./shadows";
export { motion, type Motion } from "./motion";
export { layers, type Layers } from "./layers";

import { colors } from "./colors";
import { gradients } from "./gradients";
import { typography } from "./typography";
import { spacing } from "./spacing";
import { layout } from "./layout";
import { radii } from "./radii";
import { shadows } from "./shadows";
import { motion } from "./motion";
import { layers } from "./layers";

export const cssTokens = {
  colors,
  gradients,
  typography,
  spacing,
  layout,
  radii,
  shadows,
  motion,
  layers,
} as const;

export type CssTokens = typeof cssTokens;
export default cssTokens;
