import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable, InjectionToken } from '@angular/core';
import { catchError, filter, map, Observable, of, switchMap, take, throwError, timeout, timer } from 'rxjs';
import { DEMO_ANSWER, DEMO_TIMELINE } from './demo-data';
import {
  AnswerRequest,
  AnswerResult,
  LocaleOption,
  Sourced,
  SpeechJob,
  Timeline,
  TimelineRequest,
} from './voicebot.types';

/**
 * Where the widget sends its calls. In myCSS this is a path of the Java backend (backend-for-frontend), which adds
 * authentication and forwards to the voicebot: the browser never calls the voicebot directly (docs/INTEGRATION.md).
 * In development, proxy.conf.json maps the same paths to the local services.
 */
export interface VoicebotEndpoints {
  answer: string; // answer-engine  (POST /v1/answer, /v1/timeline)
  tts: string; // tts-api        (GET /v1/locales, POST /v1/speech/jobs)
  demoFallback: boolean; // show demo data when the services are not reachable
}

export const VOICEBOT_ENDPOINTS = new InjectionToken<VoicebotEndpoints>('VOICEBOT_ENDPOINTS', {
  factory: () => ({ answer: '/voicebot/answer', tts: '/voicebot/tts', demoFallback: true }),
});

const FALLBACK_LOCALES: LocaleOption[] = [
  { code: 'de-CH', label: 'Deutsch', kind: 'standard' },
  { code: 'fr-CH', label: 'Français', kind: 'standard' },
  { code: 'it-CH', label: 'Italiano', kind: 'standard' },
];

/** Not reachable (dev proxy down, gateway timeout): the only errors the demo data stands in for. */
function unreachable(e: unknown): boolean {
  return e instanceof HttpErrorResponse && [0, 502, 503, 504].includes(e.status);
}

@Injectable({ providedIn: 'root' })
export class VoicebotService {
  private readonly http = inject(HttpClient);
  private readonly ep = inject(VOICEBOT_ENDPOINTS);

  answer(req: AnswerRequest): Observable<Sourced<AnswerResult>> {
    return this.http.post<AnswerResult>(`${this.ep.answer}/v1/answer`, req).pipe(
      map((data) => ({ data, demo: false })),
      catchError((e) =>
        this.ep.demoFallback && unreachable(e) ? of({ data: DEMO_ANSWER, demo: true }) : throwError(() => e),
      ),
    );
  }

  timeline(req: TimelineRequest): Observable<Sourced<Timeline>> {
    return this.http.post<Timeline>(`${this.ep.answer}/v1/timeline`, req).pipe(
      map((data) => ({ data, demo: false })),
      catchError((e) =>
        this.ep.demoFallback && unreachable(e) ? of({ data: DEMO_TIMELINE, demo: true }) : throwError(() => e),
      ),
    );
  }

  /** The locales the voice service offers (codes from config/locales.yaml); never hard-coded here. */
  locales(): Observable<LocaleOption[]> {
    return this.http.get<LocaleOption[]>(`${this.ep.tts}/v1/locales`).pipe(
      map((all) => all.filter((l) => l.kind !== 'sign')),
      catchError(() => of(FALLBACK_LOCALES)),
    );
  }

  /** Async speech: start a job, poll until done, return a URL to play. A cached sentence is done at once. */
  speak(text: string, locale: string): Observable<string> {
    return this.http.post<SpeechJob>(`${this.ep.tts}/v1/speech/jobs`, { text, locale, format: 'mp3' }).pipe(
      switchMap((job) =>
        job.status === 'done'
          ? of(job)
          : timer(300, 400).pipe(
              switchMap(() => this.http.get<SpeechJob>(`${this.ep.tts}/v1/speech/jobs/${job.id}`)),
              filter((j) => j.status === 'done' || j.status === 'error'),
              take(1),
              timeout(30_000),
            ),
      ),
      switchMap((job) =>
        job.status === 'done' && job.audio_url
          ? of(`${this.ep.tts}${job.audio_url}`)
          : throwError(() => new Error(job.error ?? 'speech failed')),
      ),
    );
  }
}
