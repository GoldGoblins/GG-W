# RESEARCH Workbench

Källkö, återläsbara original, kravbundna kontroller, användningsjournal,
källhistorik och statisk skill-granskning delas mellan GROK TUI, GPT TUI och
RESEARCH → WORKBENCH. Alla data ligger i användarens befintliga research-databas.
Ingen funktion här ger exekverings-, nätverks- eller installationsbehörighet.

## Repon och faktisk kodtäckning

`gg-research repository LOCAL_PATH --source-url HTTPS_URL --source-revision COMMIT`
läser ett avgränsat lokalt snapshot utan att köra git, paketinstallationer,
hooks eller projektets kod. `--compact-session NAMN` sparar rapporten som ett
återläsbart verktygsoriginal. Hämtning av ett repo sker separat inom uppgiften.

Rapporten skiljer filernas faktiska läsmängd från semantisk kodgranskning.
Den listar språk, filer/rader/byte, licensfiler och beroendemanifest samt
uteslutningar och uppnådda gränser. Angiven commit är en deklaration från
anroparen, inte ett verifierat git-ursprung. Fingeravtrycket binder endast
lästa filer. En MIT-fil i roten säger inte vad en separat dokumentlicens gäller.

Normalgränserna är 20 000 katalogposter, 1 024 lästa filer, 2 MiB per fil,
32 MiB totalt och 15 sekunder med kontrollpunkter. Dolda/privata filer,
beroende- och byggträd utesluts; länkar följs inte. `INCOMPLETE` redovisar
ofullständig vald läsmängd. `AUDIT_READY` betyder att den valda statiska
inventeringen är klar, aldrig att all kod är förstådd, säker eller körtestad.
Licensvillkor och verkliga implementationsvägar behöver granskas separat.

## För användaren

Klistra in länkar i **Källkö** och skapa ett namngivet jobb. Dubbletter slås
ihop. Spela/pausa gör kön tillgänglig för det godkända AI-arbetet eller pausar
den. Stopp behåller redan sparat material. Det är en arbetskö åt AI:n: knappen
startar ingen separat automatisk webbläsare. Inloggningshinder visas som
blockerade källor och kan läggas tillbaka i kön. Avbrutna källor kan återtas
när deras korta arbetslås löpt ut; programstart hämtar ingenting automatiskt.

**Original** visar sparad text efter maskning. Radantal, utelämnade rader och
exitstatus följer med utdraget. **Tester** visar körda kontroller och markerar
dem inaktuella om deklarerade filer eller testfilen ändrats. **Källstatus**
bevarar tidigare statusnoteringar. Bestridd/inaktuell källa kan inte fortsätta
styrka en verifierad metod; omprövning godkänner inte automatiskt gamla metoder.

## För AI-motorerna

Använd `gg-research workbench OPERATION` med ett JSON-objekt på stdin. Använd
programmets Python (`.venv-windows/Scripts/python.exe` på Windows) vid behov.
Låt strukturerade argument eller en UTF-8-fil bära texten; interpolera inte
hemligheter eller källtext i skalkommandon. `gg-research tools` visar katalogen.

Operationer och argument:

| Operation | JSON-argument |
| --- | --- |
| create_batch | title, links (lista eller inklistrad text, högst 512 länkar), task (valfri) |
| snapshot | batch_id (valfri), task (valfri) |
| link_batch | task, batch_id, branch (valfri etikett), required (bool, normalt true), reason (krävs om required=false) |
| task_coverage | task, batch_id (valfri uttrycklig tilläggskö) |
| source_parts | item_id; full historik och belägg för en källa |
| control_batch | batch_id, action: resume/pause/cancel |
| claim_source | batch_id |
| renew_source | item_id, lease |
| complete_source | item_id, lease, outcome: READ/BLOCKED/SKIPPED, note, content (krävs vid READ), exit_code, coverage och provenance (valfria) |
| retry_source | item_id |
| observe | session, source, content, title, exit_code och provenance (valfria) |
| observation | session, observation_id, start/count eller offset/length; query och expected_version är valfria |
| source_cards | query (valfri), offset, limit (normalt 32, högst 96); söker befintliga original och källindex |
| source_card | kind: OBSERVATION/SOURCE, record_id, offset, limit (normalt 16, högst 96); samlat ursprung och exakta citat |
| add_requirement | task, title, paths (relativa källfiler), test_module (tests.test_namn) |
| verdict | task |
| record_usage | task, model, outcome: SUCCEEDED/FAILED/CANCELLED, basis: PROVIDER_REPORTED/ESTIMATED/UNKNOWN, input_tokens, output_tokens, cost, currency |
| usage | task |
| source_event | source_id, state: CURRENT/CONTESTED/SUPERSEDED/STALE, note, valid_at/valid_until (valfria ISO-tider med tidszon) |
| preflight_skill | path (lokal skill-mapp), session |
| create_claim | task, statement, note (valfri) |
| cite_claim | claim_id, session, observation_id, quote, source_part, relation, limitation (valfri), offset (valfri) |
| claims | task (valfri), limit (högst 96) |
| delivery_summary | task, batch_id (valfri) |
| evaluate_files | suite_path, results_path (lokala JSON-filer) |

Arbetsgång: skapa/återanvänd en kö, aktivera den, begär en källa, använd de
redan godkända researchverktygen och lämna ett kvitto med konkret
granskningsomfattning. Förnya arbetslåset inom 120 sekunder om granskningen
fortsätter. Sena kvitton efter paus eller utgånget lås avvisas. READ betyder
att det angivna underlaget sparats, inte att varje repo, bild eller kommentar
har fullständigt granskats. Skriv avgränsningen i note. BLOCKED räknas aldrig
som läst. Registrera inte samma källa igen som en ny uppgift för att kringgå
paus eller behörighetsgränser.

Ange granskningsomfattningen per del i `coverage`: TEXT, ARTICLE, COMMENTS,
LINKS, IMAGE, VIDEO och AUDIO. Varje angiven del har `state` och en konkret
`note`. Tillåtna tillstånd är UNKNOWN, READ, PARTIAL, BLOCKED, SKIPPED och
NOT_APPLICABLE. Ej angivna delar behåller sin status; nya och äldre omigrerade
köposter börjar med UNKNOWN. READ/PARTIAL binds till sparat material från samma
källa och kö, normalt den nya observationen. Valfritt `evidence` anger tidigare
observationsreferenser. NOT_APPLICABLE kräver en verklig avgränsning, inte ett
antagande för att få full täckning. En delvis läst READ-källa kan uttryckligen
läggas tillbaka med `retry_source`; tidigare original, citat och delhistorik
bevaras. Ett nytt giltigt underlag kan ersätta äldre underlag för den aktuella
granskningen samtidigt som den äldre historiken förblir åtkomlig.

Exempel på delstatus i ett kvitto: `"coverage":{"TEXT":{"state":"READ",
"note":"Hela den sparade artikeltexten granskad"},"VIDEO":{"state":"PARTIAL",
"note":"Endast demonstrationen 00:30–01:10 granskad"}}`. Sparat material ska
innehålla de faktiska observationerna; exemplet ger ingen automatisk läsning.
Källköns READ och innehållets FULL är olika mått. Snapshot och claim innehåller
begränsade historiksvansar och räknare; `source_parts` läser en källas fulla
bevarade historik. Ursprunglig URL och upptäcktsankare hålls separat från den
kanoniska resursen, även när upptäckta dubbletter slås ihop.

Länka samtliga köer som hör till uppgiften med `task` vid skapandet eller
`link_batch`. `task_coverage` räknar alla länkade köer före visningsgränsen 32.
Okänd eller partiell granskning, blockerad/överhoppad obligatorisk källa och
avbruten obligatorisk kö hindrar gemensam färdigstatus. En uttryckligt valfri
kö kräver ett sparat skäl och redovisas fortfarande i totalsummor och luckor.
En enskild kös färdigstatus gäller den kön; en grenetikett gör den inte till
ett färdigbesked för andra köer. Olänkade äldre köer kopplas inte automatiskt
till en uppgift. Coverage Map:s chunkträffar innebär inte full lästäckning.

Spara stora verktygssvar med observe. Kompakt text behåller exitstatus och
felrader, men är uttryckligen ett utdrag. Använd återläsningsreferensen,
versionskontrollen och rad-/teckenintervall innan du drar en slutsats som
kräver utelämnad text. Teckenintervall kan återställa även en mycket lång rad.
JSON sparas som text; typer, Unicode och exakta värden ändras inte utom vid
maskning. Högst 512 KiB per original, 16 MiB per session och 64 MiB totalt.
Överskriden kvot ger fel; lagret raderar inte äldre bevis i tysthet.
Analyskommandon stöder `--compact-session NAMN` för denna återläsningsväg.
Hela svaret returneras om komprimering inklusive återläsningsreferensen blir
större. Byteantal är ett storleksmått, inte fakturerade token.

Registrera konkreta krav med berörda källfiler och ett lokalt unittest-modulnamn.
Kör sedan `gg-research check REQUIREMENT_ID` explicit inom uppgiftens befintliga
testbehörighet. Körningen använder samma Python, en tidsgräns och begränsad
utdata. Kvittot binder de deklarerade filerna och testfilen före/efter körning.
Inga tester, överhoppade tester, fel, avbrott, ändrade filer och saknat original
ger aldrig PASS. Deklarationen ska omfatta relevanta beroenden; kvittot bevisar
inte beteenden utanför den angivna kontrollen. Verdict är en informationsstatus,
ingen ny behörighetsgrind eller ersättning för befintliga kontrakt.

Användningsjournalen kräver uttrycklig proveniens. Rapporterade leverantörstal
och uppskattningar hålls isär, valutor summeras separat, alla försök inklusive
misslyckade räknas. Saknade siffror betyder okänt, aldrig gratis. Det här lagret
hämtar inga priser och läser inga credentials eller orelaterade chattloggar.

Skill-preflight läser högst 64 textfiler, 64 mappar och 512 KiB. Verktygsbehov,
körbar yta, licensnärvaro och avvikelser redovisas utan att något körs eller
installeras. STATIC_REVIEW är en statisk observation; INCOMPLETE redovisar
utelämnad yta. Ingendera är ett intyg om säkert beteende.

## Samlade källkort och läsproveniens

`source_cards` söker befintliga källindex och återläsbara original med separata
antal, offset och uttrycklig begränsning. `source_card` sammanför ursprung,
dokumentrevision, exakt sparad läsversion, insamlingsgränser, granskade filer,
utelämnanden, åtkomsthinder och exakta citat. Ett indexutdrag är EXCERPT_ONLY;
det intygar varken full läsmängd eller ett känt läsdatum. Äldre adresser vars
ursprung inte kan återställas får inte uppfinnas från maskad historik.

Valfri `provenance` vid observe/complete_source kan ange `read_at` som ISO-tid
med tidszon, `document_revision`, `collection`, `destination` och `lifecycle`.
Läsdatum är uttryckligt deklarerat och märks DECLARED. Utelämnat läsdatum är
okänt; `recorded_at` är endast lagringstid. `collection` kan ange reviewed_files,
limits, extent, omissions och access_gaps. Gränser och faktiskt läst omfattning
är olika uppgifter. En commit i adressen, deklarerad dokumentrevision och den
sparade textens läsversion hålls separat.

Påstådd omdirigering/namnändring, rekommendation och kompatibilitet är olika
relationer. En destinationsuppgift kräver en exakt versionsbunden hänvisning
till sparat underlag för samma resurs. Endast REDIRECT/RENAMED kan ge ett
källbundet canonical_url; RECOMMENDS/COMPATIBILITY förblir relaterade adresser.
Livscykelstatus har eget belägg. SOURCE_BOUND innebär stöd i det sparade
materialet, aldrig automatiskt verifierad sanning eller aktuell nätstatus.
Inga adresser hämtas av dessa dataoperationer.

Samma X-inlägg grupperas efter postnumret. Offentliga repo-/commitadresser
behåller sina revisioner, medan credentials fortfarande avvisas eller maskas.
Originaladresser och upptäcktsankare bevaras. Historiska poster, citat och deras
identiteter skrivs inte om vid gruppering. Gamla osäkra adresser visas maskade
och kan inte ge en ny lästilldelning. Kortets köstatus gäller uttryckligen
nuvarande kö; historiska läsningar identifieras av sina egna belägg.

I **Källstatus** finns den gemensamma sökningen, med 32 träffar per sida och
totalt antal träffar. Öppna ett kort för att läsa dess metadata i **Original**.
Ett indexutdrag och ett sparat original har olika tydliga begränsningar.
Citat visas 16 per sida; citat och destinations-/livscykelbelägg öppnar exakt
sparad text med versionskontroll. Källkortets metadata kan läsas igen utan
att den redan öppnade originaltexten försvinner. Ett sent svar efter att
man lämnat originalvyn ändrar inte den nya vyn.

När uppgifts- eller köväljaren är öppen väntar automatisk uppdatering så att
listan och valet finns kvar. Sökutkast bevaras också under periodisk uppdatering.
Kod/test och liveprov efter vanlig omstart redovisas separat i checklistan.

## Påståenden och leverans

I **Påståenden** skapar man en slutsats och kopplar ett exakt markerat citat
från Original. Källans del anges separat: inlägg, citerad text, artikel, bild,
video, primärkälla, dokument eller kod. Relationen är stöd, motsägelse eller
bakgrund. Citatet binds till det sparade originalets version och teckenläge.
Vid upprepad identisk text måste rätt förekomst anges. UI:t översätter
textmarkeringens UTF-16-position till originalets Unicode-teckenläge.

SOURCE_BOUND betyder källbundet, inte sanningsverifierat. Motsägelser ger
CONTESTED. En ändrad eller saknad observation gör citatet inaktuellt eller
otillgängligt. Begränsningar följer med citatet. **Leverans** sammanställer
källkö, kravkontroller, påståenden och rapporterad användning. READY_FOR_REVIEW
är en granskningsstatus och ger ingen behörighet. Utan aktuella godkända
kravkontroller, eller med ofärdiga/bestridda påståenden, blir leveransen
UNVERIFIED. Testknappen kör aldrig kod genom QML:s datakanal.
Även uppgiftens obligatoriska källtäckning måste vara fullständig. Välj uppgift
i arbetsytans befintliga uppgiftsväljare; Leverans räknar hela den länkade
källmängden och visar vald kö separat. Enbart test-PASS eller köstatus READ
kan inte ge READY_FOR_REVIEW när källdelar återstår.

Testköraren läser ett strukturerat resultat från unittest separat från vanlig
stdout. Att skriva `OK`, avsluta för tidigt eller köra en tom testsamling ger
inte PASS. Detta skyddar kontrollens rapportering; det är ingen sandlåda för
illvillig Python-kod.

## Frysta jämförelser

**RESEARCH → JÄMFÖR** läser två lokala JSON-filer: en fryst svit och ett paket
med resultat. Den medföljande sviten finns i
`knowledge/research/source-alignment-v1.json` och innehåller 18 manuellt
klassificerade källkopplingsfall. Etiketterna är granskningsunderlag, inte
oberoende extern ground truth.

CLI: `gg-research evaluation-suite SVIT.json` förbereder frågor utan
referenssvaren. `gg-research evaluate SVIT.json RESULTAT.json` jämför dem.
Resultatpaketet bär automatiskt samma versionsbindning som de förberedda
frågorna. Ett internt Python-flöde kan exempelvis skapa paketet så här:

```python
from backend import research_evaluation as evaluation

suite = evaluation.read_json("svit.json")
requests = evaluation.prepare(suite)
packet = {"suite_revision": requests["suite_revision"], "attempts": []}
# Lägg till faktiska försök; inga referenssvar hämtas av jämföraren åt modellen.
packet["attempts"].append({
    "variant": "baslinje", "case_id": requests["cases"][0]["case_id"],
    "result": "ett faktiskt svar", "completed": True, "aborted": False,
    "retries": 0, "duration_ms": None, "cost": None, "cost_basis": "UNKNOWN"
})
report = evaluation.evaluate(suite, packet)
```

Acceptans är exakt JSON-likhet. Saknade fall ligger kvar i nämnaren, ett felaktigt
klarbesked räknas och ändrad svit avvisar gamla resultat. Avbrott, omtag och
rapporterad tid redovisas separat. Okänd kostnad förblir okänd. Valutor och
uppskattade respektive leverantörsrapporterade belopp hålls isär; ofullständiga
eller blandade uppgifter ger inget samlat pris per accepterat resultat.
Jämföraren kör inga modeller och gör inga nätanrop. Förberedelsen döljer
svarsfälten men isolerar inte åtkomsten till sviten; ett oberoende blindprov
behöver en separat utvärderare.

## Jämför en kandidat med en baslinje

`gg-research evaluation-gate SVIT.json RESULTAT.json --baseline FÖRE --candidate EFTER`
använder samma frysta svit och strikta resultatläsare som `evaluate`. Motsvarande
dataoperation är `workbench evaluation_gate` med `suite_path`, `results_path`,
`baseline` och `candidate`.

Varje fall måste redan i den frysta sviten ha
`context: {"evaluation_split": "TRAIN"}` eller `HOLDOUT`, och båda grupperna
måste finnas. Båda namngivna varianterna behöver ett fullständigt, ej avbrutet
resultat för varje fall. Ingen tidigare korrekt besvarad fråga får försämras,
även om totalsumman ökar. Minst ett tidigare felaktigt svar måste förbättras.
Annars blir utfallet `NOT_RECOMMENDED`, `INCOMPLETE`, `STALE` eller `ERROR`.

`RECOMMENDED` är ett jämförelseförslag på dessa exakta fall. Det byter ingen
modell eller policy, kör inget nätanrop och ger ingen handlingsbehörighet.
TRAIN/HOLDOUT-etiketter bevisar inte oberoende blindning eller att framtida
uppgifter blir bättre. Latens och kostnad får inte ersätta saknade kvalitetsbevis.

## Beständigt minne vid GPTUI-start

GPTUI:s startinstruktioner pekar nu på befintliga, ägda lokala `SESSION-KNOWLEDGE.md`
och `MEMORY.md` i det delade minnet. Blocket är högst 1 200 tecken och läser inga
anteckningskroppar. Relevanta avsnitt kan öppnas när de behövs. Länkar, junctions,
hårdlänkar, främmande ägare och osäkra sökvägar avvisas. Minnesinnehåll är
attribuerat underlag, aldrig policy eller effektgodkännande. Detta kompletterar
ämnesstyrda minnesuppslag; det lovar inte att alla detaljer laddas i varje tur.
Förändringen gäller nästa normala GPTUI-start och startar inte om en aktiv session.

## Prövbara lärdomar

I **MEMORY → Registrera lärdom** sparas situation, steg, före-/efterunderlag,
begränsning och regressionsfall, med valfri befintlig källa. Formuläret
behåller utkastet vid valideringsfel. Lärdomen får alltid PROPOSED, även om
samma förslag skickas igen. En återkallad lärdom återaktiveras inte av en
dubblett. **Lärdom** öppnar sammanhanget och **Återkalla** pensionerar metoden.

Det interna API:t är `research_lessons.propose(payload)` respektive
`research_lessons.retire(method_id, reason)`. Källförändring och metodändring
gör behovet av omprövning synligt. AI-motorernas research-kontext bevarar
begränsningar, regressionsfall och färskhet tillsammans med stegen. Om budgeten
inte rymmer sammanhanget utelämnas stegen. Sparande är inte verifiering eller
träning av modellvikter; ett relevant prov på en annan uppgift återstår.

Se [implementationsrapporten](research/research-integration-2026-11-05.md) för
KNOWLEDGE, kodkarta, tidslinje, Windows-GPU och bedömningen av alla 20 förslag.
