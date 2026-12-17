# Logiklabb 171 · Närbilder och väntetider

## Spelbild

[Öppna torget i 1280 × 720](LOGIKLABB-171-torget.jpg). Bilden kommer från spelets WebGL-renderare utan pålagd HUD. Gå till `@torget`, tryck G, vrid kameran mot figuren och zooma in. Jämför fötterna mot stenläggningen, ärmarna när armarna svänger och vaktens profil.

## Vad som har ändrats

- Dräkterna hämtas i källupplösning. Punkterna kan följa två av elva leder samtidigt. Närbilden av trollkarlen har 429 096 punkter och den romerska vakten 209 811. Under 2,35 m kan den finaste versionen byggas stegvis medan en grövre form ligger kvar. I rörelse förfinas en synlig dräkt i taget med ett riktvärde på 1,6 ms per bild. Ett enskilt arbetsstycke, allokering och GPU-uppladdning kan ta längre tid. Cachen rensas i början av bilden mot 48 former och 64 MiB punktbuffertar. Gränsen avser enbart den cachen.
- Torgets vakt och en romersk medborgare läser nu ansiktsdetaljer från spelets befintliga porträttblad. Trollkarlen har separata vyer. Materialens småskala följer figuren och tonas ned på håll. Marginalerna runt punkterna och detaljnivån i figurernas skuggor har minskats. Fötterna stöds av den 11,6 cm höga stenläggningen.
- Stånd och hus med flera bildvinklar kan använda 104 rader per sida mot tidigare 72. De närmaste reliefobjekten delar på 86 000 punkter per vy. Marknader har fått fler fasaddetaljer. Grundmaterial för jord, sten och växttäcke varierar med terrängen. Äpplena och vindruvorna behåller sin tidigare utformning.
- [Aholo Viewer](https://github.com/manycoretech/aholo-viewer) använder strömning av delar på olika detaljnivåer. Här används principen lokalt i GG:s befintliga renderare. Ingen ny motor eller extern tjänst har installerats. [Kerbl med flera](https://huggingface.co/papers/2308.04079) optimerar bland annat täthet och anisotrop kovarians från flera kameravyer. GG uppskattar fortfarande djup från silhuetter och anatomiska mått. Fler punkter ger inte bildinformation om osynliga ytor. Hår, axlar och tyg i profil har kvar skarvar. Hela planeten är inte ombyggd. [Kortfilmen](https://www.youtube.com/shorts/dg3nJj480Kk) granskades i enstaka bildrutor.

## Träning

Vid ett försök att lägga till ett femte lager räknades alla parametrar med även när bara vissa fick ändras. Vid full uppdatering med sju grupper överskreds registerutrymmet också med 8 KiB i det observerade fallet. Nu räknar klient och brygga samma aktiva parametrar. C-kärnan kan bearbeta gradienter i delar om 8 192 tal inom samma 4 MiB. Raderna återläses före återanvändning. Referensprovet kontrollerar vikterna efter både maskerade och fullständiga uppdateringar.

I ett separat mätprov användes en kopia i minnet av en fyralagersmodell med bredd 16, FFN 197, faktorrang 16 och kontext 32. Nio arbetare, lokal C-kärna, Qwen4 och ChatGPT som lokalt textunderlag. Inga anrop till språkmodelltjänster. Ingen aktiv spelrendering eller inläsning av hela Aquarius. Samma startläge gav följande tider.

| Mätning | Före | Efter |
|---|---:|---:|
| Pass 17 | 5 052–5 261 ms | 196 ms |
| Pass 37 | 12 789–14 000 ms efter enbart maskändringen | 350 ms |

192 pass på 16,174 s, 48 tillväxtförsök, ingen observerad övergång till JavaScript-beräkning. Efter första passet var medianen mellan rapporterade träningsoperationer 47 ms, p95 202 ms, p99 391 ms och max 440 ms. Även annat arbete kan ingå i intervallet. Testmodellen låg kvar på 873 godkända steg. Användarens modell skrevs inte över.

Mätserien är rapportbaserad. För ett liknande prov används arbetsbänken i `tests/test_game_engine_cloud_causal_parallel_workbench.py` med den lokala processen `native/cloud-causal/worker.mjs`, modellagring i minnet, `start({maxPasses:0,steps:1})` och paus efter 192 pass. Mät tidsstämplarna vid rapporterade träningsoperationer. Exakta tider beror på modell och maskin. Kommandona nedan prövar beräkningsvägarna med reproducerbara testdata.

## Verifiering från projektroten

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_native_client tests.test_game_engine_cloud_causal_native -k Capacity -k capacity -k five_layer -k projected -k row_bounds -k private_multistep -k native_shape -k register_sequence
$env:GG_TEST_AQUARIUS_FLIGHT = '1'
$env:GG_TEST_AQUARIUS_HD = '1'
$env:GG_TEST_AQUARIUS = '1'
$env:GG_TEST_AQUARIUS_RIDER = '0'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet_flight_budget -k image_volumes_and_rider_joints -k distant_canopy_and_forum -k light_pass_and_baked_sky
$env:GG_TEST_AQUARIUS_RIDER = '1'
& $py -B -X utf8 -m unittest tests.test_game_engine_diffuse_gpu -k planet_flight_budget
```

- Beräkning gav först 18 av 19 godkända prov. Det kvarvarande provet antog att en hel gradient alltid måste rymmas samtidigt. Efter kontroll av den nya uppdelningen och rättad förväntan gick även det provet igenom.
- Språk och grafik gav först 31 av 32. Ledprovet räknade bara den första leden. Nu räknas båda när de har positiv vikt. Omprovet gick igenom. Samtliga fyra direkt berörda prov efter skuggändringen gick igenom, inklusive återställning om skuggpasset avbryts.
- Närmaste detaljnivån byggdes för 72 dräkter och trollkarlen i Qt WebEngine, en i taget. Totalt 16 737 151 punkter. Alla värden var ändliga och texturkoordinaterna inom bildytan. Höjden till högsta punkten var 1,626–2,047 m. Visuell granskning av ett urval, ingen fullständig kontroll av alla dräkter.
- Rymdprovet mäter med Shift, mellanslag och piltangenter. Första ryttarprovet överskred gränsen med 5,495 ms i första fönstret. Efter justering av följekamerans detaljnivå gav slutprovet med ryttare 55–61 bilder/s. Tolv GPU-medianer 2,707–3,514 ms, högsta p95 5,422 ms. Fri kamera gav 59–61 bilder/s och medianer på 1,041–2,329 ms. Provet har kvar gränsen 5 ms per median.
- I den rörliga torgvyn vid kameraavstånd 2,86 låg GPU-medianerna efter förfining runt 31 ms före optimeringen av skuggor och punktytor och runt 23 ms efter. Första kalla bilden tog drygt tre sekunder inklusive start av grafikprogram. Mätningarna är separata från samtidig modellträning i Desktop. De beskriver varken hela bildtiden eller alla orter på planeten.

## Sparat granskningsunderlag

Torgets bild togs i den lokala flygprovsmiljön med `@torget`, G, figurens riktning lika med kamerans plus ett halvt varv, avstånd 2,43 och kameravinkel −0,068 radianer. Klart väder, pågående simulering, fångst vid den 175:e tömningen av WebGL-kommandon. Tid och aktörernas positioner kan variera.

Bilden är en JPEG på 371 066 byte. Den behövs för att kunna jämföra samma utsnitt efter nästa materialändring. Denna rapport och bilden är under 1 MiB tillsammans. Den aktiva C-kärnan på 1 103 424 byte används av programmet. Tillfälliga testkataloger städades automatiskt. Återvunnet diskutrymme mättes inte. Inga extra modellkopior eller fullständiga körloggar sparades.
