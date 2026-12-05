# Supplementary sources: cantons and neighbouring countries

The main corpus (BAG + css.ch, on the VPS) is federal. It cannot say where to apply for a premium reduction in
Zug, or how co-payments work in Germany. These pages fill that gap. They are official pages, fetched on
2026-12-05, with the text as the authority published it (HTML → Markdown with trafilatura). Navigation and
cookie banners are stripped. One named person's e-mail address and the site's e-mail placeholders were removed.
Nothing else was rewritten.

| File | Publisher | Region | Language |
|---|---|---|---|
| [bag-praemienverbilligung-de](bag-praemienverbilligung-de.md), [-fr](bag-praemienverbilligung-fr.md), [-it](bag-praemienverbilligung-it.md) | BAG | CH (federal rules) | de / fr / it |
| [bag-praemienverbilligung-eu-efta-de](bag-praemienverbilligung-eu-efta-de.md) | BAG | EU (people living in the EU/EFTA, cross-border workers) | de |
| [ahv-iv-kantonale-stellen-pv-de](ahv-iv-kantonale-stellen-pv-de.md), [ahv-iv-uffici-cantonali-rp-it](ahv-iv-uffici-cantonali-rp-it.md) | AHV/IV | all 26 cantons (one entry per canton: office, address, link) | de / it |
| [zh-praemienverbilligung-de](zh-praemienverbilligung-de.md) | Kanton Zürich | ZH | de |
| [bs-praemienverbilligung-de](bs-praemienverbilligung-de.md) | Kanton Basel-Stadt | BS | de |
| [vd-subside-fr](vd-subside-fr.md), [vd-subside-conditions-fr](vd-subside-conditions-fr.md) | Canton de Vaud | VD | fr |
| [vs-subsides-fr](vs-subsides-fr.md) | Canton du Valais | VS | fr |
| [de-gesund-bund-zuzahlungen](de-gesund-bund-zuzahlungen.md) | gesund.bund.de (BMG) | DEU | de |
| [de-bmg-belastungsgrenze](de-bmg-belastungsgrenze.md) | Bundesministerium für Gesundheit | DEU | de |
| [fr-service-public-ticket-moderateur](fr-service-public-ticket-moderateur.md) | service-public.gouv.fr | FRA | fr |
| [it-lombardia-ticket-esenzioni](it-lombardia-ticket-esenzioni.md) | Regione Lombardia (salute.gov.it refused automated fetches) | ITA | it |

## How they are used

`knowledge_api.domain.supplements` loads every `*.md` here at startup. It splits each file at its headings and
searches it with BM25 in the process. A question that names a canton or a country gets that region's passages,
placed before the federal passages. Pages of other cantons and countries are never returned. A question that
names no region only gets a federal supplement (`CH`/`EU`/`ALL`) when it fills a free place. Passages come back
with `source: "supplement"`, the page `url`, the `publisher`, and `updated_at` = the fetch date. In the national
lists (`region: ALL`), a heading `XX - Name` marks one canton's entry, so "im Kanton Zug" gets the Zug entry.

## Add a page

1. Save the official page as `<region>-<topic>-<lang>.md` with this front matter:

   ```yaml
   ---
   id: zg-praemienverbilligung-de
   title: "Kanton Zug: Prämienverbilligung"
   url: https://…            # the page the text comes from
   publisher: "Kanton Zug"
   lang: de                  # de | fr | it
   kind: cantonal            # federal | cantonal | international
   region: ZG                # CH, ALL, a canton code, DEU / FRA / ITA / EU
   fetched: 2026-12-05
   ---
   ```

2. Paste the page text below it as published (Markdown headings help chunking). Do not paraphrase, and remove
   personal names and contact details of individuals.
3. Run `uv run pytest -q tests/test_supplements.py` and restart the service.

Amounts and income limits change every year. Re-fetch the pages each autumn, when cantons publish next year's
figures, and update `fetched`.
