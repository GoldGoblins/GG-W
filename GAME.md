# Logiklabb · Den trettonde klangen

**Spela i GG AI Desktop.** Öppna Game Engine → Logiklabb → 3D relationsmoln, använd Aquarius, skriv `@torget` och öppna bildfönstret. Tryck **G**. Merlin ska vara synlig framför kameran. I **C** väljer du en annan dräkt eller tar tillbaka Merlin. Öppna **L** för att besöka ett djur eller en plats. Prova **@barnen** och **E** för en kort spelbar scen.

Det här är arbetsunderlaget för spelet i [den befintliga motorn](qml/components/engine/RelationCloud.js). Filen läses av människor och utvecklingsverktyg. Själva spelreglerna körs i koden. [Spelbilder från 174](docs/LOGIKLABB-174.md) visar invånare, djur och växtlighet. [Merlin i spelmotorn och Cycles](docs/LOGIKLABB-173.md) visar vad 173 ändrar. [Provet för 172](docs/LOGIKLABB-172.md) visar nattvyn och rymdstyrningen. [Underlaget för 171](docs/LOGIKLABB-171.md) tar upp närbilder och väntetider mellan passen.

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
| Resa på ytan | `@båt` och E för att borda, W/S för fart och A/D för roder. E för att lämna. `@passet` och P växlar svävare. Håll W för att accelerera och Shift för extra fart. A/D styr, Space höjer nosen och Ctrl sänker den. |
| Samtala | E eller vänsterklick nära målet. V vid `@varg` under de första 14 sekunderna växlar utflyktens sida. Vänsterklick använder närhetsvalet. |
| Navigera | M visar karta och mål. Följ styr kompassen. Res flyttar spelaren. J visar journalen. C visar kläder, redskap och fynd. L öppnar fälthandboken. H visar sällskap. Esc stänger. |
| Prova tid och väder | B och N pausar och flyttar scenklockan ±1 s. Starta uppspelningen igen för att gå vidare. `@regn`, `@dimma` och `@klart` ger jämförbara väderlägen. |

### Från jorden till Orions bälte

Välj `@orions bälte`. Från vänster ser du Alnitak, Alnilam och Mintaka. Flyg rakt fram med **Shift + pil upp**. De båda yttre stjärnorna passerar på var sin sida innan du når Alnilam. `@alnilam` tar dig direkt till närbilden. Med `@jorden` kommer du till jorden och med `@strand` till övärlden 1,8 miljoner km därifrån.

Spelet använder ett lokalt [urval ur HYG 4.1](qml/components/engine/RelationCloudStarData.js) av David Nash, Astronexus, CC BY-SA 4.0. Av 6 805 poster delar två samma position. Deras ljus räknas ihop. Med solen blir det 6 805 separata lägen. Riktningar och avstånd följer katalogens ögonblicksbild. De flesta närbilder har uppskattade radier utifrån färg och ljusstyrka. Ytdetaljerna är simulerade.

De 33 661 punkterna i den stora kartan kommer från [Véron-katalogen hos NASA HEASARC](https://heasarc.gsfc.nasa.gov/w3browse/galaxy-catalog/veroncat.html). Konerna visar var kartläggningen har observationer. Övriga områden kan innehålla galaxer även när kartan är tom.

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

B/N styr `1.25 + sceneTick()/60` för tidsberoende scener. Kameran, flockens minne, journalen och modellens uppdateringar spolas inte tillbaka. Gratis och exakt återställning av hela världen är ett öppet mål. Planetens radie är 6 371 km. Agartha och Naras mark återanvänder terrängkärnan lokalt. Atmosfär, ljus, päls, närsand och vatten har avgränsade beräkningar. Hela universum är varken observerat, simulerat partikel för partikel eller färdigskannat i alla våglängder.

Arbetsgången tar fasta på [PJ Accetturos spelguide](https://gist.github.com/theatlas-hub/3b0c9acff4ae13ce65025151faa184ae). Motorn, förflyttningarna, uppdragen och acceptansproven ovan är GG:s egna.
