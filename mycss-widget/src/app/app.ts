import { Component } from '@angular/core';
import { ChatWidget } from './chat-widget';

/** A stand-in portal page around the widget, so the demo shows it in context. Not a copy of a real product. */
@Component({
  selector: 'app-root',
  imports: [ChatWidget],
  template: `
    <p class="banner">Prototyp (Hack Apertus) – kein offizielles Produkt. Beispieldaten, keine Kundendaten.</p>
    <header class="top">
      <span class="brand">Kundenportal</span>
      <nav aria-label="Hauptnavigation"><a>Übersicht</a><a>Rechnungen</a><a>Versicherung</a><a>Dokumente</a></nav>
    </header>
    <main>
      <h1>Grüezi</h1>
      <div class="cards">
        <section class="card"><h2>Franchise 2026</h2><p class="big">CHF 1'500</p><p>davon verbraucht: CHF 1'130</p></section>
        <section class="card"><h2>Selbstbehalt 2026</h2><p class="big">CHF 0 / 700</p><p>10 % nach der Franchise</p></section>
        <section class="card"><h2>Letzte Rechnung</h2><p class="big">CHF 950</p><p>MRI · 2. März 2026</p></section>
      </div>
    </main>
    <vb-chat-widget />
  `,
  styleUrl: './app.css',
})
export class App {}
