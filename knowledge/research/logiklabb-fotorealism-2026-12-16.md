# Logiklabb · Från geometrisk form till material i ljus

Granskning 16–17 december 2026 · GG Desktop patch 164 på disk · [234 guider med sökord och tillämpning](./logiklabb-fotorealism-2026-12-16-guider.md) · [Mätmetod](#metod)

## Vad användaren vill uppnå

En interaktiv värld som håller ihop visuellt från omloppsbana till enstaka blad, päls, sten, frukt och vattendroppar. Behåll färgen i den första lagunen, molnens volym, skiftande tid på dygnet och fri rörelse. Tekniken ska bevisas i närbild och i rörelse före utrullning till samtliga miljöer. Bilden av guldet i munnen är särskilt viktig för hur form, material och ljus samspelar.

## Vad undersökningen visade

**Börja med två ändringar som måste fungera tillsammans.** Låt reflektioner och diffus belysning behålla sitt ljusomfång ända fram till kameran. Ge sedan varje yta en begriplig form och ett separat material, med vingården som första hårda prov. Det här är teknisk research med reproducerbara mätningar och fristående Cycles-bilder. Inga av dessa jämförelser ändrar spelet.

### Samma tre material under två belysningar

![Jämnt omgivningsljus på en metallisk, en ljus och en violett provyta](./logiklabb-2026-12-16-jamnt.jpg)

![Samma kamera, material och exponering med fyra riktade ytkällor](./logiklabb-2026-12-16-riktat.jpg)

Från vänster syns guldfärgad metall, en ljus spridande yta och ett mörkt fruktskal. I den andra bilden går det att följa ljuskällornas utbredning i metallen, en bred ljusövergång på den ljusa kulan och ett smalare blänk över ojämnheterna i den mörka. Även det nästan svarta bandet i metallen beskriver rummet. Det är en viktig ledtråd från munbilden. Att måla hela metallen gul skulle utplåna den kontrasten.

Kamera, golv, kulor, material och exponering är låsta. Omgivningens styrka och fördelning av ljus ändras tillsammans. Det är en jämförelse mellan två ljusmiljöer. Total belysningsstyrka är inte matchad. Bilderna visar materialbeteende, de mäter inte den verkliga reflektansen hos en viss tand eller druva.

### Samma geometri som i vingården

![Vinrankans ursprungliga trianglar, normaler och färggrupper i ett separat Cycles-prov](./logiklabb-2026-12-16-vinranka.jpg)

Här används modellgeneratorns positioner, trianglar, normaler och färggrupper. Jag flyttade axlarna till Blender, använde en enkel färgtolkning och ersatte spelshadern med ett neutralt material. Även när formerna fångar studioljuset går det att räkna hörnen på de gröna kloten. Ingen separat bärstruktur framträder. Bilden är ett formprov och ingen exakt återgivning av färgen i spelet.

### Kontrollerat närprov av en klase

Här ändras frågan. Om de enskilda bären finns, hur mycket gör själva ytans uppbyggnad? Jag byggde en separat provkropp av 41 bär i Blender, med gemensamt sfärnät och separata instanser. Samma ljus, kamera och former gäller för A och B. C adderar små ytdroppar i geometri. D undersöker en annan vinkel och ett annat ljus.

| A · En jämn yta | B · Samma form med varierad yta |
|---|---|
| ![Enhetligt druvskal](./logiklabb-2026-12-16-skal-a.jpg) | ![Vaxhinna, färgvariation och mikrorelief](./logiklabb-2026-12-16-skal-b.jpg) |
| **C · Ljusbrytande droppar** | **D · Ny vinkel med fyllnadsljus** |
| ![Samma klasform med droppar](./logiklabb-2026-12-16-skal-c.jpg) | ![Kontroll av droppar i sidovy](./logiklabb-2026-12-16-sidovy.jpg) |

A har en jämn färg och råhet 0,425. B använder sex pigmentvarianter, färgbrus i skala 3,1, en mask för vax i skala 7 och porer i skala 85 i normaliserade objektkoordinater. Vaxet ökar råheten lokalt från 0,19 mot 0,62 och dämpar grundfärgen. Ljusspridning, klarlack och mikrorelief justerades också. Effekten av just en av dessa parametrar kan därför inte utläsas ensam. I B syns skiftningar inne i reflexerna på de övre bären. C fångar lampan i små punkter med brytningsindex 1,333. I den första sidovyn låg droppar vid golvet eftersom transformerna inte hade uppdaterats. Efter uttrycklig uppdatering ligger de synligt på klasen. Den felaktiga bilden togs bort.

**Kvarstående brister.** För regelbundna våningar av bär, samma grundform, några för täta möten, tunn stam och mörkt centrum. D har hjälp av fyllnadsljus. Ingen fullständig kontroll av skärningar eller botanisk passform är gjord. De stora studioproven är avsiktligt skalade för optisk jämförelse. Ljusspridning och fokus måste kalibreras om för verklig storlek. Detta är ett materialprov utan spelintegration, fotogrammetri eller 3DGS.

## Vad som redan finns i GG

Avser [motorkoden](../../qml/components/engine/) på disk. Radangivelser gäller patch 164. Tidigare [sex spelvyer](../../docs/gg-logiklabb-material-164.jpg) jämfördes visuellt med användarens bilder. Vattnet och de täta överlappningarna fungerar bäst vid stranden. På fjordbilden framträder upprepade koniska granar och en jämnt lysande strandremsa. I närbild på marknaden har frukten separata former men tyget är kantigt. I skogen är silhuetten och pälsens riktning fortfarande svaga vid öra, ben och svans. Det är visuella bedömningar av de visade vinklarna.

| Del | Belägg | Praktisk konsekvens |
|---|---|---|
| Renderare | [DisplayWorker](../../qml/components/engine/RelationCloudDisplayWorker.js#L874) begär WebGL2 och bygger LightPass för öläget. Det finns en separat presentationsväg och egen tidmätning. [Aquarius](../../qml/components/engine/RelationCloudAquarius.js#L1) laddas av kontextarbetaren. | Lägg material och komposition i visningsdelen. Låt simuleringen ge tid, vind, fukt, tillstånd och position. Ett nytt skuggprov ska inte ändra vad modellen lär sig. |
| Vinranka | [BiomeModels, rad 283–291](../../qml/components/engine/RelationCloudBiomeModels.js#L283) ger två stolpar, två reglar, tolv gröna och tolv lila ellipsoider. Båda använder roll 1. [Biosphere, rad 103](../../qml/components/engine/RelationCloudBiosphere.js#L103) sätter bladflaggan för den rollen. | Kontrollräkningen ger 64 trianglar för stödet, 360 gröna och 360 lila. Samtliga 720 färgade trianglar delar roll. En lila form är alltså hela klasen med en bladyta. |
| Repetition | [Biosphere, rad 206](../../qml/components/engine/RelationCloudBiosphere.js#L206) ger 16 × 12 placeringar. [Modellcachen](../../qml/components/engine/RelationCloudBiosphere.js#L374) delar form per typ. | 192 platser med samma grundform. Raderna är rimliga i en odling. Stam, skott, luckor och klase behöver egen stabil variation. |
| Bakning | [bakeSky](../../qml/components/engine/RelationCloudBiomeModels.js#L11) integrerar skydd mot himlen från tio håll i en 128² djupbild per riktning och multiplicerar resultatet in i färgen. Urvalet vid rad 448 saknar vinrankan. | Dela upp omgivningsskugga och pigment. Använd dynamisk skugga för det som rör sig. Kontrollera dubbel mörkning mot slutpasset. |
| Volym och ytskikt | [Volume](../../qml/components/engine/RelationCloudVolume.js#L5) bygger en 64³ textur med fyra kanaler och fyra frekvensband. Bildatlasen innehåller skogsmark, travertin, granit och sand. | 1 MiB för volymens basnivå. Den ger rumslig variation. En uppmätt yta behöver också normalriktning, råhet, verklig skala och egen ljusrespons. |
| Reflexer | [Biosphere, rad 331–365](../../qml/components/engine/RelationCloudBiosphere.js#L331) har redan mikroyteglans, bladgenomlysning och förenklad reflektion. Metallen använder himmel och mark. Fruktkod finns för marknadsroll 28. | Den koden kan återanvändas som utgångspunkt. Närliggande mörka föremål, en smal ljusöppning och materialets olika frekvenser behöver återges i reflexen. |
| Splatting | [Captured](../../qml/components/engine/RelationCloudCaptured.js#L1) anger två fångade objekt och en konverterad byst. [Splats](../../qml/components/engine/RelationCloudSplats.js#L193) placerar dem lokalt. [Wildlife](../../qml/components/engine/RelationCloudWildlife.js#L357) väljer upp till fyra av varg, hjort, hind, rovfågel och fågel inom sex världsenheter för ett genererat detaljskikt. | Testa den femte individen som byter plats med den fjärde. Stabil övergång behöver mätas. Flera av djuren har bara det underliggande nätet på avstånd. |
| Värld och vatten | [PlanetView](../../qml/components/engine/RelationCloudPlanetView.js#L405) beräknar uppspolning och skum. Rad 424 och 517 använder 1280 × 720 för molnprov. [Island](../../qml/components/engine/RelationCloudIsland.js#L1318) ritar en separat spegelvy. | Kontrollera faktisk buffertstorlek före dynamisk upplösning. Följ både spegelvägen och fjärrvattnet. Det äldre punktmönstrets nuvarande orsak är inte fastställd. |

### Var ljusinformationen går förlorad

[Biosphere rad 368](../../qml/components/engine/RelationCloudBiosphere.js#L368) anropar [film](../../qml/components/engine/RelationCloudDisplayWorker.js#L98) redan i materialpasset. [LightPass](../../qml/components/engine/RelationCloudLightPass.js#L136) försöker därefter uppskatta ljuset med `src*src`. Dess scenmål skapas utan angiven flyttalstyp. Med den lokala Three.js-versionen 187 fick motsvarande konstruktor RGBA med osignerad byte. Kontaktdelen använder tolv prov vid halv upplösning i varje led och tonas ned mellan 65 och 105 djupenheter. Slutpasset skärper och lägger till lite linsljus.

Jag körde samma skaläruttryck för neutralt vitt, avrundade till åtta bitar och beräknade kvadraten. Det här är ett CPU-prov av ekvationerna, utan GPU-avläsning, kantblandning eller dithering. Indata är testvärden i shaderformeln. Deras fysiska enhet är inte kalibrerad.

| In i film | 0,18 | 0,76 | 1 | 1,5 | 2 | 4 | 8 | 16 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Avrundad kod | 44 | 196 | 234 | 252 | 255 | 255 | 255 | 255 |
| Efter kvadrering | 0,02977 | 0,59079 | 0,84208 | 0,97661 | 1 | 1 | 1 | 1 |

**Konsekvens.** Fyra olika reflexnivåer blir samma vita värde. Varken efterföljande glöd, uppskärpning eller kvadrering kan avgöra vilken som var starkast. Enbart byte av buffertformat lämnar också den tidiga tonkurvan kvar.

## Föreslagen teknik i rätt ordning

### 1. En ljusberäkning och en kamera

1. Behåll nuvarande väg som jämförelse. Ange uttryckligen färgrymden för varje indata. Märk färgfoton och målade färgkartor korrekt. Normal, djup, råhet, metallhalt, tjocklek och masker läses som data. Nuvarande färgkonstanter använder bland annat `setHex(..., LinearSRGBColorSpace)`. En generell extra gammakurva skulle därför vara fel. Se [Three.js om färghantering](https://threejs.org/manual/pages/color-management.html).
2. Prova ett linjärt RGBA16F-mål för strålning före kameran. Kontrollera [stöd för flyttalsmål](https://developer.mozilla.org/en-US/docs/Web/API/EXT_color_buffer_float), [antal sampel för just formatet](https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext/getInternalformatParameter), att mål med djup och eventuell MSAA går att använda samt att blandning och upplösning fungerar med vald drivrutin. Behåll fungerande reservläge. Ett enda färgmål på 1280 × 720 går från 3,52 till 7,03 MiB. Djup, multisampling, kopior och andra pass tillkommer.
3. Separera materialets råa ljus från visningen. Följ `film` genom DisplayWorker, Biosphere, Island och PlanetView. Kontrollera även himmel, eld, spegelpass, partiklar, 3DGS och undervattensvy som kan lämna färg i andra skalor. Kombinera jämförbara ljusvärden före exponering. Ersätt den nuvarande kvadreringen i den nya vägen och ställ om alla trösklar som använder visningsfärg.
4. Beräkna diffus himmel med förintegrerad belysning och riktade reflexer från filtrerade miljökartor med råhetsberoende mipnivå och BRDF-tabell. Lägg till en lokal reflektion för rum, valv eller kaj där den behövs. Behåll lagunens plana spegling och undvik att addera samma himmel två gånger. För ytkällor ska reflexens utsträckning motsvara ljusets vinkelstorlek. Se [PBRT om ytkällor](https://www.pbr-book.org/4ed/Light_Sources/Area_Lights) och [förfiltrerad spegelbelysning](https://learnopengl.com/PBR/IBL/Specular-IBL).
5. Dela upp direkt ljus, indirekt ljus och kontakt. Låt lokal ocklusion dämpa omgivningsbidraget. Håll solskuggan och infallande ljus separata. Prova solskugga i kaskader med stabiliserade texelsteg. Låt moln och dimma dämpa sikt med optisk tjocklek samtidigt som fasta öar fortsätter skriva djup.
6. Beräkna glöd ur bevarade starka ljuskällor. Använd en gemensam exponering och en sammanhängande visningstransform. Jämför först med fast exponering, därefter med gradvis anpassning. Jämför AgX och spelets tonkurva var för sig på samma linjära bild. Se [Unreals färggradering](https://dev.epicgames.com/documentation/en-us/unreal-engine/color-grading-and-the-filmic-tonemapper-in-unreal-engine).
7. Vänta med tidsfiltrering tills föregående kamera, rörelse hos blad och djur, djupavvisning och återställning vid teleport fungerar. Håll separat historik per vy. Granska eftersläpning vid stjärnor, skum, fågelvingar och tunna staket. Ingen tränad uppskalningsmodell har verifierats.

### 2. Materialreglage och mätbara variationer

Alla intervall nedan är **provpunkter** för att skilja effekter åt. De är inte uppmätta värden från användarens bilder. Byt en variabel åt gången och fotografera den virtuella scenen med oförändrad kamera. Siffrorna hänvisar till [guideregistret](./logiklabb-fotorealism-2026-12-16-guider.md).

| Fråga | Styrning i verktygen | Vad som ska prövas i GG |
|---|---|---|
| Vad speglas i guldet? | Principled Metallic 1. Basfärg i linjärt RGB (1, 0,766, 0,336) enligt [Epic, uppmätta metaller](https://dev.epicgames.com/documentation/en-us/unreal-engine/physically-based-materials-in-unreal-engine). Variera Roughness 0,09 / 0,16 / 0,30. | Smala ljuskällor och mörka mellanrum ska vandra i kurvaturen. Rotera ljuset. Granska både slipriktning och verklig kantprofil, särskilt på brons i Rom. Guide 53–55, 229–230. |
| Vad ger en ljus yta djup? | Metallic 0. Jämför Subsurface Weight 0 / 0,16 med konstant radie och skala. Variera sedan radien mot känd tjocklek. | Kontrollera att skuggan mjuknar nära en tunn kant utan att ytan ser självlysande ut. Avsikten är en visuell provyta. Guide 1, 113. |
| Varför syns både blankt och matt? | Variera Coat Weight 0 / 0,1 / 0,25 samt Coat Roughness 0,08 / 0,2. Behåll basens råhet. | Använd egna normaler för överdrag och underlag där det behövs. Bevara energi mellan skikten. Se [Khronos om klarlack](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_clearcoat/README.md) och [Three.js fysiska material](https://threejs.org/docs/pages/MeshPhysicalMaterial.html). |
| Var bryts ljuset? | Håll transmission separat från täckning. Prova vatten med IOR 1,333 och glas med 1,52 som startvärden. Ange sträckan i mediet. | Kontrollera att djup färgar och dämpar bakgrunden och att silhuetter framför glaset inte dras med. Se [transmission](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_transmission/README.md) och [volym](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_volume/README.md). |
| Hur ser blad och fibrer ut bakifrån? | Tvåsidigt blad, tjockleksmask och orienterade normaler. Kontrollera opacitetsgräns 0,35 / 0,5 / 0,65 i färg och skugga. | Bevara yttäckning vid minskning, styr motljus över tunn vävnad och rikta päls efter växtriktning. Guide 2, 55–56, 116, 165. |
| När blir mikrodetalj till glitter? | Mät normalens variation under pixelns yta. Jämför ordinarie och filtrerad normal med råhetskompensation. | Filtrera höga frekvenser på avstånd. Kontrollera att det ger stabila blad när kameran rör sig sidledes. Guide 5, 7, 105, 221. |
| Vilken karta hör till vilken kanal? | [Unity HDRP 14 Mask Map](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Mask-Map-and-Detail-Map.html) använder R metall, G AO, B detaljmask, A släthet. | Vid intern ORM-konvention blir R = AO, G = 1 − släthet, B = metall. Spara detaljmask separat. Specificera hur råhet kvadreras en gång till GGX-parametern. Kontrollera med konstanta kanalvärden. |
| Vilken detalj ska bakas? | Modellera fasning och silhuett, lås skala, UV-sömmar, tangentbas och triangulering. Använd Selected to Active och bur som omsluter detaljen men inte grannytan. | Baka normal, omgivningsskugga och relevanta höjd- och tjockleksmasker. Håll riktat dagsljus utanför pigmentet. Inspektera genomslag och marginaler ända ned i mipkedjan. Guide 16, 28–31, 38–40, 79. |

### 3. Bevisa formen i vingården

Enligt [UC Agriculture and Natural Resources om vinstockens uppbyggnad](https://ucanr.edu/sites/default/files/2017-08/267269.pdf#page=11) och [den botaniska genomgången av Vitis](https://www.botanybrisbane.com/plants/vitaceae/vitis/) är förgrening, bladskaft, klängen och bärens yta användbara kännetecken. Det kompletterar användarens närbild. PDF-underlaget gick att granska som indexerad text och figurbeskrivningar. Direkt bilduttag ur PDF:en fungerade inte.

- Centrera stockens ved vid stödet. Bygg två ojämna armar längs trådarna. Låt skott utgå från noder med mätbar riktning och avstånd. Lägg klasar vid verkliga fästen. Klängen tvinnar sig runt tråd där de når den.
- Forma bladets flikar och större hål i profilen, böj mittnerven och variera förslitning. Baka små tandningar, ådror och tjocklek. Låt genomlysningen dämpas vid nerverna. Behåll lägre grenar och skuggade blad mörkare genom ljusberäkningen.
- Dela klasen i huvudstjälk, sidogren, skaft och bär. Tillåt asymmetri, luckor, olika mognad och skuggade innersidor. Kontrollera skärning mellan bär. Fäst ytskiktet i lokala koordinater. Prova fruktrollen från marknaden efter att ha tagit bort dess förenklade färgtillägg för försöket.
- Gör ett litet bibliotek av variationer, välj per stabil växtidentitet och dela mellan färg-, djup-, skugg- och spegelpass. Behåll samma identitet vid byte av terrängcell. Simulera vind med störst utslag vid spetsarna och lägre respons i tung frukt.
- Räkna projekterad diameter i pixlar med bildhöjd × diameter / (2 × djup × tan(vertikal bildvinkel / 2)). Prova separata bär över 6 px, förenklade ytterbär vid 2–6 px och samlad klaskropp under 2 px. Hysteres vid nivåbyte. Detta är föreslagna försök, inga fastslagna gränser.

### 4. Gaussian splatting och verklig fångst

| Metod | Användning i den här världen | Kontroll |
|---|---|---|
| [COLMAP](https://colmap.github.io/tutorial.html) och [3D Gaussian Splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/) | Fotografera samma stilla motiv med stor överlappning och förflyttad kamera. Börja med sten, bark eller en stilla klase i mjukt ljus. Registrera kameror, optimera position, utbredning, opacitet och utseende. | Håll undan ett antal vyer före optimeringen. Kontrollera dem från nära håll, sidan och ovanifrån. Bilder på olika stränder anger utseende men räcker inte för att bestämma ett gemensamt djupfält. |
| [Mip-Splatting](https://niujinshuchong.github.io/mip-splatting/) | Kontrollera rumslig bandbegränsning och projektionsfilter när samma fångst visas från mycket olika avstånd. | Granska tunnare eller tjockare konturer under zoom och snabb rörelse. Mät separat från alfamaskens mipkedja. |
| [2D Gaussian Splatting](https://surfsplatting.github.io/) | Prova ytorienterade skivor på branta fasta ytor där sammanhängande djup är viktigt. | Jämför djup, normaler och kantläckor från flera vinklar. Kontrollera kostnaden för sortering och överritning. |
| [Studie av rekonstruktion i vingårdar](https://pmc.ncbi.nlm.nih.gov/articles/PMC13765605/) | Studien rapporterar 27 rekonstruktioner. Bildavstånd längs kamerarörelsen framhålls som en begränsning i det underlaget. | Testa faktisk täckning innan upplösningen höjs. Rörliga blad och enstaka spegelblänk måste skiljas från stabil form. |

För växlande dag, natt och väder behövs kontroll över belysningen. Tränad vyfärg kan innehålla en äldre solskugga. Jämför därför en splatfångst med ett ytbaserat, ombelysningsbart material vid flyttad sol. Använd särskild geometri för kollision, animera pälsen från kroppen och låt dimman integreras genom en volym. Utvärdera om splats förbättrar just den yta som visas. Ingen ny fångst, LiDAR-mätning eller träning har gjorts här.

### 5. Projekten som användaren länkade

**[pbit](https://github.com/colonytech/pbit)** är mest intressant för varaktig variation i världen. I [C-koden](https://github.com/colonytech/pbit/blob/main/src/pbit_core.c) skiljs genererade standardvärden från särskilt sparade ändringar. Jag kontrollerade byggmålen och läste definitionerna för tabellen samt funktionerna `pbit_probe`, `pbit_vault_find` och `pbit_write`. Koden har 4 096 delade platser för undantag och 1 024 historikposter. En ny skrivning kan misslyckas vid full tabell. Ett uppslag kan behöva gå igenom många platser. Adresserbar storlek ska särredovisas från verkligt lagrade bytes och GPU-minne.

Ett separat räkneprov av maskningen i `pbit_probe` använde bank noll och koordinaterna 0, 2⁴⁸, 2 × 2⁴⁸ och 3 × 2⁴⁸. Alla är mindre än 10¹⁵ och ger samma 48 lägsta bitar. Det gäller den rumsliga nyckeln. Funktionen för lagrade ändringar jämför även bank och full koordinat. Behåll därför hela adressen för identitet och använd en Hilbertordning för närliggande data endast efter att geometrins verkliga koordinater har kodats konsekvent. Ett slumpmässigt objektindex garanterar ingen rumslig närhet.

**Försök innan integration.** Jämför dagens deterministiska generator, en enkel tabell för ändringar och pbit-principen på samma tur mellan vingård, skog och kust. Ändra mognad på ett visst bär, lämna området och återvänd från andra sidan en kubkant. Kontrollera att skadan finns kvar, att grannen är orörd och att upprepning ger samma utfall. Prova 0, 1 024, 4 095, 4 096 och 4 097 skilda ändringar med explicit hantering av full tabell. Mät ledtidens p95, minne och överförda bytes. Kör per inläst cell, undvik CPU-anrop per pixel. Vinsten måste visas mot den befintliga lösningen. Programmet hämtades inte till datorn och inga binärer från projektet kördes.

| Projekt | Användbart arbetssätt | Gräns |
|---|---|---|
| [AnyWater](https://github.com/apekshik/anywater) | Separera vågskalor och jämför samma kameraväg i realtid och i bakad referens. Testa passage genom en rörlig yta, skumhistorik och stänk. | Projektets levande hav och dess stora inspelade jämförelsedata är skilda vägar. Jämför höjd och tidsutveckling med dagens Surf innan fler simuleringar läggs till. |
| [Open Scenes](https://github.com/egeozin/open-scenes) | Kalibrera kameran från ett motiv och isolera lampornas bidrag i linjära lager så att samma utsnitt går att återskapa. | Ursprungskameran kan återanvända bildpixlar. En fri flygning kräver även dolda sidor och ytor som nyss varit skymda. |
| [Humanoit](https://github.com/azakhary/humanoit) | Undersök hur pälsriktning och tygform kan redigeras och hållas samman med rörelse. | En karaktärsredigerare täcker inte automatiskt djurens anatomi, runtimekostnad eller ljus. |
| [MengTo/Skills](https://github.com/MengTo/Skills) | Exempel på Three.js-scenbygge, kamerarörelse och visuell kontroll. | Inspiration till arbetsflödet. Inga externa färdigheter installerades. |

## Hur referenserna ska användas

Jag använder bilderna som visuella mål. Det är okänt vilka som är foto, målning, komposit eller CGI. Jag drar inga slutsatser om program, ljusstyrka eller exakt brännvidd från slutbilderna.

| Bilder i sista serien | Detalj att testa | Tecken på fel |
|---|---|---|
| 1–2 och 23, rum och utsikt | Samtidigt läsbar mörk förgrund och belyst bakgrund, fönsterreflexer, varma lampor mot kallt uteljus, obruten skugga under bordet. | Självlysande väggar, genomskinlig sten, reflex som stannar på skärmen när kameran vrids. |
| 3–9, idrottsmotiv och djur | Pälsens riktning över muskler, glans på öga och nos, överlappande fjädrar, belastade tassar, läsbar silhuett. Anatomiska proportioner ska tas från foton av respektive art. | Likformigt brus, samma glans på päls och nos, glidande tassar, överdriven illustrerad anatomi. |
| 10 och 18–21, metall och närbild | Ljusa och mörka spegelfält, fasade kanter, fin slipriktning, porös matt yta bredvid blank. Munbilderna 18–20 är samma visuella motiv. | Målad gul färg, en vit kontur runt allt eller vita reflexer utan form. |
| 11–12 och 16–17, landskap | Låg förgrund, mörkare mellanskikt och ljusare avstånd. Skiftande trädkronor, hängväxter, sprickor, lager i berget och molnens egenskugga. | Jämna parker av identiska träd, ogenomskinlig blå vägg av dimma, upplösta kustlinjer. |
| 13–15 och 22, kväll | Sval omgivning, små varma fält med lokala skuggor och utdragna reflexer i vågor. | Nattfilter som färgar allt lika, glittrande blad och obegränsat lampavstånd. |

Tidigare strandbilder ger den viktigaste kontrollen av färg, skala och ljus i övärlden. Klockan visar hur fasningar och mörka mellanrum ger metall dess läsbarhet. Penslarna ger en kontroll av trä, glas, fibrer och damm i motljus. Bergbilden visar hur dalar överlappar och förlorar kontrast på avstånd.

### Utrullning efter verifierat grundprov

För varje rad ska en närbild, ett försiktigt sidosteg, en förbiflygning och motsvarande nattvy finnas. [Planetens namngivna platser](../../qml/components/engine/RelationCloudPlanet.js#L56) är utgångspunkten. Raderna är prov som återstår, inte godkända resultat.

| Plats | Modell och ljus | Kontroll under rörelse |
|---|---|---|
| @vingård | Ved, verkliga skott, bladprofiler, bär, tråd och fläckvis grus mellan rader. | Granska på 0,5 / 2 / 10 / 50 m och vid återkomst. Luckor, bär och fästpunkter får inte flytta sig. |
| @rom, @grekland, @byst, @snäcka, @växt | Fasad sten, fog, lokala lagningar, brons, keramik, linne, marknad och fångade objekt. | Från sol till arkad. Jämför metallens reflex mot närmaste vägg och ombelysningen av bysten mot sockeln. |
| @skog, @norden, @fjord | Böjda grenar, barrskott, förna, svamp, bark, stenbrott, vatten och dis. | Passera bryn och vänd tillbaka. Mät övergång från krona till grenar och eventuell förlust av fjärrskog. |
| @amazonas | Flera kronskikt, lianer, rotben, fukt och mjukare motljus i undervegetationen. | Flyg ned genom lövverk. Kontrollera genomlysning, kontakt och att skuggorna följer vinden. |
| @öken, @aggraba, @stäpp | Sediment, vindriktad sand, sprucken jord, puts, textil, oas och stenblock med fogar. | Följ marken mot horisonten och kontrollera upprepningar, trappsteg och skalbyten. |
| @berg, @nordpolen, @sydpolen | Branter, ras, snöansamling, packad snö och färgat ljus i is. | Växla mellan släpljus, motljus och hög sol. Kontrollera skärning vid planetens sömmar och att snön behåller struktur. |
| @äng, @åker | Tuvor, stråknän, vippor, körspår, betesfläckar, stenmurar och skugga vid marken. | Följ vinden. Korta strån ska övergå till rätt medelfärg utan flimmer eller raka avklippta fält. |
| Varg, hjort, boskap, björn och fåglar | Ledvinklar, muskelvolym, fästade hår- och fjädergrupper, våt ögonyta, iris och klor. | Stegkontakt, vändning, glidflykt, jakt och flykt. Granska byte av närmaste fyra och undvik att rovdjur går igenom flocken. |
| R hem, @stim, öppet hav, botten | Behåll speglingen, dela vågfält och ytnormal där det går. [Surf](../../qml/components/engine/RelationCloudSurf.js#L1) har redan en linjär kustvågsmodell för grunt vatten med 0,5 m celler och 16 Hz. Kontrollera skum mot djup och brytning, ljusnät mot botten. | Dyk med Ctrl, stig med Space och byt fart med Shift. Vattenytan ska gå att passera åt båda håll. Kontrollera markkollision, stim och horisont från nära håll till hög höjd. |
| Luft och rymd | Planetskal, solljus, molnoptik, stjärnor, måne och himmelsljus i reflexkartan. | Lämna atmosfären och återvänd. Kontrollera att skymning, molnskuggor och sikt följer samma sol och att fasta berg behåller djup. |

### När tekniken får spridas

Detta är föreslagna godkännandekriterier och ännu inga resultat från den körande renderaren.

1. Kör fyra varianter med samma seed, väder och kameraspår. Börja med dagens version, byt sedan endast ljus, endast geometri och material, och till sist båda. Visa även neutralt formpass, albedo, normal, råhet, direkt ljus, indirekt ljus och djup.
2. Avläs före kamerakurvan. Teststegen 2, 4, 8 och 16 ska kunna särskiljas. Halverad exponering ska bete sig som halverad linjär intensitet för en fast neutral provyta. Prova blank metall och färgmättad reflex så att även kulörfel avslöjas.
3. Jämför 100-procentsutsnitt med känd bildvinkel. Kontrollera kantprofil, skärning, reflexens bredd, mörkaste kontakt, tjocklek i motljus och skuggfärg. Lås referensbilden innan parametrarna ändras. Använd numeriskt bildfel bara vid matchad kamera och innehåll.
4. Filma sidosteg och återkomst, även över en detaljgräns. Mät tidsvariation i en stilla yta och följ markerade bär mellan bildrutor. Kör ett andra pass med levande vind och vatten. Separera verklig rörelse från flimrande texlar.
5. Vid 1280 × 720, värm upp 10 sekunder och samla tre turer om 30 sekunder per vald provscen. Logga median och p95 för bildtid och GPU-pass, tappade bildrutor, minne, laddningsryck och antal ritanrop. Redovisa start och stabil drift separat för huvudvy och översikt. 60 bilder/s ger 16,67 ms per bild. Det är ett jämförelsemål, inte en uppmätt garanti.
6. Jämför med oförändrad simulering och samma steg. Behåll fungerande reservläge och stoppa utrullningen vid tappad interaktion, tydlig kvalitetsförlust i lagunen eller instabil exponering. Ingen godkänd närbild kan ensam godkänna hela världen.

## Metod

### Omfattning och begränsningar

- [Registret](./logiklabb-fotorealism-2026-12-16-guider.md) har 234 unika webbadresser och lika många separata tillämpningar. Varje sökord kontrollerades mot den åtkomliga texten. Dubbletter och sidor utan användbara instruktioner sorterades bort. GG RESEARCH visar 234 sparade, 234 partiellt granskade, 0 fullständigt granskade och 0 väntande i den avgränsade källkön. Full täckning är därför ofullständig. Varje källa har länk, sökord, avgränsning och ett svenskt tillämpningsråd. Inga påståenden görs om genomläsning av varje rad, alla externa länkar eller att samtliga programreglage har provats.
- GG KNOWLEDGE och metodsökning användes för att söka befintligt stöd. Sökningarna gav begränsat underlag om specifika materialfrågor. GG RESEARCH användes för statisk inventering, filgranskning, analys, belägg, källkort och täckning. Fem lokala påståenden om grafik och ett om pbit är knutna till källtext. PHP- och binäranalys behövdes inte för dessa JavaScript- och materialfrågor.
- Den lokala statiska inventeringen av qml/components/engine läste 99 filer, varav 94 JavaScript, 3 257 615 byte totalt. Åtta övriga filer och en stor källfil föll utanför standardurvalet. Den stora filen är RelationCloudCaptured.js. Dess proveniensheader lästes särskilt. Detta är inte en fullständig genomgång av alla filers semantik.
- Kommando från projektroten var `.\\.venv-windows\\Scripts\\python.exe -B gg-research analyze qml/components/engine/RelationCloudDisplayWorker.js --wait` och samma kommando för RelationCloudLightPass.js, RelationCloudBiomeModels.js, RelationCloudBiosphere.js och RelationCloudSplats.js. Fem operationer slutfördes. Analysjobbens status säger ingenting om bildkvalitet.
- Maskinell geometriinspektion i Node 24.20.0 med lokal Three.js 187 och patch 164 gav 50 modeller och 242 501 trianglar vid ett anrop per typ. Alla hade ändliga attribut och giltiga index inom respektive hörnlista. Inga explicita tangenter fanns i dessa provnät. Procedurmaterial kan beräkna sin bas i shadern. Kontrollen av nära nollarea gav 56 träffar i vardera civic-stall och civic-spice, samtliga i metallroll 27. Inga i övriga 48 modeller. Gränsen var kvadrerad längd av kantvektorernas kryssprodukt under 10⁻²⁰. Orsak och faktisk bildpåverkan har inte fastställts. Senare deformation, skärning, kollisionslogik, alla kustobjekt och GPU-tid täcks inte av detta prov.
- Sju separata Cycles-bilder från Blender 4.2.0 med AgX och fast exponering har inspekterats. Ingen ny realtidssekvens har mätts. Inga ändringar av runtime, patchnummer, träning eller externa projekt har gjorts. Materialet visar vilken teknik som bör testas i nästa programändring.
- Fyra isolerade körningar med ArtifactBudget och egen temporär katalog gav sammanlagt 1 047 038 logiska byte vid sista mätningen i respektive körning. De katalogerna är borttagna. En förkastad sidovy på 77 099 byte togs också bort. De sju jämförelsebilderna upptar 409 929 byte. Siffrorna gäller uppmätta filstorlekar och är inget mått på toppminne eller diskblock.

<details>
<summary>Modellmått för alla 50 prov</summary>

| Modell | Hörnposter | Trianglar | Nära nollarea | Material- och rörelseroller |
|---|---:|---:|---:|---|
| vine | 836 | 784 | 0 | 0,1 |
| fern | 4140 | 1764 | 0 | 1 |
| sward | 595 | 357 | 0 | 16 |
| pine | 5884 | 2328 | 0 | 0,6 |
| broad | 6636 | 2408 | 0 | 0,7 |
| poplar | 6636 | 2408 | 0 | 0,7 |
| jungle | 6636 | 2408 | 0 | 0,7 |
| palm | 3996 | 1400 | 0 | 0,1 |
| cactus | 372 | 276 | 0 | 0 |
| fungi | 1260 | 1152 | 0 | 0 |
| flowers | 792 | 264 | 0 | 1 |
| oats | 1512 | 504 | 0 | 1 |
| dry | 432 | 144 | 0 | 1 |
| wall | 384 | 192 | 0 | 0 |
| ice | 1680 | 560 | 0 | 0 |
| pyramid | 1116 | 636 | 0 | 0 |
| temple | 1380 | 708 | 0 | 0 |
| hellas | 8232 | 4896 | 0 | 0 |
| arches | 9552 | 4776 | 0 | 0 |
| palace | 3006 | 2394 | 0 | 0 |
| adobe | 1344 | 672 | 0 | 0 |
| villa | 1488 | 744 | 0 | 0 |
| house | 360 | 180 | 0 | 0 |
| insect | 638 | 530 | 0 | 0,4 |
| bear | 2143 | 2676 | 0 | 0,3,5 |
| cow | 2623 | 3348 | 0 | 0,3,5 |
| penguin | 260 | 258 | 0 | 0 |
| bird | 3144 | 4308 | 0 | 2,8,15 |
| hawk | 3144 | 4308 | 0 | 2,8,15 |
| deer | 3964 | 7208 | 0 | 8,10,11,12,15 |
| doe | 3680 | 6736 | 0 | 8,10,11,12,15 |
| wolf | 5508 | 9756 | 0 | 8,11,12,13,14,15 |
| crown-pine | 514 | 180 | 0 | 9 |
| crown-broad | 454 | 160 | 0 | 9 |
| crown-jungle | 454 | 160 | 0 | 9 |
| crown-palm | 454 | 160 | 0 | 9 |
| crown-poplar | 454 | 160 | 0 | 9 |
| civic-bust | 120 | 60 | 0 | 20,25,27 |
| civic-shell | 120 | 60 | 0 | 20,25,27 |
| civic-steps | 48 | 24 | 0 | 20,25 |
| civic-stall | 48107 | 61466 | 56 | 24,26,27,28,29 |
| civic-spice | 48107 | 61466 | 56 | 24,26,27,28,29 |
| civic-standard | 783 | 1134 | 0 | 26,27 |
| civic-pavement | 168 | 84 | 0 | 23 |
| civic-bay | 3576 | 1740 | 0 | 20 |
| civic-temple | 21338 | 24346 | 0 | 20,21,22,24,27 |
| civic-bath | 10384 | 10560 | 0 | 20,21,22,27 |
| civic-column | 1066 | 1174 | 0 | 20,27 |
| civic-domus | 5664 | 3288 | 0 | 20,21,22,24 |
| civic-insula | 8860 | 5196 | 0 | 20,21,22,24 |

</details>

<details>
<summary>Reproducerbart kontrollprov för geometri och ljusvärden</summary>

Skicka blocket till `node --input-type=module -` från projektroten. Använd samma källversion som ovan. Den andra loopen återger den neutrala grenen av film och avrundning till ett åttabitars mål.

```js
import * as T from './qml/knowledge-cell/vendor/three.module.js';
import {model} from './qml/components/engine/RelationCloudBiomeModels.js';
const kinds='vine fern sward pine broad poplar jungle palm cactus fungi flowers oats dry wall ice pyramid temple hellas arches palace adobe villa house insect bear cow penguin bird hawk deer doe wolf crown-pine crown-broad crown-jungle crown-palm crown-poplar civic-bust civic-shell civic-steps civic-stall civic-spice civic-standard civic-pavement civic-bay civic-temple civic-bath civic-column civic-domus civic-insula'.split(' ');
for(const key of kinds) {
 const g=model(key),a=g.attributes,p=a.position,n=p.count,ids=g.index.array;
 const valid=n>0 && ids.length%3===0 && ids.every(i=>i<n) &&
   Object.values(a).every(v=>v.count===n && v.array.every(Number.isFinite));
 let flat=0; const byRole={},flatRole={},byColour={};
 const x=new T.Vector3(),y=new T.Vector3(),z=new T.Vector3();
 for(let i=0;i<ids.length;i+=3){
  x.fromBufferAttribute(p,ids[i]);y.fromBufferAttribute(p,ids[i+1]);z.fromBufferAttribute(p,ids[i+2]);
  const role=a.motionType.array[ids[i]],col=Array.from(a.paint.array.slice(3*ids[i],3*ids[i]+3)).map(v=>Math.round(v*255).toString(16).padStart(2,'0')).join('');byRole[role]=(byRole[role]||0)+1;
  if(key==='vine')byColour[col]=(byColour[col]||0)+1;
  if(y.sub(x).cross(z.sub(x)).lengthSq()<1e-20){flat++;flatRole[role]=(flatRole[role]||0)+1;}
 }
 console.log(JSON.stringify({key,byRole,flatRole,byColour}));console.log([key,n,ids.length/3,flat,valid,[...new Set(a.motionType.array)].sort((x,y)=>x-y).join(','),a.tangent?'ja':'nej'].join(' '));
 g.dispose();
}
const rt=new T.WebGLRenderTarget(1280,720,{samples:2,depthTexture:new T.DepthTexture(1280,720)});
console.log('Three',T.REVISION,'UnsignedByte',rt.texture.type===T.UnsignedByteType,'isRGBA',rt.texture.format===T.RGBAFormat);
rt.dispose();
for(const v of [.18,.76,1,1.5,2,4,8,16]){
 let y=Math.min(.76,v)+.24*(1-Math.exp(-4.167*Math.max(0,v-.76)));
 let q=Math.round(255*(y+.094*y*(1-y)*(2*y-1)));
 console.log(v,q,(q*q/65025).toFixed(5))
}
```

</details>

<details>
<summary>Återskapa Cycles-proven med identisk utgångsgeometri</summary>

I en egen tillfällig provkatalog under ArtifactBudget sparades standardutdata från följande kommando som UTF-8 i vine.json. Kör `node --input-type=module -` från projektroten med detta som standardindata.

```js
import {model} from './qml/components/engine/RelationCloudBiomeModels.js';
const g=model('vine'),a=g.attributes;
console.log(JSON.stringify({p:[...a.position.array],n:[...a.normal.array],rgb:[...a.paint.array],i:[...g.index.array]}));
```

Blender kördes i en separat process med provkatalogen som arbetskatalog och temporärkatalog. Anropet var `blender.exe --background --factory-startup --disable-autoexec --threads 6 --python-exit-code 1 --python ljus.py -- <provkatalog>` med absolut sökväg till katalogen som sista argument. Kontrollera budgeten före och efter och behåll endast de refererade bilderna. Följande block ger de två materialbilderna och den faktiska vinrankan.

```python
import bpy as b, sys, json, math
from mathutils import Vector
from pathlib import Path
out=Path(sys.argv[-1])
b.ops.wm.read_factory_settings(use_empty=True)
sc=b.context.scene
sc.render.engine='CYCLES'
sc.cycles.samples=36
sc.cycles.max_bounces=6
sc.cycles.use_denoising=True
sc.cycles.seed=19
sc.render.resolution_x=960
sc.render.resolution_y=480
sc.render.resolution_percentage=100
sc.render.image_settings.file_format='JPEG'
sc.render.image_settings.quality=95
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'
sc.view_settings.exposure=0
world=sc.world=b.data.worlds.new('Studio')
world.use_nodes=True
bg=world.node_tree.nodes.get('Background')
bg.inputs[0].default_value=(.82,.91,1,1)
def surface(name,color,m,r,coat=0,scatter=0,grain=0):
 mat=b.data.materials.new(name)
 mat.use_nodes=True
 graph=mat.node_tree
 bs=graph.nodes.get('Principled BSDF')
 def setval(key,val):
  bs.inputs[key].default_value=val
 setval('Base Color',(*color,1))
 setval('Metallic',m)
 setval('Roughness',r)
 setval('Coat Weight',coat)
 setval('Coat Roughness',.085)
 if scatter:
  setval('Subsurface Weight',scatter)
  setval('Subsurface Scale',.045)
 if grain:
  tex=graph.nodes.new('ShaderNodeTexNoise')
  tex.inputs['Scale'].default_value=grain
  tex.inputs['Detail'].default_value=3.0
  bump=graph.nodes.new('ShaderNodeBump')
  bump.inputs['Strength'].default_value=.31
  bump.inputs['Distance'].default_value=.003
  graph.links.new(tex.outputs['Fac'],bump.inputs['Height'])
  graph.links.new(bump.outputs[0],bs.inputs['Normal'])
 return mat
def aim(o,target):
 o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def lamp(name,loc,at,w,h,power,col):
 data=b.data.lights.new(name,'AREA')
 data.energy=power
 data.color=col
 data.shape='RECTANGLE'
 data.size=w
 data.size_y=h
 o=b.data.objects.new(name,data)
 sc.collection.objects.link(o)
 o.location=loc
 aim(o,at)
 return o
def photo(name):
 sc.render.filepath=str(out/(name+'.jpg'))
 b.ops.render.render(write_still=True)
cam=b.data.objects.new('Lens',b.data.cameras.new('Lens'))
sc.collection.objects.link(cam)
sc.camera=cam
cam.location=(.55,-8.7,2.1)
cam.data.lens=76
aim(cam,(0,0,.595))
b.ops.mesh.primitive_plane_add(size=200)
base=b.context.object
base.data.materials.append(surface('Slate',(.022,.028,.043),0,.28,grain=2400))
samples=[
 surface('Au',(1,.766,.336),1,.16,grain=240),
 surface('Ivory',(.81,.758,.639),0,.275,.13,.16,110),
 surface('Fruit',(.057,.012,.042),0,.425,.24,.055,76)]
balls=[]
for x,m in zip((-1.225,0,1.225),samples):
 b.ops.mesh.primitive_uv_sphere_add(segments=128,ring_count=80,radius=.56,location=(x,0,.56))
 o=b.context.object
 b.ops.object.shade_smooth()
 o.data.materials.append(m)
 balls.append(o)
bg.inputs[1].default_value=.97
photo('jamnt')
bg.inputs[1].default_value=.045
lamp('Key',(-2.2,-2.5,3.8),(0,0,.55),2.65,.86,340,(1,.89,.76))
lamp('Rim',(2.4,1.2,2.4),(0,0,.6),.32,2.35,230,(.64,.8,1))
lamp('Strip',(-3,1,.95),(0,0,.6),.17,1.65,95,(1,.61,.29))
lamp('Ceiling',(0,.8,4.7),(0,0,.6),3,.25,92,(1,.98,.93))
photo('riktat')
for o in balls:o.hide_render=True
v=json.loads((out/'vine.json').read_text(encoding='utf-8'))
xyz=[(x,-z,y+.215) for x,y,z in zip(*[iter(v['p'])]*3)]
tris=list(zip(*[iter(v['i'])]*3))
geo=b.data.meshes.new('vine')
geo.from_pydata(xyz,[],tris)
geo.update()
obj=b.data.objects.new('vine',geo)
sc.collection.objects.link(obj)
ids={}
for poly,t in zip(geo.polygons,tris):
 c=tuple(v['rgb'][t[0]*3:t[0]*3+3])
 if c not in ids:
  ids[c]=len(ids)
  geo.materials.append(surface(str(len(ids)),tuple(x**2.2 for x in c),0,.46))
 poly.material_index=ids[c]
 poly.use_smooth=True
geo.normals_split_custom_set_from_vertices([(x,-z,y) for x,y,z in zip(*[iter(v['n'])]*3)])
cam.location=(1.61,-4.95,2.06)
cam.data.lens=59
aim(cam,(0,0,1.23))
sc.render.resolution_y=592
photo('vinranka')
print('BLENDER_OK',b.app.version_string)
```

För druvprovet behålls början av samma block till och med raden som kopplar kameran till scenen, `sc.camera=cam`. Resten byts mot följande. A–C kördes först. D gjordes i en separat körning med samma slumpfrö, utan anropen till photo för A–C och med uttrycklig uppdatering före dropparna. Här ingår alla fyra steg i ordning. Små skillnader mellan installationer kan förekomma vid avbrusning.

```python
import random
rng=random.Random(15)
r=rng.uniform
sc.cycles.samples=50
sc.cycles.max_bounces=8
sc.render.resolution_y=684
sc.render.resolution_x=1024
sc.render.image_settings.quality=93
bg.inputs[0].default_value=(.82,.91,1,1)
bg.inputs[1].default_value=.092
cam.location=(3.05,-11.33,4.62)
cam.data.lens=64
target=(0,-.17,2.1)
aim(cam,target)
cam.data.dof.use_dof=True
cam.data.dof.focus_distance=(cam.location-Vector((0,-1.03,2.07))).length
cam.data.dof.aperture_fstop=.43
lamp('Key',(-4.2,-2.5,6.6),target,4.5,2.4,610,(1,.91,.77))
lamp('Upper',(1,2.9,6.8),target,1.19,3.8,620,(1,.72,.44))
lamp('Rim',(3.6,.9,4.5),target,.47,4.1,295,(.63,.8,1))
lamp('Lower',(-5,1.2,2.7),target,.17,2.2,95,(1,.81,.45))
b.ops.mesh.primitive_plane_add(size=200)
base=b.context.object
base.data.materials.append(surface('Slate',(.025,.027,.02),0,.41,grain=930))
def twig(points):
 path=b.data.curves.new('axis','CURVE')
 path.dimensions='3D'
 path.resolution_u=5
 path.bevel_resolution=3
 path.bevel_depth=.07
 line=path.splines.new('BEZIER')
 line.bezier_points.add(len(points)-1)
 for z,(x,y,h,radius) in zip(line.bezier_points,points):
  z.co=x,y,h
  z.radius=radius
  z.handle_left_type=z.handle_right_type='AUTO'
 obj=b.data.objects.new('stem',path)
 path.materials.append(stem)
 sc.collection.objects.link(obj)
stem=surface('Woody',(.12,.083,.012),0,.625,grain=23)
twig([(1.2,.43,4.98,1.25),(.67,.14,4.53,1.42),(.18,.02,3.83,1.1),(0,0,3.19,.88),(-.11,0,2.5,.67),(.03,.04,1.71,.51),(-.09,.06,.65,.25)])
def skin(index):
 m=surface('Wax%d'%index,(.048,.008,.014),0,.4,.06,.11)
 g=m.node_tree
 bs=g.nodes.get('Principled BSDF')
 bs.inputs['Subsurface Radius'].default_value=(1,.3,.43)
 def node(t):return g.nodes.new('ShaderNode'+t)
 def wire(a,aa,z,zz):g.links.new(a.outputs[aa],z.inputs[zz])
 tex=node('TexCoord')
 def noise(size,detail):
  a=node('TexNoise')
  a.inputs['Scale'].default_value=size
  a.inputs['Detail'].default_value=detail
  a.inputs['Distortion'].default_value=.18
  wire(tex,'Generated',a,'Vector')
  return a
 def ramp(n,palette):
  c=node('ValToRGB')
  wire(n,'Fac',c,'Fac')
  arr=c.color_ramp.elements
  for i,(p,k) in enumerate(palette):
   item=arr[i] if i<2 else arr.new(p)
   item.position=p
   item.color=(*k,1)
  return c
 red=(.026,.04,.055,.089,.147,.068)[index]
 a=noise(3.1,6)
 c=ramp(a,[(.24,(red*.49,.0018,.009)),(.64,(red,.007,.024)),(.83,(red*1.35,.017,.031))])
 dust=noise(7,6)
 opa=ramp(dust,[(.31,(0,0,0)),(.63,(.39,.39,.39)),(.78,(.62,.62,.62))])
 blend=node('MixRGB')
 wire(opa,'Color',blend,'Fac')
 wire(c,'Color',blend,1)
 blend.inputs[2].default_value=(.135,.098,.161,1)
 wire(blend,'Color',bs,'Base Color')
 rough=ramp(dust,[(.29,(.19,.19,.19)),(.69,(.62,.62,.62))])
 wire(rough,'Color',bs,'Roughness')
 bump=node('Bump')
 bump.inputs['Strength'].default_value=.39
 bump.inputs['Distance'].default_value=.004
 wire(noise(85,2),'Fac',bump,'Height')
 wire(bump,'Normal',bs,'Normal')
 bs.inputs['Coat Roughness'].default_value=.17
 return m
materials=[skin(i) for i in range(6)]
plain=surface('Basic',(.057,.012,.042),0,.425)
water=surface('Water',(.998,.999,1),0,.045)
ws=water.node_tree.nodes.get('Principled BSDF')
ws.inputs['Transmission Weight'].default_value=1
ws.inputs['IOR'].default_value=1.333
b.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=36,radius=1)
proto=b.context.object
b.ops.object.shade_smooth()
proto.hide_render=True
proto.data.materials.append(plain)
def ball(loc,scale,mat):
 o=b.data.objects.new('sphere',proto.data)
 sc.collection.objects.link(o)
 o.location=loc
 o.scale=scale
 o.material_slots[0].link='OBJECT'
 o.material_slots[0].material=mat
 return o
cluster=[]
for z,rad,count,phase in [(3.38,1.21,9,.17),(2.64,1.25,9,.54),(1.922,1.083,8,.187),(1.19,.877,6,.587),(.51,.481,3,.54)]:
 for j in range(count):
  a=phase+math.tau*j/count+r(-.06,.06)
  x=rad*math.sin(a)+r(-.047,.047)
  y=rad*math.cos(a)+r(-.046,.046)
  h=z+r(-.081,.081)
  k=r(.396,.461)
  o=ball((x,y,h),(k,k*r(.93,1.06),k*r(1,1.145)),plain)
  o.rotation_euler=(r(-.4,.4),r(-.4,.4),r(-.5,.5))
  cluster.append(o)
  twig([(.07,0,h+.25,.53),(.72*x,.72*y,h+.26,.33),(x,y,h,.34)])
for x,y,h in [(0,.46,3.32),(.47,-.28,3.32),(-.39,-.35,3.27),(0,0,2.54),(-.24,-.26,1.84),(.17,.18,1.23)]:
 cluster.append(ball((x,y,h),(.45,.44,.47),plain))
photo('skal-a')
for o in cluster:
 o.material_slots[0].material=rng.choice(materials)
photo('skal-b')
b.context.view_layer.update()
for o in cluster:
 for i in range(rng.randint(10,26)):
  normal=Vector((r(-1,1),r(-1,1),r(-1,1))).normalized()
  d=.008+.041*rng.random()**3
  center=o.matrix_world@normal+normal*(d*.18)
  bead=ball(center,(d,d*.98,d*.79),water)
  bead.rotation_euler=normal.to_track_quat('Z','Y').to_euler()
photo('skal-c')
cam.location=(-7.21,-8.25,3.98)
aim(cam,(0,-.23,2.19))
cam.data.dof.focus_distance=(cam.location-Vector((-.9,-.9,2.3))).length
cam.data.dof.aperture_fstop=1.1
cam.data.lens=49
lamp('Bounce',(-4.3,-4.4,1.52),(0,0,1.88),4.8,2.7,160,(.85,.88,1))
lamp('Sun',(4.3,1.95,3.98),(0,0,2.8),.9,1.4,530,(1,.56,.27))
photo('sidovy')
print('BLENDER_OK',b.app.version_string)
```

</details>
