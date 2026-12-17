# Logiklabb 174 · Från Merlin till invånarna och omgivningen

Merlin i [173](LOGIKLABB-173.md) är den visuella måttstocken. Målet är samma detaljrikedom i hela spelet. Den här uppdateringen ändrar flera delade modeller och material. Sex spelbilder visar hur långt det räcker i de provade miljöerna.

## Granska i spelet

| Plats | Vad som går att se |
| --- | --- |
| [Torget](LOGIKLABB-174-torget.jpg) | Vid `@torget` går det att gå runt invånaren. Kontrollera näsprofil, hårfäste, brosch, ärmslut och veck när han hälsar med **E**. |
| [Marknaden](LOGIKLABB-174-egypten.jpg) | Vrid åt höger vid `@egypten`. Jämför tyg, hud och brons i skugga. Kontaktskuggan under figuren finns även på stenplattor. |
| [Templet](LOGIKLABB-174-grekland.jpg) | Vid `@grekland` syns pelarnas räfflor, frisen, taknocken och den förgyllda stjärnan. Titta även på helgedomen i förgrunden. |
| [Sommarängen](LOGIKLABB-174-sommarang.jpg) | Vid `@sommaräng` syns småblommor mellan grässtrån, stenar och löv. Se på bladen i motljus och på barken nära stammen. |
| [Vargen](LOGIKLABB-174-varg.jpg) | Vid `@varg` får den inlästa modellen med Gaussians och den tillfälliga modellen pälsstruktur i viloposens koordinater. Den inlästa modellen syns här. |
| [Sand](LOGIKLABB-174-sand.jpg) | Gå nära sanden vid `@strand` med **Ctrl** och rikta kameran snett nedåt. Se blandningen av flata skärvor och kantiga korn. |

## Teknik och gränser

* [Invånarna](../qml/components/engine/RelationCloudCitizen.js) använder elva leder, två detaljnivåer och samma ljusmodell som Merlin. 72 dräktval delar 16 kombinationer av snitt och huvudbonad. [16 porträtt](../qml/components/engine/RelationCloudCitizens.png) fördelas stabilt över de mänskliga figurerna. Besökarna behåller sina ansikten. Från 22 m och när bildark saknas används den tidigare förenklade återgivningen. Merlin har fortfarande en egen bakning från Cycles.
* [Materialarket](../qml/components/engine/RelationCloudSwatches.png) delar textursamplare med växtligheten. Det ger separata, filtrerade material för bland annat löv, bark, tyg, läder, päls, ull, fjädrar, fiskfjäll, mark och tak. [Djurarket](../qml/components/engine/RelationCloudWoodlandFauna.png) tillför teckning på varg, hjortdjur och rovfågel. Strandens 25 600 instanser följer siktpunkten inom den ursprungliga öns närzon. Resterande sand använder ytmaterial och procedurdetaljer.
* Två porträtt nåddes först aldrig. Urvalet korrigerades och alla 16 täcks av testet. Vargens tillfälliga modell överskred gränsen på 30 000 hårinstanser. Antalet minskades från 31 202 till 27 272. Det talet gäller den modellen, inte den inlästa gaussiska vargen.
* Arbetet återstår med bland annat kantiga hårfästen, handgrepp, variation mellan ansikten och upprepade träd och hus. Vissa figurer ser fortfarande lätta ut i steget. Bildproven täcker ett urval av platser och ljusförhållanden. Hela spelvärlden och alla animationer har inte bedömts visuellt.

## Verifiering från projektroten

Desktop 174, Windows, 2026-12-17. PowerShell med projektets Python och installerad Node.

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS_FLIGHT="1"
$env:GG_TEST_AQUARIUS="1"
$env:GG_TEST_AQUARIUS_HD="1"
$env:GG_TEST_AQUARIUS_RIDER="1"
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet_resident -k planet_wolf -k planet_wildlife -k planet_habitats -k planet_image_volumes -k planet_astronomer -k planet_light_pass -k planet_flight -k planet_geodesics -k planet_camera -k planet_hdr_vine -k planet_single_weather -k planet_neighbours
& $py -B -X utf8 -m unittest tests.test_app_patch
```

34 speltester godkända på 101,06 s. Efter sista ändringen i päls, arkitektur, skuggor och kläder kördes 14 berörda tester om, alla godkända på 71,59 s. I sista flygprovet med ryttaren aktiv, Shift och pilar respektive Space uppmättes 12 rapportintervall i rymden vid 1280 × 720, från stranden, vid solen och vid Orion. GPU-medianerna låg på 2,414–3,432 ms och 95:e percentilen på 3,035–5,321 ms. Första intervallet rapporterade 45 bilder/s och de övriga 59–61. Ingen mätning av hela skrivbordsappens bildtid eller av stabil prestanda på marken.

Bilderna kommer från Qt WebEngine med samma visningskod som i `tests/test_game_engine_diffuse_gpu.py`. För en motsvarande stillbild, öppna strandscenen, besök platsen enligt tabellen och frys med klart väder, `seconds=4.7` och `freezeTime=epoch`. På torget flyttades kameran med `travel(frame,-1.06,-2.62,y)`, höjd −0,06 m, gir −0,035 och lutning −0,15 radianer. I Egypten ökades giren med 0,94 och lutningen sattes till −0,22. På ängen var lutningen −0,22. På stranden sänktes kameran 1,4 m och lutningen sattes till −0,81. Vargens data förladdades med `loadWolf()`. Bildytan på 1280 × 720 skalades till 1024 × 576 vid JPEG-export. Kallstart med avstängd shadercache tog flera sekunder. Kompilatorn varnade bland annat för derivator i en slinga och möjliga oinitierade värden i himmelsberäkningen.

Sex granskningsbilder på sammanlagt 901 603 byte behölls. Tre ersatta provbilder på 434 132 byte togs bort. De tre nya bildarken på 9 616 394 byte behövs i spelet. Temporära testmappar städades vid avslut.
