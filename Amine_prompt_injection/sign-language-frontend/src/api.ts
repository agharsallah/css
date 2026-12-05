/** Typed client for sign-api. Reusable on its own: new SignApi("http://host:8050"). */

import type { ComposeResponse, EvalResponse, Frame, Mode, SampleDetail, SampleInfo, SignInResponse, VocabularyResponse } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export class SignApi {
  constructor(private baseUrl: string = import.meta.env.VITE_SIGN_API_URL ?? "") {}

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    const res = await fetch(this.baseUrl + path, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      } catch {
        /* not JSON */
      }
      throw new ApiError(res.status, detail);
    }
    return (res.status === 204 ? undefined : await res.json()) as T;
  }

  health() {
    return this.request<{ status: string; locale: string; recognizer: Record<string, unknown>; composer: string }>(
      "/health",
    );
  }

  signIn(
    frames: Frame[],
    opts: { mode?: Mode; locale?: string; compose?: boolean; aspect?: number; glosses?: string[]; top_n?: number } = {},
  ) {
    return this.request<SignInResponse>("/v1/sign-in", {
      method: "POST",
      body: JSON.stringify({ frames, source: `web-mediapipe-${__MEDIAPIPE_VERSION__}`, ...opts }),
    });
  }

  /** Glosses the user picked one by one -> German sentence. */
  compose(glosses: string[], locale?: string) {
    return this.request<ComposeResponse>("/v1/compose", { method: "POST", body: JSON.stringify({ glosses, locale }) });
  }

  vocabulary() {
    return this.request<VocabularyResponse>("/v1/vocabulary");
  }

  samples(gloss?: string) {
    return this.request<SampleInfo[]>(`/v1/samples${gloss ? `?gloss=${encodeURIComponent(gloss)}` : ""}`);
  }

  addSample(gloss: string, frames: Frame[], signer?: string, aspect?: number) {
    return this.request<SampleInfo>("/v1/samples", {
      method: "POST",
      body: JSON.stringify({ gloss, frames, aspect, signer: signer || null, source: `web-mediapipe-${__MEDIAPIPE_VERSION__}` }),
    });
  }

  sample(id: string) {
    return this.request<SampleDetail>(`/v1/samples/${encodeURIComponent(id)}`);
  }

  deleteSample(id: string) {
    return this.request<void>(`/v1/samples/${encodeURIComponent(id)}`, { method: "DELETE" });
  }

  evaluate() {
    return this.request<EvalResponse>("/v1/eval", { method: "POST" });
  }
}
