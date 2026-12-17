# Logiklabb 170 · Spelprov och begränsningar

GG AI Desktop 170 på disk, 17 december 2026. [Spelguide och kontroller](../GAME.md).

## Från felbild till prov

- **Försenat arbetarsvar.** Vid `GEOMETRIC_CAUSAL_WORKER_TIMEOUT` under en ännu opublicerad beräkning stängs försöket och dess övriga jobb. Nästa pass i samma träning tar ett steg med färre träningsexempel och utan extra tillväxtförsök. Valideringskraven ligger kvar. Ett uteblivet kontrollsvar kan aldrig godkänna en ny modell. Vid försenat textsvar går det att ställa en ny fråga. Fel vid sparning, osäker lagring och protokollfel ska fortfarande synas. Provet fördröjde riktiga arbetarsvar. Det fastställer inte vad som gjorde den tidigare sessionen långsam.
- **Sikt och skala.** Spelarens ögon ligger 1,61 m över marken. Fyrens topp ligger 17,4 m över basen. Segelbåten är cirka 6,12 × 2,07 m med egen djupkontroll. Besök `@båt`, tryck E och håll W ut från bryggan. Byt till Shift + W. Samma styrprov i koden kör 900 steg och sedan 15 000 steg med 40 ms per steg. Båten kom mer än 5,3 km bort.
- **På öppet hav.** Vid en köl utanför djupkartans 144 × 144 m läste det gamla uppslaget nästa rad eller ett värde utanför bufferten. Alla tre rörelsevärden blev ogiltiga vid bland annat (250, 120) m. Utanför lagunen används nu vågberäkningens gräns för djupt vatten, 3 m. Detta är inte ett uppmätt havsdjup. Både skrov och figur syntes i sex separata vyer. Små krusningar räknas lokalt för att undvika rutor i solglittret.
- **Flygning.** P växlar svävaren. W accelererar, Shift ger extra fart, A/D girar och Space/Ctrl ändrar höjdläget. Skrovet, kameran och figuren följer svängen. Vid stor höjd och i rymden ritas figuren med en egen närprojektion i meter. Prova `@solen`, `@månen` eller `@jorden` och G.

## Bildmaterial och terräng

[Sprite.js](../qml/components/engine/RelationCloudSprite.js) binder bilder till elva leder. Den täta ytan ritas med punkter som får en riktad Gaussprofil och optisk täthet. Trollkarlen har fram- och bakvy. För övriga 72 dräktbilder uppskattas djup och rygg. Skärmar, klädkanter och poser kan ge fel i profil. Ett separat stickprov med 9 mm punktavstånd och de tio riktiga bildbladen gav elva aktiva leder per figur och mellan 25 552 och 36 690 punkter. Närbilder använder tätare punkter. Testet av ridställning mäter mot grepp och fotstöd, med toleranserna 5 respektive 5,5 cm.

[Relief.js](../qml/components/engine/RelationCloudRelief.js) använder 16 enskilda motiv och fyra vyer vardera av ett marknadsstånd och ett värdshus. Högst 64 500 splattar används för just detta närfält. På håll används enklare bildplan. Rök, genomlysning och lyktljus är approximationer. Denna bildbaserade rekonstruktion är ingen tränad flervymodell. Djur, utrustning, delar av städerna och marken använder fortfarande geometri. Konceptbilderna visar den önskade stämningen. De är inte skärmbilder ur spelet. DLSS ingår inte.

[Cities.js](../qml/components/engine/RelationCloudCities.js) ger byggnader, gatubeläggning, vandringsvägar och kartor en gemensam plan. Testet kontrollerar mer än 700 avlägsna hus i varje testad stad och anslutningar till mindre byar utom i kraterstaden. Vägarna är lokala, vilket innebär att det fortfarande saknas sammanhängande färdvägar över kontinenter. Forum har en egen minikarta. Verifiera med G vid `@torget` och växla M. Se även `@turkar` och `@skog`. Dis och natt kan fortfarande dölja mycket av Ravnhamn på höjd.

Som inspiration för skilda handelsplatser och kvarter användes [Blizzards beskrivning av Boralus](https://worldofwarcraft.blizzard.com/en-us/news/21952595) och [Civilopedias beskrivning av kvarter](https://civilopedia.app/civilization/7/modern/en-US/concepts/buildings-5/). Stadsplanen beräknas lokalt i GG.

## Omprov från projektroten

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_parallel_workbench -k late_causal_receipt -k pause_cancels_both -k stalled_recovery_keeps
$env:GG_TEST_AQUARIUS_FLIGHT = '1'
$env:GG_TEST_AQUARIUS = '1'
$env:GG_TEST_AQUARIUS_HD = '1'
$env:GG_TEST_AQUARIUS_RIDER = '0'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
$env:GG_TEST_AQUARIUS_RIDER = '1'
& $py -B -X utf8 -m unittest tests.test_game_engine_diffuse_gpu -k planet_flight_budget
```

Fem riktade arbetarprov gick igenom på 54,1 s. De 32 spel- och grafikproven gick igenom på 74,5 s. Flygprovet med ryttaren aktiv gick igenom på 43,2 s. Rymdprovet använder Shift tillsammans med Space och pilar. Det första fönstret över gränsen redovisas separat. För varje sträcka anges spannet av medianer från fyra mätfönster och det högsta p95-värdet bland dem.

| Rymdsträcka | Fri kamera, median ms | Med ryttare, median ms | Med ryttare, högsta p95 ms |
|---|---:|---:|---:|
| Efter uppstigning | 1,040–1,096 | 1,991–2,799 | 4,721 |
| Solen | 1,243–1,527 | 2,045–2,466 | 4,561 |
| Orion | 1,225–1,936 | 2,150–2,699 | 4,986 |

GPU-medianen i övergången med fri kamera var 1,965 ms. I det andra provet aktiverades ryttaren efter gränsen. De följande tolv mätfönstren med ryttaren gav 51–61 bilder/s. GPU-tiden mäter en del av bildtiden. Provet körde Qt WebEngine separat från användarens pågående träning. Det ger ingen garanti för 5 ms överallt eller för en hel bild med alla fönster öppna.

## Bevarat underlag

På skrivbordet i **GG Logiklabb 170** finns tre konceptblad, åtta tidigare vyer och 22 senare vyer. HUD och Karta visar QML-komponenten över en sparad spelbild. Övriga spelvyer kommer från renderaren. De visuella stickproven använde 1280 × 720, fryst tid 5,95 s och klart väder. De kan jämföras manuellt med motsvarande platser ovan. Tillfälliga mellanbilder på 14,67 MiB har tagits bort. Inga modellkopior sparades av proven.
