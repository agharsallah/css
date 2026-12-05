import { Component, DestroyRef, effect, inject, input, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, debounceTime, of, Subject, switchMap } from 'rxjs';
import { DEMO_TIMELINE_REQUEST } from './demo-data';
import { VoicebotService } from './voicebot.service';
import { Timeline, TimelineBill } from './voicebot.types';
import { YearChart } from './year-chart';

/** Adult franchise levels (KVG). The calculator checks the value; this list only fills the select. */
const FRANCHISES = [300, 500, 1000, 1500, 2000, 2500];

@Component({
  selector: 'vb-year-panel',
  imports: [YearChart],
  template: `
    <div class="controls">
      <label>Franchise
        <select [value]="franchise()" (change)="setFranchise($any($event.target).value)">
          @for (f of franchises; track f) { <option [value]="f" [selected]="f === franchise()">CHF {{ f }}</option> }
        </select>
      </label>
      <button type="button" class="link" (click)="reset()">Beispieljahr</button>
    </div>

    @if (timeline(); as t) {
      <vb-year-chart [t]="t" [(selected)]="selected" />
      <p class="summary">
        Sie zahlen <strong>CHF {{ t.totals.customer }}</strong> von CHF {{ t.totals.bills }}, die CSS
        <strong>CHF {{ t.totals.insurer }}</strong>. Ihr Maximum für {{ t.year }}: CHF {{ t.max_out_of_pocket }}
        (Franchise {{ t.franchise }} + Selbstbehalt höchstens {{ t.co_payment_cap }}, ohne Spitalbeitrag).
      </p>
      @if (demo()) { <p class="demo">Demo-Daten: Rechner nicht erreichbar.</p> }
    } @else if (error()) {
      <p class="error" role="alert">{{ error() }}</p>
    }

    <table class="bills">
      <caption>Ihre Rechnungen (Beispiel, keine echten Daten)</caption>
      <thead><tr><th>#</th><th>Datum</th><th>Was</th><th class="num">CHF</th><th><span class="sr">Entfernen</span></th></tr></thead>
      <tbody>
        @for (b of bills(); track $index; let i = $index) {
          <tr [class.selected]="selected() === i" (click)="selected.set(i)">
            <td>{{ i + 1 }}</td>
            <td><input type="date" [value]="b.date ?? ''" (change)="edit(i, { date: $any($event.target).value || null })" aria-label="Datum" /></td>
            <td><input type="text" maxlength="40" [value]="b.label ?? ''" (change)="edit(i, { label: $any($event.target).value })" aria-label="Beschreibung" /></td>
            <td class="num"><input type="number" min="0" step="10" [value]="b.amount"
                   (change)="edit(i, { amount: +$any($event.target).value || 0 })" aria-label="Betrag in Franken" /></td>
            <td><button type="button" class="icon" (click)="remove(i)" [attr.aria-label]="'Rechnung ' + (i + 1) + ' entfernen'">×</button></td>
          </tr>
        }
      </tbody>
    </table>
    <button type="button" class="secondary" (click)="add()">+ Rechnung</button>
  `,
  styleUrl: './year-panel.css',
})
export class YearPanel {
  private readonly api = inject(VoicebotService);
  /** A franchise from the conversation (the calculator's input), if the customer named one. */
  readonly startFranchise = input<number | null>(null);

  protected readonly franchises = FRANCHISES;
  protected readonly franchise = signal(DEMO_TIMELINE_REQUEST.franchise);
  protected readonly bills = signal<TimelineBill[]>(DEMO_TIMELINE_REQUEST.bills.map((b) => ({ ...b })));
  protected readonly timeline = signal<Timeline | null>(null);
  protected readonly demo = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly selected = signal<number | null>(null);
  private readonly changes = new Subject<void>();

  constructor() {
    this.changes
      .pipe(
        debounceTime(250),
        // all bills, in table order: the calculator's row.index is then the table row (it sorts by date itself)
        switchMap(() =>
          this.api
            .timeline({ bills: this.bills(), franchise: this.franchise(), age_group: 'adult', multimed: false })
            .pipe(catchError(() => of(null))),
        ),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe((r) => {
        if (r?.demo) {
          // demo data answers one fixed example: show its inputs, not the ones that were asked for
          this.franchise.set(DEMO_TIMELINE_REQUEST.franchise);
          this.bills.set(DEMO_TIMELINE_REQUEST.bills.map((b) => ({ ...b })));
        }
        this.timeline.set(r?.data ?? null);
        this.demo.set(r?.demo ?? false);
        this.error.set(r ? null : 'Der Rechner hat nicht geantwortet. Bitte später nochmals.');
      });
    effect(() => {
      const f = this.startFranchise();
      if (f && FRANCHISES.includes(f)) this.franchise.set(f);
      this.changes.next();
    });
  }

  protected setFranchise(v: string): void { this.franchise.set(+v); this.changes.next(); }
  protected edit(i: number, patch: Partial<TimelineBill>): void {
    this.bills.update((bs) => bs.map((b, j) => (j === i ? { ...b, ...patch } : b)));
    this.changes.next();
  }
  protected add(): void {
    this.bills.update((bs) => [...bs, { amount: 200, label: 'Arzt', date: `${new Date().getFullYear()}-12-31` }]);
    this.changes.next();
  }
  protected remove(i: number): void {
    if (this.bills().length > 1) { this.bills.update((bs) => bs.filter((_, j) => j !== i)); this.changes.next(); }
  }
  protected reset(): void {
    this.franchise.set(DEMO_TIMELINE_REQUEST.franchise);
    this.bills.set(DEMO_TIMELINE_REQUEST.bills.map((b) => ({ ...b })));
    this.changes.next();
  }
}
