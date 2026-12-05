/// <reference types="vite/client" />

/** Set by vite.config.ts: the MediaPipe version of the sign panel (sign-language/frontend's code uses it). */
declare const __MEDIAPIPE_VERSION__: string;

/** The token sheets (ui-design-token's package exports name them without the .css extension). */
declare module "@css-voicebot/ui-design-token/css";
declare module "@css-voicebot/ui-design-token/css/base";
declare module "@css-voicebot/ui-design-token/css/components";

/** Built from config/responses.yaml by plugins/responses.ts: the messages the UI shows on its own. */
declare module "virtual:responses" {
  export interface Message {
    display: string;
    next_step: { type: string; label: string };
  }
  export const languages: string[];
  export const defaultLanguage: string;
  export const placeholders: Record<string, string>;
  export const messages: Record<string, Record<string, Message>>;
}
