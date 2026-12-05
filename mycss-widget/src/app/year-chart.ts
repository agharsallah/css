import { Component, computed, input, model } from '@angular/core';
import { Timeline, TimelineRow } from './voicebot.types';

const W = 340;
const H = 190;
const PAD = { l: 44, r: 10, t: 12, b: 26 };

/**
 * "My year": what the customer has paid so far, bill after bill, against the three phases of cost sharing:
 * franchise -> 10 % co-payment -> yearly cap reached (the insurer pays the rest). Numbers come from the
 * answer-engine's calculator (POST /v1/timeline); the chart only draws them.
 */
@Component({
  selector: 'vb-year-chart',
  template: `
    <svg [attr.viewBox]="'0 0 ' + W + ' ' + H" role="img" [attr.aria-label]="summary()">
      <!-- phase bands -->
      <rect [attr.x]="PAD.l" [attr.y]="y(t().franchise)" [attr.width]="plotW" [attr.height]="y(0) - y(t().franchise)" class="band franchise" />
      <rect [attr.x]="PAD.l" [attr.y]="y(t().max_out_of_pocket)" [attr.width]="plotW"
            [attr.height]="y(t().franchise) - y(t().max_out_of_pocket)" class="band co_payment" />
      <rect [attr.x]="PAD.l" [attr.y]="PAD.t" [attr.width]="plotW" [attr.height]="y(t().max_out_of_pocket) - PAD.t" class="band cap_reached" />
      <text [attr.x]="PAD.l + 4" [attr.y]="y(t().franchise / 2) + 3" class="band-label">Franchise</text>
      <text [attr.x]="PAD.l + 4" [attr.y]="y((t().franchise + t().max_out_of_pocket) / 2) + 3" class="band-label">
        {{ pct() }} % Selbstbehalt
      </text>
      <text [attr.x]="PAD.l + 4" [attr.y]="PAD.t + 11" class="band-label">Maximum erreicht: CSS zahlt</text>

      <!-- y axis: the two thresholds -->
      @for (v of ticks(); track v) {
        <line [attr.x1]="PAD.l" [attr.x2]="W - PAD.r" [attr.y1]="y(v)" [attr.y2]="y(v)" class="grid" />
        <text [attr.x]="PAD.l - 4" [attr.y]="y(v) + 3" class="tick" text-anchor="end">{{ v }}</text>
      }

      <!-- cumulative amount paid by the customer -->
      <path [attr.d]="area()" class="area" />
      <path [attr.d]="line()" class="line" />
      @for (r of t().rows; track r.index; let p = $index) {
        <g class="point" [class.selected]="selected() === r.index" tabindex="0" role="button"
           [attr.aria-label]="describe(r)" (click)="selected.set(r.index)" (focus)="selected.set(r.index)"
           (mouseenter)="selected.set(r.index)" (keydown.enter)="selected.set(r.index)">
          <circle [attr.cx]="x(p + 1)" [attr.cy]="y(r.customer_total)" r="4.5" [class]="r.phase_after" />
          <text [attr.x]="x(p + 1)" [attr.y]="H - 8" text-anchor="middle" class="tick">{{ r.index + 1 }}</text>
        </g>
      }
    </svg>

    @if (current(); as r) {
      <p class="detail" aria-live="polite"><strong>{{ title(r) }}</strong>: {{ explain(r) }}</p>
    }
  `,
  styleUrl: './year-chart.css',
})
export class YearChart {
  readonly t = input.required<Timeline>();
  readonly selected = model<number | null>(null);

  protected readonly W = W;
  protected readonly H = H;
  protected readonly PAD = PAD;
  protected readonly plotW = W - PAD.l - PAD.r;

  private readonly yMax = computed(() => Math.max(this.t().max_out_of_pocket, this.t().totals.customer) * 1.18);
  protected readonly pct = computed(() => Math.round(this.t().co_payment_rate * 100));
  protected readonly ticks = computed(() => [0, this.t().franchise, this.t().max_out_of_pocket]);
  protected readonly current = computed(() => {
    const rows = this.t().rows;
    const i = this.selected();
    return rows.find((r) => r.index === i) ?? rows[rows.length - 1];
  });

  protected x(i: number): number {
    return PAD.l + (this.plotW * i) / Math.max(this.t().rows.length, 1);
  }

  protected y(v: number): number {
    return PAD.t + (H - PAD.t - PAD.b) * (1 - v / this.yMax());
  }

  /** A step line: the amount stays flat between bills and jumps at each one. */
  protected readonly line = computed(() => {
    let d = `M ${this.x(0)} ${this.y(0)}`;
    let prev = 0;
    // rows come in date order; r.index is the bill's place in the request (the table's numbering)
    for (const [p, r] of this.t().rows.entries()) {
      d += ` L ${this.x(p + 1)} ${this.y(prev)} L ${this.x(p + 1)} ${this.y(r.customer_total)}`;
      prev = r.customer_total;
    }
    return d;
  });

  protected readonly area = computed(() => {
    const n = this.t().rows.length;
    return `${this.line()} L ${this.x(n)} ${this.y(0)} Z`;
  });

  protected readonly summary = computed(() => {
    const t = this.t();
    const capped = t.rows.find((r) => r.phase_after === 'cap_reached');
    return (
      `${t.year}: Rechnungen CHF ${t.totals.bills}, davon zahlen Sie ${t.totals.customer} und die CSS ${t.totals.insurer}.` +
      (capped ? ` Ab Rechnung ${capped.index + 1} ist Ihr Maximum von ${t.max_out_of_pocket} erreicht.` : '')
    );
  });

  protected title(r: TimelineRow): string {
    return `${r.index + 1}. ${r.label || 'Rechnung'}${r.date ? ` (${r.date})` : ''}`;
  }

  protected explain(r: TimelineRow): string {
    const parts = [
      r.franchise_part ? `Franchise ${r.franchise_part}` : '',
      r.co_payment ? `Selbstbehalt ${r.co_payment}` : '',
      r.hospital_contribution ? `Spitalbeitrag ${r.hospital_contribution}` : '',
    ].filter(Boolean);
    return (
      `CHF ${r.bill}. Sie zahlen ${r.customer}${parts.length ? ` (${parts.join(', ')})` : ''}, die CSS ${r.insurer}. ` +
      `Bisher total: Sie ${r.customer_total}, CSS ${r.insurer_total}.`
    );
  }

  protected describe(r: TimelineRow): string {
    return `Rechnung ${r.index + 1}, ${r.label ?? ''} CHF ${r.bill}: Sie ${r.customer}, CSS ${r.insurer}, bisher Sie ${r.customer_total}`;
  }
}
