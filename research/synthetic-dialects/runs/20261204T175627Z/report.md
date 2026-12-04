# Synthetic dialect STT run 20261204T175627Z (questions)

Lower WER is better. *Numbers right* = share of clips where the transcript has exactly the reference's numbers. Synthetic clips are ElevenLabs voices reading dialect text; *real* are the 10 recorded test clips.

| Engine | Synth DE WER | Synth DE numbers right | Synth DE key terms | Synth FR WER | Real DE WER | Real DE numbers right | Real FR WER |
|---|---:|---:|---:|---:|---:|---:|---:|
| scribe+dialect | 13.0% | 98.8% | 92.2% | 1.7% | – | – | – |
| scribe | 33.3% | 96.2% | 78.3% | 1.7% | – | – | – |

## WER per dialect (synthetic)

| Engine | basel | bern | wallis | innerschweiz | romandie |
|---|---:|---:|---:|---:|---:|
| scribe+dialect | 11.3% | 15.5% | 15.9% | 9.5% | 1.7% |
| scribe | 27.2% | 43.8% | 33.3% | 29.1% | 1.7% |

## Male vs female voices (synthetic)

| Engine | DE male WER | DE female WER | DE male numbers right | DE female numbers right | FR male WER | FR female WER |
|---|---:|---:|---:|---:|---:|---:|
| scribe+dialect | 12.4% | 13.7% | 97.5% | 100.0% | 1.0% | 2.3% |
| scribe | 35.4% | 31.2% | 95.0% | 97.5% | 1.0% | 2.3% |

## Clips with wrong numbers

**scribe+dialect**

- `wallis_04_m`: expected ['8', '700'], got ['8']. Transcript: Ischas Tochter ist acht Jahr alt. Hat es öues Franchise und gilt für Kinder der gleiche Selbstbehalt für höchstens sibuhundert Franken im Jahr wie bei mir?

**scribe**

- `bern_10_f`: expected ['3'], got []. Transcript: I gange drü Woche uf Portugal. Wenn i dert in Notfall muess, zahlt d Grundversicherig d Koschte? U welli Unterlage muess i ufbehalte?
- `wallis_04_m`: expected ['8', '700'], got ['8']. Transcript: Ischas Meitschi ist acht Johr alt. Hätt es öues Franchise und gilt für Chinder der glich Selbsthalt für höchstens sibuhundert Franko im Johr wie bi mir?
- `innerschweiz_10_m`: expected ['3'], got []. Transcript: Ich gohne drü Wuche uf Portugal. Wenn ich det in Notfall muess, zahlt dänn d Grundversicherig d Köschte? Und weli Onderlage muss ich ufbeite?

## All transcripts

### basel_01_f

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 15%): Ich hab vom Arzt eine Rechnung von 380 Franken direkt heim bekommen. Muss ich die zuerst selber zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung üereiche?
- **scribe** (WER 32%): Ich hab vom Doktor e Rechnung von 380 Franken direkt heim übercho. Muss ich die zuerst selber zahle und dann der Krankenkasse schicke oder rechnet der Doktor direkt mit der Versicherung ab? Und bis wenn muss ich d Rechnung üereiche?

### basel_01_m

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 12%): Ich habe vom Arzt eine Rechnung von 380 Franken direkt heim bekommen. Muss ich die zuerst selber zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung überreiche?
- **scribe** (WER 24%): Ich habe vom Doktor eine Rechnung von 380 Franken direkt heim übercho. Muss ich die zuerst selber zahle und dann der Krankenkasse schicke oder rechnet der Doktor direkt mit der Versicherung ab? Und bis wenn muss ich die Rechnung überreiche?

### basel_02_f

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 16%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ausgeschöpft sind und Vergütung 0 Franken ist. Heißt das, die Versicherung zahlt das mal gar nicht? Und was bedeutet 1.300 Franken offen?
- **scribe** (WER 19%): Ich habe eine Leistungsabrechnung übercho. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ausgeschöpft sind und Vergütung 0 Franken ist. Heißt das, die Versicherung zahlt das mal gar nicht? Und was bedeutet 1.300 Franken offen?

### basel_02_m

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 16%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ausgeschöpft sind und Vergütung 0 Franken ist. Heißt das, die Versicherung zahlt das Mal gar nicht? Und was bedeutet 1.300 Franken offen?
- **scribe** (WER 16%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ausgeschöpft sind und Vergütung 0 Franken ist. Heißt das, die Versicherung zahlt das Mal gar nicht? Und was bedeutet 1.300 Franken offen?

### basel_03_f

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 15%): Mein Vater muss nächste Monne für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Däg selber zähle? Ich habe etwas von 15 Franken pro Däg gehört.
- **scribe** (WER 48%): Mi Vater muss nächste Monne für e Woche ins Spital. Muss er näbe der Franchise und em Selbstbehalt no öppis pro Däg selber zähle? Ich ha öppis vo 15 Franke pro Däg ghört.

### basel_03_m

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 6%): Mein Vater muss nächste Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 33%): Mi Vater muss nächste Monat für e Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt no öppis pro Tag selber zahle? Ich ha öppis vo 15 Franke pro Tag ghört.

### basel_04_f

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 0%): Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 0%): Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?

### basel_04_m

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 4%): Unsere Tochter ist acht Jahr alt. Hat sie auch eine Franchise und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 44%): Unseri Tochter isch acht Johr alt. Hätt sie au e Franchise und gilt für Kinder der glich Selbsthalt vo höchstens 700 Franke im Johr wie bi mir?

### basel_05_f

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 12%): Ich hab mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 15%): Ich hab mir beim Skifahren das Knie verletzt. Ich schaff Teilzeit, ungefähr sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?

### basel_05_m

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 15%): Ich habe mich da beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 21%): Ich habe mich da beim Skifahren das Knie verletzt. Ich schaffe Teilzeit, ungefähr sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich denn auch die Franchise zahlen?

### basel_06_f

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 0%): Ich muss zum Zahnarzt. Die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?
- **scribe** (WER 30%): Ich muss zum Zahnarzt. D Behandlung kostet öppe 900 Franke. Übernimmt d Grundversicherung das oder bruch ich dafür e Zusatzversicherung?

### basel_06_m

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 10%): Ich muss zum Zahnarzt. Dort Behandlung kostet etwa 900 Franken. Übernimmt dort Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?
- **scribe** (WER 40%): Ich muss zum Zahnarzt. Det Behandlung kostet öppe 900 Franke. Übernimmt det Grundversicherig das oder bruch ich dafür e Zusatzversicherig?

### basel_07_f

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?

### basel_07_m

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 8%): Ich bin im Hausarztmodell versicheret. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Ihberwüsung gehe?
- **scribe** (WER 44%): Ich bi im Husarztmodell versicheret. Derf ich direkt zum Hutarzt go oder mös ich zersch zum Husarzt? Und was passiert, wenn ich ohne Ihberwüsig gang?

### basel_08_f

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 4%): Ich studiere und verdiene etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 4%): Ich studiere und verdiene etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### basel_08_m

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 4%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und müsst ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 15%): Ich studier und verdien nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung übercho und müsst ich die bei der Krankenkasse oder beim Kanton beantragen?

### basel_09_f

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 7%): Ich wollt meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich Ihne das melden? Und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 48%): Ich wollt mini Franchise fürs nächste Johr vo 300 uf 1.500 Franke wechsle. Bis wann muss ich Ihne das melde? Und cha ich spöter wieder uf 300 Franke zrugg?

### basel_09_m

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 3%): Ich würd meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich Ihnen das melden? Und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 3%): Ich würd meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich Ihnen das melden? Und kann ich später wieder auf 300 Franken zurück?

### basel_10_f

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 44%): Ich kam drei Woche auf Portugal. Wenn ich dort in Notfall muss, zahlt den grundversichert Kostä und welche Unterlagen muss ich ufpalte?
- **scribe** (WER 56%): Ich kam drei Woche uf Portugal. Wenn ich dort in Notfall muess, zahlt den grundversichert Kostä und welli Unterlage muss ich ufpalte?

### basel_10_m

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 28%): Ich gehe drei Woche auf Portugal. Wenn ich dort in Notfall muss, zahlt dann de Grundversicherung de Kosten? Und welche Unterlagen muss ich ufbehalte?
- **scribe** (WER 60%): Ich gang drei Wuche uf Portugal. Wenn ich dort in Notfall müess, zahlt denn de Grundversicherig de Koschte? Und weli Unterlage mües ich ufbehalte?

### bern_01_f

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 17%): Ich hab vom Arzt eine Rechnung von 380 Franken direkt haben bekommen. Muss ich die zuerst süber zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreiche?
- **scribe** (WER 54%): Ich hab vom Doktor e Rechnung vo 380 Franken direkt hei übercho. Muessi die zerscht süber zahle und när der Krankekasse schicke oder rechnet der Doktor direkt mit der Versicherung ab? U bis wenn muessi d Rechnung einreiche?

### bern_01_m

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 10%): Ich habe vom Arzt eine Rechnung von 380 Franken direkt haben bekommen. Muss ich die zuerst selber zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe** (WER 56%): I ha vom Doktor e Rechnung vo 380 Franke direkt hei übercho. Muss i die zersch sälber zahle u när der Krankekasse schicke oder rechnet der Doktor direkt mit der Versicherung ab? U bis wenn muss i d Rechnung ireiche?

### bern_02_f

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 11%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ausgeschöpft sind und die Vergütung 0 Franken ist. Heißt das, die Versicherung zahlt das mal gar nichts? Und was bedeutet 1.300 Franken offen?
- **scribe** (WER 11%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ausgeschöpft sind und die Vergütung 0 Franken ist. Heißt das, die Versicherung zahlt das mal gar nichts? Und was bedeutet 1.300 Franken offen?

### bern_02_m

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 19%): Ich habe eine Leischtungsabrechung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken usgschöpft si und Vergütung null Franken ist. Heisst das, die Versicherung zahlt das mal gar nichts? Und was bedeutet 1.300 Franken offen?
- **scribe** (WER 65%): Ich han e Leischtigsabrechig übercho. Dert steht, dass vo mire Franchise 1.200 vo 2.500 Franke usgschöpft si und Vergütig null Franke isch. Heisst das, d Versicherung zaat das mau gar nüt? U was bedüetet 1.300 Franke offe?

### bern_03_f

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 6%): Mein Vater muss nächste Monat für 'eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 52%): Mi Ätti muss näschte Monet für 'ne Woche ins Spital. Muss er neben der Franchise und em Sälbstbehalt no öppis pro Tag sälber zahle? I ha öppis vo 15 Franke pro Tag ghört.

### bern_03_m

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 15%): Mein Vater muss nächste Monat für 'eine Woche ins Spital. Muss er neben de Franchise uem Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 70%): Mi Ätti muess näschte Monet für 'ne Wuche ins Spital. Muess er näbe de Franchise uem Sälbsthalt no öppis pro Tag säuber zahle? I ha öppis vo 15 Franke pro Tag ghört.

### bern_04_f

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 22%): Unseres Mädchen ist acht Jahre alt. Hat er so eine Franchise und gilt für Kinder gleich Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 22%): Unseres Mädchen ist acht Jahre alt. Hat er so eine Franchise und gilt für Kinder gleich Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?

### bern_04_m

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 33%): Unser Tochter ist acht Jahr alt. Hat das so eine Franchise und güet für Kinder gleiche sälbst haut vor höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 63%): Üses Meitschi isch acht Johr alt. Hät das so ne Franchise und güet für Chinder glich sälbst haut vor höchstens 700 Franke im Johr wie bi mir?

### bern_05_f

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 12%): Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 12%): Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?

### bern_05_m

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 15%): Ich hab mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden in der Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 52%): Ich hab mir beim Skifahren ds Chnüü verletzt. Ich schaffe Teilziit, öppe sechs Stund ir Wuche. Zahlt das d Krankekasse oder d Unfallversicherung vom Arbeitgeber? Und muss i denn au d Franchise zahle?

### bern_06_f

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 0%): Ich muss zum Zahnarzt. Die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?
- **scribe** (WER 0%): Ich muss zum Zahnarzt. Die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?

### bern_06_m

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 20%): Ich muss zum Zahnarzt. De Panlung kostet etwa 900 Franken. Übernimmt Grundversicherung das oder brauche ich derfür eine Zusatzversicherung?
- **scribe** (WER 65%): I muss zum Zahnarzt. De Panlich koschtet öppe 900 Franke. Übernimmt Grundversicherich das oder bruche i derfür e Zusatzversicherich?

### bern_07_f

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 28%): Ich bin im Huusarztmodäll versichert. Darf ich direkt zum Huutarzt oder muss ich zuerst zum Huusarzt? Und was passiert, wenn ich ohni Überwiisung gange?
- **scribe** (WER 56%): I bi im Huusarztmodäll versichert. Darf i direkt zum Huutarzt oder muss i zerscht zum Huusarzt? U was passiert, wenn i ohni Überwiisig gange?

### bern_07_m

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 12%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überwiisung gange?
- **scribe** (WER 52%): I bi im Huasarztmodell versichert. Darf i direkt zum Huatarzt oder muss i zerscht zum Huasarzt? U was passiert, wenn i ohne Überwiisig gange?

### bern_08_f

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 4%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbügung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 4%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbügung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### bern_08_m

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 8%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Jetzt habe ich eine Prämienverbilligung bekommen. Und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 8%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Jetzt habe ich eine Prämienverbilligung bekommen. Und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### bern_09_f

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 14%): Ich möchte meine Franchise für das nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich euch das meide und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 48%): I möcht mini Franchise für ds nächste Jahr vo 300 uf 1.500 Franken wechsle. Bis wenn muss i euch das meide und kann i später wieder uf 300 Franken zurück?

### bern_09_m

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 10%): Ich möchte meine Franchise für das nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich euch das melden und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 55%): Ich möcht mini Franchise für ds nächste Johr vo 300 uf 1.500 Franke wächsle. Bis wann muss ich euch das mälde u kann ich spöter wieder uf 300 Franke zrugg?

### bern_10_f

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 28%): Ich gange drei Woche auf Portugal. Wenn ich dort in Notfall muss, zahlt die Grundversicherung die Kosten? Und welche Unterlagen muss ich ufbehalte?
- **scribe** (WER 84%): I gange drü Woche uf Portugal. Wenn i dert in Notfall muess, zahlt d Grundversicherig d Koschte? U welli Unterlage muess i ufbehalte?

### bern_10_m

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 32%): Ich gehe drei Wochen nach Portugal. Wenn ich dort einen Notfall habe, zahlt das Grundversicherungsrecht die Kosten und welche Unterlagen muss ich vorbereiten?
- **scribe** (WER 32%): Ich gehe drei Wochen nach Portugal. Wenn ich dort einen Notfall habe, zahlt das Grundversicherungsrecht die Kosten und welche Unterlagen muss ich vorbereiten?

### innerschweiz_01_f

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 15%): Ich hab vom Arzt 'eine Rechnung von 380 Franken direkt haben bekommen. Muss ich die zuerst selber zahlen und dann der Krankenschasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die' Rechnung einreichen?
- **scribe** (WER 29%): Ich hab vom Doktor 'ne Rechnung von 380 Franken direkt hei übercho. Muss ich die zuerst selber zahlen und dann der Krankenschasse schicke oder rechnet der Doktor direkt mit der Versicherung ab? Und bis wann muss ich d' Rechnung einreichen?

### innerschweiz_01_m

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 7%): Ich habe vom Arzt eine Rechnung von 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selbst zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe** (WER 12%): Ich habe vom Doktor eine Rechnung von 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selbst zahlen und dann der Krankenkasse schicken oder rechnet der Doktor direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?

### innerschweiz_02_f

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 16%): Ich habe eine Leistungsabrechnung bekommen. Dort stoht, dass von meiner Franchise 1.200 von 2.500 Franken usgschöpft sind und die Vergütung 0 Franken ist. Heisst das, die Versicherung zahlt das Mal gar nichts? Und was bedeutet 1.300 Franken offen?
- **scribe** (WER 54%): Ich ha e Leistungsabrechnung übercho. Dort stoht, dass vo minere Franchise 1.200 vo 2.500 Franke usgschöpft sind und d Vergütig 0 Franke isch. Heisst das, d Versicherung zahlt das Mol gar nüt? Und was bedeutet 1.300 Franke offen?

### innerschweiz_02_m

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 14%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1.200 von 2.500 Franken ugschöpft sind und Vergütung null Franken ist. Heisst das, die Versicherung zahlt das Mal gar nichts? Und was bedeutet 1.300 Franken offen?
- **scribe** (WER 49%): Ich ha e Leistungsabrechnung übercho. Dort steht, dass vo minere Franchise 1.200 vo 2.500 Franke ugschöpft sind und Vergütig null Franke isch. Heisst das, d Versicherung zahlt das Mol gar nüt? Und was bedeutet 1.300 Franke offen?

### innerschweiz_03_f

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 12%): Mein Vater muss nächste Monat für eine Woche ins Spital. Muss er läb de Franchise und dem Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 45%): Min Vater muss nächscht Monet für e Woche ins Spital. Muss er läb de Franchise und em Selbstbehalt no öppis pro Tag selber zahle? Ich ha öppis vo 15 Franke pro Tag ghört.

### innerschweiz_03_m

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 9%): Mein Vater muss nächste Monat für eine Woche ins Spital. Muss er neben de Franchise und dem Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 45%): Min Vater muss nächscht Moni für e Wuche ins Spital. Muss er neben de Franchise und em Selbstbehalt no öppis pro Tag selber zahle? Ich ha öppis vo 15 Franke pro Tag ghört.

### innerschweiz_04_f

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 11%): Unseres Mädchen ist acht Jahre alt. Hat es auch eine Franchise und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 11%): Unseres Mädchen ist acht Jahre alt. Hat es auch eine Franchise und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?

### innerschweiz_04_m

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 19%): Unser Tochter ist acht Jahr alt. Hat es auch eine Franchise und gilt für Kind de gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 56%): Euses Meitli isch acht Johr alt. Hät es au e Franchise und gilt für Chind de glich Selbstbehalt vo höchstens 700 Franke im Johr wie bi mir?

### innerschweiz_05_f

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 18%): Ich hab mich beim Skifahren chli verletzt. Ich arbeite Teilzeit, etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 45%): Ich hab mich beim Skifahren chli verletzt. Ich schaff Teilzeit, öppe sechs Stund pro Wuche. Zahlt das d'Krankechasse oder d'Unfallversicherung vom Arbeitgeber? Und muss ich denn au d'Franchise zahle?

### innerschweiz_05_m

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 9%): Ich hab mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 12%): Ich hab mir beim Skifahren das Knie verletzt. Ich schaffe Teilzeit etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?

### innerschweiz_06_f

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 0%): Ich muss zum Zahnarzt. Die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?
- **scribe** (WER 0%): Ich muss zum Zahnarzt. Die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?

### innerschweiz_06_m

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 0%): Ich muss zum Zahnarzt. Die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder brauche ich dafür eine Zusatzversicherung?
- **scribe** (WER 25%): Ich muss zum Zahnarzt. D Behandlung kostet öppe 900 Franken. Übernimmt d Grundversicherung das oder bruch ich dafür e Zusatzversicherung?

### innerschweiz_07_f

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?

### innerschweiz_07_m

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?

### innerschweiz_08_f

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 0%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 0%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### innerschweiz_08_m

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 0%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 0%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### innerschweiz_09_f

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 3%): Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich Ihne das melden und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 41%): Ich möcht mini Franchise fürs nächscht Johr vo 300 uf 1.500 Franke wechsle. Bis wann muss ich Ihne das melden und kann ich später wieder uf 300 Franke zrugg?

### innerschweiz_09_m

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 3%): Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich Ihne das melden und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 41%): Ich möcht mini Franchise fürs nächscht Jahr vo 300 uf 1.500 Franke wechsle. Bis wann muss ich Ihne das melde und kann ich später wieder uf 300 Franke zrugg?

### innerschweiz_10_f

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 20%): Ich gehe eine drei Wochen auf Portugal. Wenn ich dort in Notfall muss, zahlt dann die Grundversicherung die Kosten? Und welche Unterlagen muss ich aufbehalten?
- **scribe** (WER 20%): Ich gehe eine drei Wochen auf Portugal. Wenn ich dort in Notfall muss, zahlt dann die Grundversicherung die Kosten? Und welche Unterlagen muss ich aufbehalten?

### innerschweiz_10_m

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 20%): Ich gehe drei Woche auf Portugal. Wenn ich dort in Notfall muss, zahlt dann die Grundversicherung die Kosten? Und welche Unterlagen muss ich ufbeite?
- **scribe** (WER 64%): Ich gohne drü Wuche uf Portugal. Wenn ich det in Notfall muess, zahlt dänn d Grundversicherig d Köschte? Und weli Onderlage muss ich ufbeite?

### romandie_01_f

- **Reference:** J'ai reçu chez moi une facture du médecin de 380 francs. Est-ce que je dois d'abord la payer moi-même et l'envoyer ensuite à la caisse maladie, ou est-ce que le médecin facture directement à l'assurance ? Et jusqu'à quand dois-je envoyer la facture ?
- **scribe+dialect** (WER 0%): J'ai reçu chez moi une facture du médecin de 380 francs. Est-ce que je dois d'abord la payer moi-même et l'envoyer ensuite à la caisse maladie ? Ou est-ce que le médecin facture directement à l'assurance ? Et jusqu'à quand dois-je envoyer la facture ?
- **scribe** (WER 0%): J'ai reçu chez moi une facture du médecin de 380 francs. Est-ce que je dois d'abord la payer moi-même et l'envoyer ensuite à la caisse maladie ? Ou est-ce que le médecin facture directement à l'assurance ? Et jusqu'à quand dois-je envoyer la facture ?

### romandie_01_m

- **Reference:** J'ai reçu chez moi une facture du médecin de 380 francs. Est-ce que je dois d'abord la payer moi-même et l'envoyer ensuite à la caisse maladie, ou est-ce que le médecin facture directement à l'assurance ? Et jusqu'à quand dois-je envoyer la facture ?
- **scribe+dialect** (WER 0%): J'ai reçu chez moi une facture du médecin de 380 francs. Est-ce que je dois d'abord la payer moi-même et l'envoyer ensuite à la caisse maladie ? Ou est-ce que le médecin facture directement à l'assurance ? Et jusqu'à quand dois-je envoyer la facture ?
- **scribe** (WER 0%): J'ai reçu chez moi une facture du médecin de 380 francs. Est-ce que je dois d'abord la payer moi-même et l'envoyer ensuite à la caisse maladie ? Ou est-ce que le médecin facture directement à l'assurance ? Et jusqu'à quand dois-je envoyer la facture ?

### romandie_02_f

- **Reference:** J'ai reçu un décompte de prestations. Il indique que 1'200 francs sur 2'500 de ma franchise sont épuisés et que le remboursement est de zéro franc. Est-ce que ça veut dire que l'assurance ne paie rien cette fois ? Et que signifie 1'300 francs ouverts ?
- **scribe+dialect** (WER 6%): J'ai reçu un décompte de prestation. Il indique que 1 200 francs sur 2 500 de ma franchise sont épuisés et que le remboursement est de 0 franc. Est-ce que ça veut dire que l'assurance ne paye rien cette fois ? Et que signifie 1 300 francs ouverts ?
- **scribe** (WER 6%): J'ai reçu un décompte de prestation. Il indique que 1 200 francs sur 2 500 de ma franchise sont épuisés et que le remboursement est de 0 franc. Est-ce que ça veut dire que l'assurance ne paye rien cette fois ? Et que signifie 1 300 francs ouverts ?

### romandie_02_m

- **Reference:** J'ai reçu un décompte de prestations. Il indique que 1'200 francs sur 2'500 de ma franchise sont épuisés et que le remboursement est de zéro franc. Est-ce que ça veut dire que l'assurance ne paie rien cette fois ? Et que signifie 1'300 francs ouverts ?
- **scribe+dialect** (WER 2%): J'ai reçu un décompte de prestations. Il indique que 1 200 francs sur 2 500 de ma franchise sont épuisés et que le remboursement est de 0 franc. Est-ce que ça veut dire que l'assurance ne paie rien cette fois ? Et que signifie 1 300 francs ouverts ?
- **scribe** (WER 2%): J'ai reçu un décompte de prestations. Il indique que 1 200 francs sur 2 500 de ma franchise sont épuisés et que le remboursement est de 0 franc. Est-ce que ça veut dire que l'assurance ne paie rien cette fois ? Et que signifie 1 300 francs ouverts ?

### romandie_03_f

- **Reference:** Mon père doit aller une semaine à l'hôpital le mois prochain. En plus de la franchise et de la quote-part, doit-il encore payer quelque chose par jour ? J'ai entendu parler de 15 francs par jour.
- **scribe+dialect** (WER 0%): Mon père doit aller une semaine à l'hôpital le mois prochain. En plus de la franchise et de la quote-part, doit-il encore payer quelque chose par jour ? J'ai entendu parler de 15 francs par jour.
- **scribe** (WER 0%): Mon père doit aller une semaine à l'hôpital le mois prochain. En plus de la franchise et de la quote-part, doit-il encore payer quelque chose par jour ? J'ai entendu parler de 15 francs par jour.

### romandie_03_m

- **Reference:** Mon père doit aller une semaine à l'hôpital le mois prochain. En plus de la franchise et de la quote-part, doit-il encore payer quelque chose par jour ? J'ai entendu parler de 15 francs par jour.
- **scribe+dialect** (WER 0%): Mon père doit aller une semaine à l'hôpital le mois prochain. En plus de la franchise et de la quote-part, doit-il encore payer quelque chose par jour ? J'ai entendu parler de 15 francs par jour.
- **scribe** (WER 0%): Mon père doit aller une semaine à l'hôpital le mois prochain. En plus de la franchise et de la quote-part, doit-il encore payer quelque chose par jour ? J'ai entendu parler de 15 francs par jour.

### romandie_04_f

- **Reference:** Notre fille a huit ans. A-t-elle aussi une franchise, et est-ce que la même quote-part maximale de 700 francs par année s'applique aux enfants comme pour moi ?
- **scribe+dialect** (WER 0%): Notre fille a huit ans. A-t-elle aussi une franchise et est-ce que la même quote-part maximale de 700 francs par année s'applique aux enfants comme pour moi ?
- **scribe** (WER 0%): Notre fille a huit ans. A-t-elle aussi une franchise et est-ce que la même quote-part maximale de 700 francs par année s'applique aux enfants comme pour moi ?

### romandie_04_m

- **Reference:** Notre fille a huit ans. A-t-elle aussi une franchise, et est-ce que la même quote-part maximale de 700 francs par année s'applique aux enfants comme pour moi ?
- **scribe+dialect** (WER 0%): Notre fille a huit ans. A-t-elle aussi une franchise et est-ce que la même quote-part maximale de 700 francs par année s'applique aux enfants comme pour moi ?
- **scribe** (WER 0%): Notre fille a huit ans. A-t-elle aussi une franchise et est-ce que la même quote-part maximale de 700 francs par année s'applique aux enfants comme pour moi ?

### romandie_05_f

- **Reference:** Je me suis blessé au genou en faisant du ski. Je travaille à temps partiel, environ six heures par semaine. Est-ce que c'est la caisse maladie ou l'assurance accidents de l'employeur qui paie ? Et est-ce que je dois aussi payer la franchise ?
- **scribe+dialect** (WER 6%): Je me suis blessée au genou en faisant du ski. Je travaille à temps partiel, environ six heures par semaine. Est-ce que c'est la caisse maladie ou l'assurance accident de l'employeur qui paye ? Et est-ce que je dois aussi payer la franchise ?
- **scribe** (WER 6%): Je me suis blessée au genou en faisant du ski. Je travaille à temps partiel, environ six heures par semaine. Est-ce que c'est la caisse maladie ou l'assurance accident de l'employeur qui paye ? Et est-ce que je dois aussi payer la franchise ?

### romandie_05_m

- **Reference:** Je me suis blessé au genou en faisant du ski. Je travaille à temps partiel, environ six heures par semaine. Est-ce que c'est la caisse maladie ou l'assurance accidents de l'employeur qui paie ? Et est-ce que je dois aussi payer la franchise ?
- **scribe+dialect** (WER 2%): Je me suis blessé au genou en faisant du ski. Je travaille à temps partiel, environ six heures par semaine. Est-ce que c'est la caisse maladie ou l'assurance accident de l'employeur qui paie ? Et est-ce que je dois aussi payer la franchise ?
- **scribe** (WER 2%): Je me suis blessé au genou en faisant du ski. Je travaille à temps partiel, environ six heures par semaine. Est-ce que c'est la caisse maladie ou l'assurance accident de l'employeur qui paie ? Et est-ce que je dois aussi payer la franchise ?

### romandie_06_f

- **Reference:** Je dois aller chez le dentiste, le traitement coûte environ 900 francs. Est-ce que l'assurance de base le prend en charge, ou est-ce qu'il me faut une assurance complémentaire ?
- **scribe+dialect** (WER 0%): Je dois aller chez le dentiste. Le traitement coûte environ 900 francs. Est-ce que l'assurance de base le prend en charge ou est-ce qu'il me faut une assurance complémentaire ?
- **scribe** (WER 0%): Je dois aller chez le dentiste. Le traitement coûte environ 900 francs. Est-ce que l'assurance de base le prend en charge ou est-ce qu'il me faut une assurance complémentaire ?

### romandie_06_m

- **Reference:** Je dois aller chez le dentiste, le traitement coûte environ 900 francs. Est-ce que l'assurance de base le prend en charge, ou est-ce qu'il me faut une assurance complémentaire ?
- **scribe+dialect** (WER 0%): Je dois aller chez le dentiste. Le traitement coûte environ 900 francs. Est-ce que l'assurance de base le prend en charge ou est-ce qu'il me faut une assurance complémentaire ?
- **scribe** (WER 0%): Je dois aller chez le dentiste. Le traitement coûte environ 900 francs. Est-ce que l'assurance de base le prend en charge ou est-ce qu'il me faut une assurance complémentaire ?

### romandie_07_f

- **Reference:** J'ai le modèle du médecin de famille. Est-ce que je peux aller directement chez le dermatologue, ou dois-je d'abord passer chez mon médecin de famille ? Et que se passe-t-il si j'y vais sans bon de délégation ?
- **scribe+dialect** (WER 2%): J'ai le modèle du médecin de famille. Est-ce que je peux aller directement chez le dermatologue ou dois-je d'abord passer chez mon médecin de famille ? Et que se passe-t-il si j'y vais sans banc de délégation ?
- **scribe** (WER 2%): J'ai le modèle du médecin de famille. Est-ce que je peux aller directement chez le dermatologue ou dois-je d'abord passer chez mon médecin de famille ? Et que se passe-t-il si j'y vais sans banc de délégation ?

### romandie_07_m

- **Reference:** J'ai le modèle du médecin de famille. Est-ce que je peux aller directement chez le dermatologue, ou dois-je d'abord passer chez mon médecin de famille ? Et que se passe-t-il si j'y vais sans bon de délégation ?
- **scribe+dialect** (WER 0%): J'ai le modèle du médecin de famille. Est-ce que je peux aller directement chez le dermatologue ou dois-je d'abord passer chez mon médecin de famille ? Et que se passe-t-il si j'y vais sans bon de délégation ?
- **scribe** (WER 0%): J'ai le modèle du médecin de famille. Est-ce que je peux aller directement chez le dermatologue ou dois-je d'abord passer chez mon médecin de famille ? Et que se passe-t-il si j'y vais sans bon de délégation ?

### romandie_08_f

- **Reference:** Je suis étudiant et je gagne seulement environ 1'500 francs par mois. Est-ce que je peux recevoir une réduction de primes, et dois-je la demander à la caisse maladie ou au canton ?
- **scribe+dialect** (WER 3%): Je suis étudiant et je gagne seulement environ 1 500 francs par mois. Est-ce que je peux recevoir une réduction de prime et dois-je la demander à la caisse maladie ou au canton ?
- **scribe** (WER 3%): Je suis étudiant et je gagne seulement environ 1 500 francs par mois. Est-ce que je peux recevoir une réduction de prime et dois-je la demander à la caisse maladie ou au canton ?

### romandie_08_m

- **Reference:** Je suis étudiant et je gagne seulement environ 1'500 francs par mois. Est-ce que je peux recevoir une réduction de primes, et dois-je la demander à la caisse maladie ou au canton ?
- **scribe+dialect** (WER 3%): Je suis étudiant et je gagne seulement environ 1 500 francs par mois. Est-ce que je peux recevoir une réduction de prime et dois-je la demander à la caisse maladie ou au canton ?
- **scribe** (WER 3%): Je suis étudiant et je gagne seulement environ 1 500 francs par mois. Est-ce que je peux recevoir une réduction de prime et dois-je la demander à la caisse maladie ou au canton ?

### romandie_09_f

- **Reference:** Je voudrais passer d'une franchise de 300 à 1'500 francs l'année prochaine. Jusqu'à quelle date dois-je vous l'annoncer, et est-ce que je pourrai revenir à 300 francs plus tard ?
- **scribe+dialect** (WER 3%): Je voudrais passer d'une franchise de 300 à 1 500 francs l'année prochaine. Jusqu'à quelle date dois-je vous l'annoncer et est-ce que je pourrais revenir à 300 francs plus tard ?
- **scribe** (WER 3%): Je voudrais passer d'une franchise de 300 à 1 500 francs l'année prochaine. Jusqu'à quelle date dois-je vous l'annoncer et est-ce que je pourrais revenir à 300 francs plus tard ?

### romandie_09_m

- **Reference:** Je voudrais passer d'une franchise de 300 à 1'500 francs l'année prochaine. Jusqu'à quelle date dois-je vous l'annoncer, et est-ce que je pourrai revenir à 300 francs plus tard ?
- **scribe+dialect** (WER 3%): Je voudrais passer d'une franchise de 300 à 1 500 francs l'année prochaine. Jusqu'à quelle date dois-je vous l'annoncer et est-ce que je pourrais revenir à 300 francs plus tard ?
- **scribe** (WER 3%): Je voudrais passer d'une franchise de 300 à 1 500 francs l'année prochaine. Jusqu'à quelle date dois-je vous l'annoncer et est-ce que je pourrais revenir à 300 francs plus tard ?

### romandie_10_f

- **Reference:** Je pars trois semaines au Portugal. Si je dois aller aux urgences là-bas, est-ce que l'assurance de base rembourse les frais, et quels documents dois-je garder ?
- **scribe+dialect** (WER 0%): Je pars trois semaines au Portugal. Si je dois aller aux urgences là-bas, est-ce que l'assurance de base rembourse les frais et quels documents dois-je garder ?
- **scribe** (WER 0%): Je pars trois semaines au Portugal. Si je dois aller aux urgences là-bas, est-ce que l'assurance de base rembourse les frais et quels documents dois-je garder ?

### romandie_10_m

- **Reference:** Je pars trois semaines au Portugal. Si je dois aller aux urgences là-bas, est-ce que l'assurance de base rembourse les frais, et quels documents dois-je garder ?
- **scribe+dialect** (WER 0%): Je pars trois semaines au Portugal. Si je dois aller aux urgences là-bas, est-ce que l'assurance de base rembourse les frais et quels documents dois-je garder ?
- **scribe** (WER 0%): Je pars trois semaines au Portugal. Si je dois aller aux urgences là-bas, est-ce que l'assurance de base rembourse les frais et quels documents dois-je garder ?

### wallis_01_f

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 10%): Ich habe vom Arzt eine Rechnung von 380 Franken direkt bekommen. Muss ich die zuerst selber zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe** (WER 15%): Ich habe vom Doktor eine Rechnung von 380 Franken direkt bekommen. Muss ich die zuerst selber zahlen und dann der Krankenkasse schicken oder rechnet der Doktor direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?

### wallis_01_m

- **Reference:** Ich habe vom Arzt eine Rechnung über 380 Franken direkt nach Hause bekommen. Muss ich die zuerst selber bezahlen und dann der Krankenkasse schicken, oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe+dialect** (WER 10%): Ich habe vom Arzt eine Rechnung von 380 Franken direkt heim bekommen. Muss ich die zuerst selber zahlen und dann der Krankenkasse schicken oder rechnet der Arzt direkt mit der Versicherung ab? Und bis wann muss ich die Rechnung einreichen?
- **scribe** (WER 27%): Ich habe vom Doktor eine Rechnung von 380 Franken direkt heim übercho. Müess ich die zuerst selber zahle und dann der Krankechasse schicke oder rechnet der Doktor direkt mit der Versicherung ab? Und bis wann müess ich die Rechnung einreichen?

### wallis_02_f

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 24%): Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass vam mir Franchise 1.200 va 2.500 Franken usgschöpft sind und Vergütung null Franken ist. Heißt das, die Versicherung zahlt das Mal gar nichts? Und was bedittet 1.300 Franken offen?
- **scribe** (WER 54%): Ich ha e Leistungsabrechnung übercho. Dort steht, dass vam mir Franchise 1.200 va 2.500 Franku usgschöpft sind und Vergütig null Franku isch. Heißt das, d Versicherung zahlt das Mal gar nüt? Und was bedittet 1.300 Franku offu?

### wallis_02_m

- **Reference:** Ich habe eine Leistungsabrechnung bekommen. Dort steht, dass von meiner Franchise 1'200 von 2'500 Franken ausgeschöpft sind und die Vergütung null Franken ist. Heisst das, die Versicherung bezahlt diesmal gar nichts? Und was bedeutet 1'300 Franken offen?
- **scribe+dialect** (WER 27%): Ich habe erst Leistungsabrechnung bekommen. Dort steht, dass von mir Franchise 1200 für 2500 Franken usgschöpft sind und Vergütung null Franken ist. Heißt das, Versicherung zahlt das mal gar nicht? Und was bedeutet 1300 Franken offen?
- **scribe** (WER 35%): Ich habe erst Leistungsabrechnung übercho. Dort steht, dass von mir Franchise 1200 für 2500 Franken usgschöpft sind und Vergütig null Franken ist. Heißt das, Versicherung zahlt das mal gar nicht? Und was bedeutet 1300 Franken offu?

### wallis_03_f

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 18%): Mein Vater muss näschtu Monat für es Woche ins Spital. Müese neben der Franchise und dum Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 55%): Mi Vater mües näschtu Monat für es Wuche ins Spital. Müese näbu der Franchise und dum Selbstbehalt no öppis pro Tag selber zahlu? I ha öppis vo 15 Franku pro Tag ghört.

### wallis_03_m

- **Reference:** Mein Vater muss nächsten Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber bezahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe+dialect** (WER 6%): Mein Vater muss nächste Monat für eine Woche ins Spital. Muss er neben der Franchise und dem Selbstbehalt noch etwas pro Tag selber zahlen? Ich habe etwas von 15 Franken pro Tag gehört.
- **scribe** (WER 42%): Mi Vater müess näschte Monat für as Woche ins Spital. Müess er näbu der Franchise und dem Selbstbehalt no öppis pro Tag selber zahlu? Ich ha öppis vo 15 Franku pro Tag ghört.

### wallis_04_f

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 26%): Ischer's Tochter ist acht Jahr alt, hat es öies Franchise und gilt für Kinder der gleich Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe** (WER 44%): Ischer's Meitschi ist acht Johr alt, het es öies Franchise und gilt für Kinder der gleich Selbstbehalt vo höchstens 700 Franke im Johr wie bei mir?

### wallis_04_m

- **Reference:** Unsere Tochter ist acht Jahre alt. Hat sie auch eine Franchise, und gilt für Kinder der gleiche Selbstbehalt von höchstens 700 Franken im Jahr wie bei mir?
- **scribe+dialect** (WER 26%): Ischas Tochter ist acht Jahr alt. Hat es öues Franchise und gilt für Kinder der gleiche Selbstbehalt für höchstens sibuhundert Franken im Jahr wie bei mir?
- **scribe** (WER 56%): Ischas Meitschi ist acht Johr alt. Hätt es öues Franchise und gilt für Chinder der glich Selbsthalt für höchstens sibuhundert Franko im Johr wie bi mir?

### wallis_05_f

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 12%): Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung des Arbeitgebers? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 12%): Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung des Arbeitgebers? Und muss ich dann auch die Franchise zahlen?

### wallis_05_m

- **Reference:** Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, ungefähr sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise bezahlen?
- **scribe+dialect** (WER 6%): Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?
- **scribe** (WER 6%): Ich habe mir beim Skifahren das Knie verletzt. Ich arbeite Teilzeit, etwa sechs Stunden pro Woche. Zahlt das die Krankenkasse oder die Unfallversicherung vom Arbeitgeber? Und muss ich dann auch die Franchise zahlen?

### wallis_06_f

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 25%): Ich muss zum Zahndoktor. Die Behandlung kostet öppa 900 Franken. Übernimmt die Grundversicherung das oder brüech ich derfür eis Zusatzversicherung?
- **scribe** (WER 50%): Ich müess zum Zahndoktor. D Behandlig kostet öppa 900 Franku. Übernimmt d Grundversicherung das oder brüech ich derfür eis Zusatzversicherung?

### wallis_06_m

- **Reference:** Ich muss zum Zahnarzt, die Behandlung kostet etwa 900 Franken. Übernimmt die Grundversicherung das, oder brauche ich dafür eine Zusatzversicherung?
- **scribe+dialect** (WER 20%): Ich muss zum Zahndoktor. Der Behandler kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder bräuchte ich dafür eine Zusatzversicherung?
- **scribe** (WER 20%): Ich muss zum Zahndoktor. Der Behandler kostet etwa 900 Franken. Übernimmt die Grundversicherung das oder bräuchte ich dafür eine Zusatzversicherung?

### wallis_07_f

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 32%): Ich bin im Hüasarztmodell versichrut. Terf ich direkt zum Hüttarzt gehen und muss ich zuerst zum Hüasarzt? Und was passiert, wenn ich ohne Überwiisung gehen?
- **scribe** (WER 44%): Ich bin im Hüasarztmodell versichrut. Terf ich direkt zum Hüttarzt gah und müess ich zerscht zum Hüasarzt? Und was passiert, wenn ich ohne Überwiisig gah?

### wallis_07_m

- **Reference:** Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen, oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe+dialect** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?
- **scribe** (WER 0%): Ich bin im Hausarztmodell versichert. Darf ich direkt zum Hautarzt gehen oder muss ich zuerst zum Hausarzt? Und was passiert, wenn ich ohne Überweisung gehe?

### wallis_08_f

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 0%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 0%): Ich studiere und verdiene nur etwa 1.500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### wallis_08_m

- **Reference:** Ich studiere und verdiene nur etwa 1'500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen, und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe+dialect** (WER 0%): Ich studiere und verdiene nur etwa 1500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?
- **scribe** (WER 0%): Ich studiere und verdiene nur etwa 1500 Franken im Monat. Kann ich eine Prämienverbilligung bekommen und muss ich die bei der Krankenkasse oder beim Kanton beantragen?

### wallis_09_f

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 7%): Ich wälte meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich eu das melden? Und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 38%): Ich wälte mini Franchise fürs nächste Jahr vo 300 uf 1.500 Franke wechsle. Bis wann mües ich eu das melde? Und kann ich später wieder uf 300 Franke zurück?

### wallis_09_m

- **Reference:** Ich möchte meine Franchise fürs nächste Jahr von 300 auf 1'500 Franken wechseln. Bis wann muss ich Ihnen das melden, und kann ich später wieder auf 300 Franken zurück?
- **scribe+dialect** (WER 7%): Ich wälte meine Franchise fürs nächste Jahr von 300 auf 1.500 Franken wechseln. Bis wann muss ich auf das melden und kann ich später wieder auf 300 Franken zurück?
- **scribe** (WER 48%): Ich wälte mini Franchise fürs nächste Jahr vo 300 uf 1.500 Franke wächsle. Bis wenn mües ich uf das melde und chan ich später wieder uf 300 Franke zrugg?

### wallis_10_f

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 36%): Ich ga drei Woche auf Portugal. Wenn ich dort ich Notfall muss, zahlt die Grundversicherung die Koschtu? Und welche Unterlagen muss ich ufbehalte?
- **scribe** (WER 68%): Ich ga drei Woche uf Portugal. Wenn ich dert i Notfall müess, zahlt d Grundversicherig d Koschtu? Und welli Unterlage müess ich ufbehalte?

### wallis_10_m

- **Reference:** Ich gehe drei Wochen nach Portugal. Wenn ich dort in den Notfall muss, bezahlt dann die Grundversicherung die Kosten, und welche Unterlagen muss ich aufbewahren?
- **scribe+dialect** (WER 36%): Ich geh drei Woche auf Portugal. Wenn ich dort in Notfall muss, zahlt de Grundversicherung de Kosten? Und welche Unterlagen muss ich ufpalto?
- **scribe** (WER 60%): Ich geh drei Woche uf Portugal. Wenn ich dort in Notfall mües, zahlt de Grundversicherig de Koschto? Und welli Unterlage mües ich ufpalto?

