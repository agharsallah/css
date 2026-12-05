# titles.json: where the 60 page titles come from

Real page titles from the corpus, as the repository already holds them (nothing invented, nothing edited).
knowledge-api could not be used: the corpus database tunnel (127.0.0.1:15432) was down, so /v1/search returned 503.
Instead the titles were collected from files in the repo that record corpus pages (title + bag.admin.ch / css.ch URL):

- `knowledge-api/eval/results/20261204T210321Z.json`: 56
- `scrapping-pipeline/data/export/manifest.jsonl`: 4

Selection: German pages only (URL path /de/), under 70 characters, 30 from bag.admin.ch and 30 from css.ch,
insurance-related titles first (keywords like Franchise, Prämie, Versicherung, Leistungen), then shuffled (seed 7).

| # | Title | URL |
|---|---|---|
| 1 | Statistiken zur Unfall- und Militärversicherung | https://www.bag.admin.ch/de/statistiken-zur-unfall-und-militaerversicherung |
| 2 | Hausarzt wechseln | https://www.css.ch/de/privatkunden/schnell-erledigt/selber-erledigen/versicherung-anpassen/arzt-wechseln.html |
| 3 | Vergleiche und Analysen von Gesundheitssystemen | https://www.bag.admin.ch/de/vergleiche-und-analysen-von-gesundheitssystemen |
| 4 | Grundversicherung pausieren (Militär) | https://www.css.ch/de/privatkunden/schnell-erledigt/selber-erledigen/versicherung-anpassen/sistierung-militaer.html |
| 5 | Mahnung – Was tun bei offener Rechnung? | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/rechnung-zahlung/mahnung.html |
| 6 | CSS – Ihre Gesundheitspartnerin | https://www.css.ch/de/privatkunden.html |
| 7 | Richtig versichert | https://www.css.ch/de/privatkunden/richtig-versichert.html |
| 8 | Prämienkosten: Antworten auf häufige Fragen und hilfreiche Links | https://www.bag.admin.ch/de/praemien-und-kosten-antworten-auf-haeufige-fragen |
| 9 | Vernehmlassung Pflegeinitiative 2. Etappe: Erhaltene Stellungnahmen | https://www.bag.admin.ch/dam/de/sd-web/GsM9-6jeF1s6/stellungnahmen-2.etappe.pdf |
| 10 | Zusatzstoffe in elektronischen Zigaretten | https://www.bag.admin.ch/de/zusatzstoffe-in-elektronischen-zigaretten |
| 11 | Krankenversicherung: Leistungen im Ausland | https://www.bag.admin.ch/de/krankenversicherung-leistungen-im-ausland |
| 12 | Freie Wahl der Gesundheitsfachperson und der Pflegeeinrichtung | https://www.bag.admin.ch/de/freie-wahl-der-gesundheitsfachperson-und-der-pflegeeinrichtung |
| 13 | Wir brauchen ein starkes «Team Pflege» | https://www.bag.admin.ch/de/wir-brauchen-ein-starkes-team-pflege |
| 14 | Kunstrasen – Ein Gesundheitsrisiko? | https://www.bag.admin.ch/de/kunstrasen-ein-gesundheitsrisiko |
| 15 | Sparen & optimieren bei der Krankenkasse | https://www.css.ch/de/privatkunden/richtig-versichert/krankenkasse/sparen-optimieren.html |
| 16 | Unfalldeckung anpassen | https://www.css.ch/de/privatkunden/schnell-erledigt/selber-erledigen/versicherung-anpassen/unfalldeckung.html |
| 17 | Gesundheitsbezogene Hitzeschutzmassnahmen: Wo steht die Schweiz? | https://www.bag.admin.ch/de/gesundheitsbezogene-hitzeschutzmassnahmen-wo-steht-die-schweiz |
| 18 | Rechnung & Zahlung | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/rechnung-zahlung.html |
| 19 | Publikation der Fallkosten der Spitäler | https://www.bag.admin.ch/de/publikation-der-fallkosten-der-spitaeler |
| 20 | Krankenkasse in der Schweiz einfach erklärt | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/krankenkasse-erklaert.html |
| 21 | Demenz: Ambulantes Betreuungssetting | https://www.bag.admin.ch/de/demenz-ambulantes-betreuungssetting |
| 22 | Gut zu wissen: Rund um die Versicherung | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen.html |
| 23 | Erfolgreiche Gesundheitspolitik grenzt niemanden aus | https://www.bag.admin.ch/de/erfolgreiche-gesundheitspolitik-grenzt-niemanden-aus |
| 24 | Krankenkasse wechseln | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/krankenkasse-wechseln.html |
| 25 | Was zahlt die Krankenkasse im Ausland? | https://www.css.ch/de/privatkunden/schnell-erledigt/hilfe-erhalten/leistungscheck/ausland.html |
| 26 | Mutterschafts-Leistungen | https://www.css.ch/de/privatkunden/schnell-erledigt/hilfe-erhalten/leistungscheck/mutterschaftsleistungen.html |
| 27 | Multimed Arzt-Praxis suchen | https://www.css.ch/de/privatkunden/meine-gesundheit/beratung/arzt-spital/multimed-arzt-suchen.html |
| 28 | Kostenbeteiligung: Das zahlen Sie | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/kostenbeteiligung.html |
| 29 | Schätzung zu Kosten und Sterblichkeit von HAI | https://www.bag.admin.ch/de/schaetzung-zu-kosten-und-sterblichkeit-von-hai |
| 30 | Ergebnisbericht der Vernehmlassung 1. Etappe der Pflegeinitiative | https://www.bag.admin.ch/dam/de/sd-web/QHuyvs8HGjD7/ergebnisbericht-vl-1-etappe.pdf |
| 31 | Skiunfall: Welche Versicherung zahlt die Bergungs-Kosten? | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/skiunfall.html |
| 32 | Versicherung anpassen | https://www.css.ch/de/privatkunden/schnell-erledigt/selber-erledigen/versicherung-anpassen.html |
| 33 | Gesundheit bei Kindern | https://www.css.ch/de/privatkunden/meine-gesundheit/familie/kind.html |
| 34 | Frage zur Rechnung | https://www.css.ch/de/privatkunden/schnell-erledigt/hilfe-erhalten/frage-rechnung.html |
| 35 | Wirkung von Strahlung auf die Gesundheit | https://www.bag.admin.ch/de/wirkung-von-strahlung-auf-die-gesundheit |
| 36 | Der Einsatz der RSV-Impfung bei schwangeren Frauen | https://www.bag.admin.ch/de/der-einsatz-der-rsv-impfung-bei-schwangeren-frauen |
| 37 | Generika – günstiger als Originalmedikamente | https://www.css.ch/de/privatkunden/meine-gesundheit/beratung/apotheken-medikamente/generika.html |
| 38 | Modell wechseln | https://www.css.ch/de/privatkunden/schnell-erledigt/selber-erledigen/versicherung-anpassen/versicherungsmodell-wechseln.html |
| 39 | Was zahlt die CSS an Ihre Brille? | https://www.css.ch/de/privatkunden/schnell-erledigt/hilfe-erhalten/leistungscheck/brille.html |
| 40 | Krankenkasse kündigen – bis wann und wie? | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/versicherungstipps/krankenkasse-kuendigen.html |
| 41 | Krankenversicherung: Wahlfranchisen | https://www.bag.admin.ch/de/krankenversicherung-wahlfranchisen |
| 42 | Obligatorische Grundversicherung | https://www.css.ch/de/privatkunden/richtig-versichert/krankenkasse/grundversicherung.html |
| 43 | Leistungen: Physiotherapie | https://www.bag.admin.ch/de/leistungen-physiotherapie |
| 44 | Krankenversicherung: Zusatzversicherungen | https://www.bag.admin.ch/de/krankenversicherung-zusatzversicherungen |
| 45 | Differenzierter Selbstbehalt bei Arzneimitteln | https://www.bag.admin.ch/de/differenzierter-selbstbehalt-bei-arzneimitteln |
| 46 | Erhöhter Selbstbehalt bei Arzneimitteln | https://www.bag.admin.ch/de/erhoehter-selbstbehalt-bei-arzneimitteln |
| 47 | Individualdaten Krankenversicherung: Statistik | https://www.bag.admin.ch/de/individualdaten-krankenversicherung-statistik |
| 48 | Franchise ändern | https://www.css.ch/de/privatkunden/schnell-erledigt/selber-erledigen/versicherung-anpassen/franchise-aendern.html |
| 49 | Arzt-Suche & Spitalliste | https://www.css.ch/de/privatkunden/meine-gesundheit/beratung/arzt-spital.html |
| 50 | Rechnung einreichen | https://www.css.ch/de/privatkunden/richtig-versichert/gut-zu-wissen/rechnung-zahlung/rechnung-einreichen.html |
| 51 | Spital suchen | https://www.bag.admin.ch/de/spital-suchen |
| 52 | Die Zahlen der Krankenversicherung auf einen Blick | https://www.bag.admin.ch/de/die-zahlen-der-krankenversicherung-auf-einen-blick |
| 53 | Gynäkologische Vorsorgeuntersuchung: Was zahlt die CSS? | https://www.css.ch/de/privatkunden/schnell-erledigt/hilfe-erhalten/leistungscheck/gynaekologische-vorsorgeuntersuchung.html |
| 54 | Familienrabatt Krankenkasse | https://www.css.ch/de/privatkunden/richtig-versichert/krankenkasse/sparen-optimieren/familienrabatt.html |
| 55 | Krankenversicherung: Prämien und Kostenbeteiligung | https://www.bag.admin.ch/de/krankenversicherung-praemien-und-kostenbeteiligung |
| 56 | KVG-Änderung: Anpassung der Franchise | https://www.bag.admin.ch/de/kvg-aenderung-anpassung-der-franchise |
| 57 | Mutterschafts-Leistungen der Grundversicherung | https://www.css.ch/de/privatkunden/richtig-versichert/krankenkasse/grundversicherung/mutterschaftsleistungen-grundversicherung.html |
| 58 | Leistungen im Ausland für Versicherte mit Wohnsitz im Ausland | https://www.bag.admin.ch/de/leistungen-im-ausland-fuer-versicherte-mit-wohnsitz-im-ausland |
| 59 | Priminfo – der offizielle Prämienrechner des Bundes | https://www.bag.admin.ch/de/priminfo-der-offizielle-praemienrechner-des-bundes |
| 60 | KVG-Solvenztest Krankenversicherer | https://www.bag.admin.ch/de/kvg-solvenztest-krankenversicherer |
