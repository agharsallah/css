/** UI components for the sign-language app, styled only with the CSS Insurance Switzerland design tokens
 * (ui-design-token/css). Each component is a function that returns an element; its stylesheet is imported by
 * the component module itself, so importing a component is enough (also from another app, e.g. web/). */

export { button, iconButton, setButton, type ButtonProps, type ButtonVariant } from "./button";
export { card, cardHeader, section, type CardProps } from "./card";
export { badge, chip, setChip, type ChipProps, type Tone } from "./chip";
export { alert, emptyState, setStatus, skeleton, spinner } from "./feedback";
export { field, selectField, switchField } from "./field";
export { icon, type IconName } from "./icons";
export { confidenceTone, meter, setMeter } from "./meter";
export { segmented, type Segmented, type SegmentOption } from "./segmented";
export { tabs, type TabItem } from "./tabs";
export { toast, type ToastTone } from "./toast";
export { token, withAlpha } from "./tokens";
