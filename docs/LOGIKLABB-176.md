# Logiklabb 176 · Från galaxhopar till stjärnor

Målet är att kunna flyga in i samma struktur som först syns som ett litet ljusfält. [Snabbguide och kommandon](../GAME.md#från-det-kosmiska-nätet-till-en-stjärna). Bilderna nedan är tagna ur spelets WebGL-vy.

![21 spelvyer med kommandon. Fjärde raden visar samma pelare genom Hubble, Webb NIRCam och Webb MIRI.](LOGIKLABB-176-rymden.jpg)

## Vad du kan besöka

Den packade kartan har 401 979 poster. Flera instrument, namn, närbilder och händelser kan höra till samma plats. Dessutom finns den äldre stjärnhimlen och 5 595 planetposter i 4 149 system. Planeterna behöver en värdstjärna, avstånd, radier och en användbar banstorlek. Modellen placerar dem på illustrativa cirkelbanor med vald fas. Aktuella planetlägen kräver efemerider.

| Lager | Vad som styr placeringen | Vad bilden visar |
| --- | --- | --- |
| Kosmiska nätet | Katalogpositioner för galaxer, aktiva kärnor och hopar. Fyra överlappande volymer med radierna 26 miljarder, 5 miljarder, 600 miljoner och 70 miljoner ljusår. | En utjämnad modell av katalogtätheten med simulerad gas. Konerna speglar observationsurvalet. Luckor i mätningarna är inte bevis för tomrum. |
| Lokala galaxer | Avståndsmoduler och andra avståndsmetoder från [Pace, Local Volume Database 1.1.3](https://github.com/apace7/local_volume_database/releases/tag/v1.1.3). 503 tillagda dvärggalaxer och 97 uppdaterade avstånd. | LMC och SMC har vardera en gemensam placering för sina namn. Nya dvärggalaxers storlek avser halvljusradien. |
| Stjärnor | 206 739 stjärnposter, varav 100 817 med Gaia DR3 som huvudnamn. Avstånd från katalog eller invers parallax. | Uppmätta eller fotometriskt uppskattade radier. Färg, skimmer och minsta punktstorlek är visningseffekter. |
| Nebulosor och stoft | 64 bildlager på 384 × 320 prov vardera. Flera bilder kan beskriva samma område i olika våglängder. | Anisotropa gaussiska ljuspunkter i lokala koordinater kombineras med ljusspridning och absorption längs synstrålen. Där bilddata saknas används reproducerbara modeller. |
| Händelser | Katalogiserad riktning och avstånd från rödförskjutning, värd eller publicerad uppskattning. | Komprimerade förlopp och illustrativa radier för utbrott. |

Spelet läser [atlasen](../qml/components/engine/RelationCloudSurvey.bin) lokalt. Riktningar gäller solsystemet. Kartan använder ljusår och flygvyn räknar i meter från ett rörligt lokalt origo. För rödförskjutning används medföljande avstånd i en platt modell med H₀ = 67,4 km/s/Mpc och Ωₘ = 0,315. Kända vinkelstorlekar skalas med vinkeldiameteravstånd. Egenrörelser, avståndsfel och skilda katalogepoker kan förskjuta enskilda objekt. Det är en ögonblicksbild med blandade observationstider.

## Bildpassning

* [Pelarna](https://esahubble.org/images/heic1501a/) har ett eget bildfält på 4,72 bågminuter i M16. De alternativa filtren följer tre pelartoppar. [MUSE](https://academic.oup.com/mnras/article/450/1/1057/1009600) ger stöd för djupordningen. Gasens tjocklek och småskaliga struktur är valda för visualiseringen. [Södra ringen](https://iopscience.iop.org/article/10.3847/1538-4357/ad2848) har två modellerade ringstrukturer.
* [Romanfältet](https://science.nasa.gov/asset/roman/galactic-center/) innehåller mycket mer ljus än urvalet av individuella stjärnor. Vid inpassningen låg medianfelet kring 0,54 pixel för 88 matchade kontrollstjärnor. För Fiskhuvudet var det cirka 0,46 pixel för 84 matchade kontrollstjärnor. Siffrorna avser de matchade delmängderna i respektive referensbild. Det här är rapporterade prov från byggtillfället. Inga fullständiga råbilder eller mellanresultat sparades med rapporten.
* [Taffy](https://www.astropix.org/image/noirlab/noirlab2308a) har två centrum och ett gemensamt Gemini-fält. [UGC 12914](https://simbad.harvard.edu/simbad/sim-id?Ident=UGC+12914) och [UGC 12915](https://simbad.harvard.edu/simbad/sim-id?Ident=UGC+12915) delar det avrundade avståndet 180 miljoner ljusår. Det verkliga djupet mellan dem är osäkert.
* [SN 2023ono](https://www.wis-tns.org/node/159007) och ESO 480-G11 delar antaget djup. Den ljusa förgrundsstjärnan går att nå genom `@förgrund ESO 480-G11`. Avvikelsen på 0,085 pixel för supernovan är en kontroll mot en använd passpunkt, alltså intern överensstämmelse. [Pennans front](https://esahubble.org/images/opo0316a/) är ett utsnitt i [NGC 2736](https://www.eso.org/public/news/eso1236/).
* [Orion A](https://chandra.si.edu/photo/2026/winter/index.html), [Klipporna](https://chandra.si.edu/photo/2022/chandrawebb/more.html) och [Kattögat](https://chandra.si.edu/photo/2008/catseye/more.html) har separata filter. Skärmbilder utan fullständiga koordinatdata är visuella referenser. Färger kan representera ljus utanför ögats känslighet. Bildpunkter ger ingen entydig tredimensionell mätning. Ljuspunkterna i gasen har inget eget påhittat katalognamn.
* `@ir`, `@uv`, `@halfa`, `@gamma` och `@cmb` jämför riktningar på himlen. Hα är en spektrallinje i väte. Alfa- och betapartiklar har inte använts som avståndsmått. Gammalagret använder flödesviktade källor från Fermi. De två nya himmelskartorna är samplade i 512 × 256 punkter.

## Underlag och återbygge

[Byggverktyget](../tools/world/build_distance_atlas.py) körs med Python, NumPy, Pillow och DuckDB. Med motsvarande egna indata blir kommandot `python -B tools/world/build_distance_atlas.py indata atlas.bin bildfält`. Bygget hämtar ingenting på nätet. Följande filer används.

* [HYG 4.1](https://github.com/astronexus/HYG-Database) av David Nash, Astronexus, `hygdata_v41.csv`, och [OpenNGC](https://github.com/mattiaverga/OpenNGC) av Mattia Verga, `NGC.csv` och `addendum.csv`. Bearbetade katalogdelar med dessa data behåller [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [LVDB](https://local-volume-database.readthedocs.io/en/stable/usage.html) använder `comb_all.csv` från Andrew Pace och medarbetare.
* [ESA Gaia och DPAC](https://gea.esac.esa.int/archive/) med DR3, `gaia2.csv`, `gaia_w3.csv` och `gaia_detail.csv`. Ursprungliga 30 fält med G < 16 plus ett urval på 40 000 mot centrum med G < 15,5. W3 har G < 13,2 inom 1,35° från 36,8° och 61,87°. Sista 28 fälten följer `DETAIL_QUERY`. Kvalitetsurvalet är parallax delad med fel över 8 och RUWE under 1,4. Närhet i riktning och avstånd används för att undvika dubbletter. Täta dubbelstjärnor kan sammanföras. Urvalet är ofullständigt.
* [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html) vid Caltech/IPAC, `exo.csv` från `pscomppars`. [WISE H II](https://astro.phys.wvu.edu/wise/) använder `WISE_HII_V3.0_website.csv`. [HEASARC](https://heasarc.gsfc.nasa.gov/W3Browse/) använder `heasarc_<namn>.tdat.gz` för hstaec, mwsc, globclust, plnebulae, mcxc, atnfpulsar, snrgreen, asiagosn, swiftgrb, fermilgrb, rssgrbag och veroncat.
* [JWST-observationsmetadata](https://huggingface.co/datasets/juliensimon/jwst-observations) från Julien Simon, CC BY 4.0, `jwst_observations.parquet`. Matchning via namn och riktning ger indikativa observationsdatum. 3 399 poster innehåller HST och 573 JWST. Metadata räknas separat från bilderna.
* [WHAM](https://lambda.gsfc.nasa.gov/product/foreground/fg_wham_h_alpha_map_info.html) med `lambda_WHAM_1_256.fits` och [Fermi LAT FL16Y](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/fl16y/) med `gll_psc_v41.fit`. Äldre lager använder IRAS, GALEX och WMAP.
* Bildprover från de delade referenserna i `0.png` till `55.png`, med `roman.jpg` för fält 14, samt `56.jpg` till `63.jpg` enligt `EXTENSIONS`. Förbered källorna enligt beskärningarna i byggverktyget. De privata originalen distribueras inte. En exakt ombyggnad kräver samma kataloguttag och bildfiler.
* Bildkrediter omfattar [NASA, ESA, CSA, STScI och Webb-teamet](https://science.nasa.gov/mission/webb/multimedia/images/), [Hubble Heritage](https://science.nasa.gov/asset/hubble/the-pencil-nebula-remnants-of-an-exploded-star-ngc-2736/), [Mystic Mountain](https://science.nasa.gov/photojournal/hubble-captures-view-of-mystic-mountain/), NASA/CXC/SAO, ESA/XMM, T. Preibisch, T. Megeath, L. Frattare, R. Foley, A. Pagan, Gemini/NOIRLab/NSF/AURA, M. Rodriguez, T. A. Rector, J. Miller, M. Zamani, D. de Martin, A. S. Castelli, WIYN och R. Cool. Andra bildreferenser kom från Space 8K och universewonders. Upphov och vidareanvändning av alla tredjepartsbilder är inte verifierade för offentlig publicering.

## Kontroller av version 176

Kör från projektroten med den lokala Pythonmiljön och Node på sökvägen.

```powershell
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_ tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1';$env:GG_TEST_AQUARIUS_FLIGHT='1'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_app_patch
.venv\Scripts\python.exe -B packaging/catalog.py verify
```

Planetserien innehåller 24 tester. Den läser den packade filen från disk, kontrollerar alla positioner och radier, slår upp varje post med `@post` och kontrollerar värdstjärnorna för samtliga planeter. Den jämför en sökning i k-d-trädet mot en full genomsökning. 13 beräknade flygningar från `@nätet` nådde mindre än 3,2 målradier från centrum vid simulerade 30 steg per sekund. Övriga resmål kontrollerades genom direkt uppslag. Alla 64 bildlager gav ändliga ellipser och klarade återprojektion till sina källpixlar i provet. Det testar koordinatomvandlingen. Verkliga djup är fortsatt osäkra.

Vykartan ovan visar separata stillbilder från Three.js i Chrome med halvflyttalsbuffert, optisk efterbehandling och 768 × 432 före förminskning. Kör respektive kommando i Logiklabb för att återskapa motiven. Förhandsvisningen är en visuell kontroll av utvalda fält.

På den här datorn gav flygprovet i Qt WebEngine vid 1280 × 720 först 27,340 ms i median vid strandpassagen. Efter första optimeringen nådde Orion som mest 5,061 ms. Slutprovet gav 58–60 bilder per sekund i tolv mätintervall vid stranden, solen och Orion. GPU-medianerna låg mellan 1,166 och 3,803 ms, under gränsen 5 ms. Högsta 95:e percentilen var 5,047 ms. Gränsen gäller medianen. Andra himmelsfält har ingen uppmätt bildfrekvens här. Under rörelse samplas den diffusa gasen glesare. När kameran stannar återställs detaljnivån.

De första funktionstesterna fångade bland annat en filnamnskrock med markvyn och en avvikelse i närflygningen vid kvasaren. Originalet för markvyn återställdes och rymden har nu en egen modul. Alla 24 planettester passerade efter rättning. Berörda tester kördes om efter grafikoptimeringen. [Källkod för kontrollerna](../tests/test_game_engine_cloud_causal_language.py).
