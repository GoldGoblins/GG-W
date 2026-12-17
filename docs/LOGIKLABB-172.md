# Logiklabb 172 · Nattvyn, figurerna och rymden

## Spelbilder

Tre stillbilder från spelets WebGL-renderare i 1280 × 720, med scenklockan fryst vid 4,7 s och utan gränssnittet. De visar resultatet i enskilda lägen. De kan inte visa hur kanterna beter sig vid snabb rörelse.

* [Kärran i Ravnhamn](LOGIKLABB-172-karran.jpg). Gå till `@goter` och se mot kärran från torget. Provet använde lokala koordinater (9,12 m, −4 m), östlig riktning och påtvingat nattljus. Kontrollera att träet täcker husen och att öppningarna mellan ekrarna är fria. Den exakta kameran och nattbelysningen i felrapporten är okända.
* [Merlin och vakten](LOGIKLABB-172-merlin.jpg). Välj `@torget`, tryck G och vrid kameran ett halvt varv med vänster musknapp. Bilden togs med avståndsreglaget på 2,43 m. Titta på ansiktet, midjan, fållen och mellanrummet mellan ärmen och dräkten.
* [Kvasten från sidan](LOGIKLABB-172-rymd.jpg). Välj `@solen` och G. Dra med höger musknapp för att styra, med vänster för att se profilen och rulla hjulet för att zooma. F riktar om mot solen.

## Vad som ändrades

Kärran, husen och andra fasta bildbaserade föremål skriver djup. När en punkt täcker en ogenomskinlig del av motivet skymmer den bakgrunden helt. En sned projektion får inte minska materialets täckning. Hål i bildens mask är öppna även på håll. Röken har kvar sin genomskinlighet. Fasta bildvolymer slipper sortering för blandning. De fotograferade punktmolnen med egen transparens har kvar sin sortering.

Merlin och den romerska prästen har fått var sitt porträttblad framifrån och från sidan. Formen runt näsa, kind och haka följer huvudet. Merlins skägg, hårlockar, mantel och dräkt har egna former. Handskarna sluter sig kring styret och tyget följer knäna i sadeln. Den äldre manteln används bara när reservfiguren visas. Autofokus tar hänsyn till spelarens placering. Rymdfärden uppdaterar nu även figurens riktning och lutning.

## Vad som saknas för fotorealism

Fler punkter på samma yta gör även en felaktig silhuett tätare. Två genererade vyer lämnar bakhuvud, öron, fingrar och dolda veck osäkra. Profilen speglas på motsatt sida. Det finns fortfarande synliga skarvar i hår, tyg och stövlar. Många andra invånare har kvar den äldre kroppsformen. Kärrans djup är uppskattat från ett motiv.

[GaussianAvatars](https://shenhanqian.github.io/gaussian-avatars) binder punkterna till en deformerbar ansiktsmodell och optimerar ansiktsformen och punkterna tillsammans. [DEGAS](https://arxiv.org/abs/2408.10588) tränas på video från flera håll och styr helkroppen med rörelse och ansiktsuttryck. Den här patchen använder referensbilder och beräknade former. Ingen sådan träning har körts.

Ett relevant nästa prov är en och samma figur med kända kameravinklar runt kroppen, först stilla, sedan i steg och i sadeln. Spara några vinklar för jämförelse. Anpassa punktcentra, storlek, orientering och opacitet till de övriga vyerna. Mät konturen och granska om ansikte, grepp och veck håller i de undanhållna vyerna. Separera ljus från färg så att porträttets skuggor inte ligger kvar när solen rör sig.

## Verifiering på källversion Desktop 172

Kör i projektroten i PowerShell med den befintliga Qt-miljön, Aquarius och WebGL 2 med GPU-tidmätning.

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS_FLIGHT = '1'
$env:GG_TEST_AQUARIUS = '1'
$env:GG_TEST_AQUARIUS_HD = '1'
$env:GG_TEST_AQUARIUS_RIDER = '0'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
$env:GG_TEST_AQUARIUS_RIDER = '1'
& $py -B -X utf8 -m unittest tests.test_game_engine_diffuse_gpu -k planet_flight_budget
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet_image_volumes -k planet_walk_ride -k planet_wildlife_coats -k planet_volume_and_camera -k planet_flight_budget
```

Första körningen gav 32 godkända prov och ett godkänt flygprov med ryttare. Utan ryttare låg GPU-medianerna mellan 1,054 och 2,372 ms. Med ryttaren låg de mellan 3,548 och 4,367 ms. Efter den första körningen justerades täckningen på sneda ytor och kläder och den dubbla manteln togs bort.

Flygprovet mäter fyra intervall per sträcka från stranden, vid solen och vid Orion med Shift, piltangenter och Space. Gränsen är 5 ms för GPU-medianen i varje intervall i rymden. Första övergången särredovisas. Stillbilderna ovan togs i separata kalla starter. Första bilden i staden rapporterade omkring 5 s i mätaren, vilket inte säger hur lång tid följande bilder tar. Shaderkompilatorn varnade för ett möjligt överflödigt `isnan`-anrop.

Samtliga fem berörda prov gick igenom efter sista ändringen. Rymdfärden med ryttare gav 54–61 bilder/s och tolv GPU-medianer på 3,104–3,926 ms. Som högst låg den 95:e percentilen på 5,539 ms. Övergångens median var 2,283 ms. Det finns ingen garanti för 5 ms per bild eller för samma resultat på andra datorer.

Enbart protokollet och tre granskningsbilder på sammanlagt 487 436 byte sparas som testunderlag. En tidigare torgbild på 280 756 byte togs bort. Provens tillfälliga kataloger städades, utan separat mätning av deras storlek. Porträttbladen är spelresurser.
