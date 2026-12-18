# Logiklabb · Den trettonde klangen

**Spela i GG AI Desktop.** Öppna Game Engine → Logiklabb → 3D relationsmoln, använd Aquarius, skriv `@torget` och öppna bildfönstret. Tryck **G**. Merlin ska vara synlig framför kameran. I **C** väljer du en annan dräkt eller tar tillbaka Merlin. Öppna **L** för att besöka ett djur eller en plats. Prova **@barnen** och **E** för en kort spelbar scen.

Det här är arbetsunderlaget för spelet i [den befintliga motorn](qml/components/engine/RelationCloud.js). Filen läses av människor och utvecklingsverktyg. Själva spelreglerna körs i koden. [Spelbilder från 174](docs/LOGIKLABB-174.md) visar invånare, djur och växtlighet. [Merlin i spelmotorn och Cycles](docs/LOGIKLABB-173.md) visar vad 173 ändrar. [Provet för 172](docs/LOGIKLABB-172.md) visar nattvyn och rymdstyrningen. [Underlaget för 171](docs/LOGIKLABB-171.md) tar upp närbilder och väntetider mellan passen.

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

* `@månar` listar 66 månar. Begränsa med `@månar jupiter` eller res direkt till `@io`, `@europa` eller `@phobos`. För 34 månar har jag använt olika radier längs axlarna. De övriga visas som klot. Ytmönster och orientering är förenklade.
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
