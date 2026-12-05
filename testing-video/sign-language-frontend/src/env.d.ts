/// <reference types="vite/client" />

declare const __MEDIAPIPE_VERSION__: string;

interface ImportMetaEnv {
  readonly VITE_SIGN_API_URL?: string;
  readonly VITE_ANSWER_ENGINE_URL?: string;
  readonly VITE_HAND_MODEL_URL?: string;
  readonly VITE_POSE_MODEL_URL?: string;
  readonly VITE_MEDIAPIPE_WASM_URL?: string;
}
