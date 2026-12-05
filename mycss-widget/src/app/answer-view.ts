import { Component, computed, input, signal } from '@angular/core';
import { AnswerResult, Citation, SentenceSupport } from './voicebot.types';

/**
 * One answer, sentence by sentence, each with how well it is backed:
 *   ✓ sourced     a source says this (click: the passage and the page)
 *   = calculated  the amount comes from the cost calculator
 *   ⚠ general     general or simplified wording, not backed by a passage
 */
@Component({
  selector: 'vb-answer',
  template: `
    <p class="answer">
      @for (s of sentences(); track $index) {
        <span class="sentence" [class]="s.status">
          {{ s.text }}
          <button
            type="button"
            class="mark"
            [class]="s.status"
            [attr.aria-label]="label(s)"
            [attr.aria-expanded]="open() === $index"
            [attr.aria-controls]="'passage-' + uid + '-' + $index"
            [title]="label(s)"
            (click)="toggle($index)"
          >{{ icon(s) }}</button>
        </span>
        {{ ' ' }}
      }
    </p>

    @if (openSentence(); as s) {
      <aside class="passage" [id]="'passage-' + uid + '-' + open()" role="region" [attr.aria-label]="label(s)">
        @switch (s.status) {
          @case ('sourced') {
            @for (c of citationsOf(s); track c.n) {
              <a class="source" [href]="c.url" target="_blank" rel="noopener">
                {{ c.publisher || 'Quelle' }} · {{ c.title }}@if (c.section) { › {{ c.section }} }
              </a>
            }
            @if (s.passage) {
              <blockquote>«{{ s.passage }}»</blockquote>
            }
            <span class="hint">Belegt durch die Quelle ({{ (s.overlap * 100).toFixed(0) }} % Übereinstimmung)</span>
          }
          @case ('calculated') {
            <span>Betrag aus dem Kostenrechner (Franchise, 10 % Selbstbehalt, Jahresmaximum), nicht geschätzt.</span>
          }
          @default {
            <span>Allgemeine oder vereinfachte Aussage, nicht wörtlich durch eine Quelle belegt. Für Ihren Fall
              gilt Ihre Police.</span>
          }
        }
      </aside>
    }

    @if (answer().citations.length) {
      <ol class="citations" aria-label="Quellen">
        @for (c of answer().citations; track c.n) {
          <li><a [href]="c.url" target="_blank" rel="noopener">[{{ c.n }}] {{ c.publisher }} · {{ c.title }}</a></li>
        }
      </ol>
    }
  `,
  styleUrl: './answer-view.css',
})
export class AnswerView {
  private static next = 0;
  readonly answer = input.required<AnswerResult>();
  protected readonly uid = AnswerView.next++;
  protected readonly open = signal<number | null>(null);

  /** Older services send no sentences: show the text as one general sentence, never invent support. */
  protected readonly sentences = computed<SentenceSupport[]>(() => {
    const a = this.answer();
    return a.sentences?.length
      ? a.sentences
      : [{ text: a.display_text, status: 'general', sources: [], passage: null, overlap: 0 }];
  });

  protected readonly openSentence = computed(() => {
    const i = this.open();
    return i === null ? null : this.sentences()[i];
  });

  protected toggle(i: number): void {
    this.open.update((cur) => (cur === i ? null : i));
  }

  protected icon(s: SentenceSupport): string {
    return s.status === 'sourced' ? '✓' : s.status === 'calculated' ? '=' : '⚠';
  }

  protected label(s: SentenceSupport): string {
    if (s.status === 'sourced') return `Belegt durch Quelle ${s.sources.join(', ')}: Textstelle anzeigen`;
    if (s.status === 'calculated') return 'Berechnet: Erklärung anzeigen';
    return 'Allgemein oder vereinfacht: Erklärung anzeigen';
  }

  protected citationsOf(s: SentenceSupport): Citation[] {
    return this.answer().citations.filter((c) => s.sources.includes(c.n));
  }
}
