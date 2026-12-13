# Deklarerade GG-datapaneler

En panel är vanlig JSON i en CODE-buffer med `schema: gg.desktop-panel.v1`
och `catalog_id: gg.desktop-components.v1`. Ett deklarerat GG-svar eller en
artefakt kan lämna denna JSON till CODE:s befintliga kodflöde. Öppna **Datapanel**
i CODE för att läsa dokumentet. Detta är en lokal integrationsväg, inte ett
officiellt ChatGPT-/provider-API eller ett påstående om en modellkörning.

`backend/declarative_panel.py`, värdens `panelCommand`, `gg-panel` och
`gg-panel.cmd` använder samma katalog, validator och rena funktionsmotor.
`{"op":"catalog"}` på stdin publicerar katalog-ID, motorversion, faktisk
komponentlista, parameterbeskrivningar, strukturellt JSON Schema och ytterligare
semantiska begränsningar. Inga scheman eller renderare hämtas från nätet.
CLI använder endast en JSON-begäran på UTF-8-stdin; inga argv-operationer finns.
På Windows kan katalogen läsas med:

```powershell
'{"op":"catalog"}' | .\gg-panel.cmd
```

De sju operationerna är `catalog`, `open`, `input`, `extract`,
`apply_candidate`, `update` och `export`. Utom `catalog` bär varje anrop hela
dokumentet; ändringsoperationer kräver den aktuella `expected_revision` som
senaste svar gav. De är rena dataomvandlingar och öppnar inga filer, verktyg,
modeller eller bakgrundsmandat. Alla svar anger `action_authority: NONE`.

FORM stödjer NUMBER, TEXT, BOOLEAN och CHOICE med stabila fält-ID:n. SLIDER
ändrar ett lokalt numeriskt värde. RESULT använder endast `literal`,
`field: component.field` samt ADD/SUB/MUL/DIV/SUM från den versionerade
katalogen. TABLE och MAP använder samma namngivna rader i `source.data`, med
stabila rad-ID:n. Detaljen använder samma rad som översikten. MAP är en tydligt
märkt lokal lat/lon-koordinatvy utan karttjänst eller extern täckningsuppgift.

`source` innehåller deklarerade `id`, `version` och inbäddade testdata.
Panelen visar separat datarevision. Inget godtyckligt QML, JavaScript,
verktygsanrop, URL-laddning eller dynamisk funktion från dokumentet körs.
Okända komponenter blir passiva reservvyer. Felaktiga komponentuppdateringar
isoleras och behåller den befintliga komponentens giltiga parametrar; uttrycksfel
visar lokal felstatus och senaste giltiga numeriska resultat där sådant finns.

Ett strömfragment är ett komplett JSON-objekt med `op: update`, nästa
`sequence` och en `patch` med kompletta komponenter, källa eller titel.
Komponentlistan i en patch gör upsert per ID och tar inte bort andra kort.
Samma sekvens och innehåll är idempotent; olika innehåll med redan använd
sekvens avvisas. Ofullständig JSON behåller den fungerande panelen. Fälturval,
redigeringsutkast och fokus följer samma fält-ID vid oberoende uppdatering och
fältomordning. Ett valt rad-ID behålls även om raden tillfälligt saknas; detaljen
visar då uttryckligen att den saknas i aktuell datarevision.

`extract` sparar ett namngivet `raw_value` med deklarerat ursprung separat
från den typvaliderade `state`. `apply_candidate` validerar förslaget innan
det ändrar just det fältet. En korrigerad uppgift ändrar inte övriga val.
Begränsade händelser och fragmentsekvens sparas i dokumentet; de är data,
inte auktoritet.

**Till CODE-buffer** kräver samma buffertext och objekt-ID som lästes och en
skrivbar buffer. Panelen inväntar CODE:s accepterade byte; ett avvisat byte
ändrar inte panelens bastext eller sparbindning. Överföringen följer CODE:s
vanliga sparflöde: scratch kan autosparas; befintliga fil-/Datavalvflöden
använder sina vanliga sparvillkor. Panelens API skriver inga filer.

Den sparade redigerbara JSON-filen innehåller definition, inbäddade testdata,
versioner, validerade fält, radurval, separata extraktionsförslag och senaste
resultat. Återöppna filen i CODE och välj **Läs CODE-buffer**. Ändrat schema,
källa/data eller motor ger inaktuell bindning; tidigare lokala val och resultat
behålls. En uttrycklig export knyter den nya artefakten till aktuellt underlag.
Motorbyte i arbetsytan skapar ingen ny panelkörning eller verktygsbehörighet.

En ändrad deklaration får inte ersätta sparade fält med nya standardvärden.
Om ett sparat värde inte längre passar typ/intervall behålls hela state och
senaste resultat i ett tydligt bevarat, inaktuellt granskningsläge. Beräkningen
är då skrivskyddad; ett formulärfält kan korrigeras och typvalideras uttryckligt.
Export utan sådan korrigering bevarar originalvärden/resultat och den gamla
bindningen, även efter återöppning. Äldre fält/resultat som saknas i aktuell
definition behålls som data. Ett stabilt komponent-ID kan inte byta mellan
stödda komponenttyper via update; använd ett nytt ID för en annan komponent.

Normalgränser: 256 KiB UTF-8, 32 komponenter, totalt 512 datarader,
32 fält/formulär, åtta tabellkolumner, dokumentdjup 24 och 32 768 noder.
Uttryck har egna djup-/arbetsgränser och ändliga tal med absolutvärde högst
10^12. Okänt eller felaktigt indataunderlag behålls inte som körbar kod.
