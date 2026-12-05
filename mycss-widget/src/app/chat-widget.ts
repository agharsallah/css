import { Component, computed, ElementRef, inject, signal, viewChild } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { AnswerView } from './answer-view';
import { VoicebotService } from './voicebot.service';
import { AnswerResult } from './voicebot.types';
import { YearPanel } from './year-panel';

interface Turn {
  role: 'user' | 'bot';
  text?: string;
  answer?: AnswerResult;
  demo?: boolean;
  error?: boolean;
}

const SUGGESTIONS = [
  'Meine Franchise ist 300, die Rechnung 1000 Franken. Was zahle ich?',
  'Was ist der Unterschied zwischen Franchise und Selbstbehalt?',
  'Wo beantrage ich Prämienverbilligung im Kanton Zug?',
];

@Component({
  selector: 'vb-chat-widget',
  imports: [AnswerView, YearPanel],
  templateUrl: './chat-widget.html',
  styleUrl: './chat-widget.css',
})
export class ChatWidget {
  private readonly api = inject(VoicebotService);
  private readonly log = viewChild<ElementRef<HTMLElement>>('log');

  protected readonly open = signal(false);
  protected readonly tab = signal<'chat' | 'year'>('chat');
  protected readonly turns = signal<Turn[]>([]);
  protected readonly draft = signal('');
  protected readonly busy = signal(false);
  protected readonly locale = signal('de-CH');
  protected readonly speaking = signal<number | null>(null);
  protected readonly suggestions = SUGGESTIONS;
  protected readonly locales = toSignal(this.api.locales(), { initialValue: [] });
  private sessionId = crypto.randomUUID();
  private audio?: HTMLAudioElement;

  /** The franchise of the last calculation, so "Mein Jahr" starts from the customer's own franchise. */
  protected readonly lastFranchise = computed(() => {
    for (const t of [...this.turns()].reverse()) {
      // the calculator's result: franchise = what this bill used of it + what is left of it
      const c = t.answer?.numbers?.calculator;
      const part = c?.['franchise_part'];
      const left = c?.['franchise_remaining_after'];
      if (typeof part === 'number' && typeof left === 'number') return part + left;
    }
    return null;
  });

  protected send(text = this.draft()): void {
    text = text.trim();
    if (!text || this.busy()) return;
    this.turns.update((ts) => [...ts, { role: 'user', text }]);
    this.draft.set('');
    this.busy.set(true);
    this.scroll();
    this.api.answer({ text, locale: this.locale(), session_id: this.sessionId, channel: 'text' }).subscribe({
      next: ({ data, demo }) => this.push({ role: 'bot', answer: data, demo }),
      error: () => this.push({ role: 'bot', error: true, text: 'Das hat leider nicht geklappt. Bitte versuchen Sie es nochmals.' }),
    });
  }

  protected speak(i: number, a: AnswerResult): void {
    this.audio?.pause();
    if (this.speaking() === i) { this.speaking.set(null); return; }
    this.speaking.set(i);
    this.api.speak(a.speech_text, a.speech_locale_used).subscribe({
      next: (url) => {
        this.audio = new Audio(url);
        this.audio.onended = () => this.speaking.set(null);
        this.audio.play().catch(() => this.speaking.set(null));
      },
      error: () => this.speaking.set(null),
    });
  }

  protected newConversation(): void {
    this.turns.set([]);
    this.sessionId = crypto.randomUUID();
  }

  protected onKey(e: KeyboardEvent): void {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); this.send(); }
  }

  private push(t: Turn): void {
    this.turns.update((ts) => [...ts, t]);
    this.busy.set(false);
    this.scroll();
  }

  private scroll(): void {
    queueMicrotask(() => setTimeout(() => this.log()?.nativeElement.scrollTo({ top: 1e9, behavior: 'smooth' })));
  }
}
