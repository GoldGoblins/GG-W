# Logiklabb · Den trettonde klangen

> **GitHub · Desktop 219** Grundpaketet innehåller den bearbetade avståndsatlasen, växtmodeller och regionala vägar. För detaljerade vattenkartor, väderarkiv, lokala byggnader, marktäcke och interstellärt stoft kan du [hämta och bearbeta valfria datalager](tools/world/SURVEY-CREDITS.md#optional-data-for-desktop-194). Exemplen nedan omfattar även den fullständiga lokala datamängden.

**[Hämta bara Logiklabb.exe för Windows · 8,48 MiB](https://github.com/GoldGoblins/GG-W/releases/download/logiklabb-220/Logiklabb.exe)**. Öppna **Omni** eller skriv `/hjärna` i chatten. Den inbyggda CPU-vyn använder WebView2 och behåller träningen tills du stänger programmet. De fullständiga modellfilerna i GG sparar också framsteg mellan körningar.

**Softspace i patch 219.** Tryck **Starta**. Arbetsloggen visar när Omni använder Qbits tritkodning och när Pbit har läst tillbaka vikterna. I den fristående Windows-vyn ingår modulerna. För GG med en äldre Aquarius-installation hämtar `node packaging/build_colony.mjs --fetch` de sex låsta WebAssembly-modulerna med licenstexter. Kör samma kommando utan `--fetch` för lokal kontroll. Om en modul saknas kan Omni fortsätta med den ordinarie XYZ-beräkningen.

| Skriv i Logiklabb | Vad du ser |
| --- | --- |
| `/softspace` | Aktiva neuroner, antal ord, använda byte, läsningar och återgångar. |
| `/softspace sida 0` | Qwen- och DeepSeek-elevernas gemensamma viktsida. Nästa sida visar Phi-eleven. Från sida 2 visas Omnis lärda vikter i grupper om 32 neuroner. |
| `/softspace adress 3^2048` | Sista möjliga läget i en sida. Gå från en valfri position till tritar i XYZ, lagra i Pbit och läs tillbaka positionsnumret. |
| `/softspace spara @pi 8193` | Eget textregister. Använd `/softspace läs`, `/softspace ångra` eller `/softspace rensa`. Båda posterna delar på 4 094 byte UTF-8. |
| `/softspace platser` | De två senaste stödda scenkommandona från chatten, exempelvis `@sol`, `@universum`, `@kurvan`, `@pi 8193` eller `@e 10`. En knapp skickar kommandot igen. |
| `/qbit paritet 7 1` | Sju kontroller där en utgång i taget utelämnas. Alla återstående kombinationer har samma sannolikhet. Tillsammans har de sju utgångarna udda paritet. |
| `/qbit bell`, `/qbit steg x@0`, `/qbit ångra` | Exakta kretsar med 1–7 positioner. `/qbit hjälp` visar även de särskilda grenregistren. |
| `/musik pi 1`, `/musik e 1`, `/musik omni`, `/musik qbit` | Spela upp till 16 toner från läsbara decimaler, aktiveringar eller kretsens utfallsnummer. Stoppa med `/musik stopp`. |
| `/colony` | Öppna instrumenten. Prova `/liquidlight 2`, `/brot julia`, `/vattenprov 16`, `/pbit`, `/softshell` och `/colony licenser`. |

**Hur vikterna används.** Qbits simulator räknar vid start fram en tabell med två CX-grindar. Talen −1, 0 och +1 får koderna 00, 01 och 11. Antalet skilda bitar är då exakt avståndet mellan två tritar. Processorn kan jämföra 64 tritar med fyra ord och återanvända samma projektion under ett träningssteg. Programmet kör fortfarande med fysiskt RAM och CPU. Hastigheten beror på arbetslasten.

Pbit rymmer här 512 ord à 64 bitar per kub. En kub håller alla tre elevprojektionerna (768 byte), upp till sex sidor lärda vikter (3 072 byte) och högst 192 etiketter, totalt högst 4 032 av 4 096 byte. En sida med 2 048 tritar i 512 byte intar **ett** av 3²⁰⁴⁸ lägen åt gången. Första adressen är 1. Sista adressen är 3²⁰⁴⁸. Viktsidans adress beskriver dess tritar. Etiketter och träningsräknare behövs också för att fortsätta ett träningspass. Fullstora externa modellfiler, atlasdata och den vanliga sparfilen behåller sina egna format. WebAssembly-modulens arbetsminne redovisas separat. Text- och scenregistren är temporära och rensas med **Ny**. Tidigare svar i chatten finns kvar tills du tömmer chatten.

Paritetsprovet följer [den binära konstruktionen på Zenodo](https://zenodo.org/records/25530704). För viktsidor använder GG en egen variant modulo tre. I varje lager byts varje par (a,b) mot (a−b,b) modulo tre. Summan över de markerade tritarna bevaras. Efter elva lager jämför GG summan av alla 2 048 tritar med första triten och återställer hela sidan genom addition i omvänd lagerordning. Kontrollen avser återgång, utan antagande om slumpmässiga modellvikter.

**Källor.** Från [ColonyTech](https://github.com/colonytech) använder GG [Qbit](https://github.com/colonytech/qbit), Pbit, Softshell, LiquidLight och två moduler ur demos. Den tidigare Pbit-versionen för vattnet ligger kvar separat. Softspace är teknisk referens. Övriga granskade arkiv omfattar separata verktyg och plattformar (speedrunpapi, denserender, frac, leanonme, scribed), nät- och protokollprojekt (httpc, pricklypair, minefield, zkqx), organisationsprofilen och glean. De ingår inte i denna körmiljö.

**Lokalt jämförelseprov, patch 219.** Node 24.20.0 på Windows, 6 624 molnpunkter. Tre uppvärmningsserier följdes av elva serier i roterad ordning. Median i millisekunder utan programstart, inläsning, grafik, filskrivning eller ljud. Alla tre vägar gav identiska sparvärden och punktvärden i varje serie.

| Arbete | XYZ | XYZ med Pbit | XYZ med Pbit och Qbits tritkodning |
| --- | ---: | ---: | ---: |
| 1 000 Omni-försök från start | 86,79 | 95,70 | 54,97 |
| 4 000 utvärderingar av vindvärden efter träning | 128,93 | 129,40 | 62,68 |

Kör i PowerShell från projektroten efter installation av modulerna. Tidsprovet har ingen hårdvaruberoende godkändgräns. Funktionstestet jämför varje lager under 1 000 försök, läser tidigare sparformat och kontrollerar kretsar och återgång.

```powershell
$env:GG_TEST_AQUARIUS='1'
$env:GG_BENCH_OMNI='1'
python -B -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_colony_omni_rails_softspace_and_instruments tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_rails_timing
```

**Arbetslogg i patch 218.** Tryck **Starta** och följ **Arbete** ovanför chatten. GG visar det aktuella provet, svaret, facit och varför vikterna ändrades eller behölls. **Visa underlag** ger fler mätvärden. Loggen visar exempel ungefär var tredje sekund, sammanfattar var trettionde sekund under arbete och summerar vid paus. De senaste 64 raderna finns i vyn. **Ny** rensar chatten, loggen och väntande svarsprov.

- **Summera** eller `/sammanfatta` visar förändringen sedan starten, tid per Omni-försök och storleken på tritvikterna med etiketter. Kontrollresultatet gäller 16 återanvända kontrollfall per uppgift. Tiden gäller modellsteget och minnesmåttet gäller dess packade vikter.
- `/områden` visar kontroller och senaste mätningar. I GG visar den också vilka parövningar som har använts. En övning tränar jämförelse av två värden för samma storhet. Scen, rörelse, kust och bildprov redovisar egna mått när de finns.
- `/sök waterAt` söker i programindexet. Under drift får Omni repetera kontrollerbara sifferprov från till exempel `/omni vind 4 -2`. Då används de numeriska värdena med beräknat facit. Fritext blir bara träningsmaterial via `/lär`. GG visar bekräftad sparning av modellfilen. I fristående CPU-läge gäller träningen enbart den öppna sessionen.

**Start i patch 217.** GG läser in kartor och kamera i textminnets arbetstråd när den första bildscenen behöver dem. De två hjälptrådarna för text slipper läsa in dem. I den fristående CPU-vyn öppnas stranden direkt och programmet skapar stjärnfält och planetkarta när du går till respektive vy. Tiden vid ”9/9 klot redo” gäller bygget av textminnet efter **Starta**. Bildtid i GG mäter JavaScript och WebGL-anrop. Tiden mellan två visade bilder kan vara längre.

**Ljuspulser i patch 216.** I molnet följer pulserna riktningen mellan neuroner som är kopplade till varandra. Turkos visar en positiv länk och violett en negativ. Ljusstyrkan beror på aktiviteten i neuronen som skickar signalen. När fokus ändras tonar tidigare spår ut. Banornas form och pulsernas hastighet gör riktningen lättare att läsa. De visar ingen uppmätt överföringstid. Slå av **Arbetsrörelse** för att stoppa pulserna medan träningen fortsätter. **Pausa** stoppar även träningen.

**Spela i GG AI Desktop.** Öppna Game Engine → Logiklabb → 3D relationsmoln, använd Aquarius, skriv `@torget` och öppna bildfönstret. Tryck **G**. Merlin ska vara synlig framför kameran. I **C** väljer du en annan dräkt eller tar tillbaka Merlin. Öppna **L** för att besöka ett djur eller en plats. Prova **@barnen** och **E** för en kort spelbar scen.

Det här är arbetsunderlaget för spelet i [den befintliga motorn](qml/components/engine/RelationCloud.js). Filen läses av människor och utvecklingsverktyg. Själva spelreglerna körs i koden. [Spelbilder från 174](docs/LOGIKLABB-174.md) visar invånare, djur och växtlighet. [Merlin i spelmotorn och Cycles](docs/LOGIKLABB-173.md) visar vad 173 ändrar. [Provet för 172](docs/LOGIKLABB-172.md) visar nattvyn och rymdstyrningen. [Underlaget för 171](docs/LOGIKLABB-171.md) tar upp närbilder och väntetider mellan passen.

## Omni i Hyperspace

### Qwen4 som lokal språkmodell

GG och den fristående Windows-vyn har samma läsare. Den lilla EXE-filen innehåller körkoden och de 40 projicerade grindarna. Hela språkmodellen ligger separat i `.runtime/qwen4-xyz`. Både vikterna och chatten stannar lokalt under körning.

1. Importera en gång från GG:s rot med `python -B -m tools.world.import_qwen4_xyz` i miljön med NumPy. Importen hämtar cirka 114 GB från [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B). Avsätt cirka 140 GB ledigt inklusive arbetsutrymme och reserv. Starta bara en import åt gången. Följ `progress.json` i modellmappen. En tom fil med namnet `STOP` där avbryter vid nästa kontroll. Ta bort stoppfilen och kör samma kommando för att fortsätta.
2. Skriv `/qwen4 öppna` och välj mappen `qwen4-xyz`. Alla 33 filpar måste vara färdiga för att Qwen4 ska ta över fria frågor i Logiklabb. De lokala Omni-kommandona finns kvar. Vid en pågående import visar chatten hur många delar den kunde ansluta. Välj mappen igen efter importen.
3. Skriv `/qwen4 fråga Hej`. Modellen körs i en egen arbetstråd på CPU. Den läser vikterna i delar, väljer åtta experter per lager och visar svaret efter hand, högst 64 nya token per tur. Prompten och tidigare svar i samma session ingår. `/qwen4 stopp` avbryter, kopplar från modellen och tömmer sessionsminnet. Även en ny chatt tömmer det.
4. Prova `/qwen4 spara 999999999900 Stjärnan heter Vega.` följt av `/qwen4 läs 999999999900` och `/qwen4 fråga @999999999900 Vad heter stjärnan?`. Endast den sparade texten upptar utrymme. En läsning från en tom adress ger ett fel. Adresserna är tokenpositioner från 1 till 1 000 000 000 000. Sparade texter får inte överlappa.

**Vad 1T betyder här.** [Merlin Numas Softspace](https://huggingface.co/merlin-numa/qwen4-35b-a3b-softspace-1t) använder en gles adressrymd. I GG återför en explicit adress text till modellens indata. Uppmärksamhetslagren använder en positionsmappning till 4 160 koordinater. De behåller 64 inledande och 2 048 närliggande positioner, samt upp till 32 äldre kvantiserade sidor om 64 positioner. Indexvikterna väljer högst fyra äldre sidor åt gången. Den fysiska kapaciteten beror på ledigt minne. Modellens [ordinarie konfiguration](https://huggingface.co/Qwen/Qwen4-35B-A3B/blob/main/config.json) anger 1 048 576 positioner. Adressrymden ger ingen garanti om svarskvalitet på stora avstånd eller samtidig uppmärksamhet över en biljon token.

**Vad som lagras.** Importen kontrollerar varje källfil och jämför de återlästa BF16-bitarna med originalet. Varje godkänt värde har tio tritar i två byte. Värden utanför kodningen stoppar importen. XYZ ordnar 2 048 värden per sida. Qbit-grindarna bestämmer tritkoderna, Pbit verifierar inbäddningssidan för varje token och läser tillbaka de särskilt sparade texterna. Matrisprodukter görs i programvara. De 35 037 607 040 vanliga språkvikterna och 20 480 458 752 n-gramvärdena behåller sin ursprungliga BF16-storlek. Tre heltalstabeller följer med. Bildmodellen och den spekulativa extragrenen används inte.

Prova med `node tools/world/check_qwen4_xyz.mjs --partial` efter första delen. Utan flaggan kräver provet alla filer och räknar ett helt språksteg. `--verify` kontrollerar även filerna mot importens lokala kontrollsummor. `--chat` kör ett fast svenskt meddelande fram till första svarstoken. Proven använder installerade Aquarius-kärnor.

**Patch 221.** Efter 64 ordinarie träningsrader i ett område börjar Omni sortera repetitionerna med projicerade Qwen4-vikter. Nya observationer och frågor behåller sina egna platser. En sparad modell fortsätter från sin befintliga räknare.

| Skriv i Logiklabb | Vad du ser |
| --- | --- |
| `/qwen4` | Senaste område, valt lager, expertindex, ändrad träningsordning och aktiv Qbit/Pbit-status. |
| `/qwen4 vind 4 -2` | Jämför Omnis svar med en egen uppskattning från alla 40 projicerade lager. Även `/qwen4 vatten 293 101 0` och `/qwen4 gaia 3` fungerar. |
| `/qwen4 prov` | Expertval och lokala röster på de sista 16 frågorna i varje område. Kör `/prov` för hela Omni. |
| `/qwen4 licens` | Källnotis och Apache-licens. |

GG hämtar vid bygge de 40 matriser som väljer experter i [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B). Varje matris har 256 rader med 2 048 BF16-vikter. Bygget summerar 128 kanaler i taget, normaliserar med √128 och väljer tritarna som ger högst cosinuslikhet med den 16-dimensionella projektionen. De 163 840 tritarna tar 80 × 512 byte, alltså 40 KiB packade. Sidornas XYZ-adresser är reversibla. Projektion och kvantisering förlorar information. Vid körning tillkommer bland annat Base64, kod, rösttabeller och WebAssembly.

Varje repetitionsvarv använder ett lager per område. För varje rad väljs de åtta största svaren. GG använder återanvändningströskeln från [Merlin Numas Softspace](https://huggingface.co/merlin-numa/qwen4-35b-a3b-softspace-1t) och kräver minst två andra exempel per röst. Vid sortering utesluts radens egen röst. Fel och låg marginal får förtur. Varje varv innehåller fortfarande samtliga 64 rader exakt en gång. Modellen använder Qbit-koder och en separat Pbit-kub för återläsning, med samma urval i vanlig JavaScript när WebAssembly saknas. Textchatten har kvar sin befintliga språkmodell. Qwen4:s expertnät, CUDA-motorn, specialistarkiven och 1T-kontexten ingår inte i den här beräkningen.

Återskapa vikterna från projektroten med `python -m tools.world.build_qwen4_softspace` med NumPy och internet. Körningen för patch 221 gav 0,871313 i genomsnittlig cosinuslikhet mellan flyttals- och tritsvar på 128 konstruerade indatavektorer per lager. Testa lokalt med `python -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_qwen4_xyz_router_and_replay` med Node och installerade Aquarius-kärnor. På de 96 reserverade exemplen gav expertval med lokala röster 88 rätt. Efter 15 744 vanliga steg gav hela Omni 96 rätt med såväl ursprunglig som ändrad ordning. Resultaten gäller de sex lokala uppgifterna.

**Patch 220.** Skriv när som helst i modellchatten. Samma precisionslager används i GG och den fristående Windows-vyn.

| Skriv | Resultat |
| --- | --- |
| `/prov` | Jämför samma tritnät med och utan precisionslagret på de sista 16 frågorna i varje område. Visar också hur många tritmönster som skiljer sig från de första 64. Egen indata efter kommandot går fortfarande till det vanliga provet. |
| `Är vattnet flytande vid 274 K och 101 kPa?` | Vattenmotorn ger svaret. På nästa rad syns Omnis uppskattning. Utelämnat tryck och salthalt ger 101 kPa respektive 0 g/kg och visas i svaret. |
| `Vilken vindkomponent är störst, 4 öst eller 4,01 nord?` | Jämför komponenterna före avrundningen i tritnätet. |
| `Vad gör waterAt?` | Visar modul, exporter, namngivna importer och möjliga direkta anrop. Indexet är statiskt. Dynamiska anrop kan saknas. |

Efter 64 ordinarie träningsrader per område provas ett numeriskt precisionslager. Varje kandidat ska klara samtliga 16 kontrollrader i området. Vattenmodellen lär sig även fasgränser från Logiklabbs simulator. Efter 88 och 128 återspelade vattenrader prövar den 24 respektive 48 referenstillstånd. Båda använder 384 byte för tabellen. Den tätare varianten måste också sänka medelfelet på 22 kontrollvärden. Vid omladdning återskapas lagret från träningsräknarna och de inbyggda källorna. Paus frigör temporära Qbit-jämförelsedata. De byggs upp igen vid fortsatt körning.

Regressionstest på Windows från projektroten med `.venv-windows\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_precision_replay_audit_and_failed_commit -v`. Efter 1 000 steg gav tritnätet 91/96 och hela läsningen 96/96. Av dessa hade 26 fall nya tritmönster. På 188 734 heltalskombinationer utanför övningskorten och 8 000 valda gränsfall stämde alla fasbesked med simulatorn. Ett efterföljande stickprov gav 19 989/20 000 inom ±0,01 K från en fasgräns. Stickprovet använde flyttal, växelvis kokning och frysning, jämnt fördelade tryck 5–200 kPa och salthalter 0–40 g/kg, med samma slumptalsgenerator som i build_omni_samples.mjs och startvärde 220. Mätningarna gäller sex avgränsade klassificeringsuppgifter och överensstämmelse med Logiklabbs fysik.

Tryck **Starta** i **3D relationsmoln**. Omni använder samma 3D-punkter som den geometriska datorn. Ljusstyrkan hos en neuron följer dess värde i den senaste beräkningen. Indata är turkosa, det dolda lagret är gult, projektionerna är lila, inlärda mönster är mintgröna och svaren är korallröda. Klicka på en ljuspunkt för att se dess adress, värde och länkar. Klicka igen eller på en tom yta för att följa beräkningen. **Relationer** visar eller döljer länkarna.

**Punkter och neuroner.** Standardvyn i GG visar 6 624 punkter i nio klot. De 16 ingångarna och 13 svaren finns i mittklotet. De övriga neuronerna har fasta adresser i de åtta yttre kloten. Nya mönster får egna platser. Ett nät med 287 neuroner har till exempel 10 368 tritvikter. Vikterna fördelas över punkterna i turordning och fortsätter på nästa sida när en sida är full. En punkt kan bära flera vikter. Antalet neuroner visas separat och uppdateras när modellen växer.

Öppna **Omni** i Logiklabbs chatt eller skriv `/hjärna` för en större vy. **Moln** visar de gemensamma koordinaterna. **Lager** visar kopplingarna schematiskt. Välj ett ämne och tryck på **Nästa prov** för att följa en enskild övning. **Följ vyn** återgår till pågående beräkningar. I den fristående CPU-vyn öppnas molnet med **Omni** eller `/hjärna`.

| Inmatning | Resultat |
| --- | --- |
| `/omni` | Antal neuroner, tritvikter, XYZ-data, försök och godkända tillägg per ämne |
| `/omni vatten 293 101 0` | Fas vid 293 K, 101 kPa och 0 g/kg salt. Logiklabbs termodynamik ger jämförelsevärdet. |
| `vind 4 -2` | Vilken vindkomponent som är störst i absolutvärde, med öst och nord i m/s |
| `/omni smhi 3`, `/omni desi 12` | Ett inbyggt träningsprov, 0–63 per ämne |
| `/omni här` | Senaste observationen eller lektionsraden i GG |
| `/omni gaia cell 123`, `/omni desi cell 85` | Jämför cellen med nästa cell i GG:s laddade katalog |
| `/omni bana 2 100` | Jorden under vecka 100 i GG:s efemeridserie. Planet 0–7, vecka 0–4095. |
| `/omni fil waterAt` | Slå upp en exporterad funktion när motsvarande fil har indexerats |
| `//SELFDEV` | 48 extra träningsförsök när modellen körs |

**En gemensam beräkning.** De två trinära projektionerna från Qwen och DeepSeek använder 512 byte. Ytterligare 256 byte beskriver svar från [Phi-4 Minis första MLP-lager](https://huggingface.co/microsoft/Phi-4-mini-instruct). `tools/world/distil_phi.py` tränar den projektionen på 512 riktningar och jämför med 128 andra. Projektionerna är små matematiska approximationer. De innehåller inga kompletta språkmodeller.

Samma 16 ingångar går genom 96 dolda neuroner. De 48 svaren och 16 ingångarna bildar tillsammans underlaget för varje inlärd neuron. Närmaste mönster inom ämnet avgör vilken av 13 svarsklasser som visas. En planetuppgift använder två avstånd och frågar om planeten närmar sig solen. Den ordinarie fysikmotorn räknar fram avstånden. Logiklabbs språkmodell och dess parametrar redovisas separat.

**Träning.** `node tools/world/build_omni_samples.mjs` återskapar 576 exempel från SMHI, vattenmodellen, planetbanor, Gaia DR3, DESI DR1 och räkneövningarna. Per ämne används 64 för träning, 16 för kontroll av nya neuroner och 16 för ett separat regressionstest. Kontroll och test hålls utanför träningskön. Regressionstestet har använts under utveckling.

**Starta** sätter igång Omni i modellhubben. Du kan låta vyn stå öppen utan att skriva i chatten eller öppna en scen. Varje slutfört språkförsök i GG ger Omni ett eget träningstillfälle även när grundmodellen behåller sina gamla vikter. Följ omgångar och kontrollresultat, katalogpar och filindex samt sparade och nya neuroner under **Modell**. `/omni` visar fördelningen per ämne. Grundmodellens räknare visar dess egna godkända ändringar.

GG tar fram omgångar med sex delfrågor och varvar dem med uppgifter från enskilda källor. När det finns plats i språkpasset får modellen också jämföra värden ur de lokala katalogerna och förutsäga tecken i filnamn och exporterade namn. Med hela atlasen har GG 22 grupper av jämförelser. Åtta tillkom i patch 218 och omfattar stjärnstrålning, moln, havsvatten, vågor, tryck, gaser, vind med friktion samt kvarkar och gluoner. Under en öppen scen tillkommer observationer från vyn. Antalet möjliga omgångar beskriver hur många kombinationer som kan genereras. Räknaren visar hur många steg Omni har utfört.

`python -B tools/world/build_omni_sources.py` bygger programindexet ur filkatalogens RelationCloud-filer. GitHub-utgåvan av patch 217 har 345 filnamn och 1 698 exporterade namn från den första MiB i respektive JavaScript-fil. Omni bygger upp sitt sökindex och räknar övergångar mellan tecken under träningen. Filkroppar, chattar och privata dokument ingår inte. Programkoden ändras inte av träningen.

GG sparar vikter, räknare och plats i övningsföljden tillsammans med modellen. Efter 256 nya försök eller språklektioner begärs en sparning vid nästa lediga tillfälle. Vanliga modellsparningar kan ta med framstegen tidigare. Tryck **Pausa** och låt sparningen slutföras innan du stänger. Nästa start läser tillbaka den sparade modellen och bygger om filindexet. Obearbetade vyobservationer finns bara i arbetsminnet.

Omni har 173 fasta neuroner och plats för 192 jämförelseneuroner, inklusive 13 startmönster. En ändring måste rätta ett kontrollsvar eller minska avståndet till rätt mönster utan att förlora något tidigare rätt kontrollsvar. När nätet är fullt kan det ersätta ett inlärt mönster som inte avgör något kontrollsvar i samma ämne. Fler försök garanterar ingen förbättring på nya frågor.

Den fristående CPU-vyn (`--portable`) tränar medan den körs med inbyggda exempel, nya vatten- och räkneuppgifter samt ett index över 16 medföljande moduler. Paus stoppar träningen. Den vyn sparar inga träningsdata mellan programstarter.

**Prov för patch 215 med den lokala katalogens 535 filnamn.** Efter 768 träningssteg gav Omni med molnadresser samma svar, projektioner, klasspoäng och sparade mönster som referensen. Testet kontrollerade alla 6 624 adresser, linjernas ändpunkter för en vald neuron och återläsning av modellen. I ett separat pass med 1 025 steg gick nätet från 186 till 268 neuroner och från 81 till 93 rätt av 96 på kontrollprovet. När det fanns plats i språkmodellens träningspass fick den sammanlagt 21 repetitionsuppgifter med facit från övningar där Omni svarade fel.

```text
python -B -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_in_place_cloud_compares_every_point_and_reloads tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_omni_cloud_shared_activity_and_visibility tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_continuous_course_and_large_cursor
```

**Prov för patch 214.** Ett lokalt försök från startvikterna gjorde 1 025 Omni-steg. Nätet växte från 186 till 265 neuroner. Kontrollprovet gick från 81 till 93 av 96 rätt och det separata regressionstestet från 84 till 92 av 96. Underlaget till språkmodellen fick 256 par från 14 grupper och 256 filövningar. Provet mäter Omni och vilka uppgifter som erbjuds språkmodellen. Ett separat gränsfall startar räknaren vid 9 999 999 999 och kör två steg. Kör följande från projektroten.

```text
python -B -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_continuous_course_and_large_cursor tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_keeps_learning_at_capacity tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_auto_practice_starts_saves_resumes_and_stops
```

### Reproducera provet

Kör från projektroten med Python och Node.js. Det första provet laddar GG:s katalog och jämför svar före och efter 768 försök. Det andra jämför två körningar med samma inbyggda urval, med respektive utan GG:s 3D-minne.

```text
python -B -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_live_hyperspace_lessons tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_omni_shared_hyperspace_and_growth
```

På Windows med Node.js 24.20.0 växte nätet med GG:s lektioner från 186 till 259 neuroner. Kontrollprovet gick från 81 till 94 av 96 och regressionstestet från 84 till 91 av 96. Efter träning fick vind, vatten, banor, Gaia, DESI och räkning i tur och ordning 16, 13, 16, 15, 16 och 15 rätt av 16. Med det inbyggda urvalet blev det 248 neuroner och 91 av 96 rätt på regressionstestet.

## Geometrisk elev på 512 byte

Skriv `/hjärna #0` i Logiklabbs chatt. Dra för att vrida, rulla för att zooma och klicka på en neuron. Välj ett viktnummer från 0 till 2 047 för att se tritens XYZ-koordinat, koppling och bidrag. Positionerna bygger på hur neuronerna reagerar på 16 impulser. De tre huvudriktningarna i de normaliserade svaren bildar en 3D-projektion för varje delnät. Färgerna visar lagren. Ljusstyrkan följer aktiveringen. Talet i XYZ-fältet identifierar den lagrade vikten även när punkter överlappar i vyn.

- `/hjärna hav` gör texten till en numerisk provsignal. Texten tolkas inte som en språkfråga.
- `/hjärna #max` väljer den sista av 3²⁰⁴⁸ möjliga förskjutningar från elevens vikter. Varje trit förskjuts modulo tre. Motsatt förskjutning ger exakt den inlästa vikten. Bara nollförskjutningen avser den tränade eleven.
- **Framåt** adderar två nätutgångar i varsitt 32-bitarsregister och blandar dem med indata. **Bakåt** återskapar ingången och räknar om bidragen för att subtrahera dem. Steget kan backas från slutregistren och tritarna. Vikterna från den ursprungliga läraren ingår inte i inversen.
- `/hjärna fil` läser en egen elevfil för den aktuella vyn. GG och den portabla utgåvan har också en inbyggd elev.

Två nät med vardera 16 ingångar, 32 dolda neuroner och 16 utgångar upptar totalt 2 048 tritar. Varje byte har fyra tvåbitarsfält. Filen innehåller endast dessa vikter. Programmet står för adressering, aktivering, grafik och arbetsregister.

### Hur eleven lärdes upp

Byggverktyget strömmade det framåtkopplade delnätet i lager 0 från [Qwen3-235B-A22B](https://huggingface.co/Qwen/Qwen3-235B-A22B) och [DeepSeek-R1](https://huggingface.co/deepseek-ai/DeepSeek-R1). I Qwen ingår routern och samtliga 128 experter. I DeepSeek används ett tätt nät. Vikterna anpassas med en skala per 128 värden. Varje tillfälligt block om 444 byte innehåller 2 048 tritar, 16 skalor och en kontrollsumma. Qwens router behåller BF16. En skalning av utdata skattas med 16 vektorer och provas med 16 andra.

Eleven får svar på små positiva och negativa variationer kring en fast ingång. Deras differens projiceras på 16 fasta riktningar. Varje elev lär sig från 512 sådana provsignaler och testas på 128 andra. Tabellen visar samlad cosinuslikhet på de 128 proven. Ett värde nära 1 betyder att de samlade vektorerna pekar åt ungefär samma håll. Provet omfattar varken språkförståelse, uppmärksamhetslager eller ett fullständigt modellsvar.

| Lärardel | Cosinuslikhet mot tritlärarens projektion | Relativt fel efter skalning med träningsdata |
| --- | --- | --- |
| Qwen | 0,9764 | 21,60 % |
| DeepSeek | 0,9776 | 21,07 % |

Qwens router aktiverade sammanlagt 20 olika experter för elevens 640 prov. Ett ytterligare prov med 128 nya indata från samma fördelning gav 0,9715 för Qwen och 0,9776 för DeepSeek när den sparade elevfilen lästes tillbaka. Resultaten gäller små variationer kring samma ingång. På de ursprungliga 16 kontrollvektorerna var den relativa skillnaden mellan de större tritnätens utdata och originalens utdata 39,04 % respektive 49,08 %. De två mätningarna använder olika indata och utdata.

För att återskapa försöket krävs Python, NumPy, nätåtkomst till modellfilerna och ett ledigt målnamn. Körningen hämtar ungefär 4,9 GiB vikter. Den bygger två tillfälliga lärare inom en gemensam gräns på 216 GiB med minst 10 GiB ledigt. Den här körningen använde cirka 582 MiB för de två lärarfilerna tillsammans. Efter återläsning städas det tillfälliga utrymmet. Exakt återuppbyggnad av de större delnäten kräver fortfarande modellkällan.

```powershell
python -B -m tools.world.trit_student ny-elev.ggbrain
python -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_brain_xyz_registers_and_trits tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_compact_network_tile_regeneration -v
```

## Chatt och tritminne

Skriv i chatten nere till vänster i **3D relationsmoln**. Prova `/hjälp`, `/start`, `@strand`, `/status` och `/trit 37+25`. Använd Tab för att fylla i kommandon, piltangenterna för historik och Skift + Enter för ny rad. `/ny` rensar samtalet. Vanliga frågor går till modellens svarsfunktion. I GG skickar `/lär` en övning, `/prov` testar indata och `/stopp` avbryter ett svar. Avancerade verktyg kan öppna sina textfält i chatten för redigering. Enter sparar texten och Esc avbryter. Verktyget behåller sin egen körknapp.

I GG har motorcykel och cross fått förare, fjädring, lutning och ny styrning. Prova `@motorcykel 1`, `@cross 1`, `@focus`, `@yaris` och `@natt`. Fordonen använder 3D-geometri och orienterade färgpunkter. Färgträningen jämför med separata kontrollprover i den aktuella sessionen. Kör `.\Logiklabb.exe --portable` för den inbyggda CPU-vyn med egen chatt, lokal siffermodell och provrigg. Skriv `@fordon`, välj fordon och prova W/S och A/D. Gatukörning och den valfria Qwen3-chatten hör till GG-läget.

### Vad som ligger i XYZ

Varje sida om 512 byte rymmer 2 032 datatritar och 16 kontrolltritar i ett roterbart rutnät på 16 × 16 × 8. `/trit 0` visar siffermodellens viktlager. Sidorna 1–105 innehåller 5 431 unika räkneexempel. En separat kontroll med 166 undanhållna additions- och subtraktionsuppgifter gav 162 rätt och fyra utan svar. Exemplen kommer från träningsdata i `tools/world/build_lab_teachers.py`.

`/vikter` visar katalogen över 118 delar för [Qwen3-235B-A22B](https://huggingface.co/Qwen/Qwen3-235B-A22B) och 163 för [DeepSeek-R1](https://huggingface.co/deepseek-ai/DeepSeek-R1). För varje del finns ett prov med 2 032 ternära vikter och en separat förlustfri post med 400 originalbyte. Prova `/vikter qwen 1` eller `/vikter deepseek 163 exakt`. Ett blocknummer, till exempel `/vikter qwen 1 800`, visar var blocket ligger i fjärrfilen. Chatten hämtar inga modellfiler.

| Lokalt kommando | Viktmatris för expertval | Samma topprad | Relativt fel i utvektorn |
| --- | --- | --- | --- |
| `/matris qwen` | Lager 0, 128 × 4 096 | 23/32 | 55,68 % |
| `/matris deepseek` | Lager 4, 256 × 7 168 | 24/32 | 28,76 % |

Matrisprovet i chatten använder en ternär testsignal. Registret återgår till utgångsläget genom att samma viktade summor subtraheras. Ett valfritt sidnummer efter modellnamnet väljer vilken sida som visas. Tabellen bygger på en separat jämförelse mot originalets BF16-vikter med de första 32 vektorerna i respektive modells inbäddningstabell. Felet är normen av differensen delad med normen av de ursprungliga utvektorerna tillsammans. Provet mäter projektionens precision. Det säger inget om svarskvaliteten i en fullständig språkmodell.

Värdena i XYZ har tre nivåer med en skalfaktor per rad. Omvandlingen tappar precision. Att backa registret återställer bara själva räkneoperationen. Originalfilerna uppgår tillsammans till 1 079,20 GiB. En hypotetisk trit per lagrat värde i det här sidformatet skulle ta cirka 215,80 GiB före radskalor, filformat och övriga modelldata. Den lilla EXE-filen innehåller de angivna matriserna och proven.

### Fler matriser utan lokala originalfiler

Byggverktyget förutsätter Python och NumPy. Kör från GG-roten med nätanslutning. Den här raden väljer 131 rader ur en expert i DeepSeek. Välj ett nytt filnamn vid varje export.

```powershell
python -B -m tools.world.weight_pages deepseek 2 --tensor model.layers.3.mlp.experts.31.down_proj.weight --first 127 --rows 131 --out expert.ggxyz
```

Öppna `/matris fil` i Logiklabb och välj resultatet. Verktyget hämtar enbart de berörda intervallen och eventuella FP8-skalor. Det konverterar upp till 262 144 värden per radblock och sparar tritar, radskalor och mätvärden i filen. Programmet läser en del i taget. Utelämna `--first` och `--rows` för hela den valda matrisen. En stor export kräver plats för den färdiga tritfilen. En körning med båda standardmatriserna kan återskapas med `python -B -m tools.world.weight_pages routers`, som ersätter matrisdata i källträdet. Det fristående testet läser lokala prov och behöver ingen nätanslutning.

```powershell
python -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_weight_map_lossless_blocks_and_ternary_projection tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_xyz_streaming_fp8_matrix -v
```

## Strand och 3D-karta

Öppna `@strand` i Logiklabb. I GG flyttar skalreglaget kameran genom strandens 3D-scen. Fart, lins, skala och tidsreglage finns kvar. Tryck **M** för att vrida och zooma den stora kartan i perspektiv. Bara minimappen visar ett avgränsat, isometriskt terrängutsnitt. I Logiklabb-210 döljs DAGoblin så länge spelfönstret är öppet och visas igen när du återgår till modellhubben.

Kör `.\Logiklabb.exe --portable` i Windows med WebView2 för att prova stranden utan GG eller träningsmappen. Den inbyggda CPU-vyn genererar en enklare version av lagunen. Välj **Gå** för att gå med WASD och zooma med mushjulet. **M** visar lagunen ovanifrån med samma terräng och byggnader. Dra för att vrida, rulla för att zooma och använd WASD för att flytta kartan. **M** eller **Esc** återgår till den tidigare spelkameran. **Skift + M** sparar ett bokmärke på stranden.

## Genererade stjärnor i Logiklabb

Skriv `@modellstjärna 1` i scenchatten. Samma adress går att använda i den portabla CPU-vyn. Prova även `@modellstjärna 1000000000000000000000000`. Varje adress beskriver en väg genom grupp, galax, fält och hop till en stjärna. Logiklabb genererar de områden som behövs för vyn. De fem nivåerna ger 10²⁴ möjliga stjärnadresser.

Med rymdkatalogen tillgänglig placerar GG modellområdena kring katalogens objekt. Utan katalog bygger GG och den portabla CPU-vyn samma simulerade områden från 72 värden i modellposten. Stjärnorna är genererade. En vald stjärna behåller sin position om katalogen laddas under flygningen. En ny sökning med katalogen kan ge en annan position.

Kör `node tools/world/train_logiklabb_atlas.mjs` i projektroten för att upprepa träningen. Verktyget läser den lokala rymdkatalogen och reserverar var femte rad för kontroll. Med `--write` uppdaterar det modellposten först efter kontroll av storlek, tidigare vikter och fel mot referensen.

| Prov med katalogen i patch 209 | Träning | Kontroll | Medelposition som referens | Områdets mittpunkt | Genererad position |
|---|---:|---:|---:|---:|---:|
| Positionsfel i miljarder ljusår (RMSE) | 134 008 | 33 502 | 13,06 | 7,26 | 10,30 |

Provets referens är medelpositionen för alla träningsrader. Generatorn använder 16 områden i katalogens befintliga ordning och lägger till spridning kring deras mittpunkter. Felet gäller avståndet till respektive katalogposition i samma ordning. För ljusstyrka och temperatur användes dessutom 3 868 träningsexempel och 967 kontrollfall. Dessa värden styr hur stjärnpopulationen ser ut.

I Windows kan du öppna den inbyggda CPU-vyn med `.\Logiklabb.exe --portable` även när GG finns på datorn. Den kräver WebView2. Skriv `@träna` och välj **Träna** med motsvarande `qml/components/engine` för att upprepa fil- och temperaturpasset. I CPU-vyn gäller omträningen under sessionen. En ny profil måste rymmas tillsammans med stjärnmodellen och klara återläsningen innan den börjar användas.

Körningen för patch 209 kontrollerade 11 381 772 721 byte i 525 filer. Filprofilen förutsade 82 064 230 byte rätt (0,721 procent) och ingen hel fil. Med restdata stämde alla 525 filer. Väderprovet omfattade 4 491 GFS-fält. Den regionala säsongsmodellen tränades på 2024–2025. För 185 577 840 rutnätsvärden från 2026 blev det absoluta medelfelet 4,91 °C jämfört med 16,65 °C för träningsperiodens globala medelvärde.

## Återställ filer i Logiklabb

I **Game Engine → Logiklabb → 3D relationsmoln → Modell**, öppna **Återställ filer · 512 byte** eller skriv `@återställ` i scenchatten. Kommandot fungerar även innan textmodellen har startat.

1. **GG:s filer** använder skrivbordsappens lokala källor. **Välj mapp** läser en egen komplett `engine`-mapp med samma 525 filnamn som den portabla versionen. Övriga filer ingår inte. Registret använder aktuella filstorlekar, så ändrade längder kan flytta XYZ-adresser.
2. **Läs byte** kontrollerar ett block på upp till 512 byte. Byt fil och ange position från noll, eller klistra in en tidigare XYZ-adress för samma register. Adresser mellan två byte avvisas.
3. **Återställ alla** återskapar filerna i arbetsminnet i block om högst 4 MiB. Varje byte jämförs med den anslutna källan. **Avbryt** stoppar läsningen. Inga kopior eller restdata sparas på disk.

Filordningen kommer från den fristående versionen. Logiklabb läser den tränade profilen från en post på 512 byte i XYZ-minnet. Av 2 048 tritar används 2 032 för data och utfyllnad och 16 för felkontroll. Upprepningar och små skillnader mellan närliggande värden sparar plats. Avkodaren återställer 256 värden för filgrupper, 256 temperaturvärden och 72 värden för stjärnhimlen utan träningsfilerna. Programkod, arbetsminne för vyn och eventuella anslutna kataloger tillkommer.

**Enbart modell** visar förutsägelsen vid en ursprunglig adress. Från och med byte 8 återanvänder profilen samma åtta positioner inom varje filgrupp. Ett byte på position 8 och ett på position 16 kan därför byta plats utan att profilen ändras. Den exakta ordningen finns inte bevarad i vikterna. Vid fullständig filjämförelse läser Logiklabb källan, beräknar restdata, kastar om delblock och vänder sedan stegen. Panelen visar resultat med och utan restdata var för sig.

Kör `python -B -m unittest -v tests.test_game_engine_recovery` från projektroten med Node tillgängligt. För att inkludera hela filkontrollen i Qt WebEngine, sätt `$env:GG_VERIFY_RECOVERY="1"` i PowerShell före körning. Det provet läser hela den lokala datamängden och kräver en komplett installation.

## Bitcoin i Hyperspace

I **Game Engine → Logiklabb → 3D relationsmoln**, öppna Aquarius, skriv `@strand` och förstora bilden. Skriv `@mining` eller `@hyperspace mining`. **₿ Mining** finns även vid den yttersta zoomen i **Kurvan** och **Båda**. Välj läge och starta uttryckligen. Varje pass varar högst två minuter efter hårdvarukontrollen. **Stoppa** eller stäng panelen för att avsluta tidigare. Grafikkortet drar el under arbetet.

* **Lokalt** kör syntetiska testblock utan poolanslutning eller belöning.
* **Delad pool** använder [DirectPool](https://directpool.io/faq/). Stratum V1 går över okrypterad TCP. Poolen uppger 1 % avgift. PPLNS fördelar belöningen när poolen hittar ett block, utifrån godkända arbetsprov i det aktuella tidsfönstret. Små belopp kan föras vidare. Poolen bestämmer vilka mottagare som ingår i blocket.
* **BTC solo** använder [SoloPool.eu](https://solopool.eu/btc) över TLS. Logiklabb kräver att varje positiv utgång i jobbets coinbase betalar till den valda adressen. Belöning kräver ett eget giltigt block.

Ange endast en offentlig BTC-adress i poollägena. Poolen får adress och IP. Logiklabb visar skickade, godkända och nekade arbetsprov var för sig. En blockkandidat uppfyller även jobbets nätverksmål och stoppar sökningen. Nätverket avgör om blocket godtas. Varje nytt pass kräver en egen start.

Välj med **↻** före start. Ringen har 10 000 punkter och följer kurvans kamera. Den ljusa markören följer utfört arbete. Grönt markerar senaste träffen.

| Virtuella arbetspositioner | Per punkt i ringen |
| ---: | ---: |
| 10 000 | 1 |
| 100 000 | 10 |
| 1 000 000 | 100 |
| 5 000 000 000 000 | 500 000 000 |

I läget **5 biljoner GPU-jobb** har varje logisk enhet en egen adress och 1 000 försök. Ett helt varv motsvarar fem biljarder försök. Logiklabb delar upp adresserna i 1 250 000 sidor med fyra miljoner jobb vardera. Vid byte av sida får pooljobbet ett nytt extranonce2. Om poolen byter jobb fortsätter räknaren vid nästa lediga adress med den nya mallen. En sida skapas när den behövs. **Klara GPU-jobb** räknar bara avslutade intervall på det fysiska grafikkortet.

**GPU-data / omgång** avser den binära nyttolasten över WebGPU-gränsen. Ett gemensamt uppdrag på 128 byte innehåller sidnummer, första jobb, intervall, blockhuvudets prefix och mål. WebGPU fördelar upp till 4 000 jobb per omgång. I svaret på 384 byte ryms räknare, adress, ett stickprov och upp till 80 träffar. Fler träffar avbryter passet med fel. Summan är 512 byte per omgång. Ett helt varv med fulla omgångar kräver 1 250 000 000 sådana utbyten. Styrtrafik, webbläsarens kodning och poolanslutningen tillkommer. Panelen räknar varje slutfört försök en gång.

Aquarius Pbit lagrar startvärde och längd. I det kompakta läget delar alla jobb i omgången ett intervall i XYZ-minnet. De mindre profilerna använder egna rader som Logiklabb ordnar längs en Hilbertkurva. Grafikkortet beräknar [dubbel SHA-256 på 80 byte](https://developer.bitcoin.org/reference/block_chain.html#block-headers). Aquarius kontrollerar ett stickprov per omgång och varje träff. Värdprocessen sköter anslutningen, förbereder jobb och dubbelkontrollerar träffar före sändning. Om hårdvarukontrollen misslyckas avbryts passet.

**Pbit · XYZ ↺** visar antalet kontrollerade återställningar. Programmet återställer Pbit och XYZ-arbetsytan efter varje omgång. Inga tidigare hashresultat återanvänds i sökningen. Aktuellt jobb, räknare och senaste visningsvärden finns kvar i arbetsminnet. WebGPU använder en tillfällig webbläsarprofil som tas bort vid avslut. Hastigheten mäts i slutförda försök per sekund. Kurvan är en visuell referens.

Kör kontrollerna utan poolanslutning med `python -B -m unittest -v tests.test_game_engine_mining tests.test_game_engine_world_scale tests.test_game_engine_cloud_gpu_hash_kernel tests.test_game_engine_cloud_gpu_hash`. Lokalkörningen i Qt kräver de installerade Aquarius-modulerna och WebGPU på fysisk hårdvara.

Jämför rader och kompakt format lokalt med `python -B -c "from tests.test_game_engine_mining import benchmark_packets; benchmark_packets()"`. Provet växlar ordning mellan formaten. Båda använder samma syntetiska blockhuvud och samma 96 intervall med 1 280 000 försök vardera. Det jämför alla träffar. Start och uppvärmning ingår inte i mättiden.

## Garage och trafik

Ladda `@strand` och öppna bildfönstret. Klicka på **Garage** uppe till höger eller tryck **K** för att ta fram första bilen. För en stadstur, skriv `@jorden stockholm` och sedan `@natt`. Prova `@öken` och `@focus` för att känna skillnaden i grepp på sand.

| Styrning | Funktion |
| --- | --- |
| **K** | Växla mellan de sex färdiga bilarna |
| **I** | Skapa en ny variant inom samma fordonsfamilj |
| **W / S** och **A / D** | Gas och back, styr vänster eller höger |
| **Space**, **Ctrl** | Bromsa på marken. Stig respektive sjunk i luften |
| **P** och **G** | Välj den tvåmotoriga racern med P. Lämna fordonet med G |
| `@fordon` | Visa typer och exempel i scenchatten |

**Sport.** `@focus`, `@ds3`, `@208` och `@yaris` väljer breda rallykarosser inspirerade av Ford Focus RS RX, Citroën DS3 RX, Peugeot 208 WRX och Toyota GR Yaris Rally1. `@natt` och `@volt` väljer turbobilar med ljus under karossen. Spelfysiken tar hänsyn till effekt, vikt, växel, hjulbas, lutning, väta och underlag. Värdena är spelinställningar. Andra familjer delar förenklade modeller för körning, färd på vatten eller flygning.

**Egna varianter.** Skriv exempelvis `@fordon cross 17`, `@fordon tuner 42` eller `@fordon båt 27`. Typen och ett frö med 1–32 siffror ger samma bygge igen. Olika frön kan ge likadana detaljer. Tåg behöver spår på jorden.

| Miljö | Typer för `@fordon` |
| --- | --- |
| Sport och mark | rally, tuner, bil, lastbil, truck, motorcykel, cross, cykel, skateboard, inlines, tåg |
| Vatten | surfbräda, kite, båt, skepp, fartyg |
| Luft och rymd | svävare, flygplan, glidare, fallskärm, rymdskepp, satellit |

**Invånare och trafik.** Logiklabb simulerar grupper nära kameran med spelklockan. Förare håller avstånd, bromsar när spelaren är i vägen och tar hänsyn till korsande trafik. Fotgängare kan vända sig om och gå åt sidan. Hundar följer sina ägare. Logiklabbs rörelsemodell gör korta prognoser som påverkar reaktionerna hos förare, invånare och djur. Vägnät, rörelsemönster och lokala regler styr vart de kan gå och köra. När tiden hoppar återgår trafiken till ruttens tidsschema.

På jorden kombineras [atlasens lokala data](tools/world/SURVEY-CREDITS.md#local-3d-atlas-and-built-up-areas) med regionala vägar. Trafiken är simulerad. Detaljtäckningen varierar. Vid orter med luckor kan du skriva `@stadskiss på` för att fylla ut med genererade kvarter, trafik och fotgängare. `@stadskiss av` tar bort den kompletteringen. Varje aktivt väglager väljer upp till 72 fordon och 48 fotgängare i närheten. När du förflyttar dig byggs nästa område.

**Kontroll i patch 203.** De fyra proven nedan täcker bland annat alla fordonsfamiljer, styrning och grepp, ett möte med en stillastående lastbil, reaktion på korsande trafik och en tidsförflyttning. Kartprovet använder lokala vägdata för Stockholm, Los Angeles, Tokyo, Sydney, Nairobi och São Paulo. Kairoprovet kontrollerar att genererade kvarter ger synliga instanser och att fotgängarna i det lagret försvinner när funktionen stängs av.

```powershell
$cases = 'seeded_vehicle_garage_and_ground_control street_traffic_from_real_stockholm_tiles regional_drivers_and_generated_district driver_camera_and_local_population'.Split(' ')
$tests = foreach ($case in $cases) { "tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_$case" }
& .\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v @tests
```

**Tekniska referenser.** [Raycast Vehicle](https://github.com/icurtis1/raycast-vehicle), [Eclipse SUMO](https://github.com/eclipse-sumo/sumo) och [Traffic Simulation](https://github.com/movsim/traffic-simulation-de) användes som referenser för fordonsfysik och trafik. GG kör egna rutiner med sin befintliga Three.js-motor. Inga extra paket behövs.

## Skala i bildfönstret

Öppna **3D relationsmoln**, ladda Aquarius och öppna bildfönstret vid `@strand`. Dra **SKALA** för att byta huvudvyns bildbredd. Dra i bilden för att vrida modellen och rulla för att zooma. **Tillbaka**, dubbelklick på skalreglaget eller `@zoom av` återgår till din tidigare kamera. **LINS** är den vanliga kamerans optiska förstoring.

| Utforska | Gör så här |
|---|---|
| Kartan för sig | Rulla över minikartan eller skriv `@zoom karta planet`. I **M** går det att välja plats eller material och föra över fokus med **Visa i 3D**. |
| Sand | Klicka på **Prov** och välj sand vid strandkanten. Välj **Visa i 3D** och skriv `@zoom 1 cm`. Vänsterklicka på ett korn eller högerklicka för en skopa. Klicka igen där materialet ska landa. |
| Växt | Besök `@växt gräs`. Prova `@zoom 80 cm`, `@zoom 48 µm` och `@zoom 17 nm` för växtform, bladcell och nukleosom. |
| Rymden | Prova `@zoom planet`, `@zoom bana` och `@zoom universum`. Dra i bilden för att se stjärnorna framför och bakom det kosmiska nätet. |
| Visa ett lager i taget | Vid den yttersta zoomen ersätts **Prov** uppe till höger av **Båda**, **Kurvan** och **Universum**. **Kurvan** visar enbart kurvans stjärnor. **Universum** döljer dem och deras markeringar. **Båda** är startläget. |
| Kurvans stjärnor | Klicka på en stjärna i huvudvyn för att läsa och kopiera heltalen. Med `@kurvpunkt x y` kan du välja ett giltigt koordinatpar i decimalform direkt. |
| Stjärnfält | Använd **Nästa ›** eller skriv exempelvis `@stjärnfält 37`. **‹** går ett fält bakåt och `@stjärnfält 0` visar översikten. Klicka i tomrummet för att avmarkera en stjärna. |
| Ångra och gör om | I alla tre lägen går **B** eller **↶** tillbaka ett steg och **N** eller **↷** framåt. I övriga vyer styr **B/N** tiden som tidigare. |

Lagerbytet behåller zoom, kameravinkel, stjärnfält och vald punkt. Atlas och minikartan har kvar sina egna vyer. Väljer du ett stjärnfält eller en kurvpunkt med ett kommando medan **Universum** är valt visas båda lagren igen.

Sandprovet har egna rörliga korn och en fast botten. Fallet går i slow motion. Kornen stannar vid vertikal kontakt. Provet gäller en lokal yta under besöket. Den större terrängmodellen hanterar volym med `@gräv` och `@släpp`. Höjdändringarna ingår också i skalvyn. Ett flyttat provkorn uppdaterar inte hela strandens höjdkarta.

Växter, vävnad och atomstruktur använder [de lokala modellerna och deras källor](tools/world/SURVEY-CREDITS.md#land-cover-plants-and-the-leaf-cross-section). Den valda växtformen styr helbilden. Cellens geometri är ett exempel och 1KX5 en separat referensstruktur. Saknade mätningar kan inte återskapas ur bilden. Strängen på de minsta skalorna är en hypotes.

Kurvans läge är ett grafiskt val. Varje giltigt par på y² ≡ x³ + 7 modulo 2²⁵⁶ − 2³² − 977 får 16 Gaussviktade Fourierfrekvenser per koordinat, med sinus och cosinus för varje frekvens. Den första frekvensen placerar punkterna på en torus runt nätet. Dess stora radie är 1,10 gånger nätets radie och rörets radie är högst 0,06 gånger nätets radie. Stjärnorna har fasta lägen. Deras färger och ljusstyrkor är till för att skilja dem åt. De ingår inte i astronomiska kataloger.

Översikten visar 4 096 kontrollerade punkter. De numrerade stjärnfälten täcker tillsammans alla giltiga par (x, y). Varje fält prövar upp till 4 096 olika x-värden i en fast ordning och visar samtliga giltiga y för dessa x. Steget mellan x-värdena är skilt från noll i primkroppen och ordningen går därför igenom varje x exakt en gång. Det sista fältet är kortare. Bara det valda fältet beräknas. Heltalskoordinaterna bevaras även när flera stjärnor hamnar på samma bildpunkt. Punkten i oändligheten saknar ett sådant koordinatpar.

**Antal i patch 196.** Skriv `@zoom universum` och titta uppe till vänster. De två översta raderna jämför universumsmodellens 10²⁴ stjärnadresser med kurvans cirka 1,16 × 10⁷⁷ punkter. Alla tre mätare använder samma logaritmiska skala från 1 till 10⁸⁰. Varje intervall mellan strecken motsvarar en faktor 10¹⁰.

Den nedersta raden räknar inlästa punkter i översikten eller det öppna fältet. Flera av dem kan hamna på samma pixel. När rutorna i **Punktvy** är klara visar raden antalet separata rutor. I läget **Universum** står det att kurvlagret är dolt. Klicka på **Antal** för att fälla ihop eller visa jämförelsen.

**Punktvy i patch 195.** Skriv `@zoom universum` i Logiklabb och välj **Punktvy**. Då får varje punkt i det öppna fältet en egen ruta i läsordning. Två stjärnor som delar pixel i ringen kan väljas var för sig här. Klicka på en ruta och välj **Kopiera adress**. Klistra in kommandot `@kurvpunkt x y` i Logiklabb för att öppna samma koordinatpar igen. Adressen är oberoende av fältnummer och kamera. En punkt kan ha ett annat lokalt nummer när den öppnas med kommandot.

**Kurvan** tar dig tillbaka till ringen med samma punkt vald. Klicka utanför rutorna för att avmarkera. Använd **Nästa** eller `@stjärnfält 194` för att byta fält. Ett fält kan innehålla högst 8 192 punkter. Om bildytan är för liten, förstora fönstret. Rutornas placering är en läsordning. För den geometriska projektionen använder du ringvyn.

Stjärnvyn har en lokal historik på 128 steg. Den bevarar fältnummer, punktval, inmatade heltal, kameravinklar och skala. Vid återgång räknas fältets punkter fram igen i samma ordning. Ett nytt val efter ångra ersätter den senare grenen. Historiken släpps när du lämnar stjärnvyn. Den här återställningen gäller visningen. En ensam bildpunkt räcker inte för att bestämma de ursprungliga heltalen. Världens klocka, provboken och modellens träning har egna historiker.

### Kontroll av lager i patch 194

De två första testkommandona nedan för skalvyn och pilotfönstret gick igenom efter att knapparna kopplats direkt till Qt. Första försöket hittade inte knapparna. Den frysta WebGL-scenen på 480 × 270 kontrollerade mitten och ringens område var för sig samt jämförde bilden före och efter lagerbyte byte för byte. I HD-fönstret på 1 280 × 720 provades alla tre knapparna, fältbyte och B/N. Första bilden tog 26,1 s. HD-provet rensade 91 279 byte tillfälliga filer. Endast tester och sammanfattning sparades som underlag.

### Kontroll av skalvyn i patch 193

I den frysta WebGL-scenen på 480 × 270 gav ångra och gör om samma bild byte för byte efter fältbyte och vridning. Qt-provet kontrollerade att rullning över minikartan bara ändrar kartan. HD-provet för skalvyn gick igenom i bildfönstret på 1 280 × 720 med Aquarius, fält 37, B/N och återgång till kameran. Första HD-bilden tog 30,3 s vid kallstart. Det bredare HD-provet överskred femsekundersgränsen för att visa `@landskap` i den lilla vyn igen efter stängning. I ett separat försök hann höjden vid mellanslag inte ändras inom 350 ms. Dessa tidsgränser kvarstår i det breda provet.

Kör från projektroten i PowerShell med projektets Python. Testerna använder egna tillfälliga kataloger. Källkod, tester och denna sammanfattning är kvar. Det godkända HD-provet för skalvyn rensade 91 320 byte temporära filer.

```powershell
$python = '.\.venv-windows\Scripts\python.exe'
& $python -X utf8 -B -m unittest -v tests.test_game_engine_world_scale tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_pilot_world_scale_material_and_curve
$env:GG_TEST_AQUARIUS_HD = '1'
& $python -X utf8 -B -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_pilot_projection_and_world_scale
& $python -X utf8 -B -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
```

## Decimaler i Logiklabb

Öppna **3D Relationsmoln** och skriv `@pi` eller `@e` i scenchatten. Första
decimalen står överst. Läs medurs, π ytterst och e innerst. Klicka på en sol
eller använd vänster och höger pil. Upp och ned byter ring. Mushjulet ändrar
antalet synliga positioner mellan 12 och 96. En tom ring markerar att det
saknas en beräknad siffra i vyn. Noll visas med en lysande sol och värdet 0.

| Skriv | Vad som visas |
| --- | --- |
| `@pi 977` | 96 decimaler över en sidgräns. |
| `@e sista` | Sista 96 siffrorna i den medföljande följden för e. |
| `@pi prov` eller `@e prov` | 977 decimaler beräknade med serier. Öppna den exakta registerstorleken för att se alla 978 siffror i 3²⁰⁴⁸. |
| `@pi 8193` | Välj **Varv ›** för 20 481 och **‹ Varv** för att återgå. Siffrorna är 1, 2 och 1. |
| `@pi 56999905` | Ett separat verifierat prov på 96 siffror. Den sista, nummer 57 000 000, är 9. |
| `@pi 57 septiljoner` eller `@pi 3^2048` | Exakt adress. Den valda decimalen har inte beräknats. |

**Räkna från början** använder heltalsintervall för π och e och ger bara ut en
siffra när intervallet bestämmer den. **96 ›** går framåt. **‹ 96** inverterar
beräkningen med hjälp av de utmatade siffrorna och antalet förfiningar.
**Kör 10 sidor** visar en sida i taget. Beräkningsläget lever i den öppna vyn.
Minne och tid ökar med antalet beräknade siffror. Varken π eller e har en
sista decimal. Ett register med 2 048 tritar rymmer ett av 3²⁰⁴⁸ tillstånd.
Med heltalsdelen inkluderad ryms 976 decimaler av π eller e i en sådan post.

**Beräkna 96 siffror i vald ring** räknar ett nytt fönster från den angivna
startadressen. Motorn delar upp Chudnovskys serie för π eller fakultetsserien
för e i block. Logiklabb summerar med ADD/SUB och läser tillbaka resultatet
via två XYZ-bilder. JavaScript sköter bland annat produkter, divisioner och
överföring av minnessiffror. Summans register i denna metod har 32 MiB.
Hela arbetsprocessen kan kräva mer än 1 GiB. Stora körningar kan avbrytas.
Vid mycket stora adresser finns den stegvisa metoden kvar.

### Vad jämförelsen mäter

På Windows med Node.js 24.20.0 gav båda varianterna exakt samma 96 siffror
på plats 99 905–100 000. **Jämför vid decimal 100 000** kör samma serie med
samma precision. Medianen av fem körningar efter uppvärmning var följande.
Filuppslaget mättes separat i Node med lokal filläsning, avkodning och XYZ.

| Tal | Logiklabb ADD/SUB | BigInt | Läsa sparad sida |
| --- | ---: | ---: | ---: |
| π | 392,84 ms | 300,78 ms | 3,13 ms |
| e | 121,81 ms | 53,76 ms | 1,91 ms |

I det separata π-provet för 56 999 905–57 000 000 tog beräkningen 712,7 s med
61 641 ADD och 61 640 SUB. Hela Node-processen nådde 900,2 MiB i topp.
Samtliga 96 siffror överensstämde med oberoende nedåt- och uppåtrundning
i MPFR. För att upprepa den långa beräkningen, skriv `@pi 56999905` och
välj **Beräkna 96 siffror i vald ring**. Det ordinarie testet använder kortare
intervall. `python -B -m unittest -v tests.test_game_engine_decimals` provar
beräkningarna, felhanteringen och navigeringen i den riktiga Qt-vyn.

I ett separat CPU-prov med upprepade blockbyten tog 8 193 direkta steg
6,45 s. Att köra en period om 1 024 steg och använda dess permutation
tog 0,82 s inklusive beräkningen av perioden. Medianen av tre körningar
avser samma slutvektor med 2 048 tritar. Det upprepade schemat med
fält (7i, 13i) återgår efter 12 288 steg. Decimalerna följer inte det
schemat. Adressen behöver både varvnummer och steg inom varvet.

### Filer och mätgränser

Byggverktyget `python tools/world/build_decimal_atlas.py` kräver gmpy2 2.3.2
och ersätter de två lokala atlasfilerna. Det kontrollerar att riktad avrundning
åt båda hållen ger samma heltal efter trunkering. Vyn öppnar endast de sidor
som behövs och kontrollerar typ, sidnummer och CRC. Filerna innehåller
52 561 623 decimaler för π och 10 000 000 för e i 64 035 sidor. Deras
sammanlagda storlek är 60 byte under 32 MiB. Provfönstret vid 57 miljoner
ligger separat i visningsmodulen. Det finns en lucka mellan filens slut
och detta prov. Alla hastigheter ovan gäller den angivna mätningen.

## Qwen3 som lärare i Logiklabb

Öppna **3D relationsmoln → Modell** och tryck **Starta**. Under **Gemensam träning** ser du hur många av de fem källorna som bidrog till senaste slutförda språkpasset. Öppna **Exempel per källa** för att se antalet övningar från varje källa.

Qwen3 behöver sina [lokala modellfiler](README.md#qwen3-chat-in-logiklabb). Qwen4 och ChatGPT bidrar med färdiga exempel. Aquarius läser in texterna automatiskt när du startar med standardinställningarna. Har du valt en egen text behålls det valet. Hyperspace fyller lediga platser med övningar. En källa kan visa noll medan den laddar, när ett exempel redan har använts i passet eller när inget godkänt exempel ryms.

De gröna värdena visar arbetet i modellen. **Godkända pass** räknar sparade pass i den aktuella körningen delat med antalet påbörjade pass. **Sparade framsteg** omfattar också andra validerade ändringar sedan vyn öppnades. **Felminskning** visar den procentuella förändringen från första kontrollen. **Kontrollfel per område** jämför fyra fasta kontrollfrågor per område. Ett lägre värde betyder mindre fel på just dessa frågor. Om ett område försämras behåller GG den tidigare modellen. Håll pekaren över **Skyddade områden** för att se hela listan.

Varje omgång innehåller räkning, logik, tillstånd, vetenskap, geometri och språk. Logiklabb växlar mellan numrerade kombinationer och att turas om mellan källorna i varje område. De tio triljonerna är möjliga kombinationer av träningsfrågor i Logiklabb. En delfråga kan förekomma flera gånger. Qwen3 får en fråga åt gången utan tillgång till facit.

Håll pekaren över räknaren för att se hur det går per område under den öppna vyn.

- **Rätt** räknar svar som stämmer med facit av alla besvarade frågor.
- **Träningspass** räknar slutförda försök med ett kontrollerat svar. GG kan öva på samma svar flera gånger. Högst ett svar per område väntar i minnet och ett får plats per vanligt pass.
- **Sparade pass** räknar försök med lärarsvar där hela modelländringen klarade kontrollerna och sparades. Räknaren visar ingen garanti för att GG kan besvara en viss fråga själv.

**Pausa** stoppar undervisningen och frigör Qwen3. GG behåller sparade framsteg. Vikterna för Qwen3 ligger utanför GG:s gräns på 32 MiB. Riktade faktorprov och separata kunskapsprov använder sina vanliga underlag.

## Fråga GG

Skriv **hej** i Logiklabbs chatt nere till vänster och tryck Enter. Du kan fortsätta träna samtidigt.

| Källa i panelen | Prova |
|---|---|
| GG · Snabbsvar | `Vad är 37 plus 25?`, `Är 81 udda?`, `12 kg i g`, `area 13x11`, `x=7;x*=11;x`, `katt i plural` |
| GG · GeoNames | `Var ligger Göteborg?` ger koordinater och landskod. Vid lika namn väljs orten med störst registrerad befolkning. |
| GG · IAEA | `Vilket atomnummer har järn?` eller `Hur många neutroner har kol-14?` |
| GG · Hyperspace | `7 bitvis xor 3`, `Vatten 293 K 101 kPa 0 g/kg` eller `Omloppstid vid 15,34 varv per dygn` |

**Underlag för snabbsvar** visar hur många lärarexempel som har använts. Den lilla modellen lär sig känna igen korta svenska meddelanden och väljer ett färdigt svar för till exempel hälsningar. För vissa räkneuppgifter lär den sig vilken beräkning som passar lärarsvaren. Den tränas när vyn öppnas. De gröna mätvärdena för sparade pass fortsätter att mäta ordinarie GG-träning.

**Merkle · Laser** visar sex ämnesdelar när den lilla modellen är klar. Logiklabb läser tillbaka dem ur 3D-minnet, kontrollerar innehållet och återanvänder resultatet. Den sparade GG-modellen och Hyperspaces numeriska minne tillkommer när de finns. Då visas åtta delar. Kontrollen avser innehållet i modellen. Den bedömer inte om svaren är riktiga.

Övriga frågor går till Qwen3 i Logiklabb. Chatten kan vara öppen medan GG tränar. Qwen3 avslutar pågående övning innan den svarar i chatten och kan sedan fortsätta undervisa. Fria frågor används inte som övningar. Kontrollerbara Omni-prov kan repeteras med facit under drift.

### Löpande inlärning i Logiklabb

Tryck på **Starta** i 3D-relationsmolnet. I **Modell** visar de gröna raderna hur inlärningen går. Du kan fortsätta fråga GG under arbetet. **Pausa** stoppar nya försök och låter Logiklabb spara godkända ändringar. Nästa start använder den sparade modellen.

* **GG · träningssteg** visar hur ofta GG ändrat steglängden i vanliga träningsförsök för de sex kunskapsområdena. GG jämför hur mycket träningsfelet sjönk vid tidigare steg och växlar mellan att prova och återanvända. Äldre resultat får mindre vikt. Den statistiken gäller den öppna vyn. Tillväxt, återhämtning och särskilda faktorprov följer sina egna regler. Den gemensamma modellen måste fortfarande klara alla tidigare kontroller.
* **RSI · snabbsvar** visar hur många förbättringsförsök som har godkänts sedan vyn öppnades. RSI betyder här att nästa försök utgår från både de senast godkända vikterna och den steglängd som valdes. GG provar en justering vart fjärde avslutat språkpass, med början efter det första passet. Den lilla modellen lär sig hur enskilda ord och ordpar ska vägas när den väljer mellan sex typer av korta svar och att lämna frågan vidare.
* **Fel · rätt** visar korsentropi och antal rätt på 26 fasta svenska kontrollfraser. Lägre fel är bättre. En ändring måste sänka felet både på övningarna och på kontrollfraserna. Varje tidigare rätt beslut i de två grupperna måste behållas. Dessa fraser används för urval och mäter därför inte allmän språkförmåga. Antalet rätt kan stå still medan felet sjunker.
* **RSI · modellfil** visar hur många justeringar som har sparats. De räknas separat från GG:s gemensamma språkpass. Nya svarsvikter används i chatten när modellfilen har bekräftats. Logiklabb samlar ändringar till ordinarie sparning, paus eller nästa lediga tillfälle efter 64 språkpass. De 14 vikterna, steglängden och generationsräknaren ryms i den befintliga filen. Om utrymmet för övningar blir fullt har eget material företräde.

Inlärningen har fasta gränser. Den ändrar varken programkod eller Qwen3:s vikter. Resultaten kan plana ut även om nya försök fortsätter. Använd **Lär modellen** för att lägga till eget övningsmaterial.

## Hyperspace i Logiklabb · 192

Starta **3D relationsmoln**, ladda Aquarius under **Textminne** och öppna `@sol`. Vyträningen är aktiv från början. Flytta kameran eller ändra tid och läs `@hyperspace här` igen. `@softspace` fungerar som samma kommando.

| Vad vill du göra? | Skriv i Logiklabb |
|---|---|
| Förstora bilden eller byt skala | `@zoom 3` ger optisk zoom i rymden, från 1 till 6 gånger. `@zoom 1 AU`, `@zoom nätet` och `@zoom universum` styr huvudvyn i bildfönstret. Använd `@zoom karta nätet` för att bara ändra kartan. |
| Se vad modellen följer | `@hyperspace här` visar värde och prognos för nästa förändrade prov. Prova `@yta jorden` och `@hyperspace väder`. |
| Läs omgivningen vid olika förstoring | I `@sol`, välj `@zoom 1`, `@zoom 2`, `@zoom 3` eller `@zoom 5` och läs `@hyperspace fält` efter nästa bildrapport. Gaiafältet sammanfattar 4 096, 1 024, 256 respektive 64 celler runt den valda riktningen. |
| Jämför kunskapsområden | `@hyperspace fråga 10000000000000000000` visar den sista kombinationen, en delfråga per område. `@hyperspace överlapp` ger 16 384 provomgångar. `@hyperspace överlapp 1000000` kör en miljon. Varje ruta anger hur ofta båda områdena fick rätt. Diagonalen visar varje områdes eget resultat. |
| Se observation, modell och fel | `@hyperspace gaia`, `@hyperspace universum`, `@hyperspace fel`. Orange anger överskattning och cyan underskattning. `@hyperspace normal` släcker lagret. |
| Jämför två värden från samma källa | `@hyperspace par` listar källor och antal. Prova `@hyperspace par dr1 200000000000`, `@hyperspace par meteor 3`, `@softspace par smhi` eller `@hyperspace par atom 301`. |
| Ställ en numerisk fråga | `@hyperspace 48*19`, `@hyperspace vatten 293 101 0` (K, kPa, g/kg), `@hyperspace norad 15,34` (varv/dygn), `@hyperspace gaia 4` (mas) eller `@hyperspace desi 0,6` (rödförskjutning). |
| Kör ett varv och jämför | `@hyperspace` visar status. `@hyperspace prov` gör stickprov. `@hyperspace kör` går igenom de numeriska träningsfrågorna en gång. Följ räknaren och prova igen efter varvet. `@hyperspace rsi` prövar ändringar av träningsregeln för Gaia. |
| Pausa eller gå tillbaka | `@hyperspace stopp` avbryter varvet. `@hyperspace av` pausar även nya observationer från vyn. De vanliga övningarna fortsätter i gemensam träning. `@hyperspace på` aktiverar den igen. **Pausa** avbryter pågående arbete. `@hyperspace ångra` återställer den senaste numeriska ändringen ett steg. |

**Det som lärs under visningen.** Vid synliga bildrapporter hämtas förändringar från kameran och miljön. Vyn kan ge avstånd, himmelstäthet, kosmisk temperatur, vind, moln, fukt, lufttryck och temperatur beroende på plats. En stillastående signal ger inga nya träningsexempel. Varje storhet får tolv förändringar för anpassning och åtta följande för kontroll. En ny prognosregel behöver sänka absolutfelet med över en procent mot både föregående regel och oförändrat värde. Prognoserna skriver aldrig över fysiken eller observationerna.

**Vad som delas.** Ordningen mellan modellens egna XYZ-koordinater återanvänds i sju typer av frågor när träningssvaren stämmer. Samma jämförelse används för kamerans förflyttningar. En separat ljusgräns avgör vilka markörer som kan hoppas över. När kameran lämnar området återgår vyn till det större urvalet. De vanliga språkstegen kan få en extra uppgift från vyn, ett par, svåra exempel eller något av de sex områdena räkning, logik, tillstånd, vetenskap, geometri och språk. Räknaren skiljer tilldelade pass från sparade.

**Sex delfrågor per omgång.** I provscenen kan du välja bland tio triljoner kombinationer. Varje nummer väljer sex träningsrader. Enskilda frågor och svar kan återkomma i olika kombinationer. I ett vanligt språkpass får en prioriterad uppgift plats först. Logiklabb fyller sedan lediga platser från övriga områden upp till 32 exempel totalt. Var fjärde gång hämtas delarna från en numrerad kombination. Annars turas källorna om. Det separata överlappsprovet använder enbart provrader. Att två svar båda är rätt visar hur ofta förmågorna fungerar tillsammans. För att påvisa överföring måste också en kontrollmodell jämföras.

**Vad som lagras.** Den numeriska modellen använder privata XYZ-sidor i arbetsminnet med en kontrollerad, reversibel differens och en cache. Ångra gäller dessa koefficienter och Gaia-vikterna. Vanliga sparade språkpass och världens förlopp påverkas inte. Hyperspace skapar ingen permanent separat modellfil. Gränsen 32 MiB räknar senast uppmätta modellfil, packade lektionsdata, parindex, 32 640 byte för Gaiafältet och en reserv på 320 KiB. Atlas, grafik och tillfälliga arbetsbuffertar tillkommer. [Källorna och deras täckning](tools/world/SURVEY-CREDITS.md#hyperspace-in-desktop-192) beskriver de lokala urvalen.

<details>
<summary>Verifiering på källversion Desktop 192 i Windows med Node och Qt</summary>

* I det separata språkprovet började två kopior av samma modell med 13 872 parametrar på 0 av 360 helt rätt och loggförlust 5,7565. Efter 256 träningsförsök per kopia hade båda 20 helt rätt. Med Hyperspace godkändes 26 uppdateringar och förlusten blev 4,7607. Kontrollen utan extra frågor fick 28 uppdateringar och 4,9245. Hyperspace gav lägre förlust i logik, tillstånd och språk. Kontrollen hade lägre förlust i räkning, vetenskap och geometri. Varje område fick 60 provfrågor. Modellen fick se tidigare korrekta tecken i varje svar. Provet använder samma antal försök med olika antal exempel, ett startvärde, fast modellstorlek och minneskopior utan åtkomst till användarens modell. Skillnaden i förlust visar inget övertag i antal helt rätt.
* Det reproducerbara språkprovet nedan läser modellens koordinater. Ett tidigare prov utgick från startscenen innan språkhuvudet installerades. Nio frågor om egna 3D-relationer skilde sig. Då fick båda 19 rätt, med förlust 4,7621 för Hyperspace och 4,9279 för kontrollen.
* På samma miljon numeriska provomgångar fick modellen alla sex rätt 989 359 gånger före varvet och 999 117 gånger efter. Efteråt gav tillstånd 613 missar och geometri 271. En omgång hade fel i båda. Korta provserier återanvänds. Språk i detta prov betyder två ordningsord, ”innan” och ”efter”.
* I provscenen med 6 624 punkter gick ett varv igenom 38 796 211 träningssvar. Fem ändrade regler gav 7 071 fler rätt på träningen. Kandidater med kortare koefficienter måste klara varje berörd träningskälla minst lika bra som förut. Den numeriska delen gick från 5 162 byte med separata regler till 4 997 med gemensam 3D-ordning och 4 843 efter varvet, utan Gaia-vikter. Det separata numeriska provet gick från 3 966 729 till **3 967 431 rätt av 3 967 658**. Av 227 fel gällde 225 vatten, ett DESI och ett NASA. Detta mäter bestämda frågetyper med givna enheter. I en separat kontroll fick ett nytt otränat språkhuvud 0 av 32 helt rätt.
* De 14 lokala källgrupperna gav **1 117 436 624 603 möjliga träningsjämförelser**. Var sjuttonde par reserveras med alla sina fält. 3 584 av 3 584 jämförelser i stickprovet blev rätt. Frågorna genereras när de används. Antalet anger varken nya observationer eller utförda träningssteg. Ett Node-prov av `48*19` tog 707 ms inklusive första initieringen och 5,45 ms sammanlagt för 1 000 efterföljande frågor med varm modell.
* Efter åtta synliga rapporter kan Hyperspace göra ett automatiskt Gaia-försök per atlas. Regeln ändrar steglängd och rörelsemängd hos en kopia av sig själv. Godkända kopior styr nästa försök. Anpassning, regeländring och kontroll använder 76 464, 12 744 respektive 12 744 celler. De 12 288 slutprovcellerna är maskerade. Tre av fyra ändringar godkändes. Medelabsolutfelet i logaritmerad källtäthet blev 0,01779142 dex mot 0,01804403 med ursprunglig regel vid 16 steg och 0,01800589 med minsta kvadratmetoden. En icke-rekursiv anpassning med lika många försök fick 0,01778995. Provet visar lokal förbättring, men ingen fördel för rekursionen eller generell RSI.
* Qt gav identiska bilddata före och efter gallring vid solen i 640 × 360. Antalet markörer gick från 270 719 till 235 314. Fyra tidsprov per läge överlappade. De visar ingen säker fartökning. Inspektören höll 80 rader och rulläge stabila under nio verkliga AI-pass och paus. Provet kördes i en separat process.
* Under utvecklingen rättades en saknad geometriuppsättning i provscenen, en enhet för parallax samt ett test som blandade ihop fältvisning och enskilda mätpunkter. De berörda proven gick sedan igenom. Kommandona nedan samlar delkörningarna. Inga testmodeller eller stora loggar sparas.

```powershell
$p = './.venv-windows/Scripts/python.exe'
$env:GG_TEST_AQUARIUS = '1'
$cpu = @(
  'hyperspace_sources_are_disjoint_and_bounded', 'hyperspace_universe_pairs',
  'hyperspace_memory_and_controls', 'hyperspace_view_and_sky', 'hyperspace_joint_learning', 'hyperspace_epoch',
  'relation_lessons_pose_and_replay', 'gaussian_field_registration', 'camera_optical_settings',
  'leaf_geometry_and_smooth_dive', 'chart_focus_and_navigation', 'distance_atlas_and_flight',
  'single_weather_and_reflection_budget', 'electric_weather_and_corona', 'light_gravity_and_reversible_orbits'
) | ForEach-Object { 'tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_planet_' + $_ }
& $p -B -X utf8 -m unittest -v @cpu
$env:GG_TEST_LAB_TRAINING = '1'
& $p -B -X utf8 -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_planet_hyperspace_balanced_training
$env:GG_TEST_AQUARIUS_HD = '1'
$env:GG_TEST_AQUARIUS_FLIGHT = '1'
$gpu = @('hyperspace_sky_pixels', 'hyperspace_in_game_document', 'calendar_and_epoch_in_game_document',
  'approach_in_game_document') | ForEach-Object { 'tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_' + $_ }
& $p -B -X utf8 -m unittest -v @gpu
& $p -B -X utf8 -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work
```

</details>

## Historik, vatten och kosmisk tid · 192

**Börja på samma plats och byt tid.** Prova kommandona ett i taget. Plats, fysik och tid hör till din pågående utforskning. Skillnaden mellan arkiv, modell och egna prov behövs för att kunna jämföra vad som faktiskt hände med vad beräkningen förutsäger.

| Undersök | Prova i ordning | Avläsning |
| --- | --- | --- |
| Vänern | `@vatten vänern`, `@tid 2015-03-15`, `@flöde`, `@kurva nivå 2015 2025` | Vattenstånd och avbördningsserie. Vänern delar avrinningsmodell med Klarälven och Göta älv. |
| Reglaget för värme | `@temperatur 0 C 1013.25 0`, `@värme -75`, `@tid +1 h`, `@tid -1 h` | Följ hur stor del av ytskiktet som blir is. Vid fasgränsen kan två faser finnas samtidigt. |
| Tryck och salt | `@temperatur 95 C 800 0`, `@temperatur 95 C 1200 0`, `@temperatur -1 C 1013.25 35` | Temperatur i °C eller K, absolut tryck i hPa och salt i g/kg. Tryck och salthalt flyttar gränserna. |
| Nedre gräns | `@temperatur 0 K`, sedan `@vatten auto` | Noll kelvin är en gräns i materialprovet. Bakgrundsstrålningen har i dag omkring 2,725 K. |
| Vattnets rörelse | `@vatten göta älv`, `@regn 2`, `@tillrinning 310`, `@våg 0.2`, `@tid +1 s` | Nederbörd i mm/h, tillrinning i m³/s, vågamplitud i meter. Vågen använder Aquarius och den lokala grunda vattenmodellen. |
| Prognos | `@vatten vänern`, `@historik 2025-01-01`, `@prognos nivå`, `@tid +7 dagar`, `@prognos av` | Jämför modellens framtid med senare observerade värden. Vid start får anpassningen bara se avslutade intervall. |
| Rörelse och parallax | `@kurva bana halley 1985 1987`, `@kurva parallax proxima` | Historiska lägen från baneberäkningar respektive en synvinkel som ändras när jorden rör sig. |
| Tidiga universum | `@nätet hela`, `@början`, `@epok +1 s`, `@epok z 1089`, `@epok nu` | Skalfaktor, temperatur och kosmisk tid. `@epok spela` och `@epok bakåt` går igenom utvecklingen. |
| Observation eller uppskattning | `@nätet mätning`, `@nätet stöd`, `@nätet osäkerhet`, `@nätet massa`, `@nätdata` | Jämför katalogernas täckning med rekonstruktionen och dess spridning. `@linsning` visar Plancks projektion längs siktlinjen. |
| Karta | `@karta hela`, `@karta vänern`, `@karta östersjön`, `@profil Vänern → Göteborg` | Klicka, dra, zooma och jämför relief, temperatur, salt och väder samma datum. Välj en punkt för att resa dit. |
| Nedströms | `@flödesväg Vänern`, `@flödesväg Vänern via Nordre älv`, `@mynning Vänern via Nordre älv` | Följ ett sammanbundet vattendrag till havet eller sista kända förbindelsen. Se höjdprofilen, observerade kustvärden och utbytet med havsvatten. |
| Mynningsvatten | `@kurva havsnivå 2019 2025`, `@kurva kustprov`, `@kurva salthalt`, `@kurva djupsalt`, `@kurva våghöjd` | Se datakällan och eventuella luckor för vald plats. Närmaste kuststation kan ligga flera mil bort. |
| Vattenpelaren | `@vatten östersjön`, `@djupkurva temperatur`, `@djupkurva densitet`, `@vattentryck 30` | Följ det beräknade trycket ned till bottnen. Djupprofilen utgår från en klimatologi. |
| Solen | `@sol`, `@solkärna 0,1`, `@kurva solprofil`, `@kurva solljud`, `@kurva soldensitet`, `@neutriner` | Jämför sex standardmodeller, följ temperaturen med djup och se vilka reaktioner som bidrar till neutrinoflödet. |
| Solenergi | `@solinstrålning`, `@kurva solinstrålning 2003 2026`, `@kurva jordsol 2024` | Bläddra mellan dygn med satellitmätningar, historiska rekonstruktioner och årstidsvariation från jordbanan. |
| Stjärnornas liv | `@stjärnliv sol`, `@kurva fusion`, `@kurva bränsle`, `@stjärntid 5 Gyr`, `@epok nu` | Följ en stjärna vid samma tid som den kosmiska expansionen. X-axeln följer utvecklingspunkter. Reglaget visar den faktiska stjärnåldern. |
| Andra stjärnor | `@stjärnliv proxima`, `@stjärnliv sirius`, `@stjärnliv 10`, `@kurva stjärnliv`, `@stjärnprov`, `@stjärnliv av` | Ett tal är startmassan i solmassor för en provstjärna på huvudserien vid J2000. En namngiven stjärna utan känd ålder får en möjlig utvecklingsbana. |

### Sjöarnas yttemperatur

Prova `@vatten Vänern`, `@vatten auto`, `@tid 2019-07-14` och `@flöde`. [Tong m.fl., GLAST](https://zenodo.org/records/8322038) ger **15,70 °C** som modellvärde för sjön vid dagens mitt. `@kurva sjötemperatur 2019` visar dygnsvärden mot säsongsnormalen. Välj ett till tre år för dygnsvärden eller `@kurva sjötemperatur 1981 2020` för månadsmedel. Välj ett datum på kurvan för att besöka det i simuleringen.

Underlaget omfattar 92 245 sjöar med dygnsvärden för 1981–2020. Punkten måste ligga i rätt HydroLAKES-polygon även där SMHI eller Syke ger en finare strandlinje. Modellen interpolerar mellan dygnens mittpunkter med en kontinuerlig derivata. Utanför serien används en normal för 1991–2020 utjämnad över 15 kalenderdagar. Noll grader är seriens nedre gräns och säger inget säkert om istjockleken.

När du startar ett försök med exempelvis `@värme 50` används serien som startunderlag. Därefter styr värmebalansen tills du väljer `@vatten auto`. En aktiv prognos spärrar framtida arkivvärden. Från 35 till 40 °C får luftmodellen gradvis större vikt. Vid minst 40 °C, för särskilt salta sjöar och för serier med enbart nollor används GLAST bara som jämförelse.

### Minikartan, atlasen och reglagen

![Vandrare i lagunen med perspektivkarta nere till höger och tidslinje ovanför det mindre snabbfältet](docs/LOGIKLABB-192-pilot.jpg)

Tryck **G** för att gå på stranden eller välj **Visa karta**. I rymden syns minikartan också under flygning. **M** växlar mellan liten och stor vy. Båda använder samma fokus, riktning, skala, tidsläge och mål. Punkten visar observatören. När du tittar på en annan plats kan du gå tillbaka med **Till mig**. Avståndet avser din plats i världen även när du bara flyttar kartans blickpunkt.

| Styrning | Resultat |
| --- | --- |
| Dra med vänster knapp, högerdra, rulla | Vrid, flytta fokus och zooma i kartan. Vid marken följer förflyttningen den krökta ytan. |
| Klicka, dubbelklicka eller sök | Välj en punkt, lägg den i fokus eller skriv till exempel `Stockholm`, `59.3293 18.0686`, `Mars` eller `Halley`. |
| **+ Sätt mål**, **Mål**, **Res** | Märk ut målet. Välj det igen i listan. Res när du vill flytta själva observatören. |
| **Höjd**, **Modell**, **Linjer**, **Rutnät** | Jämför höjdkurvor och djup, en belyst miniatyr och en linjeritning av samma underlag. |
| **Fart**, **Lins**, **Skala** | Styr rörelse, kamerans inzoomning och kartans bredd i meter oberoende av varandra. Den logaritmiska skalan gör att varje lika lång förflyttning ger samma relativa förstoring. |
| Dra tidslinjen eller tryck på pilarna | Backa, stanna och spela framåt. Klicka eller rulla på intervallet för att välja 30 sekunder, en timme, ett dygn, ett år, 50 år, kosmisk epok, 500 ys eller 1 ps. Återställ med ↺. |
| **Prov** ute i världen | Klicka på en yta. När motorn kan identifiera materialet följer provet med in i atlasen. Högerklicka för att avbryta. |
| **In ↓**, **Ut ↑**, **Paus** i stora kartan | Zooma fortlöpande. Knappen mellan pilarna växlar mellan ×⅓, ×1 och ×3. Paus här stannar zoomningen. Tidslinjen styr fortfarande tiden. |

![Höjdkurvor, lagun, byggnader, bryggor och position i samma terräng](docs/LOGIKLABB-192-atlas.jpg)

**Plats → Område → Planet → Banor → Stoft → Nätet** är genvägar på skalan. Du kan stanna emellan. Terrängen i lagunen bygger på spelvärldens egen ö, som ligger på GG:s hemplanet. Jorden har egna orter, kustlinjer och höjdunderlag. Nära ytan används en lokal referenspunkt. Därmed får centimeterrörelser plats även när positionen på planeten är flera miljoner meter från centrum. En beräkning av två stora tal i grafikprocessorn gav tidigare trappsteg på ungefär en halv meter i stammar, hustak och strandlinje. Nu gör motorn den subtraktionen med dubbel precision före ritning.

![Solsystemet i ett referenssystem där solen rör sig](docs/LOGIKLABB-192-banor.jpg)

**Följ solen** visar även solens förflyttning, approximativt längs tangenten till dess galaktiska bana under den korta tid som visas. Kurvorna blir slingor eftersom planeterna samtidigt går runt solen. Den streckade delen gäller framtida lägen. Banor är modellberäkningar. Vid **Stoft** syns den tredimensionella fördelningen av stoft utifrån ljuset från stjärnor. Kartan använder medelvärde och spridning i rekonstruktionen, från cirka 69 till 1 248 parsec. Utanför mätområdet är stoftmängden okänd. Kontrasten anpassas för att tunna strukturer ska gå att se. För det kosmiska nätet går det att granska observationstäckning och alternativa skattningar separat.

#### Kvarter och marktäcke

Öppna **M**, sök på `Stockholm` och välj **Område**. Zooma in och klicka på ett hus för att se vilket underlag som använts för höjden. [Overtures kartdata](tools/world/SURVEY-CREDITS.md#local-3d-atlas-and-built-up-areas) täcker utvalda kvarter kring 1 480 orter. När höjden saknas räknar modellen med 3,1 meter per våning eller en typhöjd om även våningsantal saknas. I flygvyn på jorden fyller `@stadskiss på` luckorna med illustrativa kvarter. Med `@stadskiss av` visas bara kartlagda hus.

![Lokala kvarter i 3D-atlasen](docs/LOGIKLABB-192-stad.jpg)

Prova `@karta marktäcke 52.75 23.88`. Copernicus LC100 visar markklassen 2019 från 80° N till 60° S. I översikten sammanfattas 64 × 64 rutor med vanligaste klass och andel giltiga rutor klassade som skog. Den andelen säger inget exakt om hur tätt trädkronorna sluter sig. Växterna i vyn är exempel. Kartan saknar uppgifter om enskilda arter på platsen.

### Från material till kärna

Zooma in på provet med hjulet eller välj **mm**, **Molekyl**, **Atom**, **Kärna**, **Kvark** och **Sträng**. En kameraträff ger ytans materialklass i modellen. Två sandkorn kan ha olika sammansättning i naturen. Kvarts visar ett möjligt korn av SiO₂ och snäckskal en modell av aragonit. Bindningslängder och struktur följer respektive material. En bestämd molekylposition i ett korn på stranden går inte att läsa ut från bilderna. På djupare nivåer visas sannolikhet, fördelningar och till sist ett uttryckligen hypotetiskt strängexempel. En obruten skala ger ingen ny mätinformation mellan underlagen.

| Prov i Logiklabb | Vad det visar |
| --- | --- |
| `@atom syre-16`, `@skala kärna O16` | Nuklidens massa och laddningsradie där det finns uppgift. |
| `@skala superposition`, `@tid +200 as`, `@tid -200 as` | Fas i ett väteliknande exempel. Tidens finaste del hålls separat från den astronomiska klockan. |
| `@sönderfall kol-14 5700 år`, `@sönderfall H3`, `@tid +365`, `@sönderfall av` | Förväntad andel moderämne efter vald tid. En viss atoms sönderfallstid är okänd. |
| `@jon Fe 12`, `@jonisering H 10000 1e17`, `@jonisering Fe sol 0,99`, `@kurva jonisering` | Successiva jonisationsenergier och en jämviktsberäkning vid angiven temperatur och elektrontäthet. |
| `@kvarkar 0,1 10`, `@kurva kvarkar` | Fördelningen av protonens rörelsemängd mellan kvarkar, antikvarkar och gluoner vid andel x och energiskala Q. |
| `@skala sträng`, `@tid +23 ys` | Ett klassiskt Nambu–Goto-exempel med vald period 120 ys. Ingen fysisk sträng har identifierats i provet. |

#### Från blad till nukleosom

Sök på `Bialowieza` i **M** och välj skogsträffen. Tryck på **Prov** i skalraden för att visa en millimeter. För blad ger **Cell → Cellk. → DNA → Atom** genvägar från vävnaden till en cellkärna och vidare till DNA lindat runt proteiner i en nukleosom. **Kärna** efter **Atom** avser atomkärnan.

![Nukleosomen i atlasens DNA-vy](docs/LOGIKLABB-192-nukleosom.jpg)

Bladet, cellerna och packningen i cellkärnan är illustrationer. [Nukleosomens koordinater](tools/world/SURVEY-CREDITS.md#land-cover-plants-and-the-leaf-cross-section) kommer från en separat röntgenstruktur, PDB 1KX5, med upplösningen 1,9 Å. Av 13 607 atompositioner ligger 6 021 i DNA-kedjorna. Vyn utgår från en fosforatom. Linjerna markerar korta avstånd inom en kedja och anger ingen bindningsordning.

#### Spara och öppna ett prov

Öppna fliken **Prov** i sidopanelen och välj **Spara prov** när materialet visas. Bläddra med **‹** och **›** och klicka på en rad för att återgå till platsen, skalan, materialet och en eventuell vald atom. Provboken följer den roterande himlakroppens yta genom tiden. Att öppna ett prov lämnar klockan orörd.

Provboken använder Pbit och rymmer 4 096 sparningar under den pågående simuleringen. Flera sparningar på samma adress tar varsin plats men bara den senaste visas. **Ångra** tar bort den senaste sparningen i hela boken. Finns ett äldre prov på adressen blir det synligt igen.

### Tryckprov på en millimeter

Skriv `@tryckprov koppar 15`. Provet är en cylinder med 1 mm höjd och diameter vid 20 °C. Förkortningen anges i procent. Dra i kurvan och välj **Visa prov** för att jämföra start, maxlast efter 15 sekunder och avlastning efter 30 sekunder. Vid maxlast är höjden 0,850 mm. Kopparn fjädrar tillbaka till cirka 0,852 mm och behåller resten av deformationen. Att gå bakåt i kurvan läser ett tidigare tillstånd i samma försök.

| Prova | Modell och gräns |
| --- | --- |
| `@tryckprov koppar 15` | Fri sidoyta, upp till 35 %. Modellen använder [hårdnande hos OFHC-koppar](https://pmc.ncbi.nlm.nih.gov/articles/PMC4538613/) och [materialdata för C10100](https://alloys.copper.org/alloy/C10100). Vi antar att 90 % av det plastiska arbetet blir värme som fördelas mellan prov och verktyg. [Andelen kan variera](https://www.mdpi.com/1996-1944/17/5/1078). |
| `@tryckprov kvarts 0,05` | [Elastisk deformation längs kristallens c-axel](https://duffy.princeton.edu/sites/g/files/toruqf616/files/wang_pcm_15_revised.pdf#page=4), upp till 0,1 %. Sprickor och brott ingår inte. |
| `@tryckprov vatten 2` och `@tryckprov havsvatten 2` | Sluten cylinder med fast tvärsnitt, upp till 3,5 %. EOS-80 ger övertrycket vid konstant temperatur. Vid 2 % blir det cirka 46,7 MPa i sötvatten och 50,3 MPa vid praktisk salthalt 35. |

[Press It All](https://github.com/saturndec/press-it-all) gav inspiration till försöket. Logiklabb använder en egen beräkning utan importerad spelkod. Procentspärrarna avgränsar modellen och säger inget om säkra belastningar i verkliga material.

### Skärpedjup vid stranden

Öppna `@strand` i den levande vyn. Gå ned till vattenlinjen, titta snett mot sanden och närma dig en snäcka. Hjulet flyttar kameran i fri vy. `@zoom 3` ger tre gånger större avbildning från samma plats. Då ligger föremålen kvar i samma perspektiv. Vid ett avlägset motiv ovanifrån väljer automatiken motlut för en miniatyreffekt.

| Kommando | Verkan i markvyn |
| --- | --- |
| `@objektiv` · `@objektiv återställ` | Visa eller återställ inställningarna. Kommandona fungerar även när visningsprocessen står på paus. |
| `@zoom 2` · `@zoom 1` | Optisk förstoring 1–6×. Terräng, djup, himmel och spegling använder samma bildutsnitt. |
| `@fokus 0,6 m` · `@fokus auto` | Ställ in avståndet längs kamerans framåtriktning vid bildens mitt, eller ta medianen av nio djupvärden. |
| `@tilt -3°` · `@tilt 0` · `@tilt auto` | Styr objektivets lutning inom ±8°. Noll ger ett skärpeplan parallellt med sensorn. |
| `@shift 15 %` · `@shift 0` | Förskjut bildutsnittet uppåt eller nedåt med upp till 35 % av bildhöjden utan att vrida kameran. |
| `@bländare 2,4` · `@bländare 11` | Lägre tal ger större öppning och mer oskärpa utanför planet. Intervallet är f/1,4 till f/22. Exponeringen hålls separat. |

[Objektivlutning](https://cdn.cambridgeincolour.com/tutorials/tilt-shift-lenses2.htm) och [förskjutning](https://cdn.cambridgeincolour.com/tutorials/tilt-shift-lenses1.htm) påverkar olika led i projektionen. Modellen använder en 36 mm bred sensor, en tunn lins och ett skärpeplan enligt Scheimpflugs princip. För en stråle med lutning **q** från linsens centrum är skärpeplanets inversa djup `D(q) = Dmitt + g·(q − qmitt)`. Linsnormalen dividerad med brännvidden är `(g, 1/v + D(0))` där v är avståndet till sensorn. Oskärperadien på sensorn i första ordningen är `v f |1/z − D(q)| / (2 N)` för bländartalet N. I närbilder följer automatiken en del av underlagets lutning. Korndetaljen filtreras efter projicerad yta över hela stranden.

Realtidsbilden använder tolv till tjugofyra prov över öppningen och mjuk begränsning mot åtta bildpunkters oskärperadie före luft och rörelseoskärpa. Djupbufferten visar främsta synliga ytan. Dolda motiv, genomskinliga skikt, diffraktion och ett verkligt objektivs optiska fel kan därför avvika. Den lilla stillbilden före spelstart och rymdatlasen har egna projektioner.

Tre provbilder från visningsprocessen i 1280 × 720 visar [strandkanten](docs/LOGIKLABB-192-strand.jpg), [samma kameraställe med 2× zoom](docs/LOGIKLABB-192-zoom.jpg) och [bryggan från ovan med 3,2× zoom och 12 % förskjutning](docs/LOGIKLABB-192-brygga.jpg). Jämför hur skärpan följer bryggans längd medan för och akter i båten ligger på andra avstånd.

### Färgspill i 3D

Stå vid bryggan i `@strand`. Från sidan syns ljuset under brädorna och hur seglets färger påverkar omgivningen. Ta sedan samma utsnitt genom `@zoom 3`. Vid ett tidshopp uppdateras solprojektionen också när solen byter riktning på oförändrad höjd.

Kamerans djup och solens djup ger två vyer av ytorna. Motorn beräknar hur stor del av varje riktning en närmare yta täcker, räknar dess färg en gång och söker i återstående rymdvinkel efter solbelysta ytor. Två överlappande avståndsintervall delar samma ljusbidrag. På kort avstånd får provpunkternas läge större vikt och på långt avstånd vägs fler ljusriktningar samman. Djupskillnader begränsar blandningen över silhuetter. Ljuset når objektivet före skärpedjup och rörelseoskärpa.

Detta är en diffus studs i linjärt RGB utifrån den befintliga materialberäkningen. Stegen når ungefär nio meter. Det finns ingen information om ytor som båda vyerna missar. Smala hinder, genomskinliga skikt och rörliga objekt utanför kameran kan därför ge fel. Solvyn innehåller fast geometri. Havets spegling, ljusfläckarna på botten, moln och stjärngas har egna beräkningar.

### Ljuset i sanden och vattnet

1. Öppna `@strand`. Prova `@spektrum vatten 5 m 45°`. Flytta reglaget eller klicka i kurvan. Tryck på **Prova våglängd**. Jämför hur stor del av blått respektive rött ljus som finns kvar i strålen efter samma väg i rent vatten. Vinkeln mäts i luft från normalen. Vid 550 nm återstår cirka 73 % i det här exemplet.
2. Jämför `@kurva spektrum sand` och `@spektrum våt sand`. Kurvorna bygger på två verkliga USGS-prov. Knappen byter belysning i den levande strandvyn. Färgrutan anger provets sRGB före spelets exponering. Ett alternativ är `@ljus 455 nm` följt av `@ljus 625 nm`. `@ljus sol` återställer standardljuset.
3. Prova `@ljus 2800 K`, `@ljus d65`, `@ljus väte`, `@ljus helium`, `@ljus natrium`, `@ljus kvicksilver` och `@spektrum sol`. Temperaturvalet beskriver ett svartkroppsspektrum. `@ljus 0 K` släcker provbelysningen. Varken klockan, vädret eller vattentemperaturen påverkas. Källornas relativa exponering hålls jämförbar.
4. Kurvorna kan läsas i alla vyer. Prova `@spektrum is 1 cm`, `@spektrum guld`, `@spektrum Europa` och `@spektrum Neptunus`. Geometriskt albedo gäller en hel belyst skiva vid full fas. Luckor vid kanten av en mätserie markeras i kurvan. När en färg behöver hela det synliga området används en skattning från kanten.

471 våglängder mellan 360 och 830 nm vägs med CIE 1931. Provet för vatten använder Fresnels ekvationer vid första ytan och Beer–Lamberts lag längs angiven inre ljusväg. I strandvyn tillkommer brytning, bottensvar, spridning och ytreflexer. Havet vid jordytan använder en egen tabell för längre ljusvägar. Partikelhalt och blandningen av mineral är antaganden. För äldre bildmaterial utan mätserier används en approximation med tre färgkanaler, även för självlysande detaljer i ljusprovet. Stjärnor får termisk färg från temperatur, planeter och månar med mätserier har ett spektralt skivvärde. Mikrovyn visar enskilda tillstånd. I landskapet beskriver mätvärden och modeller stora mängder materia tillsammans. Se [mätserier och bearbetning](tools/world/SURVEY-CREDITS.md#light-and-matter).

### Vind och regn vid bryggan

Öppna `@strand` och välj `@regn`. Jämför vattnet under bryggan med ytan strax intill. Bryggan stoppar direkta regnringar och lövverk släpper igenom en del av regnet. Svall och kölvatten kan fortfarande passera. Växla till `@klart` för att se var vinden krusar vattnet.

[WateryJS](https://github.com/maxliebscher/WateryJS/blob/main/src/weather.js#L34-L99) gav idén att väga in hur långt vinden blåst över fritt vatten. GG läser fyra punkter i sitt eget höjdfält, upp till ungefär 5,6 meter mot vinden. En strand i vägen ger lä och de korta vågorna växer till igen över öppet vatten. Det är en lokal uppskattning av ytans krusningar. Den ändrar varken vattenmängden eller de beräknade långa vågorna.

### Hur långt beräkningen bär

- **Vatten.** En modell för avrinningsområdet bokför regn, snö, markvatten, grundvatten, avdunstning, utlopp, salt och värme. Vågor beräknas på ett lokalt rutnät. Avstånd från en flodmitt, antagen bredd och längsprofil ger en bädd där sjömätning saknas. Provet är förenklat och olämpligt som beslutsunderlag vid översvämning eller för sjöfart.
- **Arkiv.** SMHI:s stationsserier förankrar tre svenska sjöområden. På andra platser används bland annat månadsfält från NCEP/NCAR. Prognosen anpassar flera ledtider, väljer blandning med oförändrat värde på en senare delserie och mäter felet på en ytterligare, avskild tidsperiod. Ett 80-procentigt intervall är kalibrerat på tidigare fel. Prognoserna överlappar i tid och är inte oberoende försök.
- **Vänd tiden.** En registrerad händelse kan spelas om från sparade tillstånd. Det gäller till exempel en ändring av värmeflödet. Den diskreta gravitationsmodellen för nätet har heltalssteg som kan köras åt båda håll. Förlust av värme, blandning och ännu okända begynnelsevillkor kan inte återskapas ur en enda observation.
- **Kosmiska nätet.** DESI, 2MRS och Cosmicflows-4 ger riktningar och avstånd med olika urval. Plancks linsning ger en samlad effekt längs synlinjen. Flera möjliga tredimensionella fördelningar ryms i samma observation. Modellens hela klot är ett försök att fylla luckorna. Avvikelsen där observationer finns kan mätas genom att undanhålla data.
- **Tidsgräns.** Vid noll förfluten modelltid går skalfaktorn till noll. Storheter som saknar ett ändligt värde där visas som obestämda. Den allra första delen är en extrapolering. Modellen kan inte avgöra vad som föregick denna gräns.

- **Flödesvägar.** SMHI:s vattendragslinjer ger en riktad karta över svenska vatten. Höjdprofilen är anpassad för sammanhängande fall vid jämvikt. Verkligt vatten kan även gå baklänges. För mynningar beräknas ett utbyte med ett djupare, saltare lager. Historiska prov ger lokala referenser där sådana finns. Varken flödesvägen eller djupkartan lämpar sig för navigering.
- **Stjärnor.** MIST ger temperatur, massa, radie, sammansättning och fusionsenergi över tid för en fast metallhalt. Spåret slutar vid sista tillgängliga utvecklingspunkten. För solen avviker modellens råa ljusstyrka vid referensåldern med cirka 10,6 procent. Utvecklingen av radien och den utstrålade effekten förankras i referensvärden för solen, Proxima och Sirius A. Den aktuella solens djupberäkning använder B23. Ingen unik födelsetid kan läsas av ur färg och ljusstyrka.

### Vad kartprojekten bidrog med

Jag gick igenom 18 projekt, deras filträd och utvalda källfiler. Det finns en viktig skillnad mellan kartdata, verktyg som bearbetar geometri och program som visar ett resultat. Logiklabb använder kartmaterial från Natural Earth och egna beräkningar. Ingen programkod har kopierats och kartan behöver ingen extern karttjänst under en flygning.

| Projekt | Nytta för samma jordmodell |
| --- | --- |
| [Natural Earth](https://github.com/nvkelso/natural-earth-vector) | Öppna vektordata för land, öar, sjöar, floder, glaciärområden och hav. Djupkurvorna är glesa. NOAA:s ETOPO ger ett sammanhängande höjdfält även mellan kurvorna. |
| [H3](https://github.com/uber/h3) och [MapLibre GL JS](https://github.com/maplibre/maplibre-gl-js) | Områden som går förbi 180° och återanvändning av kartblad på andra sidan datumgränsen. Behåll de befintliga bladen i grader så att mark och vatten delar koordinater. |
| [Turf](https://github.com/Turfjs/turf), [OSRM](https://github.com/Project-OSRM/osrm-backend) och [Leaflet](https://github.com/Leaflet/Leaflet) | Avstånd till närmaste punkt på ett linjestycke och klippning mot kartkanten. Det gör flodbanker och avstånd användbara också när närmaste hörn ligger långt bort. Bilrutter ger ingen uppgift om flödesriktning. |
| [Cesium](https://github.com/CesiumGS/cesium), [OpenLayers](https://github.com/openlayers/openlayers) och [BlenderGIS](https://github.com/domlysz/BlenderGIS) | Beräknade avstånd på ellipsoiden, bågar och skillnaden mellan geodetiska koordinater och skärmkoordinater. |
| [NASA AMMOS 3DTilesRendererJS](https://github.com/NASA-AMMOS/3DTilesRendererJS) och [OpenFreeMap](https://github.com/hyperknot/openfreemap) | Välj detalj efter vad som kan ses, förbered kartblad och låt nyligen använda blad ligga kvar. Ett stort 3D- eller kartserverpaket behövs inte här. |
| [OSMnx](https://github.com/gboeing/osmnx) | Bevara ändpunkter och förgreningar vid förenkling. En korsning i en plan bild är otillräcklig för att koppla två vattendrag hydrauliskt. |
| [kepler.gl](https://github.com/keplergl/kepler.gl), [D3](https://github.com/d3/d3) och [Remotion](https://github.com/remotion-dev/remotion) | Tidsmarkör, mätserier och explicita regler vid ändpunkter. Framtida prognoser och luckor i mätserien måste synas i diagrammet. |
| [cobe](https://github.com/shuding/cobe), [prettymaps](https://github.com/marceloprates/prettymaps) och [MapToPoster](https://github.com/originalankur/maptoposter) | Belysning, lagerordning, kontrast mot vatten och läsbara namn vid olika kartskalor. Dekorativa prickar på en glob tillför inga observationer. |

[Källor och upplösning för Logiklabb](tools/world/SURVEY-CREDITS.md).

## Från en sten till en solstorm · 191

**En plats, olika avstånd.** Flyg från `@strand` upp genom molnen. `@moln` och `@molnkant` ger två vinklar på samma luft över kusten. Prova kommandona ett i taget.

| Plats | Prova | Vad som ska hända |
| --- | --- | --- |
| `@strand` | `@tryck 1020 995 0 293`, sedan `@tryck 1020 995 85 293` | Samma tryckskillnad, först torr luft, sedan fuktig. De fyra talen är högre och lägre tryck i hPa, relativ fuktighet i procent och temperatur i kelvin. |
| `@strand` eller `@yta jorden` | `@åska`, vänta en urladdningsperiod, `@klart` | Starta och avsluta väderprovet. Texten visar uppvind, blandfas och om fältet kan nå urladdningsgränsen. |
| `@strand` | `@brasa ved 2 16 21`, sedan `@brasa` | Tänd ett nytt prov med 2 kg ved, 16 % vatten av våtvikten och 21 volymprocent syre. Läs av återstående torrsubstans, effekt och energi. Jämför med `@brasa kol 2 16 21`, `@brasa halm 2 16 21` och `@brasa ved 2 16 0`. |
| `@strand` | `@gräv`, flytta dig ett steg, `@släpp` | Flytta sand. Prova `@sten` följt av `@kasta` från samma plats. En tillräckligt hård träff kan krossa den mindre stenen. |
| `@yta månen` | `@skala 8 m`, klicka två gånger på olika markpunkter | Ta upp och lägg ned material. `@lavin` och `@lera` lägger till lika stora provvolymer med olika rasvinkel. `@återställ mark` rensar den lokala arbetsytan. |
| `@yta månen` efter återställning | `@komet 20 20` | Beräkna den första kratern efter ett lodrätt nedslag. Talen är diameter i meter och hastighet vid marken i km/s. |
| `@jorden 67.84 20.22` | `@geologi`, `@geologi 57.63 18.3` | Läs berggrund, jordart och närmaste registrerade mineralförekomst inom 5 km där det finns underlag. |
| `@yta jorden` | `@skala 1 m`, `@skala 1 µm`, `@skala 1 nm`, `@skala av` | Ändra fältbredd, använd hjulet för att zooma och återgå till flygning. I vatten visas bland annat en långsam jämförelse av våglutningar och ett molekylprov. |
| `@månar saturnus` | `@yta s/2023 s 63`, `@tid +1` | Besök en liten måne och flytta banmodellen i tiden. Katalogen har 115 månar hos Jupiter, 293 hos Saturnus, 29 hos Uranus och 16 hos Neptunus, plus Månen, Phobos och Deimos. |
| `@solstorm` | Följ solranden i cirka 20 sekunder | Se ett återkommande modellutkast med 60 gånger snabbare tid. Jämför med `@solfläck` och `@plasma 100`. |

### Vad som är mätt och vad som beräknas

- **Luft och vatten.** Över hemvärlden beräknas kondensation i lyft luft med varierande fukt och inblandning av torr luft. Finare virvlar följer vindfältet. På håll samplas en filtrerad version av samma droppvolym. Is på hög höjd beror på mättnad över is längs siktlinjen. Jorden har en egen klimatmodell. Vågornas riktningar och faser är reproducerbara, så att samma tid ger samma vågor.
- **Laddning.** I åskprovet ger tryckskillnaden en antagen uppvind. Underkylda droppar och is representeras med en blandfas. Lika stora motsatta laddningar separeras, läcker tillbaka och urladdas vid ett antaget tröskelfält. På solen kan elektroner och joner driva en ström i ett nästan neutralt plasma. Bågarna följer ett analytiskt magnetfält. En antagen andel av fältenergin ger utkastets hastighet. Det här är styrda prov, inga prognoser.
- **Förbränning.** Den stora strandbrasan använder bränslets värmevärde, torkningsenergi och syretillförsel. Energiflödet styr ljus, lågans utbredning och gnistor. Sotutbytet styr röken. Facklorna har egna små bränslemängder. Den fristående scenen `@eld` har en egen modell.
- **Underlag och rörelse.** Jordens kartor anger översiktliga ämnesklasser. Korn, hållfasthet och densitet är modellvärden. Hemstranden är fiktiv. En arbetsyta har 65 × 65 provpunkter och upp till 32 stenar. Lokala ändringar lever under besöket. Ras omfördelar volym. Kraterprovet flyttar material till kanten och beräknar varken inflygning genom atmosfären eller global deformation.
- **Skala och banor.** Kamerans fältbredd är oberoende av bildens pixelantal. Vattenprovet, väteatomens 1s-täthet och `@skala planck` är märkta jämförelser. Ingen uppmätt atomkarta följer av en geologisk karta. Positionerna för 455 månar räknas fram från JPL:s medelbanelement. S/2009 S 1 har en antagen cirkelbana i B-ringen. Flera radier är grova uppskattningar.

[Källor, upplösningar och beräkningsantaganden](tools/world/SURVEY-CREDITS.md).

<details>
<summary>Verifiering av Desktop 191 i PowerShell</summary>

22 beräkningsprov och fem grafikprov gick igenom efter rättning. Först valde molnvolymen 960 × 540 från marken i stället för 576 × 324. Efter justering av höjdvillkoret gick det provet och de berörda omproven igenom med samma krav. Molnkanten kontrollerades i fem bildrutor. En separat bildjämförelse på stranden visade släckt eldstad vid 0 % syre och tända facklor med egen lufttillförsel. Provet avser lokala förhållanden. Det mäter ingen verklig brand.

Kör från projektroten med samma urval. Temporära bilder sparas inte.

```powershell
$env:GG_TEST_AQUARIUS='1'
$cpu = @'
planet_geology_lens_and_moving_sediment planet_ground_atlas_and_transport
planet_matter_exchange_and_energy planet_flight_controls_moon_shapes_and_boost
planet_light_gravity_and_reversible_orbits island_relief_walk_flight_and_steering
island_wakes_are_local_conservative_and_clocked
island_water_column_transport_and_shore_memory island_coast_and_water_are_world_fixed
island_wave_worker_finishes_before_buoyancy island_wave_flux_and_coast_response
planet_fuel_and_cloud_water planet_electric_weather_and_corona
planet_participating_matter island_cloud_projection_tracks_both_eyes
planet_single_weather_and_reflection_budget
planet_stellar_positions_and_constellation_flight planet_light_pass_and_baked_sky
planet_continuous_space_and_gas_reuse planet_camera_batches_and_rain_targets
planet_wolf_capture_and_storm_cache planet_distance_atlas_and_flight
'@ -split '\s+' | ForEach-Object { 'tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_' + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -q @cpu
$env:GG_TEST_AQUARIUS=$null
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$gpu = @'
planet_surface_motion planet_cloud_edge planet_approach_in_game_document
planet_native_cloud_resolution planet_flight_budget
'@ -split '\s+' | ForEach-Object { 'tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_' + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -v @gpu
```

</details>

## Hav, luft och gas i rymden · 190

Prova **`@yta jorden`** och sedan **`@hav`**. Jämför `@hav 4 35` med `@hav 30 35` för att ändra temperaturen vid samma salthalt. Jämför sedan med `@hav 30 0` för sötvatten. Siffrorna anger startvärden i °C och g/kg. **`@hav auto`** återställer lokala modellvärden. Över land visar kommandot ett referenshav. Himlen över land använder den lokala luftmodellen.

| Prova | Vad du kan följa |
| --- | --- |
| `@hav` och `@tid +1` | Ändrad belysning och månposition, vind, nettoavdunstning, ström i tre skikt, jämviktstidvatten och uppskattad molnbas |
| `@strand` | Hemvärldens vind, rök och små vågor. Den här fiktiva kusten har egna vattenvärden. |
| `@orion a` och `@gasdata` | Gravitation och lokalt gastryck i tre upplösningar. HOPS-370 värmer gasen i modellen. |
| `@solfläck`, `@plasma 10` och `@plasma 100` | Magnetisk och elektrisk energi i solens två ytskikt, strålning, fusionsekvivalent samt ett separat vågprov vid vald frekvens i GHz |
| `@bindningar 293` | Tre isolerade molekyldynamikprov. Jämför energidrift och vätebindningar i temperaturintervallet 250–350 K. |

### Hur beräkningarna hänger ihop

**Från ljus till hav och moln.** Stjärnans effekt och avstånd ger instrålningen. Solhöjd, atmosfär och en antagen temperaturskillnad ger ett tryckdrivet vindbidrag. Havssnittet har två kolumner 12 km från varandra med skikt på 12, 48 och 140 m. Tätheten följer temperatur och salthalt. Värme från ovan och underifrån, vindstress, tryck, jordrotation, blandning och motström påverkar två timmars respons i 60 steg. Det är en lokal beräkning för det valda läget. Den driver inga globala strömkartor och förutsäger inget hamntidvatten. Den fasta vattenvolymen innebär att avdunstat vatten bokförs separat utan att ändra salthalten.

Hav och luft utbyter värme och vattenånga. En stigande luftvolym kyls. Där vatten kondenserar frigörs värme. 25 höjder upp till 4,8 km bestämmer hur mycket ljus dropparna släcker. Renderaren beräknar ljusets väg genom samma tredimensionella moln mot solen och mot kameran. Utgångsfuktigheten 76 %, dropparnas effektiva radie 10 µm, molnens småskaliga fördelning, förenklad dämpning per färgkanal och en bottenvärme på upp till 0,09 W/m² är modellval. Vid vattenytan påverkar ström, djup, ytspänning och viskositet vågorna. Brutna strålar dämpas genom vattenlagren. Temperatur och salthalt för brytningsindex begränsas till 30 °C och 35 g/kg.

**Från gas till stjärnor.** Luft och molekylgas använder samma samband mellan temperatur, molmassa och tryck per densitet. I Orion A får varje cell ett temperaturvärde från en antagen bakgrund på 15 K och strålningsjämvikt med HOPS-370. Ett enda steg beräknar hur tryckskillnader och gravitation flyttar gas mellan celler. Övriga modellerade stjärnbildningsområden använder fortfarande lokala uppskattningar av Jeansmassan. Ingen fullständig tidsutveckling av en galax härleds ur en himmelsbild.

**Energi och laddning.** Solens referenseffekt motsvarar ett antal ppI-cykler per sekund efter neutrinoavdrag. Detta är en stationär jämförelse. Fotosfärens simulering har en separat termisk rand. Plancks lag, Wiens lag och Stefan–Boltzmann ger spektral radians, toppvåglängd och utstrålat flöde. Ett tvärgående Maxwell–Drude-prov startar med 1 V/m och omvandlar elektronernas rörelseenergi till värme vid kollisioner. Kollisionstalet är ett antagande. Gränsfrekvens och grupphastighet anges separat för kall kollisionsfri plasma.

I energijämförelsen summeras rörelseenergi och fältenergi i en lokal referensram. Den följer idén om bokföring i TSEU-underlaget. Den partiella summan delad med c² får inte adderas till en redan uppmätt gravitationsmassa. Allmän relativitet kräver ytterligare villkor för global massa och Maxwellfältet kräver en egen laddningsström. Modellen löser varken de fullständiga Einstein–Maxwell-ekvationerna eller kvantfältteori.

**Molekyler.** Integratorn använder 300 steg à 0,1 fs för två flexibla vattenmolekyler och ett jonpar, fyra kopparatomer respektive en vätgasmolekyl. Vätebindning räknas geometriskt. Laddningarna står redan för dipolernas växelverkan. Havets materialvärden kommer från empiriska samband. De korta molekylproven beräknar inte havets egenskaper.

[Källor och antaganden](tools/world/SURVEY-CREDITS.md#air-water-and-energy--190) · [Materialberäkning](qml/components/engine/RelationCloudMatter.js) · [Molekylprov](qml/components/engine/RelationCloudBonds.js) · [Plasma](qml/components/engine/RelationCloudPlasma.js)

### Kontroll av 190

Första körningen visade tre fel. Vindens integrerade läge avvek med en avrundningsenhet efter återspolning, en avståndsfunktion saknades i ytrenderingen och första vändningen mot solens riktning gav ett intervall på 1 bild/s. Vindens medelförflyttning beräknas nu direkt vid vald belysning. Renderaren återanvänder samma stjärnavstånd för ljus och väder. Orion A förbereds i bakgrunden och de färdiga gasvolymerna överförs till renderaren.

Efter riktade omprov har 24 logikprov och sex WebGL-prov gått igenom. På sista rutten från stranden via solen till Orion gav de tolv mätintervallen 51–57 bilder/s vid 1280 × 720, med GPU-medianer på 1,57–3,56 ms. Vid 480 × 270 gav 4 → 30 °C med oförändrad salthalt en medelskillnad på 0,39 av 255 steg per färgkanal. Vid 4 °C gav 35 → 0 g/kg en skillnad på 0,34 steg. Bilderna visar att indata påverkar renderingen. Provet mäter varken överensstämmelse med uppmätt väder eller prestanda i 4K. Inga rådata från provkörningarna behövs.

Kör följande i PowerShell från projektroten med Node, den lokala Pythonmiljön och Aquarius. Temperatur, salthalt, vind och bottenvärme varieras var för sig. Kontrollerna omfattar bland annat värmebalans, nettotransport, gasmassa, elektromagnetisk energi, rörelsemängd, rörelsemängdsmoment och laddning i de avgränsade försöken.

```powershell
$env:GG_TEST_AQUARIUS='1'
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$test='tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_'
$cases='planet_ground_atlas_and_transport planet_flight_controls_moon_shapes_and_boost planet_light_gravity_and_reversible_orbits planet_distance_atlas_and_flight planet_cosmos_ranges_and_observations planet_continuous_space_and_gas_reuse planet_stellar_positions_and_constellation_flight planet_habitats_hunts_and_bands planet_outer_survey_to_photosphere planet_steered_flight_from_coast_to_distant_star planet_deep_galaxy_flight planet_nebula_atlas_and_stellar_birth_sites island_wave_worker_finishes_before_buoyancy island_coast_and_water_are_world_fixed island_water_column_transport_and_shore_memory island_wave_flux_and_coast_response planet_image_volumes_and_rider_joints planet_geodesics_relief_and_camera planet_resident_skins_and_surface_atlas island_relief_walk_flight_and_steering planet_matter_exchange_and_energy planet_orion_mass_and_tracers planet_single_weather_and_reflection_budget planet_rewind_and_branch_across_schedules_and_contact_poses'.Split(' ')
$checks=$cases | ForEach-Object { $test + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -q @checks
$gpu='tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_'
$graphics='planet_flight_budget planet_surface_motion nebula_volume_and_plasma planet_approach_in_game_document solar_exposure planet_cloud_edge'.Split(' ') | ForEach-Object { $gpu + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -v @graphics
```

## Från havet till solfläcken · 189

Skriv `@solfläck` för att se solens fotosfär. Prova `@plasma` för att jämföra två magnetfält i samma gasmodell. `@fysik` visar lokala beräkningar vid ditt aktuella mål.

| Solfläck | HH 30 | Sagittarius A* |
| --- | --- | --- |
| [![Solfläckens mörka kärna och omgivande stråk](docs/LOGIKLABB-189-solflack.jpg)](docs/LOGIKLABB-189-solflack.jpg) | [![Skiva, jetstrålar och molekylvind](docs/LOGIKLABB-189-hh30.jpg)](docs/LOGIKLABB-189-hh30.jpg) | [![Ljusböjning runt ett svart hål](docs/LOGIKLABB-189-sgr.jpg)](docs/LOGIKLABB-189-sgr.jpg) |
| `@solfläck` | `@hh30` | `@sgr` |
| [![Hav i solljus](docs/LOGIKLABB-189-hav.jpg)](docs/LOGIKLABB-189-hav.jpg) | [![Månterräng](docs/LOGIKLABB-189-manen.jpg)](docs/LOGIKLABB-189-manen.jpg) | [![Modellbebyggelse vid Londons koordinater](docs/LOGIKLABB-189-london.jpg)](docs/LOGIKLABB-189-london.jpg) |
| `@yta jorden` | `@yta månen` | `@jorden london` |

De sex bilderna är tagna direkt i WebGL-renderaren i 768 × 432 utan gränssnitt. Ljuset, himlen och materialen är beräknade vyer. [Källor, urval, licenser och bearbetning](tools/world/SURVEY-CREDITS.md#surface-sun-and-stellar-outflow-models--189).

### Att flyga och undersöka

- **Jorden.** `@strand` ligger kvar på den fiktiva hemvärlden. `@jorden` går till solsystemets jord. Ange en ort med `@jorden tokyo`, land med `@jorden london,gb` eller latitud och longitud med `@jorden -33.86 151.21`. Det finns 172 450 ortsposter från GeoNames och 652 430 regionala vägsegment från Natural Earth. Kvarter, hus och trafik är modellerade. Vid `@stockholm` används dessutom 77 byggnadskonturer och 221 väg- och gångstråk från [© OpenStreetMap-bidragsgivare](https://www.openstreetmap.org/copyright) i ett begränsat utsnitt.
- **Ytor.** Följ målet med W och Shift eller gå direkt till `@yta mars`, `@tycho`, `@yta jupiter`, `@yta ceres`, `@yta vesta` eller `@yta trappist-1 e`. Alt ger finstyrning. Ctrl sänker höjden vid en ort. S backar från ytan och Space stiger. På gasjättar flyger du över moln och vid stjärnor över ett strålande skikt. Närterräng och styrning använder samma höjdfunktion. Hus och bilar är visuell bebyggelse utan egna kollisioner.
- **Banor och ljus.** `@tid spela`, `@tid stopp`, `@tid bakåt`, `@tid +30` och `@tid 0` styr planetklockan. År 2000 är referens och 1800–2050 är styrningens intervall. Planetbanor, rotation och belysning beräknas för vald tid. Månfaser i banan, exoplaneternas startlägen och flera rotationsaxlar är uppskattade. Solsystemets gemensamma förflyttning relativt övriga stjärnor är en linjär approximation.
- **Gravitation.** Prova `@sgr`, `@m87` och `@kvasar`. Strålar i en Schwarzschildmodell böjer bilden av det tillgängliga bakgrundsfältet. Modellskivan har riktningsberoende ljus och rödförskjutning. Underlaget för bakgrunden tar slut utanför synfältet. Vid infångning stannar vyn och S återställer spelaren utanför horisonten. `@vitt hål` visar ett hypotetiskt omvänt flöde vid samma källa.
- **En ung stjärna.** Vid `@hh30` syns en stoftskiva, en pulserande jet och en bredare vind. Modellen använder 0,45 solmassor, en vald jethastighet på 150 km/s och molekylvind på 9,3 km/s. Formen och färgerna är en tolkning av observationerna.

### Vad som simuleras

**Solens plasma.** Fusionen i [solens inre](https://solarscience.msfc.nasa.gov/interior.shtml) är energikällan. Ytberäkningen använder ett värmeflöde underifrån. Två lokala volymer på 40 × 40 × 8 celler jämför 0,005 och 0,20 tesla. Cellbredden är 100 km. Varje steg på sex sekunder beräknar flytkraft, magnetisk spänning, tryckutjämning, värmetransport och strålningskylning. En bakgrundstråd packar 24 ögonblick över 432 sekunder i en volymtextur på 1 228 800 byte. Renderaren interpolerar i rum och tid, blandar över skarven och skalar försöket för andra stjärnor. Färgskala, solfläckens kontur och dess temperaturunderskott är modellval. Hela stjärnans inre, enskilda kärnreaktioner och en självutvecklande magnetisk dynamo ingår inte.

**Elektriska fält.** `@plasma` visar bland annat det elektriska fältets effektivvärde från E = −v × B samt rörelseenergi per volym. `@plasma 10` och `@plasma 100` jämför vågor vid 10 och 100 GHz. En separat beräkning ger elektronernas tröghetsberoende respons med relativ permittivitet εᵣ = 1 − (fₚ/f)² för ett kallt, kollisionsfritt plasma. Den antagna elektrontätheten 10¹⁹ m⁻³ ger en gränsfrekvens kring 28,4 GHz. Approximationen bortser från magnetisk anisotropi och används som diagnostik. Ljus kan också färdas genom vakuum.

**Atmosfär och vatten.** För jorden, Mars, Venus, Titan och de fyra gas- och isjättarna ingår referensvärden för atmosfären. Solhöjd, latitud, höjd över ytan och väg genom gasen påverkar olika delar av modellen. Vind och temperatur är förenklade uppskattningar. `@meteor` visar en modellerad meteoroid med luftmotstånd och massförlust. Ett vågspektrum med tolv riktningar och frekvenser ger svall på jorden och vid hemkusten. Reflexerna beror på våglutning, synvinkel och solriktning. [Gelatin](https://github.com/IanCadle/gelatin-ultra-water-native) och [Ocean WASM](https://tympanus.net/codrops/discover/ocean-wasm/) var tekniska referenser.

### Kontroll av 189

Ytprovet för version 191 går igenom 8 planeter, 456 månar, 5 dvärgplaneter, 1 023 asteroider och 5 595 exoplaneter. Det kontrollerar att startläget ligger ovanför respektive yta. För jorden, månen och Mars används globala medelhöjder per 20 bågminuter. Småskaliga höjder, andra kroppars terräng och större delen av bebyggelsen är simulerade. Provet fastställer inte varje kropps verkliga topografi.

I de 20 logik- och styrproven ingick även manuell inflygning och reträtt. Fem grafikprov gick igenom med Aquarius och WebGL2. Ytprovet jämförde slutbilden i 480 × 270. Solfläcken ändrades i genomsnitt 15,52 steg per färgkanal på skalan 0–255 mellan 1 och 200 s och 0 steg vid återgång till 1 s. Havet ändrades 17,45 steg. Flygprovet i 1280 × 720 mätte medianer under 5 ms på GPU:n. Ett intervall vid den första kameravändningen föll till 1 bild/s med kall shadercache. Mätningen avser hela intervallet inklusive väntan. Testerna täcker varken alla rutter eller hela programmets minnesåtgång.

Kör från projektroten i PowerShell med den lokala testmiljön och Node på PATH.

```powershell
$env:GG_TEST_AQUARIUS='1'
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$test='tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_'
$cases='planet_ground_atlas_and_transport planet_flight_controls_moon_shapes_and_boost planet_light_gravity_and_reversible_orbits planet_distance_atlas_and_flight planet_cosmos_ranges_and_observations planet_continuous_space_and_gas_reuse planet_stellar_positions_and_constellation_flight planet_habitats_hunts_and_bands planet_outer_survey_to_photosphere planet_steered_flight_from_coast_to_distant_star planet_deep_galaxy_flight planet_nebula_atlas_and_stellar_birth_sites island_wave_worker_finishes_before_buoyancy island_coast_and_water_are_world_fixed island_water_column_transport_and_shore_memory island_wave_flux_and_coast_response planet_image_volumes_and_rider_joints planet_geodesics_relief_and_camera planet_resident_skins_and_surface_atlas island_relief_walk_flight_and_steering'.Split(' ')
$checks=$cases | ForEach-Object { $test + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -q @checks
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_surface_motion tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_nebula_volume_and_plasma tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_approach_in_game_document tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_solar_exposure
```

## Orion A från tre håll · 188

Börja vid [`@orionfilament`](docs/LOGIKLABB-188-filament.jpg) för att se hela gasryggen. [`@orion a`](docs/LOGIKLABB-188-orion.jpg) tar dig till OMC-2. [`@orionsida`](docs/LOGIKLABB-188-sida.jpg) och [`@orionbak`](docs/LOGIKLABB-188-bak.jpg) flyttar kameran ett kvarts respektive ett halvt varv med samma avstånd till centrum. Håll **Alt** och flyg med **W** för att komma [in i gasen](docs/LOGIKLABB-188-inuti.jpg). Jämför `@filter` och `@gasdata` på samma plats. Siktets mål kan ligga långt bakom Orion.

**Det som styr formen.** De 16 medelavstånden längs Orion A bygger på unga stjärnor i [Großschedl m.fl., tabell 2](https://arxiv.org/abs/1808.05952). I den norra delen ingår sju riktningar och uppskattade massor för gashöljena från [Bouvier m.fl., tabell 2](https://www.aanda.org/articles/aa/pdf/2020/04/aa37164-19.pdf#page=5) och fem observationscentrum från [VANDAM I, tabell 1](https://doi.org/10.3847/1538-4357/ab498f). För de tolv riktningarna uppskattar vi djupet från OMC-2:s atlasavstånd och avståndsgradienten i fyra omgivande Gaia-intervall. De 29 unga stjärnorna är fortfarande modellstjärnor. De behåller sina adresser men har flyttats till sex områden längs gasryggen.

**Beräkning.** Vi använder en avrundad [radiell massprofil för filamentet](https://www.aanda.org/articles/aa/pdf/2021/07/aa38259-20.pdf#page=9). Att använda profilen även i svansen är ett antagande. Ett grovt rutnät och två finare områden med cellbredder på 1, 0,2 och 0,04 parsec följer samma bana. Det grövre nätets potential ger randvillkor till nästa. Massor i överlappande nät får därför aldrig summeras. Vi uppskattar stjärnmassor från katalogvärden och använder [VANDAM IV:s modell för HOPS-370](https://arxiv.org/abs/2011.01160) som inbäddad källa. Beräkningen omfattar 1 383 atlasobjekt och HOPS-370 i den stora volymen. I den minsta ingår 47 av atlasobjekten samt HOPS-370.

Motorn löser Poissons ekvation approximativt och beräknar ett massbevarande steg från vila med isotermt tryck, antagen ljudhastighet 0,23 km/s och ett modellintervall på 48 000 år. Klockan interpolerar inom detta steg. Utanför intervallet hålls ändlägena fasta. Det finns ingen uppmätt fullständig hastighetskarta, magnetohydrodynamik eller kosmologisk tidsutveckling i beräkningen. Övriga lokala nebulosor använder en linjär uppskattning av tidvattenkrafter där atlasen har källor.

**Ljus.** Strålen genom gasen väger samman tätheten mellan skalorna innan motorn beräknar absorption, spridning och emission. Stoft framför en ung modellstjärna dämpar dess ljus. Färgvikter från plåtarna och IR-, UV- och Hα-kartorna beskriver relativa signaler längs siktlinjer. Finstruktur, opacitet och färgskala är modellerade.

### Kontroll i 188

Tio modell- och navigeringstester och fem grafiktester gick igenom. Det nya testet för gasflöde hade först en namnkrock i testkoden, som rättades. Testet följer alla segment i de tre näten och kontrollerar att en förflyttad massa ändrar flödet åt rätt håll. Relativ skillnad i total gasmassa före och efter steget var under 0,0001 % i varje nät före bildkomprimering. Det testar massbalans, inte om den antagna tätheten stämmer med verkligheten.

Bilderna kommer från WebGL-passet i 960 × 540. Start och slut gav identisk bild vid ett helt varv med fasta kvartsvyer. I grafiktestet vid 640 × 360 var medelskillnaden per färgkanal mot startbilden 13,98 av 255 från sidan, 14,66 inifrån och 0 vid återkomst. I ett kort prov med 3840 × 2160 rapporterade Orion A 22 bilder/s. Första beräkningen av gasnäten tog cirka 0,9 s i ett separat Node-prov. De tre lagrade volymerna är sammanlagt cirka 4,22 MiB, exklusive arbetsminne för beräkning och grafik. Drivrutinen varnade för en möjlig överflödig NaN-kontroll.

```powershell
$prefix = 'tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_planet_'
$cases = 'orion_mass_and_tracers nebula_atlas_and_stellar_birth_sites uhd_cloud_tiles_and_flight continuous_space_and_gas_reuse distance_atlas_and_flight outer_survey_to_photosphere gaussian_field_registration deep_galaxy_flight light_gravity_and_reversible_orbits stellar_positions_and_constellation_flight'.Split(' ') | ForEach-Object { $prefix + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -q @cases
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$cases = 'nebula_volume_and_plasma planet_native_cloud_resolution planet_approach_in_game_document solar_exposure planet_flight_budget'.Split(' ') | ForEach-Object { 'tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_' + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -v @cases
```

## Moln, motljus och stoft · 187

Öppna `@strand` i Logiklabb. Prova `@moln` och `@dag`. Byt sedan till `@molnkant` och skriv `@skymning`. Vyerna ligger vid samma molnbank över havet. Flyg åt sidan med A eller D för att se hur öppningarna förskjuts. Vinden fortsätter att flytta molnen, så vänta dig olika konturer vid återbesök. Skriv `@klart` för att lämna regn eller dimma.

| [Dagsljus](docs/LOGIKLABB-187-moln.jpg) | [Låg sol](docs/LOGIKLABB-187-motljus.jpg) |
|---|---|
| ![Molnbanken sedd från sidan](docs/LOGIKLABB-187-moln.jpg) | ![Ljus i en öppning mellan två molntoppar](docs/LOGIKLABB-187-motljus.jpg) |

Ljusberäkningen utgår från samma idéer som i [Cloud Labs ljusmodell](https://github.com/lovisdotio/cloud-lab/blob/main/engine/trace.glsl). Kamerastrålen samlar upp ljus genom hela volymen. Nära varje prov följer en andra stråle solriktningen genom samma virvlar. Längre bort tar grövre prov och två förberäknade solhöjder över. Beräkningen väger in skymd himmel, framåtspridning, indirekt ljus och hur mycket av strålen som når kameran. I luften framför molnet bidrar upplysta partiklar till strålarna. Motorn dämpar samtidigt bakgrunden där molnet skärmar av solen. Nära molnet används 18 prov längs siktlinjen för detta och längre bort 9. Smala strålar kan därför bli mjukare än i referensen.

Kondensatet fördelas i 128 × 128 × 24 celler. Under sex inledande steg om sex sekunder flyttar flytkraft och blandning vatten mellan cellerna med bibehållen mängd. Därefter styr vind och tredimensionell skjuvning rörelsen. Vid brasan och vid skorstenar beräknas rökens stigning, utbredning och skuggning utifrån en förenklad plym. Partiklarna beskrivs som täthet per volym. Temperaturöverskott, optiska koefficienter och småskaliga virvlar är modellval. Det här är ingen väderprognos eller fullständig simulering av vätskedynamik.

### Från Orion till Andromeda

I bildstödda fält bestämmer grupper av mätpunkter färg, riktning och utbredning hos upp till 32 gasområden. Motorn samlar deras ljus och lokala stjärnbidrag i en volym på 48³ celler. I ett tätt stjärnfält används ett urval för det diffusa ljuset. De individuella positionerna finns kvar för navigering. Nebulosor har egen emission, stoftabsorption och skuggning. Vid `@orion a` visar `@gasdata` även en uppskattad hastighetsspridning i gaskärnorna utifrån deras antagna massor och radier. Bildfälten ger ingen unik lösning för djupet.

| I motorn | Kontroll |
|---|---|
| [Orion A](docs/LOGIKLABB-187-orion.jpg) · [från sidan](docs/LOGIKLABB-187-sida.jpg) | Samma gas vid två vinkelräta kamerariktningar, 2,45 radier från centrum. |
| [Collinder 70](docs/LOGIKLABB-187-collinder.jpg) | Siktning mot `Collinder70 / S1493` från OMC-2. Stjärnhoparna löses upp i enskilda medlemmar. |
| [Modellgalax 5396465267](docs/LOGIKLABB-187-galax.jpg) | Simulerade spiralarmar, stjärnor och stoft. |
| [Andromeda](docs/LOGIKLABB-187-andromeda.jpg) | LGGS-källorna behåller sina lägen. Deras markörer dämpas med avståndet för att minska dubbelräkning av ljus i täta fält. |

I den första 20-sekundersfilmen syntes horisontella ränder till vänster om molnet vid 12 sekunder. När strålarna låg nästan parallellt med molnbasen fördelade motorn sina sista prov efter avståndet till lagrets övre gräns. I den korrigerade versionen följer stegen avståndet från kameran. När strålen passerar ett tomrum återgår den till samma provserie. De minsta virvlarna filtreras i volymen efter hur lång sträcka ett prov representerar. Rök, nebulosor, galaxstoft och det kosmiska nätet använder också avståndsanpassad filtrering.

För att jämföra filmerna mättes medelvärdet av den absoluta andra differensen i gråskala mellan tre intilliggande bildrader i utsnittet x = 4–159, y = 205–332 räknat från övre vänstra hörnet. I bildrutorna 288–292 sjönk värdet från 6,63 till 1,75 på en skala där vitt är 255. Det beskriver bildens lokala variation, inklusive komprimering och verkliga detaljer. Testet `test_planet_cloud_edge` återskapar samma kamerabana och mäter i den gröna kanalen direkt från WebGL. Det kontrollerar även horisontell variation och kontrast så att en tom himmel underkänns.

### Kontroll av 187

De sju bilderna ovan är renderade i 960 × 540 från motorn. Planetbilderna är hämtade ur en 20 sekunder lång flygning vid 0 och 12 sekunder. En styrd kamerabana passerar mellan de två vyerna medan ljuset går från dag till skymning. De övriga fem bilderna är stillbilder från rymdvyn. Molnpasset använder 960 × 540 nära molnbasen och 576 × 324 för den vanliga översikten. Regn och spegling har egna lägre upplösningar. 4K-provet avser rymdvyn.

Vid grafikprovet i 640 × 360 ändrades bildvärdena för Orion A i snitt med 12,14 av 255 från sidan och 30,16 inifrån. Efter ett byte till andra objekt var avvikelsen 0 vid återkomst. De här mätningarna kontrollerar att kameravinkeln påverkar bilden och att scenen går att återskapa. De säger inget om hur väl antagna gasdjup stämmer med verkliga avstånd.

I korta 4K-prov uppmättes 15 bilder/s i Orion, 29 vid Pelarna och 32 under inflygningen. Vid standardflygning i 1280 × 720 låg uppmätta medianer för GPU-tid mellan 1,85 och 4,11 ms i rymden. Siffrorna gäller denna dator och dessa sekvenser. Grafikdrivrutinen varnade för en möjlig överflödig NaN-kontroll. Ett tidigt kameraförsök saknade ljusprofil och avbröts. Efter korrigering av testets ljusprofil gick det att filma hela banan. Två tidiga tester hittade för hög grundupplösning och för många aktiva stjärnhopar nära solen. Båda felen rättades och samma tester gick igenom.

```powershell
$prefix = 'tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_planet_'
$cases = 'nebula_atlas_and_stellar_birth_sites distance_atlas_and_flight outer_survey_to_photosphere steered_flight_from_coast_to_distant_star deep_galaxy_flight gaussian_field_registration cosmos_ranges_and_observations stellar_positions_and_constellation_flight flight_controls_moon_shapes_and_boost light_gravity_and_reversible_orbits uhd_cloud_tiles_and_flight continuous_space_and_gas_reuse light_pass_and_baked_sky image_volumes_and_rider_joints wolf_capture_and_storm_cache single_weather_and_reflection_budget camera_batches_and_rain_targets participating_matter volume_and_camera_sorted_captures camera_shutter_and_light_atlas geodesics_relief_and_camera'.Split(' ') | ForEach-Object { $prefix + $_ }
.venv\Scripts\python.exe -B -X utf8 -m unittest -q @cases tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_tiles_bake_once_per_view
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu
```

## Flyg genom gasen · 186

Börja vid `@orionfilament` för att se Orion A från sidan. Med `@orion a` hamnar du vid OMC-2. Flyg in med **W** och håll **Alt** för kortare förflyttningar. Prova `@filter` på samma plats och skriv `@gasdata` för att se vilka mätningar och antaganden som används. Bilder från spelmotorn visar OMC-2 [framifrån](docs/LOGIKLABB-186-orion.jpg), [från sidan](docs/LOGIKLABB-186-sida.jpg) och [inifrån](docs/LOGIKLABB-186-inuti.jpg).

| Prova | Vad du ser |
|---|---|
| `@WISE G317.059-00.937` | Ett H II-område där gasens finstruktur bygger på andra områden med liknande siktlinjer. |
| `@omc-2 / s1` och `@stoftskiva` | Samma unga modellstjärna på nära håll och från 115 AU. Skivans förtätningar rör sig i Keplerbanor. Luckorna är illustrativa. |
| `@modellfält 1` och `@modellhop 1` | Gasen följer ljuskällor i [en simulerad hop](docs/LOGIKLABB-186-modellhop.jpg). `@modellstjärna 1` tar dig vidare till en stjärna i hopen. |
| `@sol`, `@sgr` och `@m87` | [Solens korona](docs/LOGIKLABB-186-sol.jpg) och [gasen kring Sagittarius A*](docs/LOGIKLABB-186-sgr.jpg) visas med olika modeller för hur ljus bildas och dämpas. |
| `@vitt hål` | Hypotetiskt experiment vid Sgr A* med omvänd rotation och en lysande inre rand. `@sgr` återgår till det svarta hålet. |

### Mätningar och modellantaganden

Orion A följer 16 medelavstånd för unga stjärnobjekt från tabell 2 i [Großschedl med flera, Gaia DR2](https://arxiv.org/abs/1808.05952). Avstånden styr en sammanhängande struktur i ett rutnät med en parsek per cell. Bredden, fördelningen mellan mätpunkterna och djupet hos enskilda slöjor är modellerade.

Motorn analyserar alla 64 bildfält. 27 referenser ger underlag för färg och kontrast i gas och stoft. IRAS, GALEX och WHAM ger relativa kartvärden längs siktlinjer från solen. Där data saknas används tillgängliga band. WMAP och Fermi redovisas separat. [DESI DR1](https://data.desi.lbl.gov/doc/releases/dr1/) bidrar till nätets fördelning på stora skalor. Antalet i `@gasdata` avser grupperade galaxer och kvasarer i samma himmelscell över flera avstånd. Varken det antalet eller bakgrundsstrålningen avgör temperaturen i ett lokalt moln.

För 14 bildfält med stjärnbildning söker modellen kontrastkanter nära ljusa områden. För atlasens 1 381 [WISE H II-områden](https://www.ipac.caltech.edu/doi/10.26131/IRSA146) jämför den siktlinjer med bildfält i Vintergatan. Ett test mot Jeansmassan använder antagna temperaturer, kärnradier och tätheter. I den här versionen ger det 288 unga modellstjärnor i 11 bildfält och 33 257 i 1 273 WISE-poster. De 33 545 besöksmålen har modelladresser. Flera katalogposter kan täcka samma gas. Antalet är varken en observation eller en prognos för stjärnbildning.

I modellfälten styr fördelningen av galaxer och närliggande ljuskällor vilka hopar som får gas. Upp till sex ljuskällor per aktivt fält hämtas ur samma koordinater som flygningen använder. En tät ansamling i projektion ger ingen entydig tredimensionell lösning. B och N ändrar den signerade simuleringstiden. Det går att återställa banorna och gasens förskjutning till samma tidpunkt. Modellen räknar inte baklänges fram universums historia.

### Ljus och beräkning

Logiklabbs egen implementation använder principer från [Cloud Lab](https://github.com/lovisdotio/cloud-lab/blob/main/engine/README.md). Ett avståndsfält byggs upp av överlappande ellipsoider. Erosion formar gasen och en separat volym sparar optiskt djup och omgivningsljus. Detaljberäkningen använder ett gemensamt par 3D-texturer på 160 × 112 × 160 och 96 × 72 × 96 för det dominerande molnet. Övriga moln har enklare skuggning. Stillastående i 4K används upp till 64 prov per stråle i den detaljerade gasen. Renderingsminne och uppackad atlas tillkommer utöver den komprimerade katalogfilen.

Stjärnornas koronor har modellerade stråk av plasma. För svarta hål integreras ljusbanor numeriskt i en Schwarzschildgeometri med en föreskriven roterande gasskiva och förenklad dopplerförskjutning. Spinn, magnetohydrodynamik och kärnreaktioner simuleras inte. [NASA beskriver hur skivan och skuggan uppstår](https://science.nasa.gov/universe/black-holes/anatomy/). Det finns [inga observationsbelägg för vita hål](https://cmns.umd.edu/news-events/news/ronald-gamble-reddit-ama-black-holes). Experimentet har ingen egen plats i katalogen.

### Kontroll av rymdvyn i 186

Atlasprovet räknar igenom 1 586 poster i klasserna nebulosa, planetarisk nebulosa, supernovarest och stoft. Det är poster med överlapp och några breda bildfält. Det kontrollerar bland annat sista giltiga stjärnadressen per område och att en extra adress saknas. Ett första test för det hypotetiska läget förväntade sig fel returvärde för ett saknat katalogobjekt. Efter rättningen gick provet igenom.

Grafikprovet läser bildpunkter från motorn i 640 × 360. Det jämför Orion från olika vinklar, byter till WISE och en modellhop, återvänder till Orion och testar en tidsändring vid stoftskivan. Vid återkomsten var skillnaden i RGB noll. Täthetsvolymens 160 skikt och ljusvolymens 96 skikt återanvändes. De sex granskningsbilderna ovan är separata ögonblicksbilder från motorn i 960 × 540. De tar sammanlagt 463 296 byte.

I korta 4K-prov ökade bildfrekvensen under inflygningen mot pelarna från 23 till 36 bilder/s efter att förhandsvisningen börjat återanvända beräknade skuggor. Bildfrekvensen under uppbyggnaden av de två stillbilderna varierade mellan 16 och 53 bilder/s. Ett separat 720p-prov överskred gränsen 5 ms vid solen med 5,63 ms. Tätare provtagning vid koronans ljusa rand och glesare i de yttre delarna gav sedan 3,80–4,05 ms i fyra mätperioder. Provet mäter korta flygningar på en dator. Långtidsstabilitet och visuell likvärdighet med Cloud Lab har inte fastställts. Upprepa de berörda kontrollerna från projektroten med följande kommandon.

```powershell
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_planet_nebula_atlas_and_stellar_birth_sites
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_nebula_volume_and_plasma tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_native_cloud_resolution tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
```

## Nebulosor och rymdvy i 4K · 185

Besök `@orion a`, skriv `@4k` och förstora spelfönstret. [Se Orion A i 3840 × 2160 från spelmotorn](docs/LOGIKLABB-185-orion.jpg). Flyg fram med **W + Shift**, håll **Alt** för att finstyra och backa med **S**. Släpp rörelsetangenterna för att se de finaste stoftstråken. Prova `@pelarna` och byt våglängdsbild med `@filter`. Prova också `@plejaderna`, `@fiskhuvudet` och `@klipporna`.

**Upplösning.** Rymdvyn börjar i 1280 × 720. På enheter med tillräckligt stora WebGL-buffertar höjer `@4k` bildytan till 3840 × 2160. Fönstrets storlek och skärmens upplösning avgör hur mycket man ser. Stjärnor ritas direkt i bildens upplösning. Den dominerande gasvolymen beräknas under rörelse i upp till 720 × 405 i 4K-läget. Vid stillastående fylls dess del av bilden i upp till 16 omgångar med 56 prov per stråle. Bilden byts när alla delar är klara. Övriga moln har lägre upplösning. `@720p` frigör de större måltexturerna. Markvyn behåller sin tidigare upplösning.

**Vad bilderna säger.** DESI och övriga avståndskataloger styr det storskaliga nätets täthet. Atlasens 64 bildfält på 384 × 320 pixlar ger färg och projicerad struktur för utvalda objekt. Djup, finstruktur och stoftets täthet är modellvärden. För moln utan eget bildfält hämtas färgtoner från andra nebulosor. Den relativa belysningen utgår från en närliggande katalogstjärna där en sådan finns i det lokala stjärnurvalet, annars från bildens ljuscentrum eller en modellerad källa. Ingen stjärna får en ny katalogposition från färgen i en bild.

**Ljus och gas.** Motorn följer ljuset genom lagren med exponentiell dämpning och uppskattar lokala skuggor mot ljuskällan. Stoft, dimma och rök använder vinkelberoende spridning med olika parametrar. [Cloud Lab av Lovis Odin](https://github.com/lovisdotio/cloud-lab) var en referens för hur täthet och belysning kan behandlas separat. Här används Logiklabbs egen volymtextur och renderare. Röken driver med tiden medan nebulosornas struktur ligger fast i deras lokala koordinater. Det här är en visuell modell med förenklad ljustransport.

### Kontroll av rymdvyn i 185

Lokalt prov den 19 december 2026 med Qt WebEngine, ANGLE och AMD Radeon Graphics. Tolv kontroller av atlas, flygning, ljus och bildminne samt fem WebGL-prov gick igenom. Kör från projektroten i PowerShell med den lokala Aquarius-installationen.

```powershell
$env:GG_TEST_AQUARIUS='1'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_outer_survey -k test_planet_steered -k test_planet_deep_galaxy -k test_planet_gaussian -k test_planet_distance_atlas -k test_planet_continuous_space -k test_planet_uhd -k test_planet_stellar_positions -k test_planet_light_pass -k test_planet_light_gravity -k test_planet_single_weather -k test_planet_flight_controls tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1';$env:GG_TEST_AQUARIUS_FLIGHT='1'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu
```

I ett första prov föll bildfrekvensen till 7 bilder/s vid pelarna. Stora överlappande ljuskärnor begränsades och gasens upplösning anpassades till rörelsen. Ett prov med bara en sekunds acceleration gav ingen mätbar förflyttning. Det utökade provet kräver minst 3,6 sekunders gaspådrag och kontrollerar förflyttningen relativt molnet. Vid omprov av `test_planet_native_cloud_resolution` gav en kort mätperiod i 4K 52 bilder/s vid Orion A, 47 vid pelarna och 34 under inflygningen. Totalt tillryggalades 2,35 molnradier. Återgången till 720p gav 53 bilder/s. Det är stickprov i renderaren, utan garanti för andra scener eller långvarig drift. Drivrutinen varnade för överflödiga NaN-kontroller under kompilering.

För att återskapa bilden ovan, använd `approach('orion a')` med noll gir och lutning, sätt avståndet längs kamerans bakåtriktning till 1,33 gånger objektets radie och tiden till 3 s. Rita med `spaceView` tills inga omritningar begärs och använd `lightPass.drawSpace` på bildytan i 4K. Bilden visar gasen och stjärnorna före gränssnittet.

## DESI i samma rymdmodell · 184

Öppna `@nätet` och håll höger musknapp medan du siktar. Flyg med **W + Shift**, håll **Alt** för finstyrning och backa med **S**. Ljus, gas, siktning och inflygning använder samma inbyggda atlas. Inga nätanrop behövs när du spelar.

| Prova | Vad du ser |
| --- | --- |
| `@sök DR1` | Skillnaden mellan lokala DR1-nummer och ursprungliga DESI-nummer. |
| `@sök DESI 39628096101421346` | En galax med mätningar från DESI och SDSS. `@SDSS DR17 832119513150416896` tar dig till samma plats. |
| `@sök CF4 PGC 2060513` | Avståndsmodul från Cosmicflows-4 samt rödförskjutningar från DESI och SDSS. |
| `@DESI 39627077367893298` | En observerad stjärna med parallax och G-magnitud. Radien är uppskattad. |
| `@sikta DR1 3000000` | Ställ in kursen mot en modellerad galax i ett observerat område. Besök sedan `@DR1 3000000 / S10`. |
| `@DR1 15000000 / värd` | Värdgalax kring en modellerad kvasar. |
| `@DR1 18000000` och `@DR1 20415123` | Två stjärnor. Den första har ett intervall från parallax. Den andra har antaget djup. |

### Hur mycket är uppmätt?

[DESI DR1](https://data.desi.lbl.gov/doc/releases/dr1/) ger 18 659 804 användbara spektra från huvudundersökningen, 141 473 specialobservationer och 1 613 846 från driftsättning och validering. Av 28 425 963 rader i zall-pix uppfyllde 20 415 123 urvalet `ZCAT_PRIMARY AND OBJTYPE='TGT' AND ZWARN=0`. Varje TARGETID förekom en gång i urvalet. Fördelningen är 14 179 871 galaxer, 1 645 842 kvasarer och 4 589 410 stjärnor. Flera instrument kan observera samma fysiska källa.

* **Direkt i atlasen** finns 660 038 resmål inklusive de tidigare 401 979. Bland de tillkommande 258 059 resmålen har 53 356 stöd i flera kataloger, varav 9 900 i tre. 204 703 har en enda källa och får tillägget **(trolig)**. Sammanlagt finns 321 315 katalogkopplingar för dessa resmål. 173 224 gäller DESI och omfattar 7 000 enskilda stjärnor. De tidigare 514 469 LGGS-källorna ligger kvar i sina egna galaxfält.
* **I modellens mätceller** ingår övriga 20 241 899 DESI-mål. `DR1 1` till `DR1 173224` hänvisar till de direkta posterna. Resterande nummer fram till `DR1 20415123` återskapar var sin plats inom en mätcell. Ett DR1-nummer gäller denna atlasversion. Det är ingen astronomisk beteckning. Inom varje cell ordnas målen efter TARGETID. Modellen lagrar antal, klass och område. Den tilldelar ett reproducerbart läge inom cellen och visar **(trolig)**. En sådan position har inte den enskilda observationens precision.
* **Katalogmatchning** kräver en entydig närliggande riktning samt förenlig klass och förenligt avstånd eller rödförskjutning. Vanlig sökradie är 1,5 bågsekunder, upp till 3 för det första CF4-steget. Matchning är ett indicium. En vald primärkälla ger riktning och avstånd. De andra ger jämförelsemätningar. Kataloger kan ha gemensamma ursprungsdata. Dubbletter mellan kataloger kan finnas kvar. M31, M33, Centaurus A och Magellanska molnen använder befintliga resmål även med CF4-namn.
* **Modellstjärnor** i galaxerna och modellens 10²⁴ stjärnadresser är simuleringar. En kartlagd galax ger ingen observation av varje stjärna i den.

Rektascension och deklination har 296 × 148 fack, cirka 1,22° per koordinat. Avstånd från rödförskjutning är komovande med H₀ = 67,4 km/s/Mpc och Ωₘ = 0,315 i en plan ΛCDM-modell. Egenrörelser i synlinjen kan ge stora fel vid låga rödförskjutningar. Galaxernas 64 avståndsfack är 250 miljoner ljusår breda, kvasarernas 48 cirka 667 miljoner ljusår. Gasen på de två största skalorna använder fördelningen av dessa källor. Direktlänkar dras av från cellerna. Instrumentens täckning och urval påverkar bilden.

Stjärnornas 16 avståndsfack bygger på invers parallax vid 0,2 till under 32 mas, med cirka 1 040 ljusår per fack. Osäkerhet i parallax saknas här. Två egna lager för 70 267 galaxer och 1 274 591 stjärnor med otillräckligt djup använder antagna avstånd. Stjärnors rödförskjutning används aldrig för att placera dem på kosmologiska avstånd. Storlek, ljus och värdgalaxer är uppskattningar.

### Bygg om och kontrollera underlaget

[Datakällor, citering och erkännanden](tools/world/SURVEY-CREDITS.md). Byggverktygen använder Python med NumPy och DuckDB. Använd en tom arbetskatalog för källdatan. `import_desi_dr1.py` läser valda kolumner ur 75 HATS-filer från en fixerad LSDB-version av DESI. Tillfälliga byggdata behöver mer utrymme än spelmodellen. De importerade DESI-kolumnerna tog 777 MiB. Med övriga källor, packning och anpassning användes en arbetsbudget på 2 GiB. Den färdiga filen `RelationCloudSurvey.bin` är 33 407 081 byte, 31,86 MiB komprimerad. Detta mått avser filen. Avkodning, JavaScript och grafik använder ytterligare minne. Högst tre områden ur den nya cellfördelningen visas samtidigt.

I `tools/world/extend_distance_atlas.py` finns källfrågorna. Spara CF4 från `CF4_URL` som `cf.tsv`, Euclids `EUCLID_ADQL` via [ESA TAP](https://eas.esac.esa.int/tap-server/tap) som `eu3.csv` och SDSS-frågan `SDSS_SQL` via [SkyServer DR17](https://skyserver.sdss.org/dr17/) i 24 intervall om 15° som `sdss000-015.csv.gz` till `sdss345-360.csv.gz`. Använd SkyServers CSV-format med två inledande rader. CF4 omfattade 55 877 rader. SDSS gav 3 372 089 efter kvalitetsurval. Euclid är ett urval av 15 000 kandidater, vars ordning kan ändras vid ett nytt TOP-uttag. Återskapande från aktuella nätkällor kan därför ge ett annat urval. Den installerade filen bevarar urvalet i 184.

```powershell
.venv\Scripts\python.exe -B tools/world/import_desi_dr1.py $inputs
$atlas = 'qml/components/engine/RelationCloudSurvey.bin'
.venv\Scripts\python.exe -B tools/world/extend_distance_atlas.py $inputs $atlas $output
.venv\Scripts\python.exe -B tools/world/extend_distance_atlas.py $inputs $atlas --targetid 2253318910902272
```

Sätt `$inputs` till arbetskatalogen och `$output` till en ny fil. Sista kommandot spårar en observation till `@DR1 19583898` med hjälp av byggunderlaget. Den fullständiga råtabellen behövs bara vid ombyggnad och sådan spårning.

### Kontroll i Desktop 184

En oberoende genomgång av den packade filen och alla 75 indatadelar bekräftade varje direkt DESI-koppling mot rätt mätvärde och samtliga cellantal. Ursprungliga GGS4-data kunde återställas byte för byte. Tidiga prov hittade dubblerade Magellanska moln, bakgrundsval i M87 och växling av mål nära en galax. Efter rättning klarades 13 berörda tester, inklusive riktade omprov. Vid samma musrörelse som tidigare valdes nu en ny DESI-kvasar. Provet kör även vägen via den tidigare SDSS-kvasaren. Fyra positioner i mätceller provades från fri kamera med val, inflygning och återval.

Qt WebEngine med SwiftShader klarade sikte, inflygning, synlig stjärnskiva och backning i M87, vid nätets DESI-kvasar, i Andromeda och vid DR1 3000000. Testerna täcker ett urval av färdvägar och mäter inte hårdvarans bildfrekvens eller hela processens minnesförbrukning.

```powershell
$env:GG_TEST_AQUARIUS='1'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_walk_ride -k test_island_relief_walk -k test_planet_steered -k test_planet_outer_survey -k test_planet_gaussian -k test_planet_deep_galaxy -k test_planet_distance_atlas -k test_planet_continuous_space -k test_planet_flight_controls -k test_planet_stellar -k test_planet_cosmos_ranges -k test_planet_light_gravity -k test_planet_light_pass tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1';$env:GG_TEST_AQUARIUS_FLIGHT='1'; $env:QTWEBENGINE_CHROMIUM_FLAGS='--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_approach_in_game_document
```

## Sparad gas och finstyrning · 183

Högerdra för att sikta. Håll **W** och tryck **Shift** för att öka gasen. I rymden tar det 3,5 sekunder från noll till full gas. Släpp **Shift** med **W** kvar så behålls gasnivån som visas under kompassen. Nästa tryck fortsätter därifrån. Avståndet till målet begränsar fortfarande farten under inflygningen.

Håll **Alt** på kvasten för att flyga i grundfart och sikta med en fjärdedel av musens vanliga utslag. Även med **Shift** nedtryckt ligger gasen kvar medan du finstyr. Släpp **Alt** för att återgå till sparad gas. Släpp alla rörelseknappar för att stanna och nollställa gasen. **S** backar från stjärnytan. Racern har kvar sin egen fartkurva.

### Kontroll i Desktop 183

De 13 berörda rörelse- och rymdproven klarades efter riktade omprov. Under arbetet gick den första inflygningen för långsamt och ett snabbare försök gav för stora steg vid lodrät återfärd. Fri flygning begränsar nu steget på alla axlar. Vid byte av koordinatursprung mäter provet ändrat avstånd till samma mål. Med 50 ms steg gav Alt 0,1175 m per steg även ute i nätet. Från stranden gick det att släppa Shift, nå konernas ytterkant och vända tillbaka till en stjärnyta med W kvar.

Speldokumentet klarade inflygning och backning i M87, kosmiska nätet och Andromeda med simulerad tangentstyrning. Helt avstängd grafik kunde inte skapa en WebGL-kontext. Omprovet använde SwiftShader. Tre varv mellan sju platser i scenprovet behöll samma 8 853 432 byte för position och ljus i stjärnfältens punktbuffertar. Den lokala läsaren avkodar atlasens 30 MiB bilddata i den befintliga bufferten. Proven mäter varken hela datorns minne eller grafikkortets stabilitet.

Kör från projektroten i en ny PowerShell-process.

```powershell
$env:GG_TEST_AQUARIUS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_steered -k test_planet_outer_survey -k test_planet_gaussian -k test_planet_deep_galaxy -k test_planet_distance_atlas -k test_planet_continuous_space -k test_planet_flight_controls -k test_planet_stellar -k test_planet_cosmos_ranges -k test_planet_light_gravity -k test_planet_walk_ride -k test_planet_light_pass -k test_island_relief_walk tests.test_game_engine_cloud_causal_language
$env:QTWEBENGINE_CHROMIUM_FLAGS='--use-gl=angle --use-angle=swiftshader'
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_approach_in_game_document
```

## Tidigare styrning i galaxer · 182

Stå still på kvasten och håll höger musknapp medan du siktar. En turkos ring visar punkten som **W** kommer att följa. Håll **W + Shift** för att färdas långt. Släpp **Shift** med **W** kvar för att återgå direkt till 2,35 m/s i simuleringen. Nästa tryck på **Shift** bygger upp farten på nytt under 3,5 sekunder. På nära håll begränsas steget av avståndet till målet. Släpp **W** för att stanna eller använd **S** för att backa från en stjärnyta. Racern har kvar sin egen fartkurva.

### Vad som hände

Styrningen fick ingen katalog eftersom spelsidans regel `connect-src 'none'` stoppade den direkta läsningen. Bildmotorn läste samma lokala fil i sin arbetstråd och kunde rita punkterna ändå. I 182 får styrningen filens data från en kortlivad lokal arbetstråd. Säkerhetsregeln är oförändrad. Sikteshjälpen ger svaga bakgrundspunkter lägre prioritet i ett upplöst stjärnfält. Små steg som ryms under koordinatens avrundningsgräns sparas till nästa steg.

### Kontroll i Desktop 182

I Qt WebEngine gav samma siktlinje först tom katalog och inget mål. Efter rättningen lästes 401 979 katalogposter. Provet öppnar `RelationCloud.html` och matar in styrning automatiskt med 60 ms mellan bildrutorna. Det kontrollerar att det går att bromsa, accelerera igen, nå en synlig stjärnskiva i scenen och backa. I M87 nåddes modellstjärnan NGC4486 / S22007, i kosmiska nätet en modellstjärna i värdgalaxen till SDSS J17234+2620 och i Andromeda LGGS J004044.75+410549.8 med modellerat djup. Det är tre provvägar. Enskilda modellstjärnor har inga anspråk på uppmätta positioner.

De 13 berörda rörelse- och rymdproven godkändes efter riktade omprov. Två äldre testförväntningar behövde ändras för den nya accelerationen och färdvägen under sväng. Både kvasar och gammablixt ingår fortfarande. Ett nytt fartprov behövde även starta kameran före resan. Med 50 ms steg blev förflyttningen 0,1175 m direkt efter att Shift släpptes. GPU-provet klarade gränsen 5 ms för medianen i samtliga 16 mätfönster. Dessa prov körs från projektroten i PowerShell.

```powershell
$env:GG_TEST_AQUARIUS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_steered -k test_planet_outer_survey -k test_planet_gaussian -k test_planet_deep_galaxy -k test_planet_distance_atlas -k test_planet_continuous_space -k test_planet_flight_controls -k test_planet_stellar -k test_planet_cosmos_ranges -k test_planet_light_gravity -k test_planet_walk_ride -k test_planet_light_pass -k test_island_relief_walk tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$env:GG_TEST_AQUARIUS_DEEP='1'
$env:GG_TEST_AQUARIUS_ATLAS='1'
$env:GG_TEST_AQUARIUS_RIDER='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_approach_in_game_document
```

## Fortsätt genom punktfältet · 181

Högerdra mot en ljuspunkt och håll **W + Shift** på kvasten. När den turkosa ringen syns kan du släppa högerknappen och fortsätta framåt. Flygningen följer punkten vidare genom galaxen till en stjärna. Vill du byta mål kan du vrida undan eller släppa **W**, sikta om och trycka **W** igen. **S** backar från stjärnytan.

[Sex vyer från styrprovet](docs/LOGIKLABB-181-styrning.jpg) visar en flygning från kanten av konen, ett stopp bland de blå och röda punkterna, ett nytt mål i fältet och ankomsten till stjärnan. Spelmotorn renderade de sex vyerna i WebGL. Bildserien visar även spelets Qt-gränssnitt för respektive läge. Stjärnan och galaxen i den här flygningen är modellerade.

I 180 kunde flygningen fastna vid galaxens centrum när högerknappen släpptes. En punkt 24 bildpunkter från mitten hamnade också utanför det tidigare siktet. I 181 fortsätter kvasten söka vid framåtrörelse ute i galaxerna. Sökavståndet har ökat från cirka 13 till 36 bildpunkter vid 720p. Närmast solen är det oförändrat.

Styrprovet startar i `@nätet` med **G**. Musen flyttas 100 steg åt höger i spelets indata. I ett fält med 5 970 modellerade grupper släpps **W + Shift**. Musen flyttas 13 steg åt höger och 8 nedåt, högerknappen släpps och kvasten fortsätter med **W + Shift**. Testet följer kopplingen mellan grupp, galax, fält, hop och stjärna och kontrollerar att det går att backa från ytan. Det körs med automatiserad inmatning i spelmotorn. Upprepa från projektroten i PowerShell.

```powershell
$env:GG_TEST_AQUARIUS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_steered tests.test_game_engine_cloud_causal_language
```

Alla 12 berörda speltester gick igenom. Ett separat prov med tidssteg på 17, 32 och 60 ms nådde en stjärnyta med både nedtryckt och släppt högerknapp. Grafikprovet över fyra resmål överskred först gränsen 5 ms med en GPU-median på 5,213 ms vid LGGS-källan medan andra tester pågick. En fristående körning av samma prov klarade samtliga 16 intervall med som högst 4,789 ms i median. Provet begränsar medianen, enskilda bildrutor kan ta längre tid.

```powershell
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$env:GG_TEST_AQUARIUS_DEEP='1'
$env:GG_TEST_AQUARIUS_ATLAS='1'
$env:GG_TEST_AQUARIUS_RIDER='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
```

## Från konens ytterkant till en stjärna · 180

Håll **höger musknapp** på kvasten och styr med musen. Håll **W + Shift** och placera ljuspunkten mitt i siktet. En turkos ring visar vilken punkt du följer. Små rörelser behåller målet. Vrid undan för att byta eller släpp **W**. När en galax eller hop fyller synfältet väljer spelet automatiskt en av dess stjärnor längs inflygningsriktningen. Du kan också styra mot en annan stjärna i fältet. **S** backar från ytan och **mellanslag** lyfter.

### Två provflygningar i spelmotorn

I båda proven startade Merlin vid lagunen. Efter uppstigningen fortsatte flygningen med högerstyrning och **W + Shift** genom hela svängen. Styrprovet jämförde alla 401 979 poster i grundkatalogen och valde den som låg längst ut i vyn, mätt som vinkel från riktningen tillbaka mot solen. När svängen tog längre tid hann kameran flytta sig och en annan källa hamnade ytterst.

| Sväng | Yttersta katalogkälla | Stjärna i källans modellerade värdgalax | Bilder |
| --- | --- | --- | --- |
| Snabb | Kvasaren CFHQS J00331-0125 | S14693 | [Följ den blå spiralgalaxen](docs/LOGIKLABB-180-flygning.jpg) |
| Gradvis | Gammablixten GRB 080913 | S7050 | [Följ den gulvita galaxen](docs/LOGIKLABB-180-gammablixt.jpg) |

Varje bildserie visar sex lägen från flygningen, renderade med WebGL i 1280 × 720 och förminskade med förklarande text, ringar och en förstoring av startpunkten. R anger stjärnans radie. I båda fallen nådde kvasten 1,003 R från centrum och kunde backa. Katalogen anger de två källorna. Spelet beräknar deras värdgalaxer och enskilda stjärnor. Proven gäller just dessa resor.

Styrprovet skickade musrörelser och knapptryckningar till spelets navigering i steg om 32 ms utan målklick eller hopp till objekt längs de två rutterna. Det kontrollerade kopplingen mellan katalogpost, galax och stjärna samt att stjärnskivan växte med samma rendering som solen. Gammablixten fångade först styrningen vid galaxens centrum. Nu leder en inflygning utifrån vidare till en stjärna. Sikta inifrån galaxen om du vill följa själva utbrottet eller kärnan. Vid första bildkontrollen stod provklockan stilla. Efter korrigeringen visade WebGL sex skilda vyer per resa.

Alla 12 berörda speltester gick igenom i 180. Det separata grafikprovet med ryttare i Andromeda, vid en LGGS-källa, i en modellgalax och vid en modellstjärna klarade prestandagränsen. Siktets placering och synlighet kontrollerades separat i Qt. Kör följande från projektroten i PowerShell för att upprepa styrprovet och grafikprovet.

```powershell
$env:GG_TEST_AQUARIUS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_steered tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$env:GG_TEST_AQUARIUS_DEEP='1'
$env:GG_TEST_AQUARIUS_ATLAS='1'
$env:GG_TEST_AQUARIUS_RIDER='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
```

## Från konerna till fotosfären · 179

Öppna `@nätet` och klicka på en ljuspunkt. Namnet och avståndet visas överst. Håll **W + Shift** på kvasten och släpp när du ser en grupp eller galax som du vill undersöka. Klicka igen för att välja nästa mål. **S** backar ut från ytan. Vrid kameran för att släppa kursen. Flera källor kan dela en bildpunkt. Använd då `@identifiera` och `@dit 1` till `@dit 6` eller flyg närmare.

[Sex vyer från spelmotorn](docs/LOGIKLABB-179-atlas.jpg) visar två riktningar utifrån, Andromeda, en LGGS-källa, en modellgalax och en modellstjärna. Prova följande kommandon.

| Kommando | Vad du ser |
| --- | --- |
| `@nätet 55 0` | Samma karta sedd från rektascension 55° och deklination 0°. Ange 0 till under 360° och −90 till 90°. Kartkameran börjar 68 miljarder ljusår från solen för att rymma hela urvalet. |
| `@andromeda` och `@triangeln` | 368 765 respektive 145 704 källor med uppmätta himmelsriktningar. |
| `@sikta LGGS J003806.42+401342.0` | Rikta in en flygning till en källa i Andromedafältet. `@sök LGGS J003806.42+401342.0` visar mätvärden och osäkerhet. |
| `@modell` | Växla det nya modellagret i rymdvyn. Den äldre kartans gas och modellfält finns kvar. |
| `@modellgalax 842835001` och `@modellstjärna 842835000000000000002` | Två stopp från provflygningen via 3C 279. Skriv ett heltal från 1 till 10²⁴ efter `@modellstjärna`. |
| `@fysik` | Nära stjärnan visas bl.a. ljusflöde och hur mycket väte som skulle behöva omvandlas till helium per sekund för att ge den uppskattade effekten. |

### Hur kartan är byggd

Grundkatalogen har 401 979 poster. [Massey, Neugent och Smart, LGGS 2016, tabell 5 och 6](https://vizier.cfa.harvard.edu/viz-bin/VizieR-3?-source=J%2FAJ%2F152%2F62%2Fcatalog) tillför 514 469 källor efter bortval av 3 932 spektroskopiska icke-medlemmar. Av de behållna är 1 994 bekräftade medlemmar. Övriga har osäker eller okänd tillhörighet. En katalograd kan representera flera objekt eller samma källa som i en annan katalog. Källnamn, korrigerade J2000-koordinater, V, B−V och medlemskod bevaras. För ombyggnad använder `tools/world/build_distance_atlas.py` även `lggs.tsv` från den offentliga frågan `LGGS_URL` i filen.

Stjärnornas djup antas följa lutande skivor med en liten spridning i höjd. För M31 används positionsvinkel 38° och lutning 77°, för M33 21° och 49°, med nordvästra sidan närmast enligt [den valda geometrin](https://academic.oup.com/mnras/article/418/3/2014/1066169). Gasens orientering i M31 har anpassats efter huvudaxeln i bilden. Passningen är ungefärlig. `S`-nummer från de gamla modellfälten i dessa två galaxer fungerar nu som radval i LGGS. Använd LGGS-namnet för återbesök.

[ESA uppskattar](https://www.esa.int/articles/about-us/directorates/science/how-many-stars-are-there-in-the-universe) det observerbara universums stjärnantal till storleksordningen 10²²–10²⁴. Spelet använder 10²⁴ som övre scenario. Katalogens 167 510 kvasarer och aktiva galaxkärnor förankrar en miljard simulerade grupper. Varje grupp innehåller 1 000 modellgalaxer med vardera 10 000 fält à 10 000 hopar à 10 000 stjärnor. Indelningen är ett beräkningsval. Adressen anger vägen genom nivåerna och detaljpositioner beräknas vid behov. Kartans koner följer observationernas täckning. Luckor, tätheter och modellerade positioner har ingen säker fysisk tolkning.

En tvådimensionell kärntäthetsskattning i logaritmerad ljusstyrka och temperatur använder 2 970 närbelägna källor och en separat fördelning för 1 865 LGGS-medlemmar med användbar färg. V- och G-band ger approximationer av total effekt. Sambandet mellan färg och ljusstyrka är statistiskt och tar ingen hänsyn till individuell utsläckning i stoft. För B−V används [Ballesteros temperaturformel](https://arxiv.org/abs/1201.1809). Radier följer Stefan–Boltzmanns lag. Blandningen av fördelningarna beror på lokal källtäthet och är ett antagande. I översikten bidrar förväntad sammanlagd effekt per område till ljuset vid katalogpunkten. Flödet avtar med avståndet i kvadrat före skärmens tonkurva. Nära en modellstjärna uppskattas gravitationen från ett antaget samband mellan massa och ljusstyrka på huvudserien. Spelet använder en energiekvivalent för vätefusion och en förenklad rumslig modell utan stjärnutveckling, kosmologisk strålningstransport eller full gravitationssimulering.

### Kontroll av 179

Från sex riktningar rymdes samtliga 401 979 positioner i kartkameran. För varje riktning valdes den yttersta kvasaren i projektionen. Flygningen nådde målet och samma punkt gick att välja efter återgång till kartan. I ett annat prov valdes sex successivt mindre mål med kamerans inmatning från 3C 279 till en fotosfär. Alla LGGS-namn kontrollerades för dubbletter inom respektive fält, var 128:e riktning jämfördes med katalogen och en källa i vardera galaxen besöktes med backning. Proven täcker stickprov av resor. Bilden visar WebGL-utdata utan QML-panelen. Musrörelser i den körande skrivbordsappen har inte provats manuellt.

Två äldre flygprov nådde först inte sina mål. Efter gemensam beräkning av fart från målavståndet klarade båda proven tidsgränsen. Vid 3C 279 och modellgalaxen var de första uppmätta GPU-medianerna 5,37 respektive 5,57 ms. Efter avtoning av överlappande lager och borttagning av dubblerad grafik klarade båda rutterna 5 ms-gränsen. För Andromeda, LGGS-källan, modellgalaxen och modellstjärnan var de 16 medianerna 3,00–4,32 ms och högsta p95 8,60 ms. Tillfälliga hack kan förekomma.

De åtta datafilerna tar 29 270 216 byte (27,91 MiB) på disk. Kartpaketet blev 3 686 376 byte mindre tack vare förlustfri differenskodning av bildlagren. Vid ompackning jämfördes det återställda gamla innehållet byte för byte. Arbetsminne och grafikminne tillkommer.

Reproducera från projektroten i PowerShell. De två sista körningarna använder hårdvarans GPU-tidtagning.

```powershell
$env:GG_TEST_AQUARIUS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_ tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
$env:GG_TEST_AQUARIUS_DEEP='1'
$env:GG_TEST_AQUARIUS_RIDER='1'
$env:GG_TEST_AQUARIUS_ATLAS='0'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu
$env:GG_TEST_AQUARIUS_ATLAS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
```

## Flyg från jorden till stjärnorna · 178

Skriv `@omloppsbana`, öppna 3D-vyn och tryck **P**. Med **W + Shift** ökar farten hela tiden. Från stillastående når racern [12 000 km/h efter 30 spelsekunder](docs/LOGIKLABB-178-racer.jpg) och ljushastigheten efter tre minuter. Startaccelerationen är tre gånger så hög som med enbart W. Släpp Shift för att sakta ned. **S** bromsar och backar. **A/D** styr. **Space** höjer banan och **Ctrl** sänker den medan du behåller siktet. P växlar tillbaka till kvasten.

Racern följer en storcirkel med automatisk höjdhållning, från början 400 km över jorden. Det är en styrd flygbana. Spelet tillåter överljusfart och bortser från krafterna som skulle behövas för att hålla höjden. Vid extrem markfart är kollisionsproven glesare.

På kvasten kan du flyga mot `@solen` eller `@jupiter` med **W**. När du når fotosfären eller molntopparna följer kvasten ytan. **S** eller **pil ned** backar ut och **Space** lyfter. Vid fri flygning styr Shift accelerationen. Diagonalrörelse ger ingen extra fart.

[Jämför ljuset på fyra avstånd och under en panorering nära solen](docs/LOGIKLABB-178-ljus.jpg). Först ändras avståndet med fast siktlinje. Därefter vrids kameran från 48° till 75° från solens centrum på 5,5 solradiers avstånd. De sista sex vyerna visar ytor och former. Varje vy kommer från spelets rymd- och ljuspass i Qt WebEngine, renderad i 1280 × 720 och förminskad till halva bredden.

För stjärnor med känd ljusstyrka räknas flödet med inversa kvadratlagen. Kameran väger in skivans synliga del, förmörkelser och ströljus. Svaga detaljer förstärks mer långt från den ljusa kanten. Detta är en visuell tolkning med teleskopliknande känslighet. Färg och ljusstyrka i sammansatta nebulosabilder är inte kalibrerade flödesmätningar.

* `@månar` listar 456 månar. Begränsa med `@månar jupiter` eller res direkt till `@io`, `@europa` eller `@phobos`. För 34 månar har jag använt olika radier längs axlarna. De övriga visas som klot. Ytmönster och orientering är förenklade.
* `@tid spela` och `@tid bakåt` går ett dygn per spelad sekund. Stoppa med `@tid stopp`. `@tid +30` och `@tid -30` flyttar 30 dygn. `@tid 0` återgår till J2000. B och N stegar ett dygn när bantiden är aktiverad. Reverseringen gäller planeternas och månarnas lägen.
* `@fysik` visar bland annat ljusgångstid och uppskattat flöde nära stjärnan. Lokal gravitation summeras från solen, planeterna och månar med känd gravitationsparameter. Klockjämförelsen gäller en stillastående observatör i ett förenklat fält. Värdena är avläsningar och styr inte flygfarkostens rörelse.

Underlaget kommer från JPL:s [planetbanor 1800–2050](https://ssd.jpl.nasa.gov/planets/approx_pos.html), [medelbanor för månar](https://ssd.jpl.nasa.gov/sats/elem/), [fysikaliska data](https://ssd.jpl.nasa.gov/sats/phys_par/), [gravitationsparametrar](https://ssd.jpl.nasa.gov/astro_par.html) och [NAIF:s radier och poler](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc). Modellen använder jordens och månens gemensamma masscentrum för jordbanan. Månarnas fas beräknas med medelelement och kan avvika från exakta lägen, särskilt långt från referenstiden. Spelvärlden `@hem` är skild från `@jorden`.

### Körprov för 178

Racerprovet följer 185 spelsekunder med 50 ms steg och upprepar med 37 ms steg efter första bilden. Båda körningarna nådde 12 000 km/h vid 30 s och 1 c vid 180 s. Höjdfelet var under 1 cm. Bilden visar den frysta spelvyn efter 600 steg på 50 ms, utan QML-panelen. Första försöket att spara bilden nådde provets tidsgräns. Flygprovets normala tidsgräns räckte.

Vid fem avstånd svepte kameran i steg om 0,001 radian över solkanten. Största steg var mindre än 0,025 på exponeringsskalan 0–1. I de fyra renderade panoramavyerna steg det ljusaste värdet i ett centralt mätfält från 11 till 28, 106 och 180 av 255. Det mäter en bildregion medan kameran vrids. Olika stjärnor passerar fältet.

38 prov för planeten och ön gick igenom, inklusive det separata Aquarius-provet. Berörda prov kördes om efter justering av kamera och gaspådrag. Vid Cartwheel överskred två tidigare körningar gränsen 5 ms i GPU-median. Efter ändringen låg medianerna för de 16 mätintervallen i fjärrymden på 2,44–4,40 ms med ryttare. Högsta p95 var 17,46 ms vid 3C 279, så korta hack kan fortfarande förekomma.

I version 178 tog det komprimerade kartpaketet, tre himmelskartor, stjärn- och måntabellerna samt texturerna för jorden och månen sammanlagt 31,43 MiB på disk. Arbetsminne och grafikminne tillkommer.

Reproducera med den installerade Aquarius-versionen från projektroten i PowerShell.

```powershell
$env:GG_TEST_AQUARIUS='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_ -k test_island_ tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_TEST_AQUARIUS_FLIGHT='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu
$env:GG_TEST_AQUARIUS_DEEP='1'
$env:GG_TEST_AQUARIUS_RIDER='1'
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
```

## Vad vi ville från början

Låt en spelare kliva från stranden ut i en filmiskt belyst värld, resa från ett marknadsstånd till omloppsbana och vända tillbaka utan att tappa känslan för skala. Låna färgdjupet från de första druvorna, hårlagren från vargen och speglingarna vid bryggan. När någon väljer en annan väg ska bilden, spåren och mötet svara på det valet.

## Vad vi kom fram till

- En stad, en flock och en båt måste först fungera på gångavstånd. Det viktigaste provet för båten är fötterna mot däcket genom en hel våg. För kvasten är det hur ben, skaft, styre och sadel möts från båda sidor.
- Kvalitet bedöms i den styrbara 720p-vyn. Håll isär bildförlaga, modellerad geometri, skriptad rörelse, spelarens val och den del modellen lär sig. En vacker bild är ett mål. En avklarad scen ska tåla rörelse och omtagning.
- Historien utspelar sig i en alternativ samtid runt 1561. Handelsvägar, resenärer, förskjutningar i tid och olika tolkningar av samma tecken förklarar mötena. Gör skillnad på historiska källor, lokal sägen, senare litteratur och egen fiktion. De grå, deras teknik och Agartha hör till berättelsen.

## Spelarens verktyg

| Avsikt | Inmatning och synlig konsekvens |
|---|---|
| Gå eller se sig om | G växlar tredjeperson. WASD eller pilar, Shift för fart, högerdra för styrning. Hjulet ändrar avståndet i tredjeperson. R återställer vyn. |
| Flyga på kvasten | Hoppa, släpp, hoppa igen och håll andra Space minst 950 ms. Space stiger, Ctrl sjunker. Två nya tryck inom 360 ms återför gravitationen. Merlin har kvast. Övriga dräkter har vanligt flygläge. |
| Styra i rymden | Prova `@solen` och G. Dra med höger musknapp för att rikta figuren. Dra med vänster för att se den från sidan. Hjulet zoomar. Shift + pil upp följer siktet. Shift + Space stiger. F riktar figur och kamera mot systemets stjärna. |
| Hitta stjärnorna | `@stjärntecken` visar de tolv himmelsvyerna och deras städer. Välj exempelvis `@oxen` från jordens omloppsbana eller `@aldebaran` för en närbild. `@karlavagnen`, `@lilla björnen` och `@orions bälte` fungerar också. |
| Resa på ytan | `@båt` och E för att borda, W/S för fart och A/D för roder. E för att lämna. `@passet` och P växlar svävare. Håll W och Shift för att fortsätta accelerera. A/D styr, Space höjer farkosten och Ctrl sänker den. |
| Samtala | E eller vänsterklick nära målet. V vid `@varg` under de första 14 sekunderna växlar utflyktens sida. Vänsterklick använder närhetsvalet. |
| Navigera | M visar karta och mål. Följ styr kompassen. Res flyttar spelaren. J visar journalen. C visar kläder, redskap och fynd. L öppnar fälthandboken. H visar sällskap. Esc stänger. |
| Prova tid och väder | B och N pausar och flyttar scenklockan ±1 s. Starta uppspelningen igen för att gå vidare. `@regn`, `@dimma` och `@klart` ger jämförbara väderlägen. |

### Från jorden till Orions bälte

Välj `@orions bälte`. Från vänster ser du Alnitak, Alnilam och Mintaka. Flyg rakt fram med **Shift + pil upp**. De båda yttre stjärnorna passerar på var sin sida innan du når Alnilam. `@alnilam` tar dig direkt till närbilden. Med `@jorden` kommer du till jorden och med `@strand` till övärlden 1,8 miljoner km därifrån.

Spelet använder ett lokalt [urval ur HYG 4.1](qml/components/engine/RelationCloudStarData.js) av David Nash, Astronexus, CC BY-SA 4.0. Av 6 805 poster delar två samma position. Deras ljus räknas ihop. Med solen blir det 6 805 separata lägen. Riktningar och avstånd följer katalogens ögonblicksbild. De flesta närbilder har uppskattade radier utifrån färg och ljusstyrka. Ytdetaljerna är simulerade.

### Från det kosmiska nätet till en stjärna

Öppna `@rymd` och välj `@nätet` för översikten. Utöver LGGS och den äldre stjärnhimlen har kartan 401 979 poster och 5 595 exoplaneter. Skriv ett namn för att resa direkt. För en sammanhängande flygning väljer du exempelvis `@sikta pelarna` och håller **Shift + pil upp**. Släpp när du är framme.

När en punkt i konen växer fram kan du styra mot den med musen och hålla **W** eller **pil upp**. Håll **Shift** för högre fart. Spelaren kan sitta kvar på kvasten. Om en punkt ligger inom ungefär två bildpunkter från mitten vid 720p hjälper spelet dig att hålla kursen. En ny musrörelse släpper greppet. Efter en kort stund med stilla sikte kan flygningen följa en annan punkt.

I en galaxhop växer medlemsgalaxerna fram. Flyg in i en av dem och välj en stjärna på samma sätt. Du kan också hoppa till `@3c 279 / värd`, `@abell2744 / g45` eller `@cartwheel / s10`. G och S anger en modellerad galax respektive stjärna. Numret är lokalt för just det området. Kataloguppgifter och spelmodeller hålls isär i `@identifiera` och `@avstånd`.

| Du vill | Gör så här |
| --- | --- |
| Hitta ett mål | `@kosmos` ger förslag. `@sök ngc` ger träffar. `@sök SN 2023ono` visar information. `@post Carina` öppnar dvärggalaxen, `@carina` nebulosan. |
| Flyga till något du ser | `@identifiera` visar kandidater längs siktlinjen. `@nära` söker i tre dimensioner. Låt kameran stå stilla, välj `@dit 1` till `@dit 6` från den senaste söktypen och håll **Shift + pil upp**. `@avstånd` visar aktuell position och eventuell kurs. |
| Jämföra instrument | Välj `@pelarna`, `@orion a`, `@klipporna` eller `@kattögat` och växla med `@filter`. Prova `@pelartoppen` för närbild. `@splat` växlar mellan ljuspunkterna och den sammansatta gasvyn i närfältet. |
| Se hur fälten hänger ihop | `@Taffy` visar galaxparet. `@UGC12914` och `@UGC12915` delar samma bildfält. `@roman` visar Vintergatans centrum. `@irs3` är ett mindre fält i samma riktning. |
| Jämföra hela himlen | `@ir`, `@uv`, `@halfa`, `@gamma`, `@cmb` och `@jämför` visar kartor från solsystemet. `@synligt` återgår till flygvyn. |

Konerna i översikten speglar var himlen är kartlagd. Gasens täthet bygger på katalogens fördelning, och djup inne i bildfälten är till stor del modellerat. [Se flygningen från galax till stjärna](docs/LOGIKLABB-177.md) eller [läs om kartans källor och mätgränser](docs/LOGIKLABB-176.md).

### En spelbar väg genom berättelsen

1. Börja i `@nürnberg`. Tryck E vid trycket. Följ ledtråden till `@nördlingen` och gå till altaret eller använd `@kyrkan`. E undersöker stenen.
2. Besök `@barnen`. E får syskonen att visa vägen genom passet. Följ till fots, undersök stjärnstenen med E. `@grottan` fungerar även om spelaren missade barnen. Den valfria anteckningen ska aldrig bli en sjätte obligatorisk ton.
3. Vid `@porten` går du med E in till Agartha. Tala med vägvisaren. Gå tillbaka till ringen bakom dig, cirka 14 m, för att gå ut. `@zeta` visar dubbelstjärnan. Besök `@nara` och använd E för Lyshamn eller res direkt med `@lyshamn`. Tala med Siv.
4. Läs J eller `@1561`. När fem olika toner är funna, återvänd till `@kyrkan` och tryck E. Upprepade fynd ska vara ofarliga. Som sidospår kan kuriren, smeden vid det blå taket och sköldvakten i samma stad ge en vaktbricka. Progressionen tillhör arbetsytans pågående session.

### Sjöfolk, förbund och två sorters minne

Öppna **H**. Börja gärna hos Kronans lotsar, tryck **Ta uppdrag** och res till `@morgan`. Tryck E, gå tillbaka till H och res till `@england`. Anropa skeppet med E. Nu väljer du i H vem som ska få rullan. Lämnar du ut de räddades namn hjälper du kronan på öbornas bekostnad. Du kan också varna öborna. Är du medlem kan Morgan stryka namnen och få båda sidor att acceptera rullan.

- Du kan vara obunden, medlem i ett enda sällskap eller medlem i alla sex. Varje sällskap har två uppdrag. Du kan avbryta ett pågående uppdrag. Du behöver aldrig en viss tillhörighet för att träffa folk, öppna kistan eller följa huvudberättelsen.
- Första beslutet ger +2 hos uppdragsgivaren och −1 hos motparten. Det andra vänder på utfallet. Medlemsvägen ger +1 hos båda. Rykte från −6 till +6 påverkar hälsningen. Ett medlemsmärke försvinner vid utträde. Ditt rykte finns kvar under sessionen.
- Skatten har sin egen kedja. Tryck E vid `@morgan`, `@tempelriddare` och `@pirater` i valfri ordning. Välj sedan `@skattkammarön` och tryck E vid kistan. Flottans skepp ligger för ankar. Lagunens mindre segelbåt går att köra.
- Vid `@camelot` finns Runda bordet. Gå via `@rundabordet`, `@stenen`, `@morgana` och `@excalibur` till `@dee`. Tryck E på varje plats. Följ `@folion` och `@flamel`. De två svärden har olika historia. Svärdet vid sjön står i en anlagd bassäng.
- `@janus`, `@isis`, `@athena` och `@melqart` har var sin röst. Templets bronslinje visar riktningen till Poseidons valv längs en storcirkel. Tryck E vid `@tidvatten` efter de fyra besöken och följ sjökortet till `@atlantisflottan`.

Fälthandbokens tio bildblad har 120 motiv. De sista tre visar flottor, öbor och föremål ur sagan. Med **Res dit** kommer du till mötet, personen eller berättelsen. Fältboken markerar vilka motiv som också har en fysisk motsvarighet.

## Vilken kod äger vad?

Alla filnamn i tabellen har prefix `RelationCloud` under [qml/components/engine](qml/components/engine). Börja i befintlig ägare. Följ en händelse från inmatning via tillstånd till renderad bild innan du inför en ny lagring eller en ny uppdateringsslinga.

| Ansvar | Första stället att läsa | Regel vid ändring |
|---|---|---|
| Värd, inmatning och bild | [GameEngineCloudLab.qml](qml/components/GameEngineCloudLab.qml), [Hud.qml](qml/components/engine/RelationCloudHud.qml), [Adventure.js](qml/components/engine/RelationCloudAdventure.js) | Qt skickar `cameraInput`. `instruments` skickar sammanfattningar tillbaka. Mät både inbäddad och fristående bild. Pausa rörelse när en meny tar fokus. |
| Modell och arbetsyta | [GeometricWorkbench.js](qml/components/engine/RelationCloudGeometricWorkbench.js), [ContextWorkbench.js](qml/components/engine/RelationCloudContextWorkbench.js) | Återanvänd `geometric-checkpoint`, `retainCoast` och `retainMotion`. Kontrollera om minnet faktiskt behölls. Märk enbart RAM som sådant. |
| Tolkning och scen | [Aquarius.js](qml/components/engine/RelationCloudAquarius.js), [SceneCamera.js](qml/components/engine/RelationCloudSceneCamera.js) | `openAquarius`, `resolve`, `sceneNavigation` och `visit` är samma väg för prov och spel. Prov med direkt tilldelade kameraposer mäter bilder, inte styrning. |
| Bildägare | [Display.js](qml/components/engine/RelationCloudDisplay.js), [DisplayWorker.js](qml/components/engine/RelationCloudDisplayWorker.js) | En aktiv renderare. När fönstret öppnas lämnar inbäddad vy över till en ny arbetstråd. Kontrollera att den gamla slutar leverera och att den återstartar när fönstret stängs. |
| Mark, skala och karta | [Planet.js](qml/components/engine/RelationCloudPlanet.js), [PlanetView.js](qml/components/engine/RelationCloudPlanetView.js), [PlanetTerrain.js](qml/components/engine/RelationCloudPlanetTerrain.js) | Använd radien från `earthRadius`. `siteOffset` och `localXZ` växlar mellan plats och meter. Provta `remoteGround` vid varje fot. Använd samma position för karta och E. Kontrollera både marknivå och överflygning. |
| Ljus och atmosfär | [IslandClouds.js](qml/components/engine/RelationCloudIslandClouds.js), [LightPass.js](qml/components/engine/RelationCloudLightPass.js), [Radiance.js](qml/components/engine/RelationCloudRadiance.js) | Begränsa volymstrålen vid den synliga sluttningen. Skilj rensat djup från träff. Kontrollera horisont, molnkant, spegling och närfokus innan ljusglöd ändras. |
| Lagun och segling | [Surf.js](qml/components/engine/RelationCloudSurf.js), [Island.js](qml/components/engine/RelationCloudIsland.js), [Lagoon.js](qml/components/engine/RelationCloudLagoon.js), [Subsea.js](qml/components/engine/RelationCloudSubsea.js) | Samma vågfält för lagun och skrov. Fem prov ger höjd och lutning. `deckAttitude` vrider även passageraren kring samma punkt. Ytmodell och lokal undervattensvolym har olika uppgifter. |
| Flottor och öbor | [Fleet.js](qml/components/engine/RelationCloudFleet.js), [Shipyard.js](qml/components/engine/RelationCloudShipyard.js) | `harbours` styr resmål och anrop. `shipyard` bygger ett nät per typ. Två mindre fartyg återanvänder flaggskeppets nät. `sampleKeel` använder `mooredHull`. |
| Sällskap | [Guilds.js](qml/components/engine/RelationCloudGuilds.js), [Legends.js](qml/components/engine/RelationCloudLegends.js) | `chronicle` äger sessionens relationer, skatt och sägner. `visit` och `nearby` läser samma kontaktpunkter. H väljer, E bekräftar mötet på plats. |
| Människor och sägner | [Cities.js](qml/components/engine/RelationCloudCities.js), [Encounters.js](qml/components/engine/RelationCloudEncounters.js) | `neighbourhood` ger rutin och roll. `nearby` väljer möte. `chronicle` äger journal och belöningar. Återanvänd `lanterns` för barnens position i bild och interaktion. |
| Bildbaserade figurer | [Sprite.js](qml/components/engine/RelationCloudSprite.js), [Biosphere.js](qml/components/engine/RelationCloudBiosphere.js), [Astronomer.js](qml/components/engine/RelationCloudAstronomer.js), [Citizen.js](qml/components/engine/RelationCloudCitizen.js) | Merlin och invånarna har samma elva leder. Inom 22 m delar invånarna 16 kropps- och dräktformer med två detaljnivåer. På större avstånd visas punktfigurer. Zooma vid @torget och kontrollera ansikte, profil, ärm och stövel på båda detaljnivåerna. Kontrollera händer mot styret och fötter mot däcket. Behåll reservmodellen vid bildfel. Baka om Merlins [kontaktskuggor](docs/LOGIKLABB-173.md) när hörnens ordning eller modellens form ändras. |
| Marknadsstånd och växter | [Relief.js](qml/components/engine/RelationCloudRelief.js), [Splats.js](qml/components/engine/RelationCloudSplats.js) | Samma bildmaterial används nära och på håll. Kontrollera övergången i rörelse och skuggor i motljus. |
| Geometri och material | [BiomeModels.js](qml/components/engine/RelationCloudBiomeModels.js), [Merlin.js](qml/components/engine/RelationCloudMerlin.js), [Equipment.js](qml/components/engine/RelationCloudEquipment.js), [Foliage.js](qml/components/engine/RelationCloudFoliage.js) | Kontrollera ådring, päls och mark på nära håll vid @sommaräng, @varg och @strand. Materialen ligger i [ett gemensamt bildark](qml/components/engine/RelationCloudSwatches.png). Bygg i meter, återanvänd `model`, `bakeSky` och instanser. Figurens lokala +X pekar framåt. Kontrollera siluett först, sedan atlas, normaler, glans, kontakt och skugga. |
| Djur, natur och rörelse | [FieldGuide.js](qml/components/engine/RelationCloudFieldGuide.js), [Wildlife.js](qml/components/engine/RelationCloudWildlife.js), [Flock.js](qml/components/engine/RelationCloudFlock.js), [Biosphere.js](qml/components/engine/RelationCloudBiosphere.js) | Ett blad har 3 kolumner × 4 rader. `profiles` rymmer profilmått och separat djup. Låt `stamp` använda mark, riktning och benfas. Återanvänd `closeCoats` nära kameran. Märk bara en verifierad plats med egen aktör som möte. |
| Rymd | [Cosmos.js](qml/components/engine/RelationCloudCosmos.js), [SpaceView.js](qml/components/engine/RelationCloudSpaceView.js) | Samma ankare för avstånd, flygning och belysning. Håll isär astronomisk utgångspunkt och fiktiva världar kring Zeta. |

## Så arbetar vi med modellen

När H öppnas utan pågående uppdrag används en läskopia av Logiklabbs språkvikter. `forwardSelectedAsync` får högst 125 ms för att rangordna sällskap med återstående uppdrag. Rådet är frivilligt. Saknas en modell, tar tiden slut eller har spelaren redan valt, kan man ändå spela. Modellen får aldrig ändra medlemskap, ge belöningar eller avgöra att en plats har besökts.

När ett uppdrag slutförs får den ordinarie aktiva Aquarius-träningen ett exempel av formen `lag 6300=1`. Siffrorna före likhetstecknet beskriver tidigare uppdragsgivare, tidigare beslut, antal medlemskap och tecknet på föregående anseende. Siffran efteråt motsvarar sällskapet vars uppdrag spelaren faktiskt slutförde. Samma prefix används när modellen ger råd. Träningskön innehåller inga repliker eller fria inmatningar. Kontrollera antagningen med `includeAquariusExample`. Antagning bevisar inget om förbättrad träffsäkerhet.


[Motion.js](qml/components/engine/RelationCloudMotion.js) lär en framförhållning för nästa förflyttning. `motionSampler.observe` tar koordinater från samma objekt med samma referenssystem. Under 0,18 s mellan prov väntar den. Om ett intervall överstiger 0,39 s eller platsen byts börjar den om. Använd en stabil individ, exempelvis kurir 5 per stad. Ny individ eller nytt område behöver en ny mätserie. Blanda aldrig en teleportering med ett steg.

De 15 spåren i ordning är `herd, birds, fish, insects, dolphin, ray, boat, waves, wind, walk, swim, flight, orbit, resident, wolf`. De är del av sparformatet. Håll ordningen fast. Kvasten delar spelarens flygning. Mät vilket spår som verkligen får prov innan en förbättring tillskrivs en art.

`motionLearner` prövar 0, 0,5, 1, 1,5 och 2 gånger förra förflyttningen. Minst 16 anpassningsprov och 8 separata kontrollprov behövs. Medelfelet ska sjunka med mer än 0,002 i **båda** grupperna. Ett enda godkänt val bevisar en lokal prognosförbättring. Det bevisar varken lärd anatomi, fritt NPC-beslutsfattande eller träning på hela bildbiblioteket. `studyMotion` hanterar ändringar och `move NN=K` är ett begränsat träningsexempel. Följ antal prov, försök, accepterade ändringar och återladdning var för sig.

## Arbetsgång för nästa miljö eller figur

1. **Välj en spelbar situation.** Beskriv tjugo sekunder ur spelarens perspektiv. T.ex. landa på sanden, gå till segelbåten, kliv ombord och gira. Skriv vad ett missat E ska göra. Spara samma startplats, synvinkel, scenklocka och väder.
2. **Prova skalan.** Lägg först fram gångyta, fysiska mått, kamera och kontaktpunkter. Låt det gå att vända, passera och backa. Börja med ett kvarter eller en stig. Vänta med fler varianter tills ett exemplar fungerar.
3. **Prova bilden.** Jämför framifrån, i profil, bakifrån, i låg vinkel och i faktisk spelkamera. Lås pose och ljus när materialet växlas. Kontrollera UV-sömmar, hårsilhuett, skuggor, speglingar och avståndsbyte i rörelse. En djurprofil från ett foto behöver uppmätt eller modellerad bredd och fungerande ben. En enda bild ger ingen verifierad flervyrekonstruktion.
4. **Prova två vägar.** A går ombord vid `@båt` och håller W. B börjar om på exakt samma plats, avstår E och håller W. Position och fordonstillstånd ska skilja sig. Kör A igen. Gör motsvarande för ett uteblivet möte, en redan hämtad ledtråd och en ändrad väg vid vargen. Automatiska prov finns i [scenproven](tests/test_game_engine_cloud_causal_language.py).
5. **Mät kostnaden.** Skilj första bild, bildintervall, JavaScript, GPU och träning. Rapportera upplösning, median och p95 för varje färd samt synliga hack vid övergång. Sikta mot 5 ms i rymden. Prov med Shift + rörelse ska omfatta inträde, styrning, stopp och återresa. En snabb median är inget garantivärde.
6. **Lämna en reproducerbar ändring.** Uppdatera plats, fälthandbok, paketets bildfiler och berörda prov i samma ändring. Bevara ett före/efter-par, kommandot och kända fel. Separera vad spelaren gjorde från en arrangerad kamerabild.

### Kontrollpunkter som går att spela om

| Plats | Bra utfall | Tecken på regression |
|---|---|---|
| H → @morgan → @england → H | Två olika slut från samma rulla. Medlemsvägen kräver medlemskap. Anseende ändras en gång. | Belöning vid avbrott, besök på fel plats eller omspelat beslut. |
| `@sommaräng` med Merlin | Samma figur vid gång, dubbelhopp, kvast, gravitation och landning. Vid flygning syns knän på var sin sida och ena stöveln framför skaftet i profil. | Dubbla kroppar, flytande skor, händer som stannar kvar när kvasten försvinner. |
| `@barnen` → `@grottan` | Samma båda ljus i den visade scenen och närhetsprovet. E vid stenen för in en anteckning. | Två räknade toner för samma fynd, eller att en frivillig omväg låser spelet. |
| `@rödräv`, `@lodjur`, `@fennek`, `@jaguar` | Varje närbild har platsbunden art, egen storlek och rörelsepaus. | Päls från grannrutan, likadana öron, ben som försvinner i lutningen. |
| `@strand`, `@båt`, `@stup` | Stranddetaljer på nära håll, samma gir för person och däck, bergskam skymmer moln. | Mörk skiva runt öarna, moln genom sluttningar, z-fel eller en dubblerad vattenyta. |
| `@båt` → öppet hav | Håll W och Shift från bryggan. Följ båt och spelare förbi lagunens djupkarta och 4,4 km från öarna. | Lutning saknas, båten försvinner eller spegelbilden blir ett rutnät. |
| `@torget` → `@babylon` | Skilda möten och stabila färger per invånare. | Identiteten byts vid kameravändning eller två personers steg bildar en mätserie. |

## Var gränsen går i dag

Fältbokens bildblad är visuella förlagor och platsberättelser. 72 val av roll och dräkt delar geometri. Verktyg och vapen ger utseende, medan t.ex. vindstövlarna ändrar rörelsen. Stadskvarteren använder gemensamma byggfamiljer. Spelaren kan möta invånare, men det finns ännu ingen komplett ekonomisk simulation eller stridsmodell. Rörelser för fyra nya ensamlevande djur är författade slingor. Var särskilt försiktig med att kalla dem inlärd jakt.

Utanför läget för planetbanor styr B/N `1.25 + sceneTick()/60` för tidsberoende scener. Kameran, flockens minne, journalen och modellens uppdateringar spolas inte tillbaka. Gratis och exakt återställning av hela världen är ett öppet mål. Planetens radie är 6 371 km. Agartha och Naras mark återanvänder terrängkärnan lokalt. Atmosfär, ljus, päls, närsand och vatten har avgränsade beräkningar. Hela universum är varken observerat, simulerat partikel för partikel eller färdigskannat i alla våglängder.

Arbetsgången tar fasta på [PJ Accetturos spelguide](https://gist.github.com/theatlas-hub/3b0c9acff4ae13ce65025151faa184ae). Motorn, förflyttningarna, uppdragen och acceptansproven ovan är GG:s egna.
