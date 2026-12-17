# Logiklabb 173 · Merlin i spelmotorn och Cycles

## Vad vi ville uppnå

En enda spelbar figur ska tåla att kameran går från ryggen till ansiktet, även på kvasten. Den böjda hatten, glasögonen, flätan, den mörka dräkten med guldtråd och de böjda knäna hör till originalet. Särskilt viktigt var att få bort den konformade kroppen, sidovyn med utstruket ansikte och de platta händerna.

## Vad bilderna visar

* [Merlin på torget i 173](LOGIKLABB-173-torget.jpg) och [tidigare spelbild i 172](LOGIKLABB-172-merlin.jpg). Välj `@torget`, tryck **G** och dra med vänster musknapp. Avstånd, vinkel och figurernas positioner skiljer sig mellan bilderna.
* [I sadeln](LOGIKLABB-173-kvast.jpg). Hoppa, släpp och håll andra Space minst 950 ms. Vrid till profil. Se hur fingrarna omsluter styret och hur manteln lämnar sadeln. Själva kvasten och vakten på torget är äldre modeller.
* [Form utan färg och siluett](LOGIKLABB-173-form.jpg) och [samma fyra kameror med material](LOGIKLABB-173-vyer.jpg). Framtill skiljs rocken från ärmarna. Snedvyn visar väskans djup, profilen näsa och fläta, baksidan mantelns veck. Hårets kontur är fortfarande kantig på vissa ställen. Provet har neutral bakgrund, 36° vertikal bildvinkel, avstånd 3,37 m och höjd 0,956 m. Kameravinklarna är 0, 0,73, 1,57 och π radianer. Det grå provet visar normalernas riktning med förenklad belysning.
* [Blick](LOGIKLABB-173-blick.jpg). Samma närbild med öppet, halvslutet och stängt ögonlock. Rörelsen sker på modellens yta. Stillbilderna avser styrvärdena 0, 0,5 och 1.
* [Porträtt i Blender Cycles](LOGIKLABB-173-cycles.jpg). Samma närgeometri i vilopos med tre ytkällor, 65 mm objektiv, AgX och 20 sampel per pixel som tak. Material och kamera skiljer sig från spelvyn. Porträttet är en separat kontroll av form och ljus.

Torget och kvasten är riktiga bildrutor från spelets WebGL-renderare i Qt WebEngine, 1280 × 720, klart väder, fryst vid 4,7 s. Starta vid torget. För torget användes reglaget 1,72 m, vinkel relativt framifrån −0,39 rad och lutning 0,071 rad. För kvasten användes 2,52 m, 1,30 rad och 0,118 rad med flygläge 18 m upp. Färgprovet med neutral bakgrund visar materialet med enkel visningskurva. Det saknar spelets skärpedjup och efterbehandling.

## Vad vi lärde oss

På den första Cycles-bilden syntes ett spänne både på bilden av rocken och ovanpå bältet. Hårfästet vid tinningen lämnade en mörk springa. Skägget hade en hård överkant. Jag ändrade rockens bildkoordinater, delade ärmarna vid sömmarna, flyttade in hårfästet, byggde mustaschen och lade till smalare hårstrån. Ett prov med stängda ögon visade en mörk fläck som följde med från fotografiets ögonfransar. Ögonlocken hämtar nu sin färg högre upp på huden.

[De 234 guiderna](../knowledge/research/logiklabb-fotorealism-2026-12-16-guider.md) och [gårdagens analys](../knowledge/research/logiklabb-fotorealism-2026-12-16.md) gav underlag för urvalet. För den här figuren användes framför allt 1–2, 5, 8, 12–16, 53–54, 94, 198, 207 och 227–228. Det är en tillämpning i GG av relevanta moment. Samlingen innehåller också andra motorer, vatten, terräng, rök och verktyg som inte ingår i figurprovet.

* [Principled BSDF](https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html) användes i Blender för att skilja hud, tyg, läder och metall. Spelets shader använder bland annat [GGX och Fresnel](https://learnopengl.com/PBR/Theory), olika råhet och lokalt ytljus. Spelet uppskattar hudens ljusspridning med en varm färgterm.
* [Ambient Occlusion i Cycles](https://docs.blender.org/manual/en/latest/render/shader_nodes/input/ao.html) mäter skymd omgivning. Bakningen provar båda sidor av öppna ytor inom 10,4 cm. Den ljusare sidan används för att undvika svarta veck på tunna ytor. Resultatet blir 84 230 värden och 16 byte filhuvud. Det dämpar omgivningsljuset i spelet. Solen följer världen. Bakningen uppdateras inte efter varje rörelse.
* [Astronomer.js](../qml/components/engine/RelationCloudAstronomer.js) bygger en figur i meter med 11 leder, 1,89 m till hattens topp i grundposen. Bildreferenserna ger färg och landmärken. Djup och dolda delar är tolkningar. Detaljnivåerna delar hörndata och växlar mellan 143 572 och 35 084 trianglar vid 2,60 m på väg in och 2,84 m på väg ut. Punktfiguren finns kvar som reserv vid saknade bilder. Detta är ett modellerat nät, inte en uppmätt 3DGS-rekonstruktion.
* Bakningen är knuten till hörnordningen. Spelet kontrollerar format, längd, antal index, hörnens koordinater avrundade till 0,1 mm och trianglarnas ordning mot en kontrollsumma. Ny form eller ändrad ordning kräver en ny bakning. I Qt-provet ändrades omgivningsljuset med mer än fem procent på 70 624 hörn. Vid utebliven bakning används det inbyggda ljuset.

## Videoreferenser och avgränsning

Jag granskade utvalda bilder, beskrivningar, kapitel och tillgängliga transkript. Jag såg inte alla filmer i sin helhet.

* [Gorge Gate](https://www.youtube.com/watch?v=uI9clPdhf1E&t=26s), [Holden Parsons](https://www.youtube.com/watch?v=rIqFIuUWYaA) och [Nuno Silva](https://www.youtube.com/watch?v=HipTau12taM) gav jämförelser för formljus, ljusriktning, materialvariation och kameraval.
* [Stefan om uppdelade modeller](https://www.youtube.com/watch?v=mbBNQXuJ6_I) och [figurens kroppsdelar, hud och kläder](https://www.youtube.com/watch?v=4uy8X28k49U&t=450s) användes för att granska ihopfogning, storlek och bindning till samma skelett.
* [Material i Blender](https://www.youtube.com/watch?v=4gVTOuuDlbc), [miljöbygge](https://www.youtube.com/watch?v=Udahf4a0UwQ) och [lokal modellering och riggning](https://www.youtube.com/watch?v=S--SebtPhnQ) jämfördes med GG:s kodstyrda modell och lokala provbilder.
* [VizMaker](https://www.youtube.com/watch?v=WRiuqYljDQ4), [pagoden](https://www.youtube.com/watch?v=1dAcJEIlQM8), [Meshy](https://www.youtube.com/watch?v=j3nTKx3rgzQ), [Tripo](https://www.youtube.com/watch?v=2_ZFnJnq6SI) och [fladdermusen](https://www.youtube.com/watch?v=FF07X-VGSP8) är inspirationsmaterial. Inga modeller laddades upp till externa tjänster. Inga externa verktyg installerades.

### Fler jämförelser

I [dalen i Unreal](https://www.youtube.com/watch?v=KimzZ69upCg&t=287s) var två moment särskilt användbara. Varje yta har en ansvarig källa och kontrollerna ska upptäcka avsiktligt införda fel. Blender läser därför Merlins verkliga spelgeometri. Testet flyttar ett hörn 2 mm med oförändrat antal hörn och kontrollerar att en främmande bakning avvisas. Den visuella granskningen behövdes ändå.

* [Blenders modelleringsverktyg](https://www.youtube.com/watch?v=hLnOnkSPLsA), [ytmonterade detaljer](https://www.youtube.com/watch?v=2qdCIDZbF8s) och [avrundade kanter](https://www.youtube.com/watch?v=_XHKLxxn4Ng) gav en konkret kontroll. I profil syntes en glipa bakom broschen och ärmen stack genom guldkanten. Fästet går nu in i tyget, kanten är rundad och kragen har mer vidd. Ett första försök sänkte ned halva broschen i vecket. Den justerades från både front och profil.
* [Chlorophyll och skogen](https://www.youtube.com/watch?v=jUcoVWxfw4s&t=226s) tar upp hur tunna detaljer beter sig på avstånd. Den enklare modellen utelämnar enskilda hårstrån men behåller de stora lockarna. Separata gränser vid in- och utzoomning minskar växlingar. [Vega-filmen](https://www.youtube.com/watch?v=93ff-hDn3AI&t=75s) visar en annan situation med verkliga observationer från flera håll. De ritade vyerna av Merlin är tolkningar utan en sådan kameramätning.
* [Jetmotorn](https://www.youtube.com/watch?v=My80mRXSo1M), [LITHI](https://www.youtube.com/watch?v=HnSTAdz8vuU) och [parallax på ytor](https://www.youtube.com/watch?v=TUAyiCswYt4) gäller bland annat rök, olika skalor på berg och djupillusion vid sneda vinklar. Eld, terräng och väggmaterial lämnades utanför det här figurprovet.
* [Atomics fysikfilm](https://www.youtube.com/watch?v=omzfpqLf5co) länkar till en [egen motor i C++ och Vulkan](https://github.com/ncmmusicproductionz-del/AtomicsPhysicsEngine). Enligt [motorns beskrivning](https://github.com/ncmmusicproductionz-del/AtomicsPhysicsEngine/blob/main/docs/DIRECTION.md) använder terräng och kollisioner samma höjdkälla. Den har flera vattenmetoder. Ingen andra fysikmotor tillkom i GG.

## Kontroll på Desktop 173

Kör från GG-roten i PowerShell med den befintliga Pythonmiljön, Node och Blender 4.2. Välj lediga utdatafiler. Det lokala Blender-tillägget svarade inte, så provet kördes i en separat Blender-process med fabriksinställningar.

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
& $py -B -X utf8 tools/world/render_astronomer_cycles.py merlin.jpg --bake merlin.bin
$env:GG_TEST_AQUARIUS_FLIGHT = '1'
$env:GG_TEST_AQUARIUS = '1'
$env:GG_TEST_AQUARIUS_HD = '1'
$env:GG_TEST_AQUARIUS_RIDER = '1'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language -k astronomer_costume_and_mount
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k image_volumes_and_rider -k planet_flight_budget
```

Första körningen gav 31 av 33 godkända prov. Det nya testet återanvände ett variabelnamn och en mätperiod vid Orion hade GPU-median 5,055 ms. Efter rättningen och införandet av avståndsberoende geometri godkändes båda i omprov. Efter ändringen av ögonlocken, växlingsavstånden och broschen kördes de berörda proven om och godkändes. Alla 33 kontroller har därmed godkänts över körningarna. I en tidigare omgång med ögonlocken nådde p95 7,914 ms vid Orion. Grafikdrivrutinen gav även varningar om överflödiga isnan-kontroller.

| Slutligt flygprov med Merlin | Lägsta till högsta GPU-median | Högsta p95 |
|---|---:|---:|
| Från stranden ut i rymden | 1,790–1,905 ms | 5,293 ms |
| Solen | 1,888–2,662 ms | 5,440 ms |
| Orion | 2,694–3,329 ms | 5,434 ms |

Fyra mätperioder per sträcka med Shift, piltangenter och Space. Rapporteringen under övergången mätte 1,71 ms i median och 3,83 ms vid p95. De tolv perioderna efter uppvärmning gav 48–61 bilder/s. Gränsen 5 ms avser median för GPU-arbetet i varje period. Kallstart, kompileringskostnad och långsamma enskilda bildrutor ligger utanför det löftet. Första stillbilden kunde ta flera sekunder. Jämförelsen isolerar inte effekten av varje enskild ändring.

Sex granskningsbilder på 979 369 byte bevaras för att kunna jämföra spel, form, rörelse och referens. Två nya bildkartor och en binär ljusbakning används av spelet. Den sista bakningens 11 263 317 byte temporära data städades bort. Användarens sparade AI-modell och pågående GG-sessionen lämnades orörda.

**Kvar till fotorealism** är bland annat en helt tredimensionell ögonglob med rörlig blick, tätare naturliga hårövergångar, mer levande mun och mimik samt tyg som reagerar på kontakt med sadeln. Referensbilderna innehåller redan skuggor. En separat uppmätt basfärg och bättre ytdata skulle ge säkrare resultat när ljuset rör sig. Provet omfattar endast Merlin.
