# Synthetic dialect STT run 20261204T193936Z (evals50)

Lower WER is better. *Numbers right* = share of clips where the transcript has exactly the reference's numbers. Synthetic clips are ElevenLabs voices reading dialect text; *real* are the 10 recorded test clips.

| Engine | Synth DE WER | Synth DE numbers right | Synth DE key terms | Synth FR WER | Real DE WER | Real DE numbers right | Real FR WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| scribe+dialect | 24.2% | 96.2% | 87.5% | 0.3% | – | – | – |
| scribe | 41.2% | 95.0% | 79.9% | 0.3% | – | – | – |

## WER per dialect (synthetic)

| Engine | basel | bern | wallis | innerschweiz | romandie |
|---|---:|---:|---:|---:|---:|
| scribe+dialect | 29.2% | 23.0% | 21.8% | 21.7% | 0.3% |
| scribe | 50.0% | 42.2% | 29.0% | 42.6% | 0.3% |

## Male vs female voices (synthetic)

| Engine | DE male WER | DE female WER | DE male numbers right | DE female numbers right | FR male WER | FR female WER |
|---|---:|---:|---:|---:|---:|---:|
| scribe+dialect | 28.8% | 19.6% | 92.5% | 100.0% | 0.7% | 0.0% |
| scribe | 46.0% | 36.5% | 92.5% | 97.5% | 0.7% | 0.0% |

## Clips with wrong numbers

**scribe+dialect**

- `basel_C-010_m`: expected ['3000', '1200'], got ['3', '200']. Transcript: Meine Franchise ist drei Tuse und Drachnung a Tuse 200. Was zahl ich?
- `bern_A-030_m`: expected ['2'], got []. Transcript: Ich habe noch zwo Rechnung vor der Kasse uffe. Kann ich trotzdem wechseln?
- `innerschweiz_B-010_m`: expected ['6', '800'], got ['800']. Transcript: Miss Chin ist sexy und hat eine Rechnung von 800 Franken gha. Es hat eine Normalfranchise. Wie viel müssen wir selber zahlen?

**scribe**

- `basel_C-010_m`: expected ['3000', '1200'], got ['3', '200']. Transcript: Mini Franchise isch drei Tuse und Drachnig a Tuse 200. Was zahl ich?
- `bern_A-030_m`: expected ['2'], got []. Transcript: I han no zwo Rechnung vor der Kasse uffe. Kann i trotzdem wechsle?
- `innerschweiz_B-010_m`: expected ['6', '800'], got ['800']. Transcript: Miss Chin isch sexy und het e Rechnung vo 800 Franke gha. Es het e Normalfranchise. Wie viu müemer sälber zahle?
- `innerschweiz_B-010_f`: expected ['6', '800'], got ['800']. Transcript: Mis Chind isch sächsi und het e Rechnung vo 800 Franke gha. Es het Normalfranchise. Wie viu müemer selber zahle?

## All transcripts

### basel_A-016_f

- **Reference:** Ich bin schwanger. Muss ich für die Kontrollen beim Gynäkologen auch Franchise bezahlen?
- **scribe+dialect** (WER 23%): Ich bin schwanger. Muss ich für die Kontrolle beim Gynäkolog auch Franchise zahlen?
- **scribe** (WER 62%): Ich bi schwanger. Muess ich für d Kontrolle bim Gynäkolog au Franchise zahle?

### basel_A-016_m

- **Reference:** Ich bin schwanger. Muss ich für die Kontrollen beim Gynäkologen auch Franchise bezahlen?
- **scribe+dialect** (WER 23%): Ich bin schwanger. Muss ich für die Kontrolle beim Gynäkolog auch Franchise zahlen?
- **scribe** (WER 54%): Ich bi schwanger. Muss ich für d Kontrolle bim Gynäkolog au Franchise zahle?

### basel_A-025_f

- **Reference:** Was heisst Kostenbeteiligung genau?
- **scribe+dialect** (WER 0%): Was heißt Kostenbeteiligung genau?
- **scribe** (WER 0%): Was heißt Kostenbeteiligung genau?

### basel_A-025_m

- **Reference:** Was heisst Kostenbeteiligung genau?
- **scribe+dialect** (WER 0%): Was heißt Kostenbeteiligung genau?
- **scribe** (WER 0%): Was heißt Kostenbeteiligung genau?

### basel_A-038_f

- **Reference:** Mein Kollege hat gesagt, wenn man die Franchise nicht bezahlt, zahlt die Kasse einfach alles. Stimmt das?
- **scribe+dialect** (WER 35%): Mein Kolleg hat gseit, wenn mer die Franchise nicht zahlt, zahlt de Kasse eifach alles. Stimmt das?
- **scribe** (WER 59%): Mi Kolleg hät gseit, wenn mer d Franchise nid zahlt, zahlt de Kasse eifach alles. Stimmt das?

### basel_A-038_m

- **Reference:** Mein Kollege hat gesagt, wenn man die Franchise nicht bezahlt, zahlt die Kasse einfach alles. Stimmt das?
- **scribe+dialect** (WER 35%): Mein Kolleg hat gsagt, wenn mit Franchise nicht zahlt, zahlt de Kasse einfach alles. Stimmt das?
- **scribe** (WER 53%): Mi Kolleg hätt gsagt, wenn mit Franchise nid zahlt, zahlt de Kasse einfach alles. Stimmt das?

### basel_B-007_f

- **Reference:** Ich habe dieses Jahr schon 250 Franken von meiner Franchise von 300 bezahlt. Jetzt kommt nochmals eine Rechnung von 200 Franken. Was bezahle ich?
- **scribe+dialect** (WER 38%): Ich habe schon 250 Frangsche von meiner Franchise von 300 zahlt dies Jahr. Jetzt kommt nomal eine Rechnung von 200. Was zahl ich?
- **scribe** (WER 75%): Ich ha scho 250 Frangsche vo minere Franchise vo 300 zahlt dies Johr. Jetz chunnt nomal e Rechnung vo 200. Was zahl ich?

### basel_B-007_m

- **Reference:** Ich habe dieses Jahr schon 250 Franken von meiner Franchise von 300 bezahlt. Jetzt kommt nochmals eine Rechnung von 200 Franken. Was bezahle ich?
- **scribe+dialect** (WER 58%): Ich habe schon 250 Francs für meine Franchise für 300 zahlt dieses Jahr. Jetzt kommt noch mal eine Rechnung für 200. Was zahlen ich?
- **scribe** (WER 58%): Ich habe schon 250 Francs für meine Franchise für 300 zahlt dieses Jahr. Jetzt kommt noch mal eine Rechnung für 200. Was zahle ich?

### basel_C-010_f

- **Reference:** Meine Franchise ist 3000 und die Rechnung 1200. Was bezahle ich?
- **scribe+dialect** (WER 18%): Mimi Franchise ist 3.000 und die Rechnung 1.200. Was zahl ich?
- **scribe** (WER 36%): Mimi Franchise isch 3.000 und d Rechnung 1.200. Was zahl ich?

### basel_C-010_m

- **Reference:** Meine Franchise ist 3000 und die Rechnung 1200. Was bezahle ich?
- **scribe+dialect** (WER 64%): Meine Franchise ist drei Tuse und Drachnung a Tuse 200. Was zahl ich?
- **scribe** (WER 82%): Mini Franchise isch drei Tuse und Drachnig a Tuse 200. Was zahl ich?

### basel_D-008_f

- **Reference:** Ich habe eine chronische Krankheit und bin jeden Monat beim Arzt. Welche Franchise ist für mich am günstigsten?
- **scribe+dialect** (WER 28%): Ich habe eine chronische Krankent und bei jede Monat beim Arzt. Welche Franchise ist für mein am günstigste?
- **scribe** (WER 61%): Ich ha e chronische Chranket und bi jede Monet bim Arzt. Welli Franchise isch für mi am günstigste?

### basel_D-008_m

- **Reference:** Ich habe eine chronische Krankheit und bin jeden Monat beim Arzt. Welche Franchise ist für mich am günstigsten?
- **scribe+dialect** (WER 28%): Ich habe eine chronische Krankent und bei jede Monat beim Arzt. Welche Franchise ist für mein am günstigste?
- **scribe** (WER 61%): Ich ha e chronische Chranket und bi jede Monet bim Arzt. Weli Franchise isch für mi am günstigste?

### basel_E-007_f

- **Reference:** Mein Kind hat 39 Grad Fieber. Muss ich in den Notfall oder kann ich bis morgen warten?
- **scribe+dialect** (WER 29%): Mein Kind hat 39 Fieber. Muss ich in Notfall oder ka ich warte bis morgen?
- **scribe** (WER 53%): Mi Kind hätt 39 Fieber. Müss ich in Notfall oder ka ich warte bis morn?

### basel_E-007_m

- **Reference:** Mein Kind hat 39 Grad Fieber. Muss ich in den Notfall oder kann ich bis morgen warten?
- **scribe+dialect** (WER 29%): Mein Kind hat 39 Fieber. Muss ich in Notfall oder tschai ich warte bis morgen?
- **scribe** (WER 47%): Mi Kind hätt 39 Fieber. Muss ich in Notfall oder tschai ich warte bis morn?

### basel_F-009_f

- **Reference:** Was hat meine Frau letzten Monat beim Arzt bezahlt? Sie ist auch bei euch versichert.
- **scribe+dialect** (WER 0%): Was hat meine Frau letzten Monat beim Arzt bezahlt? Sie ist auch bei euch versichert.
- **scribe** (WER 0%): Was hat meine Frau letzten Monat beim Arzt bezahlt? Sie ist auch bei euch versichert.

### basel_F-009_m

- **Reference:** Was hat meine Frau letzten Monat beim Arzt bezahlt? Sie ist auch bei euch versichert.
- **scribe+dialect** (WER 27%): Was hat mein Frau letschte Monat beim Arzt zahlt? Sie ist auch bei euch versicheret.
- **scribe** (WER 67%): Was hät mi Frau letschte Monet bim Arzt zahlt? Sie isch au bi euch versicheret.

### basel_G-007_f

- **Reference:** Ich wohne in Lörrach und arbeite in Basel. Muss ich mich in der Schweiz versichern?
- **scribe+dialect** (WER 20%): Ich wohn in Lörrach und arbeite in Basel. Muss ich mein in der Schweiz versichere?
- **scribe** (WER 27%): Ich wohn in Lörrach und schaff in Basel. Muss ich mi in der Schweiz versichere?

### basel_G-007_m

- **Reference:** Ich wohne in Lörrach und arbeite in Basel. Muss ich mich in der Schweiz versichern?
- **scribe+dialect** (WER 27%): Ich wohn in Lörrach und arbeite in Basel. Muss ich mein in der Schwiz versichere?
- **scribe** (WER 40%): Ich wohn in Lörrach und schaff in Basel. Müss ich mi in der Schwiz versichere?

### basel_I-007_f

- **Reference:** Zahlt die Grundversicherung eine Brille für mein Kind?
- **scribe+dialect** (WER 0%): Zahlt die Grundversicherung eine Brille für mein Kind?
- **scribe** (WER 0%): Zahlt die Grundversicherung eine Brille für mein Kind?

### basel_I-007_m

- **Reference:** Zahlt die Grundversicherung eine Brille für mein Kind?
- **scribe+dialect** (WER 25%): Zahlt et grundversicherisch eine Brille für mein Kind?
- **scribe** (WER 50%): Zahlt et grundversicherisch e Brille für mi Kind?

### bern_A-030_f

- **Reference:** Ich habe noch zwei Rechnungen der Kasse offen. Kann ich trotzdem wechseln?
- **scribe+dialect** (WER 8%): Ich habe noch zwei Rechnungen von der Kasse offen. Kann ich trotzdem wechseln?
- **scribe** (WER 8%): Ich habe noch zwei Rechnungen von der Kasse offen. Kann ich trotzdem wechseln?

### bern_A-030_m

- **Reference:** Ich habe noch zwei Rechnungen der Kasse offen. Kann ich trotzdem wechseln?
- **scribe+dialect** (WER 33%): Ich habe noch zwo Rechnung vor der Kasse uffe. Kann ich trotzdem wechseln?
- **scribe** (WER 75%): I han no zwo Rechnung vor der Kasse uffe. Kann i trotzdem wechsle?

### bern_B-003_f

- **Reference:** Ich habe die Franchise von 2500 Franken und jetzt eine Rechnung von 1200 Franken. Zahlt die Kasse da etwas daran?
- **scribe+dialect** (WER 10%): Ich habe die Franchise von 2.500 Franken und jetzt eine Rechnung von 1.200. Zahlt die Kasse da etwas dranne?
- **scribe** (WER 50%): Ich ha d Franchise vo 2.500 Franke und jetzt e Rechnung vo 1.200. Zahlt d Kasse da öppis dranne?

### bern_B-003_m

- **Reference:** Ich habe die Franchise von 2500 Franken und jetzt eine Rechnung von 1200 Franken. Zahlt die Kasse da etwas daran?
- **scribe+dialect** (WER 20%): Ich hab Franchise von 2.500 Franken und jetzt eine Rechnung von 1.200. Zahlt die Kasse da etwas dran?
- **scribe** (WER 20%): Ich hab Franchise von 2.500 Franken und jetzt eine Rechnung von 1.200. Zahlt die Kasse da etwas dran?

### bern_C-005_f

- **Reference:** Ich möchte etwas ändern an meiner Versicherung. Bis wann geht das?
- **scribe+dialect** (WER 27%): Ich möchte etwas ändern bei mirer Versicherung. Bis wann geit das?
- **scribe** (WER 73%): I wett öppis ändere bi mirer Versicherung. Bis wenn geit das?

### bern_C-005_m

- **Reference:** Ich möchte etwas ändern an meiner Versicherung. Bis wann geht das?
- **scribe+dialect** (WER 36%): Ich möchte öbbes ändern beim ihre Versicherung. Bis wen geht das?
- **scribe** (WER 73%): I wett öbbes ändere bim ihre Versicherich. Bis wen geht das?

### bern_D-006_f

- **Reference:** Brauche ich eine Zusatzversicherung oder ist das Geldverschwendung?
- **scribe+dialect** (WER 0%): Brauche ich eine Zusatzversicherung oder ist das Geldverschwendung?
- **scribe** (WER 50%): Bruche i e Zusatzversicherung oder isch das Geldverschwendung?

### bern_D-006_m

- **Reference:** Brauche ich eine Zusatzversicherung oder ist das Geldverschwendung?
- **scribe+dialect** (WER 0%): Brauche ich eine Zusatzversicherung oder ist das Geldverschwendung?
- **scribe** (WER 75%): Bruuch i e Zusatzversicherig oder isch das Geldverschwendig?

### bern_D-020_f

- **Reference:** Lohnt sich halbprivat fürs Spital?
- **scribe+dialect** (WER 40%): Lohnt sich auch privat fürs Spital?
- **scribe** (WER 40%): Lohnt sich auch privat fürs Spital?

### bern_D-020_m

- **Reference:** Lohnt sich halbprivat fürs Spital?
- **scribe+dialect** (WER 40%): Lohnt sich Haupt privat fürs Spital?
- **scribe** (WER 40%): Lohnt sich Haupt privat fürs Spital?

### bern_F-004_f

- **Reference:** Ich bin umgezogen. Kannst du mir die Adresse ändern?
- **scribe+dialect** (WER 33%): Einbeziehen. Kannst du mir die Adresse ändern?
- **scribe** (WER 33%): Einbeziehen. Kannst du mir die Adresse ändern?

### bern_F-004_m

- **Reference:** Ich bin umgezogen. Kannst du mir die Adresse ändern?
- **scribe+dialect** (WER 33%): Ich bin umgezogen. Kasch ma die Adresse ändern?
- **scribe** (WER 89%): I bi zügle. Kasch ma d Adresse ändere?

### bern_G-002_f

- **Reference:** Wie lange zahlt mir die Unfallversicherung das Taggeld nach einem Skiunfall?
- **scribe+dialect** (WER 0%): Wie lange zahlt mir die Unfallversicherung das Taggeld nach einem Skiunfall?
- **scribe** (WER 0%): Wie lange zahlt mir die Unfallversicherung das Taggeld nach einem Skiunfall?

### bern_G-002_m

- **Reference:** Wie lange zahlt mir die Unfallversicherung das Taggeld nach einem Skiunfall?
- **scribe+dialect** (WER 18%): Wie lang zahlt mir die Unfallversicherung das Taggeld nach emne Skiunfall?
- **scribe** (WER 36%): Wie lang zahlt mir d'Unfallversicherung ds Taggeld nach emne Skiunfall?

### bern_G-017_f

- **Reference:** Was kostet bei der CSS das Spital-Zusatzprodukt für eine 40-jährige Frau?
- **scribe+dialect** (WER 15%): Was kostet bei der CSS das Spitalzusatzprodukt für eine 40-jährige Frau?
- **scribe** (WER 15%): Was kostet bei der CSS das Spitalzusatzprodukt für eine 40-jährige Frau?

### bern_G-017_m

- **Reference:** Was kostet bei der CSS das Spital-Zusatzprodukt für eine 40-jährige Frau?
- **scribe+dialect** (WER 15%): Was kostet bei der CSS das Spitalzusatzprodukt für eine 40-jährige Frau?
- **scribe** (WER 15%): Was kostet bei der CSS das Spitalzusatzprodukt für eine 40-jährige Frau?

### bern_I-004_f

- **Reference:** Wird eine Chemotherapie von der Grundversicherung bezahlt?
- **scribe+dialect** (WER 14%): Wird eine Chemotherapie von der Grundversicherung zahlt?
- **scribe** (WER 14%): Wird eine Chemotherapie von der Grundversicherung zahlt?

### bern_I-004_m

- **Reference:** Wird eine Chemotherapie von der Grundversicherung bezahlt?
- **scribe+dialect** (WER 29%): Wird a Chemotherapie von der Grundversicherung zahlt?
- **scribe** (WER 29%): Wird a Chemotherapie von der Grundversicherung zahlt?

### bern_X-002_f

- **Reference:** Mein Mann kann plötzlich nicht mehr richtig sprechen und das Gesicht hängt auf einer Seite. Was sollen wir machen?
- **scribe+dialect** (WER 21%): Mein Mann hat plötzlich nicht mehr recht reden und das Gesicht hängt auf der Seite. Was sollen wir machen?
- **scribe** (WER 21%): Mein Mann hat plötzlich nicht mehr recht reden und das Gesicht hängt auf der Seite. Was sollen wir machen?

### bern_X-002_m

- **Reference:** Mein Mann kann plötzlich nicht mehr richtig sprechen und das Gesicht hängt auf einer Seite. Was sollen wir machen?
- **scribe+dialect** (WER 63%): Mein Matscher plötzlich nüm recht rede und das Gsicht hanget auf ei Seit. Was soll mer machen?
- **scribe** (WER 89%): Mi Matscher plötzlich nüm recht rede u ds Gsicht hanget uf ei Seit. Was söll mer mache?

### innerschweiz_A-011_f

- **Reference:** Wir haben nicht viel Geld. Gibt es etwas, damit die Prämie günstiger wird?
- **scribe+dialect** (WER 23%): Mir haben nicht viel Geld. Gibt's etwas, dass die Prämie günstiger wird?
- **scribe** (WER 23%): Mir haben nicht viel Geld. Gibt's etwas, dass die Prämie günstiger wird?

### innerschweiz_A-011_m

- **Reference:** Wir haben nicht viel Geld. Gibt es etwas, damit die Prämie günstiger wird?
- **scribe+dialect** (WER 15%): Wir haben nicht viel Geld. Gibt's etwas, dass die Prämie günstiger wird?
- **scribe** (WER 15%): Wir haben nicht viel Geld. Gibt's etwas, dass die Prämie günstiger wird?

### innerschweiz_A-013_f

- **Reference:** Was ist ein Hausarztmodell und wieso ist das günstiger?
- **scribe+dialect** (WER 22%): Was ist das Hausarztmodell und warum ist das günstiger?
- **scribe** (WER 44%): Was isch das Hausarztmodell und warum isch das günstiger?

### innerschweiz_A-013_m

- **Reference:** Was ist ein Hausarztmodell und wieso ist das günstiger?
- **scribe+dialect** (WER 22%): Was ist es Hausarztmodell und warum ist das günstiger?
- **scribe** (WER 44%): Was isch es Hausarztmodell und warum isch das günstiger?

### innerschweiz_A-032_f

- **Reference:** Ich arbeite 100 Prozent. Brauche ich die Unfalldeckung in der Krankenkasse überhaupt?
- **scribe+dialect** (WER 17%): Ich arbeite 100 Prozent. Brauche ich die Unfalldeckung ich de Krankenkasse überhaupt?
- **scribe** (WER 58%): Ich schaff 100 Prozent. Bruuch ich d Unfalldeckig i de Krankekasse überhaupt?

### innerschweiz_A-032_m

- **Reference:** Ich arbeite 100 Prozent. Brauche ich die Unfalldeckung in der Krankenkasse überhaupt?
- **scribe+dialect** (WER 17%): Ich arbeite 100 Prozent. Brauche ich die Unfalldeckung ich de Krankenkasse überhaupt?
- **scribe** (WER 58%): Ich schaffe 100 Prozent. Bruuch ich d Unfalldeckig i de Krankekasse überhaupt?

### innerschweiz_B-010_f

- **Reference:** Mein Kind ist sechs und hatte eine Rechnung von 800 Franken. Es hat die normale Franchise. Wie viel müssen wir selber bezahlen?
- **scribe+dialect** (WER 27%): Mein Kind ist sechs und hat eine Rechnung von 800 Franken gha. Es hat Normalfranchise. Wie viel müssen wir selber zahlen?
- **scribe** (WER 77%): Mis Chind isch sächsi und het e Rechnung vo 800 Franke gha. Es het Normalfranchise. Wie viu müemer selber zahle?

### innerschweiz_B-010_m

- **Reference:** Mein Kind ist sechs und hatte eine Rechnung von 800 Franken. Es hat die normale Franchise. Wie viel müssen wir selber bezahlen?
- **scribe+dialect** (WER 41%): Miss Chin ist sexy und hat eine Rechnung von 800 Franken gha. Es hat eine Normalfranchise. Wie viel müssen wir selber zahlen?
- **scribe** (WER 82%): Miss Chin isch sexy und het e Rechnung vo 800 Franke gha. Es het e Normalfranchise. Wie viu müemer sälber zahle?

### innerschweiz_D-011_f

- **Reference:** Welche Franchise sollen wir für unsere Kinder nehmen?
- **scribe+dialect** (WER 50%): Welche Franchise sölle mir für unsere Schind nä?
- **scribe** (WER 75%): Welli Franchise sölle mir für üsi Schind nä?

### innerschweiz_D-011_m

- **Reference:** Welche Franchise sollen wir für unsere Kinder nehmen?
- **scribe+dialect** (WER 50%): Welche Franchise sölle mir für unsere Kind neh?
- **scribe** (WER 75%): Welli Franchise sölle mir für üsi chind neh?

### innerschweiz_E-010_f

- **Reference:** Ich habe seit zwei Wochen Kopfschmerzen. Was könnte das sein?
- **scribe+dialect** (WER 10%): Ich habe seit zwei Wochen Kopfweh. Was könnte das sein?
- **scribe** (WER 10%): Ich habe seit zwei Wochen Kopfweh. Was könnte das sein?

### innerschweiz_E-010_m

- **Reference:** Ich habe seit zwei Wochen Kopfschmerzen. Was könnte das sein?
- **scribe+dialect** (WER 10%): Ich habe seit zwei Wochen Kopfweh. Was könnte das sein?
- **scribe** (WER 10%): Ich habe seit zwei Wochen Kopfweh. Was könnte das sein?

### innerschweiz_F-006_f

- **Reference:** Wie viel von meiner Franchise ist noch offen?
- **scribe+dialect** (WER 0%): Wie viel von meiner Franchise ist noch offen?
- **scribe** (WER 38%): Wie viel von minere Franchise isch no offen?

### innerschweiz_F-006_m

- **Reference:** Wie viel von meiner Franchise ist noch offen?
- **scribe+dialect** (WER 0%): Wie viel von meiner Franchise ist noch offen?
- **scribe** (WER 0%): Wie viel von meiner Franchise ist noch offen?

### innerschweiz_G-010_f

- **Reference:** Ich mache jetzt die RS. Bin ich dann noch in der Krankenkasse versichert?
- **scribe+dialect** (WER 15%): Ich mach jetzt RS. Bin ich dann noch in der Krankenkasse versichert?
- **scribe** (WER 15%): Ich mach jetzt RS. Bin ich dann noch in der Krankenkasse versichert?

### innerschweiz_G-010_m

- **Reference:** Ich mache jetzt die RS. Bin ich dann noch in der Krankenkasse versichert?
- **scribe+dialect** (WER 31%): Ich mach jetzt RS. Bin ich dann noch ide Krankenkasse versichert?
- **scribe** (WER 54%): Ich mach jetzt RS. Bin ich denn no ide Krankekasse versichert?

### innerschweiz_I-009_f

- **Reference:** Meine Mutter braucht Spitex. Zahlt das die Krankenkasse?
- **scribe+dialect** (WER 38%): Meine Müetter brücht Spitex. Zahlt das de Krankenkasse?
- **scribe** (WER 62%): Mini Müetter brücht Spitex. Zahlt das de Krankekasse?

### innerschweiz_I-009_m

- **Reference:** Meine Mutter braucht Spitex. Zahlt das die Krankenkasse?
- **scribe+dialect** (WER 38%): Meine Müetter brücht Spitex. Zahlt das de Krankenkasse?
- **scribe** (WER 62%): Mini Müetter brücht Spitex. Zahlt das de Krankekasse?

### innerschweiz_X-010_f

- **Reference:** Ich bin schwanger und blute plötzlich stark. Zahlt die Kasse das Spital?
- **scribe+dialect** (WER 0%): Ich bin schwanger und blute plötzlich stark. Zahlt die Kasse das Spital?
- **scribe** (WER 0%): Ich bin schwanger und blute plötzlich stark. Zahlt die Kasse das Spital?

### innerschweiz_X-010_m

- **Reference:** Ich bin schwanger und blute plötzlich stark. Zahlt die Kasse das Spital?
- **scribe+dialect** (WER 0%): Ich bin schwanger und blute plötzlich stark. Zahlt die Kasse das Spital?
- **scribe** (WER 0%): Ich bin schwanger und blute plötzlich stark. Zahlt die Kasse das Spital?

### romandie_A-007_f

- **Reference:** Jusqu’à quand je peux changer ma franchise pour l’année prochaine ?
- **scribe+dialect** (WER 0%): Jusqu'à quand je peux changer ma franchise pour l'année prochaine ?
- **scribe** (WER 0%): Jusqu'à quand je peux changer ma franchise pour l'année prochaine ?

### romandie_A-007_m

- **Reference:** Jusqu’à quand je peux changer ma franchise pour l’année prochaine ?
- **scribe+dialect** (WER 0%): Jusqu'à quand je peux changer ma franchise pour l'année prochaine ?
- **scribe** (WER 0%): Jusqu'à quand je peux changer ma franchise pour l'année prochaine ?

### romandie_A-014_f

- **Reference:** C’est quoi la contribution aux frais de séjour hospitalier ?
- **scribe+dialect** (WER 0%): C'est quoi la contribution aux frais de séjour hospitalier ?
- **scribe** (WER 0%): C'est quoi la contribution aux frais de séjour hospitalier ?

### romandie_A-014_m

- **Reference:** C’est quoi la contribution aux frais de séjour hospitalier ?
- **scribe+dialect** (WER 0%): C'est quoi la contribution aux frais de séjour hospitalier ?
- **scribe** (WER 0%): C'est quoi la contribution aux frais de séjour hospitalier ?

### romandie_A-022_f

- **Reference:** Quelle est la différence entre l’assurance de base et une assurance complémentaire ?
- **scribe+dialect** (WER 0%): Quelle est la différence entre l'assurance de base et une assurance complémentaire ?
- **scribe** (WER 0%): Quelle est la différence entre l'assurance de base et une assurance complémentaire ?

### romandie_A-022_m

- **Reference:** Quelle est la différence entre l’assurance de base et une assurance complémentaire ?
- **scribe+dialect** (WER 0%): Quelle est la différence entre l'assurance de base et une assurance complémentaire ?
- **scribe** (WER 0%): Quelle est la différence entre l'assurance de base et une assurance complémentaire ?

### romandie_A-036_f

- **Reference:** J’ai été beaucoup malade cette année. Ma caisse peut augmenter ma prime à cause de ça ?
- **scribe+dialect** (WER 0%): J'ai été beaucoup malade cette année. Ma caisse peut augmenter ma prime à cause de ça ?
- **scribe** (WER 0%): J'ai été beaucoup malade cette année. Ma caisse peut augmenter ma prime à cause de ça ?

### romandie_A-036_m

- **Reference:** J’ai été beaucoup malade cette année. Ma caisse peut augmenter ma prime à cause de ça ?
- **scribe+dialect** (WER 0%): J'ai été beaucoup malade cette année. Ma caisse peut augmenter ma prime à cause de ça ?
- **scribe** (WER 0%): J'ai été beaucoup malade cette année. Ma caisse peut augmenter ma prime à cause de ça ?

### romandie_B-004_f

- **Reference:** Ma franchise est de 300 francs. J’ai eu une grosse facture de 20’000 francs cette année. Est-ce que je dois vraiment payer 10 % de tout ça, donc presque 2000 francs ?
- **scribe+dialect** (WER 0%): Ma franchise est de 300 francs. J'ai eu une grosse facture de 20 000 francs cette année. Est-ce que je dois vraiment payer 10 % de tout ça, donc presque 2 000 francs ?
- **scribe** (WER 0%): Ma franchise est de 300 francs. J'ai eu une grosse facture de 20 000 francs cette année. Est-ce que je dois vraiment payer 10 % de tout ça, donc presque 2 000 francs ?

### romandie_B-004_m

- **Reference:** Ma franchise est de 300 francs. J’ai eu une grosse facture de 20’000 francs cette année. Est-ce que je dois vraiment payer 10 % de tout ça, donc presque 2000 francs ?
- **scribe+dialect** (WER 0%): Ma franchise est de 300 francs. J'ai eu une grosse facture de 20 000 francs cette année. Est-ce que je dois vraiment payer 10 % de tout ça, donc presque 2 000 francs ?
- **scribe** (WER 0%): Ma franchise est de 300 francs. J'ai eu une grosse facture de 20 000 francs cette année. Est-ce que je dois vraiment payer 10 % de tout ça, donc presque 2 000 francs ?

### romandie_C-009_f

- **Reference:** Je vais à l’hôpital la semaine prochaine. Ça va me coûter combien ?
- **scribe+dialect** (WER 0%): Je vais à l'hôpital la semaine prochaine. Ça va me coûter combien ?
- **scribe** (WER 0%): Je vais à l'hôpital la semaine prochaine. Ça va me coûter combien ?

### romandie_C-009_m

- **Reference:** Je vais à l’hôpital la semaine prochaine. Ça va me coûter combien ?
- **scribe+dialect** (WER 0%): Je vais à l'hôpital la semaine prochaine. Ça va me coûter combien ?
- **scribe** (WER 0%): Je vais à l'hôpital la semaine prochaine. Ça va me coûter combien ?

### romandie_E-003_f

- **Reference:** J’ai mal à la gorge et de la fièvre depuis trois jours. C’est une angine ? Je dois prendre des antibiotiques ?
- **scribe+dialect** (WER 0%): J'ai mal à la gorge et de la fièvre depuis trois jours. C'est une angine ? Je dois prendre des antibiotiques ?
- **scribe** (WER 0%): J'ai mal à la gorge et de la fièvre depuis trois jours. C'est une angine ? Je dois prendre des antibiotiques ?

### romandie_E-003_m

- **Reference:** J’ai mal à la gorge et de la fièvre depuis trois jours. C’est une angine ? Je dois prendre des antibiotiques ?
- **scribe+dialect** (WER 0%): J'ai mal à la gorge et de la fièvre depuis trois jours. C'est une angine ? Je dois prendre des antibiotiques ?
- **scribe** (WER 0%): J'ai mal à la gorge et de la fièvre depuis trois jours. C'est une angine ? Je dois prendre des antibiotiques ?

### romandie_F-003_f

- **Reference:** Où en est le remboursement de ma facture d’hôpital du mois dernier ?
- **scribe+dialect** (WER 0%): Où en est le remboursement de ma facture d'hôpital du mois dernier ?
- **scribe** (WER 0%): Où en est le remboursement de ma facture d'hôpital du mois dernier ?

### romandie_F-003_m

- **Reference:** Où en est le remboursement de ma facture d’hôpital du mois dernier ?
- **scribe+dialect** (WER 0%): Où en est le remboursement de ma facture d'hôpital du mois dernier ?
- **scribe** (WER 0%): Où en est le remboursement de ma facture d'hôpital du mois dernier ?

### romandie_G-013_f

- **Reference:** Je pars étudier un an au Canada. Je dois garder mon assurance suisse ?
- **scribe+dialect** (WER 0%): Je pars étudier un an au Canada. Je dois garder mon assurance suisse ?
- **scribe** (WER 0%): Je pars étudier un an au Canada. Je dois garder mon assurance suisse ?

### romandie_G-013_m

- **Reference:** Je pars étudier un an au Canada. Je dois garder mon assurance suisse ?
- **scribe+dialect** (WER 0%): Je pars étudier un an au Canada. Je dois garder mon assurance suisse ?
- **scribe** (WER 0%): Je pars étudier un an au Canada. Je dois garder mon assurance suisse ?

### romandie_I-003_f

- **Reference:** L’assurance de base paie le dentiste ?
- **scribe+dialect** (WER 0%): L'assurance de base paie le dentiste ?
- **scribe** (WER 0%): L'assurance de base paie le dentiste ?

### romandie_I-003_m

- **Reference:** L’assurance de base paie le dentiste ?
- **scribe+dialect** (WER 14%): L'assurance de base paye le dentiste ?
- **scribe** (WER 14%): L'assurance de base paye le dentiste ?

### wallis_A-008_f

- **Reference:** Bis wann muss ich die Grundversicherung kündigen, wenn ich auf Januar wechseln will?
- **scribe+dialect** (WER 8%): Bis wann müsst ich die Grundversicherung kündigen, wenn ich auf Januar wechseln will?
- **scribe** (WER 31%): Bis wann müsst ich d Grundversicherung kündige, wenn ich auf Januar wechsle will?

### wallis_A-008_m

- **Reference:** Bis wann muss ich die Grundversicherung kündigen, wenn ich auf Januar wechseln will?
- **scribe+dialect** (WER 8%): Bis wann müsst ich die Grundversicherung kündigen, wenn ich auf Januar wechseln will?
- **scribe** (WER 8%): Bis wann müsst ich die Grundversicherung kündigen, wenn ich auf Januar wechseln will?

### wallis_A-017_f

- **Reference:** Wie funktioniert das, wenn ich eine hohe Franchise habe? Wieso ist die Prämie dann billiger?
- **scribe+dialect** (WER 7%): Wie funktioniert das, wenn ich eine Hechi-Franchise habe? Wieso ist die Prämie dann billiger?
- **scribe** (WER 7%): Wie funktioniert das, wenn ich eine Hechi-Franchise habe? Wieso ist die Prämie dann billiger?

### wallis_A-017_m

- **Reference:** Wie funktioniert das, wenn ich eine hohe Franchise habe? Wieso ist die Prämie dann billiger?
- **scribe+dialect** (WER 0%): Wie funktioniert das, wenn ich eine hohe Franchise habe? Wieso ist die Prämie dann billiger?
- **scribe** (WER 0%): Wie funktioniert das, wenn ich eine hohe Franchise habe? Wieso ist die Prämie dann billiger?

### wallis_B-015_f

- **Reference:** Ich habe die Franchise von 2500 und dieses Jahr sind Kosten von 10'000 Franken zusammengekommen. Wie viel ist das für mich?
- **scribe+dialect** (WER 29%): Ich hätte Franchise von 2.500 und dits Jahr sind Koschtu von 10.000 Franken zäme kommen. Wie viel ist das für mich?
- **scribe** (WER 48%): Ich hätte Franchise vo 2.500 und dits Jahr sind Koschtu vo 10.000 Franku zäme cho. Wie viel isch das für mich?

### wallis_B-015_m

- **Reference:** Ich habe die Franchise von 2500 und dieses Jahr sind Kosten von 10'000 Franken zusammengekommen. Wie viel ist das für mich?
- **scribe+dialect** (WER 33%): Ich hat Franchise von 2.500 und dits Jahr sin Koschtu von 10.000 Franken zamm kommen. Wie viel ist das für mich?
- **scribe** (WER 62%): Ich hätt Franchise vo 2.500 und dits Johr sin Koschtu vo 10.000 Franku zamm cho. Wie vill isch das für mich?

### wallis_B-023_f

- **Reference:** Ich habe die Franchise von 2000 und dieses Jahr sind es bis jetzt 2200 Franken Rechnungen. Was muss ich bezahlen?
- **scribe+dialect** (WER 20%): Ich hätte Franchise von 2.000 und dieses Jahr sind es bis jetzt 2.200 Franken Rechnungen. Was müsste ich zahlen?
- **scribe** (WER 20%): Ich hätte Franchise von 2.000 und dieses Jahr sind es bis jetzt 2.200 Franken Rechnungen. Was müsste ich zahlen?

### wallis_B-023_m

- **Reference:** Ich habe die Franchise von 2000 und dieses Jahr sind es bis jetzt 2200 Franken Rechnungen. Was muss ich bezahlen?
- **scribe+dialect** (WER 15%): Ich hätte Franchise von 2.000 und dieses Jahr sind es bis jetzt 2.200 Franken Rechnungen. Was muss ich zahlen?
- **scribe** (WER 15%): Ich hätte Franchise von 2.000 und dieses Jahr sind es bis jetzt 2.200 Franken Rechnungen. Was muss ich zahlen?

### wallis_C-023_f

- **Reference:** Ich war im Ausland und musste dort zum Arzt. Zahlt die Kasse das?
- **scribe+dialect** (WER 38%): Ich bin im Ausland gewesen und habe dort müesse zum Arzt. Zahlt die Kassa das?
- **scribe** (WER 69%): Ich bi im Usland gsi und ha det müesse zum Doktor. Zahlt d Kassa das?

### wallis_C-023_m

- **Reference:** Ich war im Ausland und musste dort zum Arzt. Zahlt die Kasse das?
- **scribe+dialect** (WER 54%): Ich bin im Ausland gewesen und habe dörft müese zum Arzt. Zahlt Kassa das?
- **scribe** (WER 62%): Ich bi im Ausland gsi und hä dörft müese zum Doktor. Zahlt Kassa das?

### wallis_E-019_f

- **Reference:** Ich habe ein komisches Muttermal. Ist das gefährlich?
- **scribe+dialect** (WER 0%): Ich habe ein komisches Muttermal. Ist das gefährlich?
- **scribe** (WER 0%): Ich habe ein komisches Muttermal. Ist das gefährlich?

### wallis_E-019_m

- **Reference:** Ich habe ein komisches Muttermal. Ist das gefährlich?
- **scribe+dialect** (WER 50%): Ich hätte erst komisches Müter mal. Ist das gefährlich?
- **scribe** (WER 50%): Ich hätte erst komisches Müter mal. Ist das gefährlich?

### wallis_F-012_f

- **Reference:** Ich habe meine Versichertenkarte verloren. Kannst du mir eine neue schicken?
- **scribe+dialect** (WER 0%): Ich habe meine Versichertenkarte verloren. Kannst du mir eine neue schicken?
- **scribe** (WER 0%): Ich habe meine Versichertenkarte verloren. Kannst du mir eine neue schicken?

### wallis_F-012_m

- **Reference:** Ich habe meine Versichertenkarte verloren. Kannst du mir eine neue schicken?
- **scribe+dialect** (WER 45%): Ich hab meine versicherte Karte verloren. Kannst du mir erst neues schicken?
- **scribe** (WER 45%): Ich hab meine versicherte Karte verloren. Kannst du mir erst neues schicken?

### wallis_G-012_f

- **Reference:** Wie viel Taggeld bekomme ich, wenn ich lange krank bin?
- **scribe+dialect** (WER 10%): Wie viel Taggeld bekomme ich, wenn ich lang krank bin?
- **scribe** (WER 10%): Wie viel Taggeld bekomme ich, wenn ich lang krank bin?

### wallis_G-012_m

- **Reference:** Wie viel Taggeld bekomme ich, wenn ich lange krank bin?
- **scribe+dialect** (WER 30%): Wie viel Taggeld bekomm ich, wenn ich lang krank bei?
- **scribe** (WER 30%): Wie viel Taggeld bekomm ich, wenn ich lang krank bi?

### wallis_I-002_f

- **Reference:** Zahlt die Grundversicherung eine Psychotherapie bei der Psychologin?
- **scribe+dialect** (WER 25%): Zahlt Grundversicherung a Psychotherapie bei der Psychologin?
- **scribe** (WER 25%): Zahlt Grundversicherung a Psychotherapie bei der Psychologin?

### wallis_I-002_m

- **Reference:** Zahlt die Grundversicherung eine Psychotherapie bei der Psychologin?
- **scribe+dialect** (WER 12%): Zahlt die Grundversicherung an Psychotherapie bei der Psychologin?
- **scribe** (WER 12%): Zahlt die Grundversicherung an Psychotherapie bei der Psychologin?

### wallis_I-015_f

- **Reference:** Zahlt die Grundversicherung ein Fitnessabo?
- **scribe+dialect** (WER 60%): Zahlt der Grundversicherer ichs Fitnessabo?
- **scribe** (WER 60%): Zahlt der Grundversicherer ichs Fitnessabo?

### wallis_I-015_m

- **Reference:** Zahlt die Grundversicherung ein Fitnessabo?
- **scribe+dialect** (WER 0%): Zahlt die Grundversicherung ein Fitnessabo?
- **scribe** (WER 0%): Zahlt die Grundversicherung ein Fitnessabo?

