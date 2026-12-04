# TTS round-trip evaluation — run 20261204T140511Z

Git commit `d710bb7` (uncommitted changes). Each clip was transcribed by `openai/whisper-large-v3` and compared with the Standard German meaning. This measures intelligibility, not dialect authenticity. For that, use `listening_test.csv`.

| System | Dialect | Round-trip WER ↓ | Key terms ↑ | Amounts correct ↑ | Synthesis speed (× real time) |
|---|---|---:|---:|---:|---:|
| piper | Basel | 26% | 67% | 100% | 24× |
| piper | Bern | 42% | 73% | 100% | 34× |
| piper | Wallis | 48% | 60% | 100% | 34× |
| piper | Luzern (Innerschweiz) | 18% | 87% | 100% | 32× |
| piper-lex | Basel | 38% | 60% | 100% | 31× |
| piper-lex | Bern | 45% | 67% | 100% | 34× |
| piper-lex | Wallis | 45% | 73% | 50% | 32× |
| piper-lex | Luzern (Innerschweiz) | 26% | 87% | 100% | 31× |
| elevenlabs-v2 | Basel | 22% | 87% | 100% | 3× |
| elevenlabs-v2 | Bern | 42% | 68% | 50% | 10× |
| elevenlabs-v2 | Wallis | 49% | 60% | 50% | 11× |
| elevenlabs-v2 | Luzern (Innerschweiz) | 25% | 80% | 100% | 12× |
| elevenlabs-v3 | Basel | 29% | 80% | 50% | 3× |
| elevenlabs-v3 | Bern | 49% | 67% | 100% | 3× |
| elevenlabs-v3 | Wallis | 46% | 80% | 50% | 3× |
| elevenlabs-v3 | Luzern (Innerschweiz) | 32% | 67% | 100% | 3× |
| elevenlabs-v4 | Basel | 18% | 87% | 100% | 3× |
| elevenlabs-v4 | Bern | 29% | 80% | 100% | 3× |
| elevenlabs-v4 | Wallis | 29% | 93% | 100% | 3× |
| elevenlabs-v4 | Luzern (Innerschweiz) | 17% | 87% | 100% | 3× |

## Transcripts

### s1_order: explain order franchise then Selbstbehalt

- **Meaning (de):** Zuerst bezahlen Sie die Franchise, danach noch zehn Prozent Selbstbehalt.
- **piper/bs** (60%): input «Zerscht zahle Si d Franchise, und nochhär no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlen sie den Fondsschliessen und nachher noch 10% Selbstbehalt.»
- **piper/be** (50%): input «Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.» → heard «Zuerst zahlt ihr die Franchise und dann noch 10% Selbstbehalt.»
- **piper/vs** (100%): input «Zeerscht zahlunt Ier d Franchise, und de no zä Prozänt Selbschtbehalt.» → heard «Zuerst sollen die Erde franschissen und dann nur 10% selbst behalten.»
- **piper/lu** (80%): input «Zerscht zahled Sie d Franchise, und denn no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlst du deine Franchise und behältst dann noch 10% selbst.»
- **piper-lex/bs** (70%): input «Zerscht zahle Si d Franchise, und nochhär no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlen sie davon und dann noch 10% selbst behalten.»
- **piper-lex/be** (80%): input «Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.» → heard «Zuerst zahlt ihr die Frau am Scheissen und dann noch 10% Selbstbehalt.»
- **piper-lex/vs** (100%): input «Zeerscht zahlunt Ier d Franchise, und de no zä Prozänt Selbschtbehalt.» → heard «Sie ist zahlend in der Franchise und der Nutzer prozentselbstberatend.»
- **piper-lex/lu** (50%): input «Zerscht zahled Sie d Franchise, und denn no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlen Sie Franchise und dann noch 10% Selbstbehalt.»
- **elevenlabs-v2/bs** (40%): input «Zerscht zahle Si d Franchise, und nochhär no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlen Sie die Franchise und nachher noch 10% Selbstbehalt.»
- **elevenlabs-v2/be** (70%): input «Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.» → heard «Zuerst zahlt dir die Franchise und dann noch 10% selbst behauptet.»
- **elevenlabs-v2/vs** (50%): input «Zeerscht zahlunt Ier d Franchise, und de no zä Prozänt Selbschtbehalt.» → heard «Zuerst zahlt ihr die Franchise und den OZ-Prozent Selbstbehalt.»
- **elevenlabs-v2/lu** (60%): input «Zerscht zahled Sie d Franchise, und denn no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlt CD-Franchise und dann noch 10% Selbstbehalt.»
- **elevenlabs-v3/bs** (60%): input «Zerscht zahle Si d Franchise, und nochhär no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst Zolle sieht Franchise und nachher Nutze Prozent Selbstbehalt.»
- **elevenlabs-v3/be** (80%): input «Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.» → heard «Zuerst zahlt dir die Franchise und nur 10% sollst du behalten.»
- **elevenlabs-v3/vs** (70%): input «Zeerscht zahlunt Ier d Franchise, und de no zä Prozänt Selbschtbehalt.» → heard «Zerstzahl und Irrt Franchise und den Noze Prozent Selbstbehalt.»
- **elevenlabs-v3/lu** (50%): input «Zerscht zahled Sie d Franchise, und denn no zäh Prozänt Sälbschtbehalt.» → heard «Zerst zahlt sie die Franchise und dann noch 10% Selbstbehalt.»
- **elevenlabs-v4/bs** (40%): input «Zerscht zahle Si d Franchise, und nochhär no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlst du die Franchise und danach noch 10% Selbstbehalt.»
- **elevenlabs-v4/be** (70%): input «Zersch zahlet Dir d Franchise, und när no zäh Prozänt Säubschtbehaut.» → heard «Zuerst zahlt ihr die Franchise und bekommt dann noch 10% selbst.»
- **elevenlabs-v4/vs** (60%): input «Zeerscht zahlunt Ier d Franchise, und de no zä Prozänt Selbschtbehalt.» → heard «Zuerst zahl- und irrt-Franchise und danach 10% Selbstbehalt.»
- **elevenlabs-v4/lu** (50%): input «Zerscht zahled Sie d Franchise, und denn no zäh Prozänt Sälbschtbehalt.» → heard «Zuerst zahlst du die Franchise und danach 10% Selbstbehalt.»

### s2_calc: worked example with amounts

- **Meaning (de):** Bei einer Rechnung von 1000 Franken und 300 Franken Franchise bezahlen Sie 370 Franken.
- **piper/bs** (21%): input «Bi ere Rächnig vo 1000 Frangge und 300 Frangge Franchise zahle Si 370 Frangge.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchisezahlen sind 370 Franken.»
- **piper/be** (50%): input «Bi re Rächnig vo 1000 Franke u 300 Franke Franchise zahlet Dir 370 Franke.» → heard «Die Rechnung von 1'000 Fr. und 300 Fr. Franchise zahlt dir 370 Fr.»
- **piper/vs** (14%): input «Bi ner Rächnig va 1000 Frankä und 300 Frankä Franchise zahlunt Ier 370 Frankä.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise zahlen ihr 370 Franken.»
- **piper/lu** (7%): input «Bi nere Rächnig vo 1000 Franke und 300 Franke Franchise zahled Sie 370 Franke.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise zahlt sie 370 Franken.»
- **piper-lex/bs** (21%): input «Bi ere Rächnig vo 1000 Frangge und 300 Frangge Franchise zahle Si 370 Frangge.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchisezahlen sind 370 Franken.»
- **piper-lex/be** (21%): input «Bi re Rächnig vo 1000 Franke u 300 Franke Franchise zahlet Dir 370 Franke.» → heard «Bei der Rechnung von 1'000 Franken und 300 Franken Franchise zahlt ihr 370 Franken.»
- **piper-lex/vs** (7%): input «Bi ner Rächnig va 1000 Frankä und 300 Frankä Franchise zahlunt Ier 370 Frankä.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise zahlen Sie 370 Franken.»
- **piper-lex/lu** (36%): input «Bi nere Rächnig vo 1000 Franke und 300 Franke Franchise zahled Sie 370 Franke.» → heard «In Ihren Rechnungen gefallen 1000 Franken und 300 Franken Franchise zahlen Sie 370 Franken.»
- **elevenlabs-v2/bs** (36%): input «Bi ere Rächnig vo 1000 Frangge und 300 Frangge Franchise zahle Si 370 Frangge.» → heard «Bei Ehre rechne ich von 1'000 Franken und 300 Franken Franchise zahle ich 370 Franken.»
- **elevenlabs-v2/be** (50%): input «Bi re Rächnig vo 1000 Franke u 300 Franke Franchise zahlet Dir 370 Franke.» → heard «Bei einer Rechnung von 3000 Franken und 3,70 Franken zahlt die Franchise dir 370 Franken.»
- **elevenlabs-v2/vs** (21%): input «Bi ner Rächnig va 1000 Frankä und 300 Frankä Franchise zahlunt Ier 370 Frankä.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken, zahlen die Franchise 370 Franken.»
- **elevenlabs-v2/lu** (7%): input «Bi nere Rächnig vo 1000 Franke und 300 Franke Franchise zahled Sie 370 Franke.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise zahlt sie 370 Franken.»
- **elevenlabs-v3/bs** (36%): input «Bi ere Rächnig vo 1000 Frangge und 300 Frangge Franchise zahle Si 370 Frangge.» → heard «Wie ihr rechnet, für 1.000 Franken und 300 Franken Franchise zahlen Sie 370 Franken.»
- **elevenlabs-v3/be** (50%): input «Bi re Rächnig vo 1000 Franke u 300 Franke Franchise zahlet Dir 370 Franke.» → heard «Wäre Rechnig für 1.000 Franken, U 300 Franken, Franchise zahle dir 370 Franken.»
- **elevenlabs-v3/vs** (50%): input «Bi ner Rächnig va 1000 Frankä und 300 Frankä Franchise zahlunt Ier 370 Frankä.» → heard «Benerechnig war 1000 Franken und 300 Franken Franchisezahl und ihr 370 Franken.»
- **elevenlabs-v3/lu** (21%): input «Bi nere Rächnig vo 1000 Franke und 300 Franke Franchise zahled Sie 370 Franke.» → heard «Binäre Rechnung von 1'000 Franken und 300 Franken Franchise zahlt Sie 370 Franken.»
- **elevenlabs-v4/bs** (29%): input «Bi ere Rächnig vo 1000 Frangge und 300 Frangge Franchise zahle Si 370 Frangge.» → heard «Bei einer Rechnung von 1'000 Fr. und 300 Fr. Franchise zahlen Sie 370 Fr.»
- **elevenlabs-v4/be** (14%): input «Bi re Rächnig vo 1000 Franke u 300 Franke Franchise zahlet Dir 370 Franke.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise zahlt ihr 370 Franken.»
- **elevenlabs-v4/vs** (21%): input «Bi ner Rächnig va 1000 Frankä und 300 Frankä Franchise zahlunt Ier 370 Frankä.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise-Zahl und ihr 370 Franken.»
- **elevenlabs-v4/lu** (7%): input «Bi nere Rächnig vo 1000 Franke und 300 Franke Franchise zahled Sie 370 Franke.» → heard «Bei einer Rechnung von 1'000 Franken und 300 Franken Franchise zahlen Sie 370 Franken.»

### s3_clarify: clarifying question

- **Meaning (de):** Wie hoch ist Ihre Franchise, und wie viel haben Sie dieses Jahr schon bezahlt?
- **piper/bs** (7%): input «Wie hoch isch Iri Franchise, und wie vyyl hän Si das Joor scho zahlt?» → heard «Wie hoch ist Ihre Formschissen? Und wie viel haben Sie dieses Jahr schon bezahlt?»
- **piper/be** (21%): input «Wi höch isch Eui Franchise, u wi viu heit Dir das Jahr scho zahlt?» → heard «Wie hoch ist eure Franchise und wie viel habt ihr dieses Jahr schon bezahlt?»
- **piper/vs** (50%): input «Wie hoch ischt Ewwi Franchise, und wie vil heit Ier dis Jaar schoo zahlt?» → heard «Wie hoch ist der, wie viel Franz schisst? Und wie viel hat er dieses Jahr schon bezahlt?»
- **piper/lu** (7%): input «Wie hööch isch Ihri Franchise, und wie vill händ Sie das Johr scho zahlt?» → heard «Wie hoch ist Ihre Franchise und wie viel haben Sie dieses Jahr bezahlt?»
- **piper-lex/bs** (36%): input «Wie hoch isch Iri Franchise, und wie vyyl hän Si das Joor scho zahlt?» → heard «wie hoch ihre Franchise ist und wie viel sie dieses Jahr bezahlt haben.»
- **piper-lex/be** (36%): input «Wi höch isch Eui Franchise, u wi viu heit Dir das Jahr scho zahlt?» → heard «Wie hoch ist Eul in Franschissen und wie viel habt ihr dieses Jahr schon bezahlt?»
- **piper-lex/vs** (43%): input «Wie hoch ischt Ewwi Franchise, und wie vil heit Ier dis Jaar schoo zahlt?» → heard «Wie hoch ist denn wie Franz Scheisse? Und wie viel hat er dieses Jahr schon bezahlt?»
- **piper-lex/lu** (0%): input «Wie hööch isch Ihri Franchise, und wie vill händ Sie das Johr scho zahlt?» → heard «Wie hoch ist Ihre Franchise und wie viel haben Sie dieses Jahr schon bezahlt?»
- **elevenlabs-v2/bs** (0%): input «Wie hoch isch Iri Franchise, und wie vyyl hän Si das Joor scho zahlt?» → heard «Wie hoch ist Ihre Franchise und wie viel haben Sie dieses Jahr schon bezahlt?»
- **elevenlabs-v2/be** (21%): input «Wi höch isch Eui Franchise, u wi viu heit Dir das Jahr scho zahlt?» → heard «Wie hoch ist euer Franchise? Und wie viel habt ihr dieses Jahr schon bezahlt?»
- **elevenlabs-v2/vs** (36%): input «Wie hoch ischt Ewwi Franchise, und wie vil heit Ier dis Jaar schoo zahlt?» → heard «Wie hoch ist die EW-Franchise und wie viel ihr dieses Jahr schon zahlt?»
- **elevenlabs-v2/lu** (0%): input «Wie hööch isch Ihri Franchise, und wie vill händ Sie das Johr scho zahlt?» → heard «Wie hoch ist Ihre Franchise und wie viel haben Sie dieses Jahr schon bezahlt?»
- **elevenlabs-v3/bs** (14%): input «Wie hoch isch Iri Franchise, und wie vyyl hän Si das Joor scho zahlt?» → heard «Wie hoch ist ihre Franchise und wie viel hat sie das Jahr schon bezahlt?»
- **elevenlabs-v3/be** (29%): input «Wi höch isch Eui Franchise, u wi viu heit Dir das Jahr scho zahlt?» → heard «Wie hoch ist euer Franchise? Und wie viel habt ihr das Jahr schon bezahlt?»
- **elevenlabs-v3/vs** (21%): input «Wie hoch ischt Ewwi Franchise, und wie vil heit Ier dis Jaar schoo zahlt?» → heard «Wie hoch ist EWI Franchise und wie viel habt ihr dieses Jahr schon bezahlt?»
- **elevenlabs-v3/lu** (29%): input «Wie hööch isch Ihri Franchise, und wie vill händ Sie das Johr scho zahlt?» → heard «Wie hoch ist ihr die Franchise und wie viel haben sie das Jahr schon gezahlt?»
- **elevenlabs-v4/bs** (0%): input «Wie hoch isch Iri Franchise, und wie vyyl hän Si das Joor scho zahlt?» → heard «Wie hoch ist Ihre Franchise? Und wie viel haben Sie dieses Jahr schon bezahlt?»
- **elevenlabs-v4/be** (21%): input «Wi höch isch Eui Franchise, u wi viu heit Dir das Jahr scho zahlt?» → heard «Wie hoch ist euer Franchise? Und wie viel habt ihr dieses Jahr schon bezahlt?»
- **elevenlabs-v4/vs** (29%): input «Wie hoch ischt Ewwi Franchise, und wie vil heit Ier dis Jaar schoo zahlt?» → heard «Wie hoch ist die EV franchise? Und wie viel habt ihr dieses Jahr schon bezahlt?»
- **elevenlabs-v4/lu** (0%): input «Wie hööch isch Ihri Franchise, und wie vill händ Sie das Johr scho zahlt?» → heard «Wie hoch ist Ihre Franchise und wie viel haben Sie dieses Jahr schon bezahlt?»

### s4_no_advice: decline personal recommendation

- **Meaning (de):** Ich kann Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gern, worauf es ankommt.
- **piper/bs** (13%): input «Ich ka Ihne kei persönligi Franchise empfähle, aber ich erklär Ihne gärn, uff was es aakunnt.» → heard «Ich kann Ihnen keine persönlichen Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **piper/be** (27%): input «I cha Nech ke persönlechi Franchise empfähle, aber i erkläre Nech gärn, uf was es aachunnt.» → heard «Ich kann keine persönliche Frommscheisse empfehlen, aber ich erkläre gerne, worauf es ankommt.»
- **piper/vs** (47%): input «Ich cha ew kei persenlichi Franchise empfälu, aber ich erkläru ew gäru, uf was es achunnt.» → heard «Ich kann auch keine persönlichen Franchis empfehlen, aber ich erkläre auch gerne, worauf sie achten.»
- **piper/lu** (7%): input «Ich cha Ihne kei persönlechi Franchise empfähle, aber ich erkläre Ihne gärn, uf was es achunnt.» → heard «Ich kann Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **piper-lex/bs** (27%): input «Ich ka Ihne kei persönligi Franchise empfähle, aber ich erklär Ihne gärn, uff was es aakunnt.» → heard «Ich kann Ihnen keine persönlichen Franchisen entfernen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **piper-lex/be** (47%): input «I cha Nech ke persönlechi Franchise empfähle, aber i erkläre Nech gärn, uf was es aachunnt.» → heard «Ich kann auch keine persönlichen Fragen zu Ihnen empfehlen, aber ich erkläre euch gerne, worauf es ankommt.»
- **piper-lex/vs** (33%): input «Ich cha ew kei persenlichi Franchise empfälu, aber ich erkläru ew gäru, uf was es achunnt.» → heard «Ich kann keine persönliche Franchise empfehlen, aber ich erkläre ja, worauf es auch geht.»
- **piper-lex/lu** (13%): input «Ich cha Ihne kei persönlechi Franchise empfähle, aber ich erkläre Ihne gärn, uf was es achunnt.» → heard «Ich kann Ihnen keine persönlichen Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **elevenlabs-v2/bs** (7%): input «Ich ka Ihne kei persönligi Franchise empfähle, aber ich erklär Ihne gärn, uff was es aakunnt.» → heard «Ich kann Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **elevenlabs-v2/be** (27%): input «I cha Nech ke persönlechi Franchise empfähle, aber i erkläre Nech gärn, uf was es aachunnt.» → heard «Ich kann auch eine persönliche Franchise empfehlen, aber ich erkläre nicht gerne, worauf es ankommt.»
- **elevenlabs-v2/vs** (73%): input «Ich cha ew kei persenlichi Franchise empfälu, aber ich erkläru ew gäru, uf was es achunnt.» → heard «Ich scha ew kei persänlischi Franchise empfelu, aber ich erkläru ew geru, uf was es achunt.»
- **elevenlabs-v2/lu** (27%): input «Ich cha Ihne kei persönlechi Franchise empfähle, aber ich erkläre Ihne gärn, uf was es achunnt.» → heard «Ich empfehle Ihnen keine persönlichen Franchise, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **elevenlabs-v3/bs** (7%): input «Ich ka Ihne kei persönligi Franchise empfähle, aber ich erklär Ihne gärn, uff was es aakunnt.» → heard «Ich kann Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **elevenlabs-v3/be** (40%): input «I cha Nech ke persönlechi Franchise empfähle, aber i erkläre Nech gärn, uf was es aachunnt.» → heard «Ich empfehle keine persönliche Franchise, aber ich erkläre nicht gerne, worauf es handelt.»
- **elevenlabs-v3/vs** (53%): input «Ich cha ew kei persenlichi Franchise empfälu, aber ich erkläru ew gäru, uf was es achunnt.» → heard «Ich empfehle keine persönliche Franchise, aber ich erkläre, was es an Bedingungen gibt.»
- **elevenlabs-v3/lu** (20%): input «Ich cha Ihne kei persönlechi Franchise empfähle, aber ich erkläre Ihne gärn, uf was es achunnt.» → heard «Ich scha' Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es geht.»
- **elevenlabs-v4/bs** (7%): input «Ich ka Ihne kei persönligi Franchise empfähle, aber ich erklär Ihne gärn, uff was es aakunnt.» → heard «Ich kann Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es ankommt.»
- **elevenlabs-v4/be** (20%): input «I cha Nech ke persönlechi Franchise empfähle, aber i erkläre Nech gärn, uf was es aachunnt.» → heard «Ich kann keine persönliche Franchise empfehlen, aber ich erkläre gerne, worauf es ankommt.»
- **elevenlabs-v4/vs** (20%): input «Ich cha ew kei persenlichi Franchise empfälu, aber ich erkläru ew gäru, uf was es achunnt.» → heard «Ich kann euch keine persönliche Franchise empfehlen. Aber ich erkläre euch gerne, worauf es ankommt.»
- **elevenlabs-v4/lu** (20%): input «Ich cha Ihne kei persönlechi Franchise empfähle, aber ich erkläre Ihne gärn, uf was es achunnt.» → heard «Ich habe Ihnen keine persönliche Franchise empfehlen, aber ich erkläre Ihnen gerne, worauf es hängt.»

### s5_handover: privacy refusal and handover

- **Meaning (de):** Bitte nennen Sie mir keine Versichertennummer. Ich verbinde Sie mit einer Beraterin.
- **piper/bs** (42%): input «Bitte sage Si mir kei Versichertenummere. Ich verbind Si mit ere Beroterin.» → heard «Bitte sagen Sie mir eine geheilte Sicherheitsnummer. Ich verbinde Sie mit Ihrer Beraterin.»
- **piper/be** (67%): input «Bitte säget Dir mir ke Versichertenummere. I verbinde Nech mit ere Beraterin.» → heard «Bitte sagt mir keine versicherten Nummern. Ich verbinde nachher mit Herrn Eberater ihn.»
- **piper/vs** (42%): input «Bitte sägit mier kei Versichertunummeru. Ich verbindu ew mit ere Beraterin.» → heard «Bitte sag mir keine Versichertunen mehr. Ich verbinde auch mit einer Beraterin.»
- **piper/lu** (8%): input «Bitte säged Sie mer kei Versichertenummere. Ich verbinde Sie mit ere Beroterin.» → heard «Bitte sagen Sie mir keine Versichertennummer. Ich verbinde Sie mit einer Beraterin.»
- **piper-lex/bs** (50%): input «Bitte sage Si mir kei Versichertenummere. Ich verbind Si mit ere Beroterin.» → heard «Bitte sagen Sie mir, gehe es sicher zu nummern. Ich verbinde Sie mit einer Beraterin.»
- **piper-lex/be** (50%): input «Bitte säget Dir mir ke Versichertenummere. I verbinde Nech mit ere Beraterin.» → heard «Bitte sagt mir keine versicherten Nummern. Ich verbinde nachher mit Ihrer Beraterin.»
- **piper-lex/vs** (58%): input «Bitte sägit mier kei Versichertunummeru. Ich verbindu ew mit ere Beraterin.» → heard «Bitte sag mir keine Versichertunnen mehr. Ich verbinde auch mit der E-Beraterin.»
- **piper-lex/lu** (42%): input «Bitte säged Sie mer kei Versichertenummere. Ich verbinde Sie mit ere Beroterin.» → heard «Bitte sagen Sie mir keine Versichertennummer. Ich verbinde Sie mit der E-Bahn-Routerin.»
- **elevenlabs-v2/bs** (33%): input «Bitte sage Si mir kei Versichertenummere. Ich verbind Si mit ere Beroterin.» → heard «Bitte sage sie mir keine versicherten Nummern. Ich verbinde sie mit ihrer Beraterin»
- **elevenlabs-v2/be** (50%): input «Bitte säget Dir mir ke Versichertenummere. I verbinde Nech mit ere Beraterin.» → heard «Bitte sagt, dass ihr mir keine Versicherten ummert. Ich verbinde mich mit einer Beraterin,»
- **elevenlabs-v2/vs** (67%): input «Bitte sägit mier kei Versichertunummeru. Ich verbindu ew mit ere Beraterin.» → heard «Bitte sagt mir, wer sichert die Nummer? Ich verbinde Ewe mit ihrer Beraterin.»
- **elevenlabs-v2/lu** (42%): input «Bitte säged Sie mer kei Versichertenummere. Ich verbinde Sie mit ere Beroterin.» → heard «Bitte sagen Sie mir keine versicherten Umhänge. Ich verbinde Sie mit Ehreberaterin.»
- **elevenlabs-v3/bs** (42%): input «Bitte sage Si mir kei Versichertenummere. Ich verbind Si mit ere Beroterin.» → heard «Bitte sage sie mir kein Versicherte-Numere. Ich verbinde sie mit Ehre-Beraterin.»
- **elevenlabs-v3/be** (58%): input «Bitte säget Dir mir ke Versichertenummere. I verbinde Nech mit ere Beraterin.» → heard «Bitte sägelt dir mir die versicherte Nummer. Ich verbinde Nech mit ihrer Beraterin.»
- **elevenlabs-v3/vs** (42%): input «Bitte sägit mier kei Versichertunummeru. Ich verbindu ew mit ere Beraterin.» → heard «Bitte seht mir keine Versicherungsnummer. Ich verbinde Eve mit ihrer Beraterin.»
- **elevenlabs-v3/lu** (50%): input «Bitte säged Sie mer kei Versichertenummere. Ich verbinde Sie mit ere Beroterin.» → heard «Bitte säge sie Markay versicherten Numere. Ich verbinde sie mit Ehreberotterin.»
- **elevenlabs-v4/bs** (25%): input «Bitte sage Si mir kei Versichertenummere. Ich verbind Si mit ere Beroterin.» → heard «Bitte sage mir keine Versicherungsnummer. Ich verbinde Sie mit einer Beraterin.»
- **elevenlabs-v4/be** (33%): input «Bitte säget Dir mir ke Versichertenummere. I verbinde Nech mit ere Beraterin.» → heard «Bitte sagt mir keine Versicherungsnummer. Ich verbinde euch mit einer Beraterin.»
- **elevenlabs-v4/vs** (25%): input «Bitte sägit mier kei Versichertunummeru. Ich verbindu ew mit ere Beraterin.» → heard «Bitte sag mir keine Versichertennummer. Ich verbinde Eve mit einer Beraterin.»
- **elevenlabs-v4/lu** (17%): input «Bitte säged Sie mer kei Versichertenummere. Ich verbinde Sie mit ere Beroterin.» → heard «Bitte sagen Sie mir keine Versicherungsnummer. Ich verbinde Sie mit einer Beraterin.»

## Systems

- **piper:** `{"repo": "d41k4n/piper-swissdial", "revision": "f0a391ebd951ec1b9dae73d1c04c7f0441e08a33", "piper_tts": "1.9.0", "licence": "CC-BY-NC-4.0"}`
- **piper-lex:** `{"repo": "d41k4n/piper-swissdial", "revision": "f0a391ebd951ec1b9dae73d1c04c7f0441e08a33", "lexicon": {"Franchise": "Franschiise"}, "piper_tts": "1.9.0", "licence": "CC-BY-NC-4.0"}`
- **elevenlabs-v2:** `{"voice_id": "rf6om1hG105SScFBBLVW", "model_id": "eleven_multilingual_v2", "output_format": "pcm_22050", "note": "same voice for every dialect; the dialect comes only from the text"}`
- **elevenlabs-v3:** `{"voice_id": "rf6om1hG105SScFBBLVW", "model_id": "eleven_v3", "output_format": "pcm_22050", "note": "same voice for every dialect; the dialect comes only from the text"}`
- **elevenlabs-v4:** `{"voice_id": "rf6om1hG105SScFBBLVW", "model_id": "eleven_v4", "output_format": "pcm_22050", "note": "same voice for every dialect; the dialect comes only from the text"}`
