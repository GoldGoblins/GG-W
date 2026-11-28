# Research integrerad i GG AI DESKTOP

Researchrunda: 2026-11-05. Implementation och slutkontroll: 2026-11-06
(Europe/Stockholm). Avser lokal implementation efter instruktionen att
implementera det användbara.

## Ursprunglig avsikt

Gå igenom hela länklistan och använd materialet för att förbättra GG AI DESKTOP
och assistenternas arbetssätt. Resultatet ska vara fungerande förbättringar i
systemet, inte bara en lista med externa projekt.

## Fynd och beslut

Researchen omfattade 135 länkrader, 129 unika inlägg, 39 artiklar och 230
README-underlag. Genomgångens källregister, begränsningar och ursprungliga
utvecklingsplan finns i användarens research-output/2026-11-05-x-round.
Ett sparat underlag innebär inte att varje externt repos kod har granskats.

Den mest direkt användbara delen var bättre källkoppling, robustare kontroller,
prövbara lärdomar, sökning och synliga mätningar. Dessa har integrerats i den
befintliga arkitekturen. Nya externa beroenden, modellvikter och tjänstekonton
har inte behövts. Forskningskandidater kräver fortfarande ett konkret jämförande
experiment innan de kan motivera ett nytt standardval.

## Funktioner som har implementerats

| Område | Beteende och praktisk användning |
| --- | --- |
| RESEARCH → WORKBENCH → Påståenden | Exakt citat, originalversion, källdel, stöd/motsägelse/bakgrund och begränsning per påstående. Öppna rätt originalposition direkt. Källbundet betyder inte sanningsverifierat. |
| WORKBENCH → Tester och Leverans | Separat strukturerat unittest-resultat avvisar falskt `OK`, tomma tester och tidiga avbrott. Leveransblad samlar aktuella kontroller, källor, luckor och användning. |
| RESEARCH → JÄMFÖR | Fryst exakt JSON-acceptans; saknade fall, felaktiga klarbesked, avbrott, omtag, rapporterad tid och kostnadsproveniens. Inaktuella resultat rensas. Medföljande svit med 18 källkopplingsfall. |
| Verktygsoriginal | Komprimering bevarar slutet och felstatus. Återläsning använder version och teckenläge; UTF-8-byte är ett storleksmått och kallas inte fakturerade token. |
| RESEARCH → MEMORY | Lärdomsförslag med före-/efterunderlag, begränsningar, regressionsfall och återkallning. AI-kontexten behåller villkoren eller utelämnar stegen om utrymmet är för litet. |
| KNOWLEDGE → Samband | Typade stöd, motsägelser och tolkningar med exakta sidcitat. Ändrad källa gör relationen inaktuell, även när detaljvyn redan är öppen. |
| KNOWLEDGE → Kodkarta | Asynkron karta över valda Python-filer: definitioner, syntaktiska importer och upplösta interna kanter med fil/rad. Källan importeras eller körs aldrig som Python. |
| KNOWLEDGE → Sök | Först alla söktermer; vid noll träffar kan frågeord filtreras bort. Ämnesord och negation bevaras. Valet och använda termer visas i resultatet. Fryst sökbenchmark finns. |
| KNOWLEDGE → Scener | Valfri författad tidslinje driver klickpunkter och indikatorer från samma deterministiska tillstånd. Uppspelning/slider, linjär eller stegvis övergång. Inaktuell källa stoppar det animerade tillståndet. |
| TMOG på Windows | GPU-belastning, dedikerat/delat minne per adapter och per PID från drivrutinsräknare. Tidsbegränsad bakgrundsinsamling. Popup visar källa, ålder och partiella mätningar. Inaktuellt/fel/saknat visas som okänt. |

## Samtliga 20 utvecklingsspår

Numreringen följer researchens ursprungliga utvecklingsplan. "Delvis" anger
exakt den del som levererats; det innebär inte att hela experimentet är klart.

| Nr | Förslag | Utfall |
| --- | --- | --- |
| 1 | Påståenden till exakt källa | Implementerat i WORKBENCH, inklusive motsägelser och inaktualitet. |
| 2 | Pröva verifieringen med avsiktliga fel | Implementerat för unittest-kvitton och fryst jämförelse. Ingen sandlåda för fientlig testkod. |
| 3 | Värde per accepterad uppgift | Jämföringsmotor och vy implementerade. Den medföljande sviten gäller research; en verkligt blandad GG-benchmark och uppmätt modellvinst återstår. |
| 4 | Säkert återläsbara verktygssvar | Förstärkt och negativt testat med Unicode, stora original och avgörande slutrader. |
| 5 | Källbundna KNOWLEDGE-samband | Implementerat med typ, citat, revision och inaktualitet. |
| 6 | Prövbara lärdomar | Implementerat som förslag med sammanhang och återkallning. Överförbarhet måste prövas separat. |
| 7 | Kodkarta | Implementerad Python-AST-karta med import till KNOWLEDGE. Dynamiska beroenden och beteenden kräver annan analys. |
| 8 | Windows-GPU | Implementerad läsande WDDM/CIM-adapter och TMOG-vy. Modellidentitet/KV-cache eller fysisk kapacitet gissas inte. |
| 9 | Gemensamt tillstånd för scen och mätare | Delvis: validerad rastertidslinje och gemensamt tillstånd. Ingen ny redigerbar 3D-export eller validerad fysik. |
| 10 | Kort granskningsblad | Implementerat i Leverans med aktuella krav-, käll- och påståendestatusar. |
| 11 | Typad extern routing | Jämförelsegrunden finns. Jev/Drex aktiveras inte utan visad GG-nytta på frysta fall. |
| 12 | UHP-adapter | Avvaktar konkret integrationsbehov och vald kompatibel version. Befintligt motor-/sessionskontrakt behålls. |
| 13 | Sökbenchmark före nytt index | Implementerad fryst lexikal benchmark och frågeordsförbättring. LEANN är inte installerat; något generellt semantiskt kvalitetslyft är inte uppmätt. |
| 14 | 3D-generering som tillval | StableGen/TRELLIS.2/SkinTokens/3D-Coder kvarstår som kandidater. Hårdvara, licens, kvalitet och export behöver objektprov. |
| 15 | Reproducerbar innehållskedja | Delvis: samma författade tidslinje kan återge samma tillstånd. Ny filmexport, röst och undertextkedja är inte implementerade. |
| 16 | Finansforskning | Befintliga paper-/holdout-gränser behålls. Jämförelsestöd finns generellt; ingen ny Kronos/RD-Agent eller livehandel. |
| 17 | Säkerhetsfynd som triage | Påståenden/motsägelser kan dokumenteras. Ingen ny IoC-skanner eller automatisk incidentåtgärd. |
| 18 | Lokal modellforskning | Mätgrunden förbättrad. Ingen ny inferensmotor, modell eller viktträning. |
| 19 | Fjärrtillstånd och behörighet | Befintliga mål- och uppgiftskontrakt behålls. Ingen ny TwinDesk-fjärrkanal. |
| 20 | Jämförbar bevisverifiering | Forskningsspår bevarat; inga nya mobil-/hårdvarubevis eller protokollpåståenden. |

## KNOWLEDGE för AI-motorerna

`gg-knowledge` använder samma lokala materiallager som skrivbordet:

```text
gg-knowledge code-map backend --import
gg-knowledge relation-add relation.json
gg-knowledge relations --query "ett påstående"
gg-knowledge search "Hur fungerar källstatus?"
gg-knowledge search "källstatus" --literal
gg-knowledge search-benchmark benchmark.json
```

En relationsfil innehåller `claim`, `relation_type` (SUPPORTS, CONTRADICTS
eller INTERPRETATION) och `citations` med `source_id`, `page`, `quote` samt
valfri `revision`. Citatkontrollen styrker textidentitet, inte slutsatsens
sanning. De gamla ordomnämnandekanterna har inte bytt betydelse.

Scenmanifest kan få `timeline` enligt `gg.knowledge-timeline.v1`: varaktighet,
nyckelrutor med numeriskt tillstånd, klickpunktsbindningar, indikatorer och
källcitat. Första och sista nyckelrutan måste täcka hela tidsintervallet.
Endast begränsad linjär/stegvis interpolation tillåts. Ingen eval, körbar kod
eller fysikmotor används. `knowledge_scenes.state_at` och QML använder samma
provtagningsregler; illustrativ animation märks i vyn.

## Verifiering och begränsningar

Körkvitton sparas i användarens implementation-output/x-research-integration.
Tester använder temporära materiallager och syntetiska GPU-/GUI-fixtures;
användarens riktiga material raderas inte. Separata riktiga Qt-flöden täcker
citat och emoji-positioner, jämförelse/inaktualitet, relationer/kodkarta,
lärdomar, tidslinjeparitet samt GPU-popupens färskhetskontroll.

Den utvalda svensk-/engelskspråkiga sökfixturen gav 4/8 träffar med strikt
ordmatchning och 8/8 med frågeordsfallet. Detta är åtta kuraterade fall och
ingen generell sökkvalitetsmätning. En riktig Windows-prob visade att räknarna
går att läsa på utvecklingsdatorn; tester på andra drivrutiner återstår.
Delat processminne kan räknas hos flera processer och summeras därför inte
till fysisk GPU-kapacitet. PID är ett aktuellt processnummer, inte en
beständig processidentitet. Räknarnas betydelse följer
[Microsofts beskrivning](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/).

Jämförelsernas kostnader och tider är inrapporterade värden, inte oberoende
leverantörskvitton. Exakt JSON-acceptans är lämplig för frysta etiketter men
ersätter inte beteendetester av WEB, Blender eller annan exekverande yta.
Förberedda frågor saknar svarsfälten men är inte kryptografiskt blindade.
Inga påståenden om bättre modellvikter, allmän kostnadsbesparing eller
prestandavinst görs av denna implementation.

De nya backendfunktionerna läses vid nästa normala programstart. Den pågående
huvudprocessen har inte tvångsavslutats under arbetet.
