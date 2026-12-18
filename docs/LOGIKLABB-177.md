# Logiklabb 177 · Flyg in i ljuspunkterna

![Tolv spelvyer från konerna till modellerade stjärnytor](LOGIKLABB-177-flygning.jpg)

## Flyg med kvasten

Välj `@nätet` och tryck **G** för att få med spelaren. Rikta kamerans mitt mot en punkt och håll **W** eller **pil upp**. **Shift** ökar farten. En liten styrhjälp håller kursen mot punkten rakt framför dig. Styr åt sidan för att släppa den. När musen har varit stilla i 0,15 sekunder kan en ny punkt fångas upp medan du flyger framåt. Du kan också stanna och starta igen.

* För att börja vid en kvasar, välj `@3c 279 / värd`. Flyg in i galaxen och sväng mot en enskild stjärna.
* För att börja vid en galaxhop, välj `@abell2744`. Du kan flyga vidare mot `@abell2744 / g45` och därefter `@abell2744 / g45 / s190`.
* Vid `@cartwheel` kan du välja `@sikta cartwheel / s10` och hålla **Shift + pil upp** tills stjärnan fyller synfältet.
* Använd `@identifiera` för träffar i siktlinjen, `@nära` för avstånd i rymden och `@dit 1` till `@dit 6` för att välja från senaste söktypen. Sök på nytt efter en förflyttning. `@avstånd` visar vad du närmar dig.

## Från observation till modell

[Underlaget från 176](LOGIKLABB-176.md) anger riktningar, avstånd och bildfält. Konerna speglar katalogens täckning. Den ljusa spetsen i översikten rymmer många överlappande objekt i riktning mot vår egen galax.

I det medföljande urvalet finns 133 062 kvasarposter och 34 448 aktiva galaxkärnor längre bort än 500 000 ljusår. Tidigare kunde själva markören slockna redan när flygningen bytte koordinatursprung. Det gav ett tomt område före den mycket mindre kärnan. Nu finns ett separat sökområde för en modellerad värdgalax kring kärnan. Även avlägsna utbrott får en sådan värd när de saknar en överlappande kataloggalax. Totalt får 173 497 poster en modellerad värd i den packade kartan. Flera poster kan gälla samma verkliga system.

**G** och **S** är lokala spelnummer för modellerade galaxer och stjärnor. Varje modellerad galaxhop får 128 medlemmar. Galaxer får ett urval av 24 576 stjärnor, klotformiga hopar 8 192 och öppna hopar 1 536. Antalen är valda för visningen. En galax kan innehålla långt fler stjärnor i verkligheten. Modellstjärnornas positioner, färger, temperaturer och radier genereras på samma sätt vid varje besök med den här kartversionen. Där det finns bildfält påverkar ljusfördelningen var stjärnorna hamnar. De ljusa partiklar som gestaltar gas och stoft är fortfarande delar av en volym.

I närfältet används lokala koordinater för både grafiken och navigeringen. En stjärnas punkt och dess glödande yta har samma centrum. Upp till två närliggande galaxhopar och fyra stjärnfält hålls aktiva samtidigt. Den stora översikten tonas ned när den lokala himlen tar över. Det kan förekomma korta pauser när ett nytt fält beräknas.

## Kontroller av version 177

Kommandon i PowerShell från projektroten med den installerade Pythonmiljön och Node på sökvägen.

```powershell
.venv\Scripts\python.exe -B -X utf8 -m unittest -v -k test_planet_ tests.test_game_engine_cloud_causal_language
$env:GG_TEST_AQUARIUS_HD='1';$env:GG_TEST_AQUARIUS_FLIGHT='1';$env:GG_TEST_AQUARIUS_RIDER='1';$env:GG_TEST_AQUARIUS_DEEP='1'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
$env:GG_TEST_AQUARIUS_HD='1';$env:GG_TEST_AQUARIUS_FLIGHT='1';$env:GG_TEST_AQUARIUS_RIDER='0';$env:GG_TEST_AQUARIUS_DEEP='0'; .venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_game_engine_diffuse_gpu.DiffuseGPUTest.test_planet_flight_budget
.venv\Scripts\python.exe -B -X utf8 -m unittest -v tests.test_app_patch
.venv\Scripts\python.exe -B packaging/catalog.py verify
```

Alla 25 planettester gick igenom. Det nya styrprovet använder musrörelser, kvast, Shift och pil upp. Det flyger från översikten till 3C 279, svänger in mot stjärna 38 och kontrollerar att samma punkt övergår i en yta inom 3,2 stjärnradier från centrum. Det prövar även fria koordinatbyten, en centimeters förflyttning i närbild, tre flygningar med angivna mål och att en tidigare stjärna återskapas efter att cachen fyllts. Det täcker ett urval av flygvägar.

Bildkartan är separata kameravyer med spelets rymdrendering och ljuspass i Qt WebEngine, 1024 × 576 före förminskning. För närbilder inne i fälten användes 0,25 värdradier för 3C 279, 0,18 för G45, 0,4 för Vagnshjulet, 0,34 för M13 och 0,28 för M51. Stjärnorna visas från 3,1 radier. Bildkartan sparas för visuell granskning.

Den första grafikkontrollen visade att punkterna hade noll synlig styrka i den additiva blandningen. Det rättades och motiven kontrollerades igen. Ett tidigare mätförsök skickade en spelarposition innan visningen hunnit starta. Efter rättning av provet överskred GPU-medianen 5 ms, som mest 9,749 ms vid G45. Efter optimering klarade alla intervall i båda rutterna gränsen för medianen. Enskilda bildrutor kan ta längre tid.

| Slutprov i Qt WebEngine, 1280 × 720 | Intervall | Bilder/s | GPU-median, ms | Högsta 95:e percentil, ms |
| --- | ---: | ---: | ---: | ---: |
| Med kvast vid 3C 279, Abell 2744 G45, Vagnshjulet och S10 | 16 | 46–61 | 2,163–4,315 | 7,710 |
| Fri kamera vid strand, sol och Orion | 12 | 54–58 | 1,594–3,909 | 6,509 |

Prestandaproven gäller de angivna platserna och den här datorn. De startar om från respektive plats för att kunna jämföras. Den sammanhängande flygningen prövas med styrtestet ovan. [Styrning och koordinater](../tests/test_game_engine_cloud_causal_language.py) · [Grafikprov](../tests/test_game_engine_diffuse_gpu.py)
