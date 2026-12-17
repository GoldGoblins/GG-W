# Aquarius: mekanism, evidens och återbruk för GG

## Patch 164 · Ljus och material i närbild, 16 december 2026

### Mål och bildkontroll

De inskickade referenserna visar hur ljus fångas av borst, blank metall,
glas, ojämna brottytor och dimma mellan berg. En trovärdig närbild behöver
både små former som bryter konturen och material som svarar olika på ljus.
I [sex bilder från GG](../../docs/gg-logiklabb-material-164.jpg) syns
stranden och skogen överst, vargen och fjorden i mitten, forumet och ett
marknadsstånd nederst. Samma lokala WebGL-arbetare ritade varje vy i
1280 × 720 med fryst tid 1,25 s. Bildarket visar 800 × 450 per vy.
Starta med `@strand`, `@skog`, `@fjord` eller `@rom`. Gå fram mot flocken
eller fram till stånden på torgets högra sida för närbilderna.

Skogsmarken har större färgvariation och granarna fler synliga mellanrum.
Lågt dis mellan bergssidorna gör det lättare att läsa avståndet.
Granarnas upprepade växtsätt, vargens ben och byggnadernas raka kanter
avslöjar fortfarande förenklingar. Detta är en visuell granskning av ett
urval. Bilderna visar varken rörelsestabilitet eller motsvarande kvalitet
i varje biom.

### Teknik och källor

- [Open Scenes](https://github.com/egeozin/open-scenes/blob/main/docs/BUILDING_A_SCENE.md)
  visar hur djup, normaler och strävhet kan separeras för ny belysning.
  GG har redan djup från geometrin. Ett nytt pass återskapar positioner
  och ytriktningar, uppskattar skymt omgivningsljus och lokala färgreflexer
  med tolv prov per pixel i halv upplösning och väger ihop dem mot djupet
  i full upplösning. [XeGTAO](https://github.com/GameTechDev/XeGTAO)
  och [Alchemy](https://research.nvidia.com/sites/default/files/pubs/2011-08_The-Alchemy-Screen-space/paper.pdf)
  var metodreferenser. Information utanför bilden saknas i det passet.
- Vid laddning av en modell bakas även sikt mot himlen från tio riktningar
  in i vertexfärgen på utvalda objekt. Solskuggor beräknas under rörelse.
  Skogens ljusspridning följer trädkronornas skuggkarta och stoppas vid
  den första synliga ytan. Bergsdis använder tolv prov i ett rörligt
  tredimensionellt täthetsfält. Se MengTo om
  [ljus i trädkronor](https://github.com/MengTo/Skills/blob/main/agent-skills/3d/light-shallow-focus-groves/SKILL.md)
  och [ormbunkar](https://github.com/MengTo/Skills/blob/main/agent-skills/3d/forest-floor-specimen/SKILL.md).
- Fyra AI-genererade materialprover i `RelationCloudSurfaces.png` ger
  ytstruktur till skogsmark, travertin, granit och sand. De är syntetiska.
  Nära skogsmarken förankras upp till 24 576 Gauss-ellipsoider i triangel-
  ytorna. Färg och höjd styrs av bilden. Pälsens fibrer får riktade reflexer
  och tar emot solskuggor. Bildlagret är procedurgenererat. De tre
  tidigare statiska 3DGS-objekten har oförändrade källor i patch 163.
- [Filament](https://google.github.io/filament/Materials.html) gav
  underlag för olika ytors ljussvar. Brons, väv, fruktskal och keramik
  har separata material. [Any Water](https://github.com/apekshik/anywater/blob/main/interactions/README.md)
  granskades för framtida skrovkontakt. Ingen vattenmotor byttes ut.
  Beräkningen använder WebGL 2 och extra färg- och djupbuffertar på GPU.
  Den tränar inget neuralt ljusnät och använder ingen DLSS-modul.

### Verifiering på Windows i patch 164

Återskapa med PowerShell-blocket under patch 161 från GG 164. Hoppa
över de två raderna för basic och använd Qt:s ordinarie renderingsloop
med `GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'`. Alla 19 riktade tester gick
igenom på 34,57 s. De omfattar bland annat skymd himmel, djupbuffert,
växling av ljuspass, terrängförankring och avstånd i en simulerad flock
med 14 bytesdjur och ett rovdjur under 300 steg. Trängsel vid hinder
kan fortfarande ge överlappande kroppar.

Två HD-körningar överskred gränsen på 11 s till första strandbild.
I en separat mätning av förhandsvyn hade de förberedda shaderprogrammen
andra vertexattribut än objekten som ritades. När attributen matchade
sjönk antalet WebGL-länkningar från 28 till 19. En separat bildkörning
missade även sidladdningen. Efter tillägg av feldiagnostik gick den att
genomföra. Orsaken till det enskilda sidfelet är okänd.

Hela HD-provet passerade på 123,61 s med samma tidsgränser.
Strandens första bild tog 6,255 s från start av bildarbetaren. Sju
efterföljande intervall gav 54,32 bilder/s i snitt och 12,39 ms
GPU-median. Fönstret visade 40,6 bilder/s och 18,33 ms i ett stickprov.
Paus, återupptagning, gemensam bild, rörelse och scenbyten passerade.
Efter ändringen av förberedda program kördes också kusttestet separat.
Vid den sista närbilden av ståndet ändrades bland annat korgar, tyg,
frukter och brons. De två berörda modell- och ljustesterna passerade
på nytt, och bildarket renderades om. HD-provet mäter stranden,
landskapet och elden. Bildfrekvensen i Rom och skogen är inte verifierad
över tid. Den godkända HD-körningens yttre temporära katalog frigjorde
247 646 byte. Endast sammanfattningen, testkoden och det slutliga
bildarket på 708 051 byte sparas som provunderlag.

## Patch 163 · Material, djur och tre objekt med 3DGS, 16 december 2026

### Mål och jämförelse

Målet är att kunna gå nära föremålen och röra sig runt dem med samma
trovärdighet som i strandfotona. Granskningen gäller renderade vyer i
motorn, de inskickade fotona av kust, vatten, klippor och växtlighet
samt bildsökningens motivbeskrivningar och källor för övriga miljöer.
Bildsökningen gav textbeskrivningar här. Det är en kvalitativ jämförelse.
Den mäter varken bildfel mot en kalibrerad kamera eller hela planetens kvalitet.

| Motiv och underlag | Vad som syns i GG och vad som återstår |
| --- | --- |
| Strandfotona, [rev i Mentawai](https://www.luex.com/surf/places/togat-nusa-retreat.html) | De vita punktraderna över djupt vatten försvann när havsdyningen slutade ge skum över hela djupfältet. På flygbilden syns ännu riktningen på vågorna. Skum, färgbrytning och stranddetalj är approximationer. |
| [Gråvarg](https://www.the06legacy.com/wolf-stories-926f), [rådjur](https://a-z-animals.com/animals/roe-deer/), [vithövdad havsörn i flykt](https://www.featheredphotography.com/blog/2021/01/22/adult-bald-eagle-in-flight-2/) | Fylligare svans, markerad nos, separata öron och horn, ledade ben, böjd näbb och individuella vingpennor ändrar silhuetten. Övergångar vid bog och höft, klövarnas kontakt och vingarnas veck syns ännu som modellering. |
| [Skogsbryn](https://www.aquabilbor.ro/citeste/bilbor-abundenta-apelor-minerale-pure), [regnskog](https://www.gov.br/suframa/pt-br/assuntos/invest-pt/zfm/diferencial), [fjord](https://www.piqsels.com/en/public-domain-photo-jnnrj) | Trädkronor syns även ovanför 100 m. I skog, nordisk dal, berg, Amazonas och fjord upprepas trädformer och luckorna mellan krontaken är stora. |
| [Havsis vid polerna](https://woods.stanford.edu/research/funding-opportunities/big-ideas-oceans/documenting-antarctic-sea-ice-floes), [öken](https://passportranker.org/visa/visa-for-egypt), [oas](https://www.nosybe-travel.pl/wyprawy/afryka/1/wyprawa-algieria-sahara-algieria-objazd-sahara-algieria-ghardaia-oazy) | Vid båda polerna saknas den spruckna havsisen. Pyramidernas sluttningar och oasens palmer syns tydligt medan sandens relief och byggnadernas kanter är enkla. |
| [Vingård](https://sommy.wine/blog/tuscany-wine-region-guide/), [havre](https://depositphotos.com/tr/photos/yulaf-otu.html), [stäpp](https://pixers.be/fotobehang/steppe-mongolie-33383859) | Vingård, åker och äng har murar, rader eller betesdjur. Stäppen ser gles ut och fältens kanter är för raka. |
| [Ostias forum](https://ostiaforumproject.com/virtual-3d-reconstruction-of-ancient-architecture-in-the-ostia-forum-project/), [Parthenon](https://www.traveladventures.org/continents/europe/acropolis-athens06.html) | I Rom finns ett stenlagt torg, tempel, bad, bostadshus, pelargångar och en amfiteater med 30 sektioner. Både Rom och Grekland är fria kompositioner. Patina och byggnadsvariation kan förbättras. |
| [Fiskstim](https://www.businessinsider.com/un-world-oceans-day-award-winning-photos-2021-7) | Den separata undervattensvyn visar tätheten i stimmet. En fryst vy säger inget om hela jakten. |
| [Snäcka](https://commons.wikimedia.org/wiki/File%3AHaliotis_rufescens_22a.jpg), [krukväxt](https://emedelynas.lt/kambariniai/3357-ficus-lyrata-bambino-fikusas.html), [byst](https://day.kyiv.ua/blog/polityka/uroky-vid-demosfena) | Två kameravinklar per modell visar skilda silhuetter. Pärlemorns vinkelskiftning, skuggor mellan blad och marmor under ändrat ljus återges bara delvis. |

### Metod, källa och licens

[3D Gaussian Splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/)
beskriver projektion av anisotropa Gaussiska volymer. GG projicerar lokal
kovarians, djuptestar mot scenen och sorterar de tre statiska modellerna i
djupintervall när kameran roterar. Färgerna är bakade med en anpassning för
dygnsljus. Modulen laddas lokalt först nära föremålen. Den innehåller 126 520
punkter. Högre ordningens riktningsberoende färg ingår inte.

* [Gaussian Splat Objects Dataset](https://github.com/marcelpadilla/splats)
  av Marcel Padilla. Houseplant (41 991) och Abalone shell (44 508)
  är fotografiska rekonstruktioner. Demosthenes (40 021) utgår från en
  [modell av ryanfb via odedstein/meshes](https://github.com/odedstein/meshes/tree/master/objects/demosthenes)
  som Marcel Padilla omvandlat till Gaussiska punkter. Alla tre används
  enligt [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  GG gallrar punkter efter vikt, kvantiserar positioner, rotation och
  radier, justerar färg och opacitet och placerar modellerna i scenen.
  Källangivelser finns även i RelationCloudCaptured.js.
* [RigGS](https://openaccess.thecvf.com/content/CVPR2025/papers/Yao_RigGS_Rigging_of_3D_Gaussians_for_Modeling_Articulated_Objects_in_CVPR_2025_paper.pdf)
  belyser problemet med att få statiska punkter att följa leder.
  GG använder en enklare egen metod. Högst fyra djur inom sex meter får ett
  tunt lager procedurgenererade Gaussiska fibrer på kroppsytan. De rör sig
  med kroppens deformation och använder djupbufferten. Lagret är osorterat
  med låg opacitet. Djuren är modellerade och har ingen fotoskannad rigg.
* Volymtexturen har 64³ texlar i fyra kanaler, 1 MiB på grundnivån.
  Filtrering över tre axlar ger detaljer på olika djup i mark, trä, sten
  och päls. Minnessiffran avser själva texturen före mipnivåer.

### Verifiering på Windows i patch 163

Kör PowerShell-blocket under patch 161 med källan för 163. Hoppa över
de två raderna för basic och kör HD med `QSG_RENDER_LOOP` avstängd som
åsidosättning och `GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'`. Samma urval tar nu
med 18 tester. Två föll på saknad ljusfas och ett namnlöst testdjur.
Båda godkändes efter rättning, liksom de fyra berörda tester som kördes
efter ändrad shaderstart. Sammanlagt 18 godkända i urvalet efter rättelser.

Två HD-körningar överskred gränsen på 11 sekunder till första strandbild.
Efter tidigarelagd kompilering av planetens material gick standardprovet
igenom på 128 sekunder, inklusive paus, återupptagning och vybyten.
Stranden tog 10,509 s till första bilden och gav 50,13 bilder/s i snitt
efter start. Fönstret visade 39,5 bilder/s vid avläsningen. Motsvarande
snitt för landskap och eld var 60,07 och 59,93. Det finns liten marginal
vid kallstart. Hastighet vid närkontakt med djur och vid samtliga resmål
är inte uppmätt i en långkörning.

För visuell kontroll, starta `@strand`, besök de 15 platserna i `@biomer`
och `@stim`, undersök djuren vid `@skog` och gå runt de tre objekten.
Kontrollen använde `RelationCloudDisplayWorker.js` i Qt WebEngine, 1280 × 720,
första kustfröet, fryst tid 1,25 s och nedskalade bilder i minnet. Jämför
även från 76 m över havet vid x = −27, z = 102 med yaw 0,22 och pitch −0,57.
Den första provvyn utan ett Qt-fönster gav inga bilder. Med QWebEngineView
fungerade kontrollerna. Inga provbilder eller råa modellarkiv sparades.
Tillfälliga kataloger för källdata och det godkända HD-provet frigjorde
tillsammans minst 31,4 MiB. Endast lokala scenmoduler, tester och
dokumentation behövs för fortsatt användning.

## Patch 162 · Från skärgård till levande planet, 16 december 2026

### Mål och utgångsläge

Målet är att kunna lämna den detaljrika stranden, landa var som helst och
komma nära växter, djur, vatten och hus med samma känsla av skala. De egna
skärmbilderna visade en skarp kant vid kontinenten och gles vegetation.
I koden hade varje kubsida 96 markceller i bredd. Nära mitten motsvarade
en cell 85,3 meter. En fin sandtextur kan inte ändra den silhuetten.
GG Research användes för kodöversikten. GG Knowledge gav bakgrund om
terräng. Sökningen efter stimlogik gav ingen direkt träff där.

**Vad som ändrats.** Kameran styr ett fyrträd på sex kubsidor. Varje
yta innehåller 16 × 16 celler. Sju förfiningar ger högst cirka 0,67 m
mellan punkter närmast fotgängaren. Tätare kanter ansluts till grannens
grövre rutnät. Höjdprovet för gång använder samma diagonal på den finaste
nivån. Bottenhöjd och havsnivå är separata. På land tar marken emot.
I vatten går det att dyka med Ctrl och simma upp med Space. Tangenten R tar kameran till scenens startläge.

[Hoppe och Asirvathams terrängrendering](https://hhoppe.com/gpugcm.pdf)
visar värdet av regelbundna nät och olika upplösning nära och långt bort.
[Planetary Terrain](https://ralith.com/blog/planetary-terrain/) tar upp
geometri över kubkanter. GG använder återanvändbara ytor och diskreta
nivåer. Täthetsbyten kan fortfarande synas vid snabb flygning. Kontrollera
strandlinje, skuggor och trädbaser genom att passera samma kant i båda
riktningarna.

### Biomer, odlingslandskap och kust

[Dinerstein med flera](https://anthroecology.org/wp-content/uploads/2020/09/dinerstein_2017.pdf)
och [UNEP-WCMC:s ekoregioner](https://resources.unep-wcmc.org/products/WCMC_PT023)
ger en jämförelse med 14 landbiomer och 846 ekoregioner. GG:s 15 resmål
är miljöprov på en egen planet. Indelningen nedan är en granskningsmall.
Den beskriver både nuläge och vad som skulle krävas för högre trohet.

| Referensbiom | Stöd i GG 162 | Vad närbilden bör visa vid fortsatt utveckling |
|---|---|---|
| Fuktig tropisk och subtropisk lövskog | @amazonas, flod, palmer, lövkronor | Flera kronskikt, rotben, lianer, lövförna och fuktig bark |
| Torr tropisk och subtropisk lövskog | Fuktstyrd övergång med glesare träd | Årstidsstyrd bladfällning och torra flodbäddar |
| Tropisk och subtropisk barrskog | Ingen särskild tallskog för varma berg | Tallarter och ljusöppningar som följer höjd och brandhistorik |
| Tempererad lövskog och blandskog | Lövträd, popplar och bryn | Åldersvariation, fröplantor, död ved, färgskifte |
| Tempererad barrskog | @skog, barrgrenar och svampgrupper | Grenkransar, ojämn stamtäthet och mossor |
| Boreal skog | @norden, barrträd och dalgång | Myrkanter, torv och snö som fastnar på grenar |
| Tropisk gräsmark, savann och buskmark | Torra tuvor och öppna trädgrupper | Betesstråk, separata grässorter och övergång till buskmark |
| Tempererad gräsmark, savann och buskmark | @stäpp och @äng med flockar | Sammanhängande gräs, vindbyar och nedtrampade stigar |
| Översvämmad gräsmark och savann | Lågt liggande fuktiga ytor | Periodiska vattenstånd, vass och sediment |
| Bergsgräsmark och buskmark | @berg och @fjord med sluttningar | Trädgräns, blockfält, rasbranter och låg vindpinad vegetation |
| Tundra | Kalla, glesa delar av polarregionerna | Dvärgbuskar, lavar och tövatten. Polarisen är en egen yta |
| Medelhavsskog och buskmark | @grekland, @rom och @vingård | Silvergröna olivblad, torra buskmarker och terrasser |
| Öken och torr buskmark | @öken och @aggraba, dyner, sand och oas | Skilda vind- och läsidor, sandtransport och lokal växtlighet |
| Mangrove | Ingen egen mangrovebiom | Stödrötter, tidvattenrännor och grumligt bräckt vatten |

[Deussen med flera](https://algorithmicbotany.org/papers/ecosys.sig98.pdf)
visar hur växternas omgivning påverkar deras fördelning.
[Guerrillas system för placering](https://www.guerrilla-games.com/read/gpu-based-procedural-placement-in-horizon-zero-dawn)
och [NVIDIAs vegetationskapitel](https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis)
motiverar återanvänd geometri, avståndsfiltrering och bladens rörelse i
vinden. GG kombinerar latitud, en fuktighetsindikator, brus på flera skalor,
höjd och uppmätt lutning. Samma världscell får samma grundplacering.
Barr och lövsamlingar sitter på vikta ytor med filtrerade utskärningar.
Ett nästa prov bör mäta skillnaden mellan två bildrutor vid en långsam
sidoförflyttning genom skogen. Små grenar ska varken blinka eller flytta
sig med kameran. Trädkonkurrens, årstider och vattenbalans är öppna frågor.

### Bebyggelse och material

[Parish och Müller](https://people.eecs.berkeley.edu/~sequin/CS285/PAPERS/Parish_Muller01.pdf)
skiljer gatunät och tomter från byggnader. [Müller med flera](https://www.peterwonka.net/Publications/pdfs/2006.SG.Mueller.ProceduralModelingOfBuildings.final.pdf)
beskriver hur volymer och fasaddetaljer kan följa gemensamma formregler.
I GG finns små grupper av hus, fria siktlinjer vid monument, pelarrader,
valv, kupoler, stenmurar, vinrankor och havre. Dessa är stiliserade
byggnadsstudier. Det saknas ett vägnät som själv följer terräng, kompletta
städer, historiskt uppmätta byggnader, interiörer och trafiksimulering.
Närbilder vid en port bör visa fogar runt öppningen, kontakt mot marken
och konsekvent storlek på trappsteg, karmar och beslag.

[Filaments materialmodell](https://google.github.io/filament/main/filament.html)
beskriver hur glans, ytans ojämnhet och betraktningsvinkel samverkar.
De nya objektens shader använder GGX, varierande grovhet, detaljfiltrering,
genomlysning för löv samt en lokal djupkarta för solskuggan. Det är en
förenkling med befintliga färger i GG. En referens för fortsatt arbete
är att jämföra samma våta sten, torra sten, blad och puts i sol, skugga
och motljus. Det kräver enhetligt ljus i linjär färgrymd och uppmätta
material för att kunna bedöma absoluta avvikelser.

För gator ger [Chen med flera](https://www2.cs.uh.edu/~chengu/Publications/streetModeling/street_modeling.html)
ett sätt att styra kvarterens riktning över större ytor. Tre lämpliga
prov är ett tätt kvarter runt en gård i oasen, en terrasserad hamn med
trappor i den grekiska miljön och en romersk huvudgata mot ett torg.
Välj först en gångväg från entré till entré. Granska sedan om takavrinning,
siktlinjer, dörrhöjder och grundernas anslutning håller längs hela vägen.

[Disneys materialstudie](https://www.disneyanimation.com/publications/physically-based-shading-at-disney/)
utgår från uppmätt ljusrespons. [Filtrering av små högdagrar](https://www.jcgt.org/published/0010/02/02/)
och [översikten över temporal kantutjämning](https://research.nvidia.com/labs/rtr/publication/yang2020survey/)
ger två separata prov för glittret på bladen. Lås vinden och jämför en
långsam panorering med och utan ytans glans. Finns flimret kvar i silhuetten,
granska bladmaskernas täckning i mipnivåerna. Syns det bara i högdagrarna,
granska fördelningen av normaler inom pixeln. Om tidigare bildrutor används
måste nya bakgrunder bakom ett rörligt blad få färsk färg direkt.

### Djur, flyktvågor och rörelse

[Skaparens inlägg](https://x.com/nachat_dayo/status/2133087638030872587)
och [akvariets lista](https://cda-social.github.io/aquarium/) identifierar
[Kuroshio Tank](https://cda-social.github.io/aquarium/kuroshio-tank.html)
med 20 000 sardiner och jagande tonfiskar. Två korta sekvenser visade
föränderlig täthet, öppningar och ljusa vågor i stimmets vändningar.
[Modellgalleriet](https://cda-social.github.io/aquarium/models-gallery.html)
beskriver nedladdningsbara fiskmodeller. Kontots publika GitHub-lista
visade två andra projekt. Koden för just Kuroshios stim kunde inte
verifieras. Djurmodeller och rörelsekod i GG är egen implementation.

[Reynolds](https://www.red3d.com/cwr/boids/) beskriver separation,
gemensam riktning och sammanhållning. [Three.js eget exempel](https://github.com/mrdoob/three.js/blob/dev/examples/webgl_gpgpu_birds.html)
visar hur dessa regler och flykt kan användas i en shader.
[Herbert-Read med flera](https://pmc.ncbi.nlm.nih.gov/articles/PMC4448869/)
och [studien av flockar av starar](https://link.springer.com/article/10.1007/s00265-018-2609-0)
motiverar att testa hur en lokal störning sprids genom en tät flock.
GG:s regler är visuella approximationer. De är inte kalibrerade mot
artspecifika mätningar.

I @stim har 200 styrpunkter 100 fiskinstanser var. De delar en rumslig
grannlista med fast tidssteg, 30 Hz. Larm läses från föregående steg.
Varje instans får egen placering, storlek, stjärtrörelse och ljusrespons.
Tre tonfiskar väljer mål, följer dem och avbryter jakten. Samma styrning
används för fåglar, rovfåglar, insekter och flockar på land. Höjd och
rörelseområde varierar. Utanför lagunen har undervattensvyn mindre stim.
Djur uppdateras lokalt. En ny arbetstråd kan starta om en flock. Simuleringen
saknar bestående populationer, fortplantning och näringskedjor. Ben och
vingar behöver mer anatomisk rörelse och fötterna behöver individuella
markkontakter i branta sluttningar.

### Vatten, atmosfär och volym

[Transmets beskrivning](https://x.com/transmet64/status/2133266186557133242)
anger spektrala vågor i flera skalor, dynamisk indelning och ett separat
lager för lokala händelser. Den publika beskrivningen avser DX12.
[Tessendorfs havsmodell](https://jtessen.people.clemson.edu/reports/papers_files/waterslides2001.pdf)
och [GPU Gems om vatten](https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-1-effective-water-simulation-physical-models)
ger underlag för att skilja stora geometriska vågor från små ytnormaler.
GG lägger tre riktade vågkomponenter med brantare toppar på befintligt
flöde i grunt vatten i skärgården. Båt och bojar använder samma koefficienter.
Lokala svall och skum finns kvar. Utanför skärgården används ett separat
vågfält i planetens koordinater. Övergången till simning följer den
genomsnittliga havsnivån. Undervattensvyn har eget ljus och bottennät.
Det finns ingen kaskad av FFT-lösare, brytande volymvåg eller fullständig
tvåvägskoppling till varje fisk.

[IUCN:s ekosystemindelning](https://portals.iucn.org/library/efiles/documents/2020-037-En.pdf)
ger en separat referens för kust, sötvatten och hav. Ett urval för GG är
klart korallrev, skyddad lagun, grumlig flodmynning, rinnande vattendrag,
djup fjord, tångskog och öppet hav. I patchen kan man jämföra lagunen
med fjorden. Övriga vatten behöver egna prov av bottensubstrat, sikt,
partiklar, växtzoner och djurens skydd. Ett stim som vänder nära en
revvägg ska lämna utrymme för både vägg och jagande fisk.

[Akkaynak och Treibitz](https://openaccess.thecvf.com/content_cvpr_2018/papers/Akkaynak_A_Revised_Underwater_CVPR_2018_paper.pdf)
skiljer dämpningen av färg från föremålet från det spridda ljus som når
kameran genom vattnet. [Spektral rendering under vatten](https://doi.org/10.1111/cgf.15009)
ger en referens för ljusbrytning, ljusmönster på botten och färgskiftning.
Ett lämpligt prov är en ljus sten på 1, 5 och 15 meters siktavstånd i samma
ljus. Variera sedan djupet vid fast avstånd. Genom att skilja djup och
siktavstånd kan man se om kameran bara får ett enhetligt färgfilter.
Jämför också utsikten uppåt genom ytan och speglingen vid flack vinkel.

[Hillaire](https://sebh.github.io/publications/egsr2020.pdf) behandlar
spridning från mark till rymd. [Guerrillas moln](https://www.guerrilla-games.com/read/the-real-time-volumetric-cloudscapes-of-horizon-zero-dawn)
visar hur begränsad sampling kan ge läsbara volymer. GG har ett
volymetriskt molnfält, en ny polprojektion och en riktad komponent
i diset. Ljuset är approximativt. Prova molnskuggan på samma sluttning
från marken, molnbasen och omloppsbana. Jämför även rätt horisontfärg
när solen ligger under den lokala horisonten.

### Avvägning för realtid

[3D Gaussian Splatting](https://repo-sam.inria.fr/fungraph/3d-gaussian-splatting/3d_gaussian_splatting_low.pdf)
utgår från kalibrerade bilder av samma scen. Referenserna i chatten visar
olika stränder. De räcker som stöd för färg och form. En bra jämförelse
skulle använda en separat fotoserie runt samma sten och granska osedda
vinklar, rörelse, minne och ombelysning. Inga tränade splats, skanningar
eller neurala uppskalare ingår i denna patch.

[SIGGRAPH 2025](https://advances.realtimerendering.com/s2025/index.html)
och [SIGGRAPH 2026](https://advances.realtimerendering.com/s2026/index.html)
ger jämförelsepunkter för kostnadsstyrd belysning, adaptiv geometri
och volymeffekter. För 60 bilder/s är hela bildbudgeten 16,67 ms.
Första bilden, förflyttning, stillastående kamera och modellträning
behöver mätas separat. De mest synliga kvarvarande problemen i GG är
upprepade objekt, glesa sluttningar, växtsilhuetter på nära håll,
finmaterial som saknar uppmätt skala och korta hack vid stora scenbyten.

### Verifiering på Windows i patch 162

De 16 riktade testerna passerade på 31,988 s i sista körningen.
De kontrollerade bland annat omloppsbana, förflyttning över polerna,
återbesök, stabil mark i öknen, dykning och uppstigning, havsbotten,
vågor, flockarnas flykt och jakt, spegling och 96 kustlayouter.

Två körningar av HD-provet med modellträning i 1280 × 720 passerade inom
ordinarie tidsgränser. Den andra gjordes efter den sista ändringen av
renderingen. Värdena gäller @strand. Förstorad vy är ett stickprov.

| Version | Tid till bild | Medel efter start | Median GPU | Förstorad vy | Paus och fortsätt |
|---|---:|---:|---:|---:|---|
| Under utveckling | 7,43 s | 47,78 bilder/s | 12,49 ms | 40 bilder/s | Godkänt |
| Slutligt prov | 9,40 s | 56,59 bilder/s | 11,15 ms | 44 bilder/s | Godkänt |

Sista provet tog 135,220 s. Strandens medel omfattar sju intervall
efter det första. @landskap och @eld gav 60,00 respektive 59,51 bilder/s
efter start. Skillnaden mellan två körningar räcker inte för att avgöra
hur mycket en enskild ändring sparade. Siffrorna täcker varken planetens
alla miljöer eller en lång sammanhängande flygning.

I ett separat bildprov i Qt WebEngine granskades de 15 resmålen under
utvecklingen. Första försöket hittade inte modulerna. Absoluta
moduladresser med scenens sida som bas löste det. Bildprovet ledde till
ändrad vy i regnskogen, justerade isformationer, korrigerade skuggor och
ny projektion vid polerna. Sista granskningen omfattade startvyn,
@stim, @fjord ovan och 2,13 m under vatten, @sydpolen, @stäpp, @amazonas
och ytan 1,6 m över stimmet. Nedskalade bilder användes för att granska
former och synlighet. Det saknas jämförande fotomätning och ett
fullständigt tidsprov av flimmer och vågövergångar.

Återskapa med PowerShell-blocket under patch 161 nedan i samma källträd
för 162. Hoppa över raden med `QSG_RENDER_LOOP='basic'` och dess HD-prov.
Använd Qt:s vanliga renderingsloop med `GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'`.
I scenchatten visar @biomer resmålen. Byt mellan platserna och kör Ctrl
ned genom ytan, WASD under vattnet, Space upp och R hem.
Testkod och denna sammanfattning är kvar. Inga bildserier sparades.
HD-provens två yttre temporära kataloger frigjorde 470 689 byte totalt.
Övriga tillfälliga testkatalogers storlek ingår inte i den siffran.

## Patch 161 · Från stranden till rymden, 16 december 2026

Utgångspunkten var de bifogade strandfotona och närbilderna från GG.
Behåll lagunens färger och vattenspeglingen, låt fasta ytor stå still
och gör det möjligt att flyga upp genom molnen. GG Research användes för
att kartlägga renderingskoden. GG Knowledge gav bakgrund om bland annat
ytreflexer. Följande externa källor styrde konkreta val i försöket.

* [Guerrillas Nubis³](https://www.guerrilla-games.com/read/nubis-cubed)
  behandlar moln som går att flyga igenom. Här fortsätter strålen genom
  den befintliga täthetsvolymen längs ett sfäriskt skal på 113–321 m.
  Stegen ligger tätare nära kameran när den befinner sig i volymen.
  Vyn och speglingen använder samma väderfält. Formen och skuggan på
  fjärrhavet använder samma förvrängda koordinater.
* [Brunetons atmosfär](https://ebruneton.github.io/precomputed_atmospheric_scattering/atmosphere/demo/demo.glsl.html)
  och [Hillaires arbete om himmel och luft](https://diglib.eg.org/server/api/core/bitstreams/f17c98cb-60c8-4a58-b459-181dd009ef4e/content)
  gav stöd för att dela upp strålarna efter träff med mark och atmosfär.
  GG använder en analytisk havsyta och förenklad ljusspridning. Sol,
  måne och stjärnor har riktningsbaserad belysning och placering.
  De saknar astronomiska banor.
* [Filaments materialmodell](https://google.github.io/filament/main/filament.html),
  [Cornells mätningar av trä](https://www.cs.cornell.edu/~srm/publications/SG05-wood.html)
  och [fjädrars ljusrespons](https://doi.org/10.1111/cgf.15235) motiverade
  att skilja glansriktning, pigment och ytstruktur åt. Träfibrer och
  fjäderstrån får riktat ljus. Normalvariation över en bildpunkt breddar
  högdagrar. Smala mönster tonas ned när de blir för täta.
* [Mip-Splatting](https://arxiv.org/abs/2311.16493) beskriver hur
  samplingsskalan påverkar detaljer i en Gaussisk representation.
  Referensfotona visar olika platser och föremål. De ger ingen gemensam
  kalibrerad serie för 3D-rekonstruktion. GG behåller sina procedurbyggda
  blad, volymer och ytor för belysning, djup och animation. Ingen tränad
  3DGS-modell, LiDAR-mätning eller DLSS ingår.

Planetens radie är 4 096 m för att resan ska fungera i scenens skala.
Kamerans lokala axlar följer storcirklar. Samma trianglar bestämmer
markhöjd och synlig terräng på kontinenterna. Shift fyrdubblar farten.
Höjdtillägget börjar 6 m över havet och accelerationen upphör vid drygt
fyra planetradier. Avståndet har inget inställt stopp. Detaljerad
vågmodell, byggnader och djur hör fortfarande till skärgården. Övriga
områden har enklare hav, mark, stenar och växter. Flygning är fri
kameraförflyttning utan gravitationssimulering.

Vid bildkontroll av 1280 × 720 i separat Qt WebEngine syntes två
fyrkantiga havsgränser på 460 m höjd. En mjukare bottenprofil och
djupstyrd övergång tog bort dem. En molnmask över en närliggande
bergssluttning korrigerades med hänsyn till siktsträckan. På båten
ersattes upprepade triangulära texturkoordinater med en sammanhängande
yta. Granskningen är kvalitativ. Fortfarande syns begränsad upplösning
i molnen, glesare vegetation långt från stranden och förenklad geometri.
För visuell jämförelse används startvyn, lodrätt ned över lagunen på
460 och 7 050 m, och en molnvy vid x 145, z 143, höjd 188 m, yaw 0,2,
pitch −0,18. Återbesökstestet använder samma kontinent som bildprovet
efter 600 m västerut och 3 100 m norrut i ett enda storcirkelsteg.

### Verifiering på Windows i patch 161

De 15 valda testerna passerade. De omfattar bland annat ett helt varv
på fyra höjder, passerade poler, styrning, höjdberoende fart, återbesök
med identiska objektplaceringar, kustmodell, vågor och överföring till
96 kustlayouter. Två tidiga körningar av HD-provet utan inställning av
Qt:s renderingsloop eller den inbyggda beräkningsmotorn nådde gränsen
180 s. Kortare diagnostik lokaliserade stoppet till Qt-uppstarten före
scenprovet. Första diagnostikens utskriftsfilter hanterade inte byteföljder.
I läget `basic` passerade hela HD-provet med ordinarie tidsgränser, även
efter tillägget av tangentprovet Shift + Space. Förhandsvyn gav då
57,29 bilder/s i snitt efter start och GPU-median 10,88 ms. Ett stickprov
i fönstret visade 50,0 bilder/s. Samtidigt kördes de riktade testerna.
Provet mäter korta intervall vid 1280 × 720. Det fastställer inte
bildfrekvensen i en längre flygning eller i användarens huvudprocess.

Med den inbyggda motorn och Qt:s förvalda renderingsloop passerade
HD-provet med ordinarie gränser. Första bilden från visningsarbetaren
tog 7,80 s. Förhandsvyn gav 57,86 bilder/s i snitt efter start och
10,73 ms i GPU-median. Fönstret visade 43,0 bilder/s och 17,31 ms vid
ett stickprov. Tio träningsförsök registrerades. Kamerastyrning inklusive
Shift, gemensam bild, paus, återupptagning och scenbyten passerade.
Bildprovens tillfälliga filer och de tre godkända HD-provens yttre
testkataloger frigjorde sammanlagt cirka 31,2 MiB. Bara denna sammanfattning
och provkoden bevarades som underlag för ny körning.

Återskapa i en separat PowerShell från projektroten. Använd samma
Python som för föregående patch. Sista gruppen använder den lokala
beräkningsmotorn och Qt:s förvalda renderingsloop.

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
$env:GG_TEST_AQUARIUS_HD='1'
@'
import re, unittest
from tests.test_game_engine_cloud_causal_language import RelationCloudCausalLanguageTests as C
selected = [C(k) for k in sorted(vars(C)) if re.match(r'^test_(?:island_|planet_|gg_field_camera|self_adapting_coast|coast_transfer|world_parallel)', k)]
result = unittest.TextTestRunner().run(unittest.TestSuite(selected))
raise SystemExit(not result.wasSuccessful())
'@ | & $py -B -X utf8 -
$env:QSG_RENDER_LOOP='basic'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
$env:QSG_RENDER_LOOP=$null
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
& $py -B -X utf8 -m unittest tests.test_app_patch
& $py -B -X utf8 packaging/catalog.py verify
```

## Patch 160 · Molnvolym och vegetation i @strand, 16 december 2026

Molnen låg i ett spegelvänt panoramafält. Den markerade symmetrin försvann
när himlen och vattnet började beräkna ljus genom samma tredimensionella
täthetsfält. Den ursprungliga väderbilden påverkar nu tätheten. Fältet
upprepas efter 2 048 meter och använder två förberäknade solriktningar.
Det är en approximation av ljusspridning. Blad och gräs är modellerade.
De första bildproven visade för runda moln och sedan ett rutmönster.
Efter ändringen till avståndsbaserade steg syntes inget av det tidigare
rutnätet vid vattenlinjen. Jämför samma vy som i patch 159 med y 1,58,
buskarna vid x −14, y 1,6, z −7,95, yaw 0,32 och pitch −0,06 och gräset
vid x −6,51, y 1,77, z 16,98, yaw −2,61 och pitch −0,77. Även skymning
och natt granskades i isolerade Qt-prov under utvecklingen.

Vid utvecklingen överskreds HD-provets startgräns flera gånger. En
tillfällig tidsmätning hade en namnkrock. Dubbla deklarationer i
bladshadern och ett namn i ett test rättades. Material, skuggor och
spegling delar nu fler resurser. Vågberäkningen kan köras parallellt
med uppstarten. Första bilden kräver en färdig våglösning och en
signalerad GPU-synkronisering. Vid en separat mätning med förlängd
väntan kom stranden efter 11,37 s och det nya fönstret efter 6,51 s.
Ett tidigare försök att mäta detta frågade efter ett ännu tomt fält.
Mätningen var diagnostik och klarade inte de ordinarie gränserna.

En aktiv strandvy behåller nu 1,38 MiB av botten och vågsvar för
fönsterbyte. Hela kustprofilen måste matcha och rörliga svall skapas
på nytt. Minnet ingår i Logiklabbs mätare och släpps när sessionen
stängs. Flammornas ljus och fyrarnas rotation räknas en gång per bild.
Samtliga 13 berörda JS-prov passerade inklusive kontroller av havsbotten,
vågsvar, vybyte, ändrad kust och båda kamerorna.

Prov på Windows i 1280 × 720 med pågående träning. Det ordinarie
HD-provet hann inte från @strand till den första klara bilden inom
11 s. En separat diagnostisk körning hade 24 s väntetid för start och
mätte fönsterbytet efter minst 3,2 s med ytterligare upp till 20 s
för första bildräknaren. Tidsgränserna i provfilen är oförändrade.
I den körningen tog det 10,88 s från att visningsarbetaren startade
till första bild och cirka 4,72 s från klick till fönstrets bildräknare.
Start från kommando omfattar också förberedelser innan arbetaren finns.
Förhandsvyn gav 17,38 bilder/s i snitt efter start och 33,78 ms i
GPU-median under ett kort prov med nio träningsförsök. Ett stickprov i
fönstret gav 33,5 bilder/s och 16,64 ms. Det är ingen garanti för flyt
under gång. Prov av likhet mellan vyerna, styrning, paus, återupptagning
och byte mellan landskap, strand och eld passerade i diagnostiken. Qt
loggade en varning om en delad bild som inte längre fanns. Ingen tom
bild upptäcktes av bildkontrollerna. 60 bilder/s uppnåddes inte för
stranden i detta prov. Ett separat bildprov av de slutliga ändringarna
gav 13,9–15,5 bilder/s i två intervall. Vid inspektion hade himlen
sammanhängande moln och gräset finare strån. Konturerna på vissa blad
och palmer är fortfarande kantiga på nära håll.

De isolerade provkatalogerna för bilder och modeller rensades och
minst 32 MiB återvanns. Källkod, regressionstester och denna korta
sammanfattning har behållits. Uppgifterna om äldre körningar bygger
på rapporterade mätvärden.

Kör i GG på Windows med installerad Aquarius v5.

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
$prefix='tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_'
$cases=@(
    ($prefix+'island_tiles_bake_once_per_view')
    ($prefix+'island_granite_volume_and_canopy')
    ($prefix+'island_shared_buffers_and_mirror_bounds')
    ($prefix+'island_coast_and_water_are_world_fixed')
    ($prefix+'island_wakes_are_local_conservative_and_clocked')
    ($prefix+'island_wave_flux_and_coast_response')
    ($prefix+'island_breach_and_reentry')
    ($prefix+'island_relief_walk_flight_and_steering')
    ($prefix+'self_adapting_coast_inverse_validation_retention_and_pause_boundary')
    ($prefix+'coast_transfer_across_new_sphere144_layouts')
    ($prefix+'gg_field_camera_uses_original_coordinates_and_perspective')
    ($prefix+'island_cloud_projection_tracks_both_eyes')
    ($prefix+'island_wave_worker_finishes_before_buoyancy')
)
& $py -B -X utf8 -m unittest -v @cases
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
$env:GG_TEST_AQUARIUS_HD='1'
& $py -B -X utf8 -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
& $py -B -X utf8 -m unittest -v tests.test_app_patch
```

## Patch 159 · Granit och bladverk i @strand, 16 december 2026

De inskickade bilderna visar flera platser. De ger visuell vägledning
och mätvärden för ytor och ljus. Den lokala variationen i ljushet hos
bark, sand, granit och skum lagras i fyra kanaler med 128 × 128 prover.
Molntäcke och ljushet har 640 × 224 prover. Det blir cirka 0,45 MiB
för de två texturerna med mipnivåer, utöver geometri och drivkostnader.
Endast övyn laddar dessa resurser. Större klippgrupper nära lagunen
byggs som volymfält med en gemensam yta för ljus och vattenkontakt.
Grenar och vikta blad kompletteras av riktade 3D-Gaussianer som
projiceras i båda vyerna med djuptest och kanttäckning. Placeringen
är procedurgenererad. Ingen plats har uppmätts med lidar eller
rekonstruerats genom träning på överlappande kameravyer.

Första bildprovet visade ett shaderfel efter att buskkod hamnat
i projektionssträngen. Koden flyttades till geometribyggaren.
Senare bilder visade ett mörkt horisontband och ovala blad.
Övergången mot öppet vatten, bladspetsarna och nerverna justerades.
Inspekterat i isolerad Qt vid vattenlinjen, vid facklan, i skymning
och på natten. För samma vy nära vattnet använd x −3,4, y 0,51,
z 4,8, yaw −0,94 och pitch 0,215. Stugor och palmer är fortfarande
tydligt modellerade. Ingen jämförelse med uppmätt djup finns.

Elva JS-prov, ordinarie HD-prov samt tre prov av patch och titelrad
godkända på Windows. Aktiv träning och 1280 × 720 gav första strandbild
efter 9,030 s med gränsen 11 s. De sju följande mätintervallen gav
57,92 bilder/s i snitt, 9,43 ms GPU-median och 12,52 ms som högsta
intervall-p95. En avläsning i förstorad vy gav 53,1 bilder/s och
14,44 ms. Det är korta prov av renderaren. Paus, återupptagning,
styrning, förhandsvy, scenbyte, @landskap och @eld passerade.
Tillfälliga provbilder och modeller rensades med provens egna kataloger.
Minst 23,9 MiB återvanns. Källkod, materialdata, regressionstester och
denna sammanfattning är kvar.

Kör i GG med installerad Aquarius v5 och samma definitioner av
`$py`, `$cases` och `GG_TEST_AQUARIUS` som för patch 157.

```powershell
$prefix = 'tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_'
& $py -B -X utf8 -m unittest -v @cases ($prefix+'tiles_bake_once_per_view') ($prefix+'granite_volume_and_canopy')
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
$env:GG_TEST_AQUARIUS_HD='1'
& $py -B -X utf8 -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
& $py -B -X utf8 -m unittest -v tests.test_app_patch
```

## Patch 158 · Strandljus och ytor, 16 december 2026

Fyra lokala materialkartor skapas på grafikkortet en gång per öppnad
3D-vy. RGBA8 med mipnivåer ger cirka 5,33 MiB för de fyra tillsammans.
Kontaktfältet byttes från en RGBA-canvas till en enkanalig textur.
Om båda formaten har fulla mipkedjor blir den sammanlagda ökningen
cirka 3 MiB. Det är en formatberäkning. Drivrutinens kostnad,
arbetsminne under uppstart och övriga buffertar tillkommer.
Rörliga skuggor följer solens projektion. Markkontakt och lokal
skymning förberäknas. Vågfältet styr de små krusningarnas förskjutning.
Ljusspridning, moln och material är visuella approximationer.
Djur, hus och växter ser fortfarande modellerade ut på nära håll.

Första utkastet tog 14,65 s till första bild i ett separat bildprov
med längre observationsfönster. Diskreta molnlager gav ränder.
En kontinuerlig molnyta, förenklad materialberäkning och tidigare
start av shaderkompilering användes sedan. Ett felplacerat index för
stolpändar och en namnkonflikt i kontaktprovet rättades. Slutlig
visuell kontroll i isolerad Qt med samma frysta vyer omfattade
strand, blommor och brygga, solnedgång och natt. Jämför blommorna
vid x 0,90, y 1,08 och z 4,96, yaw 0,795 och pitch −0,46 i scenkoordinater.

Tio berörda JS-prov, HD-provet och tre prov av patch och titelrad
godkändes efter rättning. Ordinarie HD-prov med aktiv träning,
1280 × 720, första strandbild efter 7,069 s med oförändrad gräns
11 s. Medelvärde över sju mätintervall efter uppstart 57,91 bilder/s,
GPU-median 8,92 ms, högsta intervall-p95 12,54 ms. Separat
avläsning i förstorad vy 48,2 bilder/s och 15,07 ms. Ett tidigare
prov före sista markjusteringen gav 56,0 bilder/s i den vyn.
Detta gäller testfönstren. Kontinuerliga 60 bilder/s är inte visade.
Kamera, förhandsvy, paus, återupptagning, @landskap och @eld passerade.

Använd samma Windows-miljö, Aquarius v5, flaggor och kommandon som
i patch 157 nedan för de nio JS-proven och HD-provet. Lägg även till

```powershell
& $py -B -X utf8 -m unittest -v tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_tiles_bake_once_per_view tests.test_app_patch
```

Provbilder och tillfälliga modeller städades i provens egna kataloger.
Minst 25 MiB återvanns. Källkod, regressionstester och denna
sammanfattning behölls för att kunna upprepa kontrollerna.

## Patch 157 · Fasta öar och kontakt med vattnet, 16 december 2026

Terrängen följde ett kameracentrerat rutnät och delade höjdpunkter med
vattnet. En beräkning med den gamla formeln gav upp till 1,06 m skillnad
i interpolerad markhöjd vid atollen när kameran flyttades två meter.
Nu har land och vatten separata ytor på samma fasta rutnät. Mätning i ett
isolerat Qt-fönster med fryst tid, kamerans z från 6 till 8 och tillbaka,
gav en förändrad mellanbild och identiska RGBA-värden vid återkomst i
896 × 504. Den kontrollen mäter repeterbarhet. Geometritestet kontrollerar
att själva rutnätet ligger still. I nattprovet sågs inga av de vita
prickarna efter korrigerad kantinterpolation och dämpad bladglans.

Öarnas rörelseyta är 128 × 128 m. Vågor i grunt vatten beräknas i
ett linjärt, djupmedelvärderat fält med fasta våta och torra celler. Inkommande
vågor förberäknas över 256 × 256 celler. Lokala störningar från rörliga
kontaktvolymer beräknas i 384 × 384 celler vid 24 Hz, med två sekunders
uppvärmning vid ny vy. Fasta objekt registreras från nedsänkta hörn
och skärningar med vattenlinjen. Tunna detaljer kan missas. Djurens
banor, skummet och stänkpartiklarna är approximationer. Hastighet längs
ytan behövdes för att en strykande mås skulle ge droppar vid kontakt.

Vid kallstart kunde 10 sekunders väntetid löpa ut och utlösa ett byte
till fel miljö. Öarna får nu 22 sekunder att starta. Ett misslyckande
behåller valet för nytt försök. Det ordinarie HD-provet klarade den
ursprungliga testgränsen på 11 sekunder. Första bilden tog 9,494 s.
Med träning pågick sju mätintervall efter uppstart vid 1280 × 720.
Medelvärdet var 57,42 bilder/s, GPU-median 8,33 ms och en separat
avläsning i det förstorade fönstret var 55,1 bilder/s. Ingen mätning
av användarens pågående session. Slutlig visuell kontroll efter
justering av stänk och startmeddelanden omfattade dag, natt och en
mås vid vattenytan. Raka färggränser vid de yttre öarna försvann
med mjuk övergång till djup botten.

Nio berörda JS-prov och två Qt-prov godkända. En första objektkontroll
missade att fem eldar också ritas som instanser. Provet utan OffscreenCanvas
avslöjade ett för generellt felmeddelande. Båda felen rättades och
omproven passerade. Testbilder och tillfälliga modeller städades i
provets egna kataloger. Minst 4,6 MiB återvanns. Källkod, regressionstester
och denna sammanfattning är kvar. Kör i GG med installerad Aquarius v5.

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
$cases = @('island_shared_buffers_and_mirror_bounds','island_coast_and_water_are_world_fixed','island_wakes_are_local_conservative_and_clocked','island_wave_flux_and_coast_response','island_breach_and_reentry','island_relief_walk_flight_and_steering','self_adapting_coast_inverse_validation_retention_and_pause_boundary','coast_transfer_across_new_sphere144_layouts','gg_field_camera_uses_original_coordinates_and_perspective') | ForEach-Object { "tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_$_" }
& $py -B -X utf8 -m unittest -v @cases
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
& $py -B -X utf8 -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout
$env:GG_TEST_AQUARIUS_HD='1'
& $py -B -X utf8 -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
```

## Patch 155 · Inlärda kustprofiler, 16 december 2026

I Logiklabb väljer GG ett av tre kustprogram från Aquarius Plato genom att
värdera orden beach, tides och ocean. Två program hade samma fyra första
tecken och kunde tidigare inte särskiljas. Sphere144 ger grundfältet. GG:s
nio klot och byteprediktion rangordnar sektorer utifrån nio höjdvärden.
Förslagen styr försöksordningen. Alla sektorer provas. Med **Träna också
på Aquarius** kan ett godkänt försök ge ett träningsexempel för samma
prediktion. Det finns inget uppmätt kvalitetslyft för språkmodellen.

Nio heltal för höjd och nio för nästa steg får plats i den befintliga
modellfilen. Fullt övningsminne prioriterar användarmaterialet. Varje
höjdförslag backas exakt före beslut. Ett antaget steg ökar steglängden
och ett avslag byter riktning och minskar den. Reversibiliteten gäller
höjdförskjutningen. Val, inlärning, rendering och friktion förlorar
information. RSI här är en självjusterande sökning i en given terrängfamilj.

Nio första prov görs innan ön visas. Högst 90 prov per layout körs för
den aktiva kusten och sedan för tre kommande öar. Den synliga terrängen
är låst tills nästa öppning. 72 träningspunkter och 72 förskjutna
kontrollpunkter mäter bland annat lutning och höjd över medelvatten.
Båda serierna ingår i urvalet. Gränsen 18 cm är ett valt gångmått.
Måttet garanterar varken torr mark i varje våg eller en komplett väg.

I första överföringsprovet förbättrades kontrollfelet i 76 av 96 fall,
medan 20 försämrades. En ny jämförelse vid öppning kan använda hela,
halva eller en fjärdedel av ändringen, eller lämna marken oförändrad.
För vart och ett av tre riktiga kustprogram användes layout 0–3 för
sökning och 40–71 för nästa överföringsprov. Utan jämförelsen blev 78
av 96 bättre. Med jämförelsen blev 93 bättre och 3 lika. Medelfelet
sjönk från 0,03378 till 0,02246 och låga punkter från 1 537 till
752 av 6 912. Provet körde ordinarie rotation utan neural prioritering.
Urvalsmåttet används även när en ny profil öppnas, så detta mäter
anpassning vid öppning. Det är inget blint generaliseringsprov.

I en separat Qt-körning av `@atoll` såg jag 17 godkända ändringar
efter 45 prov och 15 → 7 låga punkter. Den första bilden tog 9,495 s.
Panelen gav 60,00 färdiga GPU-bilder/s efter start och 2,61 ms i
GPU-median. Provets rörelsekontroll följde kamerans riktning vid fyren.
Sista ordinarie HD-provet gav 7,284 s till första strandbild och
60,00 bilder/s i snitt efter start med 5,91 ms i GPU-median. Paus,
återstart, samma motiv i förhandsbilden, sektorval och 18 heltal i
den sparade filen verifierades. Landskapet gav 60,00 bilder/s och
elden 58,94. I den sista mätningen av den förstorade elden gick
fysiken i 0,53 gånger realtid med interpolerad visning.
Mätningen avser färdiga GPU-bilder i 1280 × 720, med träning i
testfönstret. Bildskärmens presentation och användarens pågående
session mättes inte. Bildstilen är fortfarande stiliserad.

Sammanlagt 141 unika kontroller passerade. Ett länktest hoppades över
eftersom Windows saknade stöd för att skapa testets symboliska länk.
En ny process läste 155. Källkod, tester och denna sammanfattning
bevaras. Tillfälliga testbilder och modellfiler städades i testernas
egna kataloger, med minst 4 MiB återvunnet i de uppmätta körningarna.

Reproduktion i Windows med installerad Aquarius v5 från GG-katalogen

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_model_codec tests.test_game_engine_model_store tests.test_app_patch
$cases = @('island_relief_walk_flight_and_steering','gg_field_camera_uses_original_coordinates_and_perspective','island_wave_flux_and_coast_response','island_breach_and_reentry','pinned_crystal_sparsity_and_every_distinct_lesson_with_fixed_controls') | ForEach-Object { "tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_$_" }
& $py -B -X utf8 -m unittest @cases
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_coast_transfer_across_new_sphere144_layouts tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_self_adapting_coast_inverse_validation_retention_and_pause_boundary
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work
$env:GG_TEST_AQUARIUS_HD='1'
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
& $py -B -X utf8 -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
```

## Patch 152 · Strömning och material på öarna, 16 december 2026

### Vad jag hämtade från Sierra Water

Jag läste [modellbeskrivningen](https://patch.gg/rehan/sierra-water/files/MODEL.md)
och granskade delar av [källan](https://patch.gg/rehan/sierra-water/files/src)
för bland annat ändliga volymer, dyning, optik, kapillärvågor, brytning,
hydraulik och bottentransport. Dokumentationen skiljer mellan flodens
tvärsnittsmodell, en lokal volymberäkning och optiska förenklingar. Vid
floden uppdateras det djupmedelvärdesbildade fältet åtta gånger per
sekund med interpolering mellan stegen. Skrovet följer flera provpunkter.
Bottenmaterialet har en separat tidskala och budget per kornklass.
Vattennivå, virvel, lokal inblandning av luft och skum har olika modeller.
Referensen är en spelmodell. Jag använde dokumentationen och de skickade
bilderna som underlag. GG:s implementation är egen, utan importerade
Sierra-filer. Ingen jämförande körning av deras spel utfördes.

### Vad som faktiskt finns i GG

För varje optiskt kustprogram tar GG prov från samma höjdfunktion som
används för gång och grafik. RelationCloudSurf löser linjär gruntvattenrörelse
på 128 × 128 celler med 0,5 m sida, högst 3 m djup och 1/16 s tidssteg.
Vattenstånd i cellerna och transporter över gemensamma kanter ger
motstående bidrag till granncellernas volym. Torr mark stänger kanterna.
Stenar och pålar minskar djupet lokalt. Yttre drivning och en förenklad
lokal vindkälla tillför och tar bort vatten i den öppna modellen.

Efter 16 simulerade sekunders insvängning projiceras nästa åtta sekunder
på två frekvenser. De fyra koefficienterna per cell tar 65 536 byte per
vy i den packade kartan. Höjdkarta, material, geometri, grafikbuffertar,
GPU-kopior och tillfälliga beräkningsfält tillkommer. Uppspelningen
utvärderar den periodiska lösningen och kortare vindvågor vid aktuell
tid. Den förtöjda båten följer fem filtrerade höjder i fältet. Skrovet
påverkar ingen dynamisk ström nedströms. Skum, strandens uppspolning,
kontaktringar, bottenljus och korn är visuella approximationer.
Botten ligger fast. Erosion, sedimentbudget, fria tredimensionella
strömningar, virvelförlopp och förändrad vattenvolym vid tömning ingår
inte i den här kustscenen.

En gemensam geometri ger rörliga skuggor och speglingar. Reflektionsvyn
är 640 × 360 och använder förenklad markfärg. Vattenytan, ljusbrytningen
och materialen skuggas per bildpunkt i 1280 × 720. Scenen beräknas av
GG:s visningsarbetare med WebGL 2 och ingår inte i modellens tränade vikter.
Skärmbilderna granskades i separata Qt-vyer med isolerad testdata.

### Kontroller i Windows med Aquarius v5

Till en början dämpades dyningen nästan helt i viken. En lokal
vindkälla gav mätbar rörelse. Ett prov med 2 048 steg i en sluten
bassäng klarade toleransen för volym och isolerade två sidor av en
torr barriär. Kontrollerna för geometri, spegelgränser, navigering och
båtrörelse passerade. Överlappande terrasser lutade i första provet.
Viktad utjämning utanför golven gav plana underlag för alla fem hus.

Tidiga Qt-prov fick reservkusten efter fem sekunder. Även det första
HD-provet saknade bild vid sju sekunder. En separat mätning gav
8,73 s till första GPU-bild. En återanvänd textur på 256 KiB minskade
kompileringsarbetet. Öarna får upp till tio sekunder för kallstart.
Under drift är gränsen fortfarande fem. Före tilläggen med djur och eld gav HD-provet
57,01 färdiga GPU-bilder/s över tio intervall, median 3,68 ms.

I den färdiga miljön finns fem måsar med överlappande vingpennor,
fyra stim om nio fiskar och två delfiner. Simbanor och hopp är animerade
med scenens klocka. Inträde och utträde beräknas vid medelvattennivån
och styr stänk och ringar. Fiskar och delfiner under ytan visas genom
en separat 640 × 360-bild med optisk förskjutning. Glödbädd, stenar,
facklor, blommor och grässtrån har egen geometri. Brasan och de fyra
facklorna använder volymetriska lågmodeller, gnistor och lokalt ljus.
De kör ingen ytterligare @eld-simulering. Uttrycket är stiliserat.

När dropparna tillkom räknade ett nytt test felaktigt in dem bland
markytorna. Det kontrollerar nu de delade geometriintervallen i båda
vyerna separat från djuren. Två djurbanor testades mot samtliga tre
kustprogram. HD-provet redovisar nu starttiden separat och observerar
panelen sju hela sekunder efter det första bildbeskedet. Jag granskade
även separata närbilder vid bestämda tidpunkter i animeringen. Den
ordinarie WASM-reserven klarade provet utan OffscreenCanvas före de
sista tilläggen i WebGL-vyn.

Slutprovet gav 6,140 s från start av arbetaren till första strandbild.
I panelen mättes i snitt 54,74 färdiga GPU-bilder/s över 15 intervall
efter uppstarten. Nio intervall låg runt 60. Med båda vyerna i drift
gick panelen ned till 43,2–53,1. Förstoringen rapporterade 52,0 i sista
intervallet. Medianen av intervallens GPU-medianer var 5,78 ms. Högsta
P95 var 10,58 ms. 209 språkprov utfördes under strandprovet. Kamera,
natt, paus och fortsättning fungerade. @landskap gav 60,00 och @eld
59,51 bilder/s i snitt. Siffrorna gäller GPU-arbetet och visar varken
skärmens presentation eller fysikens stegtakt. Inget belägg för stabila 60 i två vyer.

Nio unika fall passerade, inklusive tre patchkontroller. Ny import
läste 152. Användarens Main visade fortfarande 151. Privata modeller
lämnades orörda. De uppmätta, städade testkatalogerna frigjorde minst
31 621 700 byte. Källkod, tester, ändringslogg, katalog och denna
anteckning bevaras. Tillfälliga bilder och tidsprober har tagits bort.

Reproduktion i Windows med installerad Aquarius v5 från GG-katalogen

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
$env:GG_TEST_AQUARIUS_HD='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_wave_flux_and_coast_response tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_shared_buffers_and_mirror_bounds tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_breach_and_reentry tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_relief_walk_flight_and_steering
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B packaging/catalog.py verify
```

## Patch 151 · Öar och närbilder, 16 december 2026

GG väljer ett av tre kustprogram för `@strand`. Sphere144 ger den optiska
grundscenen. GG formar fem öar från dess höjdfält och havsnivå. Vandring
och brygga använder samma funktion som grafikens 384 × 384 höjdkarta.
Grafiken interpolerar mellan prover. Små höjdavvikelser är därför möjliga.
Utsmyckningen är procedurbyggd 3D i GG. Sandkornen är individuellt
skuggade detaljer vid rätt skala. De har ingen egen fysik. De senaste
16 stegen ryms i 256 byte i kameravyn. Vågornas skum och solblänk är
optiska effekter. Skuggan under växterna är en statisk projektion.
Varje vy har egna grafikbuffertar och en egen lokal kopia av geometrin.

Jag kontrollerade dag och skymning i Qt, utseendet på nära håll samt
öarna uppifrån. I Windowsprovet med träning och två vyer kontrollerades
även högerdrag under W, Space, Ctrl, R, nattljus, paus och fortsättning.
Första körningen fick en tom mätperiod innan GPU:n bekräftat första
bilden. Arbetaren levererar nu alltid klartecknet först.

Efter startintervallet gav panelen 58,19 färdiga GPU-bilder/s över 12
intervall för @strand (52,8–60,1), median 1,72 ms och högsta P95 3,13 ms.
118 språkprov utfördes under mätningen. Förstoringen rapporterade 60,0
bilder/s i sista intervallet. @landskap gav 60,00 och @eld 59,15 i snitt.
Första intervallet på öarna gav 0,6 bilder/s med uppstarten inräknad.
Samma mätdefinitioner och begränsningar som i 150 gäller. Detta mäter
varken skärmens presentation eller hur ofta fysiken stegar.

Med OffscreenCanvas avstängt visades ett meddelande och den underliggande
Aquarius-kusten. Totalt 12 godkända fall inklusive tre för laddad patch.
Ny import gav 151. Användarens Main och privata modeller lämnades orörda.
De fyra tillfälliga bildproven och de två godkända Qt-provens yttre
testkataloger frigjorde tillsammans 9 901 660 byte. Bara källändringar,
tester och denna anteckning bevaras. En tillfällig bildkontroll behövde
uppdateras när väntetiden i testkoden fick ett eget värde för öarna.

Reproduktion i Windows med installerad Aquarius v5 från GG-katalogen

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
$env:GG_TEST_AQUARIUS_HD='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_gg_field_camera_uses_original_coordinates_and_perspective tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_island_relief_walk_flight_and_steering
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_world_parallel_fire_matches_serial_pixels_and_bounded_rewind tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_show_preserves_prior_modes_and_callbacks_without_replacing_stable_button_text tests.test_floating_panel_focus.FloatingPanelFocusTests.test_installed_main_compiles_and_successful_dispatch_closures_are_preserved tests.test_floating_panel_focus.FloatingPanelFocusTests.test_lab_panels_share_the_stack_and_return_focus tests.test_floating_panel_focus.FloatingPanelFocusTests.test_native_web_bounds_follow_both_lab_panels
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B packaging/catalog.py verify
```

## Patch 150 · Lokala scener i 720p, 16 december 2026

STARTA och @landskap eller @eld använder fortfarande GG:s val från de nio
kloten. Sphere144 lämnar samma 96 optiska värden till en förenklad
terrängyta. World v5 fortsätter på rutnätet 32 × 48 × 32 med 44 ms per
fysiksteg. Temperatur och sot packas för visning i RG8. Glödpartiklarna
behåller sin precision. Överföringen per eldsteg minskade från 401 408 till
106 500 byte. Modellen och dess begränsade återspolning påverkas inte av
kvantiseringen. Mellan stegen interpoleras volymen före strålföljningen.

Varje öppen vy ritar direkt i 1280 × 720 utan kantutjämning, AO eller
efterbearbetning. Båda använder samma kamera och simulatortillstånd.
En extra vy kostar en egen rityta och grafikminne. Ingen bildkö eller
PNG-kodning per bild behövs. GPU-bilder räknas vid signalerade WebGL-staket.
GPU-tid är uppmätt rittid med EXT_disjoint_timer_query_webgl2. Varken
skärmens faktiska presentation, fysikens körtid eller total inmatningslatens
kan härledas ur den tiden. Paus visar Optics/World i 320 × 180. Färger,
belysning och detaljnivå kan ändras vid växlingen. Mekaniska snitt,
okända program och system utan fungerande GPU-väg använder den tidigare
WASM-renderingen.

Det isolerade Windowsprovet använder Qt Quick RHI, D3D11, samma Chromiumflaggor
som GG och aktiv träning på ett eget testtillstånd. Varje scen körs cirka
17 s i panelen och 14 s med förstoringen öppen. Mätvärdena gäller
inbäddade vyns avslutade GPU-ritningar i cirka en sekund långa intervall.
Första intervallet med initiering särredovisas. GPU-medianen är medianen
av intervallens medianer. P95 nedan är högsta enskilda intervallvärde
efter uppstart. Qt-bildernas pixlar verifierades separat i förstoringen.

- Landskap gav 36,7 bilder/s under första intervallet och 59,99 i snitt
  över följande 30. GPU-median 0,45 ms och högsta P95 1,93 ms.
  239 språkprov genomfördes. Sista mätvärdet i förstoringen var 60,3 bilder/s.
- Eld gav 42,6 bilder/s under första intervallet och 58,91 i snitt över
  följande 28. GPU-median 1,35 ms och högsta P95 3,14 ms. 140 språkprov
  genomfördes. Sista mätvärdet i förstoringen var 54,0 bilder/s med 7,0
  World-steg/s och 0,31× realtid. Mellanbilder och en extra bildperiod
  för ojämna steg döljer en del av variationen. Full fysiktakt återstår.

Navigering, nattljus, vind, stor och liten vy, fortsatt uppspelning i
fristående ruta när labbet doldes, paus, exakt återspolning och tidigare
WASM-väg kontrollerades. Ett tidigt kantlinjetest antog heltalsbredd vid
Windows-skalning. Det mäter nu symmetri och minst en fysisk pixel.
Den första reservkörningen valde ändå AMD D3D11 trots SwiftShader-flaggor.
Reservprovet simulerar därför avsaknad av OffscreenCanvas. Två längre
prov stannade när träningen avbröts under 17 s sammanhängande väntan i QTest. Med samma Qt-händelseloop som applikationen fortsatte träningen
under mätfönstren. Orsaken till avbrottet är inte isolerad. Ett enstaka
felmeddelande om delad Chromium-bild förekom också i tidiga prov.
Inga privata checkpoints eller laddad Main ändrades. Endast källkod,
regressionsprov och denna rapport bevaras. De två slutliga Qt-provens
yttre testkataloger frigjorde 438 102 byte tillsammans. Även de fyra
tillfälliga bildproven städades med sin testkatalog. En extra kontroll
av den första filkatalogen upptäckte att projektionens HTML-sida saknades.
Den ingår nu uttryckligen i packaging/source-base.json. 36 unika testfall
godkändes inklusive tre för laddad patch och titel. Ny import läste 150.

Reproduktion i ett nytt PowerShell-fönster från GG med installerad Aquarius v5

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
$env:GG_TEST_AQUARIUS_HD='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_show_preserves_prior_modes_and_callbacks_without_replacing_stable_button_text
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_world_parallel_fire_matches_serial_pixels_and_bounded_rewind tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_gg_field_camera_uses_original_coordinates_and_perspective tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_pinned_crystal_sparsity_and_every_distinct_lesson_with_fixed_controls
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_dashboard tests.test_floating_panel_focus
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B packaging/catalog.py verify
```

## Patch 149 · Logiklabb över hela arbetsytan, 16 december 2026

Samma WebGL-yta fyller arbetsytan bakom genomskinliga textreglage, scenchatt
och mätare. Kamerans projektion och punktval använder samma förskjutning.
Vid smal vy flyttas det befintliga chattfältet till verktygen. Under spel
behåller spelbilden och modellen var sin klickyta. FOKUS döljer överläggen.

38 unika godkända fall inklusive tre för patch och titel. Qt-provet mätte
hela bildytan, fria klick, genomskinlighet och chattens två linjer i
360 × 640, 740 × 466, 966 × 607 och 960 × 720. En ny Aquarius-bild blev
synlig efter rullning. Uppspelning och fristående fönster fungerade.
Listan med 80 rader hade 0 px förskjutning. Gästprovet nådde först sin
10-sekundersgräns för återgång till lärande med de extra testflaggorna.
Två separata körningar med ordinarie gästinställningar passerade med
oförändrad gräns. Orsaken till tidsöverskridandet är okänd.
Tre uppmätta yttre testkataloger frigjorde sammanlagt 593 522 byte.
Testfall och denna notering bevaras för reproduktion. Ingen sparad
användarmodell användes. Ny process läste 149 från disk. Ordinarie Main
startades inte om och dess visning efter omstart återstår att bekräfta.

Reproduktion i ett nytt PowerShell-fönster från projektroten med installerad Aquarius v5

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$eng='qml/components/engine'
node --check $eng/RelationCloud.js
node --check $eng/RelationCloudContextWorkbench.js
& $py -X utf8 -B -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint
$env:GG_TEST_AQUARIUS='1'
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
 & $py -X utf8 -B -m unittest -v tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_flat_dashboard_tabs_real_telemetry_and_theme tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_actual_cloud_render_edit_readback_and_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_one_computer_keeps_running_across_inspectors_and_drains_common_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_missing_webgl_explains_failure_and_preserves_benchmark_navigation tests.test_game_engine_cloud_dashboard tests.test_floating_panel_focus
$env:QT_QPA_PLATFORM='offscreen'
& $py -X utf8 -B -m unittest -v tests.test_settings_theme.SettingsThemeTests.test_actual_text_focus_and_selection_colors_across_both_saved_palettes
& $py -X utf8 -B -m unittest tests.test_app_patch; if($LASTEXITCODE -eq 0){& $py -X utf8 -B -c "from backend.app_patch import LOADED_PATCH; assert LOADED_PATCH.number == 149; print('Diskpatch',LOADED_PATCH.number)"}
```

## Patch 148 · Gemensam scenchatt, rörelse och ljus, 16 december 2026

STARTA förbereder lokala Aquarius v5 i samma arbetsyta som GG:s nio klot.
En redan vald textkälla lämnas kvar. GG rangordnar tre landskapsbeskrivningar
eller vindprofiler med klotens textminne och tillgängliga språkvikter.
World simulerar elden. Plato Optics ritar landskapet och läser GG:s
WorldAtmosphere för fyra ljuslägen. Bilden och den fristående rutan delar
kamera och simulering. Träning på Aquarius-material kräver fortsatt eget val.
Samordningen innebär ingen sammanslagning av alla vikter eller hela spelmotorn.

Fältkameran följer den grova terrängytan och vattennivån. Den saknar kollision
med enskilda objekt. Den validerar v5-kamerans layout vid varje bild och
använder banrotation vid okänd layout. Elden har en egen bana runt härden.
World behåller upp till sju bakåtsteg i arbetsminnet. Bara de tre fälten för
bildritningen överförs parallellt efter kontroll mot originalbilden. Den extra
WASM-arenan på 4 521 984 byte frigörs vid paus. Bildstorleken anpassas
från 320 × 180 till som lägst 128 × 72 och återställs vid paus.

I separat Qt-prov gav den tidiga seriella vägen cirka 8–11 bilder/s.
Att låta bildritningen överlappa varje enskilt fysiksteg gav 19,1–21,9
bilder/s i ett längre prov och 20,8–23,1 i det sista, där tio mätfönster
visade 0,91–1,02× simuleringstid. Under samtidig träning visade enskilda
fönster 15,5 respektive 18,9 eldbilder/s och 27,1 respektive 28,8
landskapsbilder/s. Hastigheten varierar. Värdena gäller leverans till
bildytan i testmiljön. De bevisar varken skärmens frekvens eller 60 Hz.

24 unika godkända fall inklusive tre för patchmarkör och titel. En tidig
teststart läste resultatvariabeln för tidigt. En utfälld panel flyttade
mätvärdena 870 px. Båda felen rättades och slutprovet visade 80 stabila
rader med 0 px drift. Kontrollerna jämförde 24 bilder i fem upplösningar
och flera vinklar exakt mot den seriella motorn och provade återspolning,
gång, kamerans återställning, ljusbyte, kön under scenbygge, vindbyte,
flikbyte samt huvudpaus och återupptagning under pågående träning.
Sex JS-moduler klarade syntaxkontrollen. Separat QJSEngine-prov verifierade
de fyra ljuslägena och de delade kamerahastigheterna.

Ytterligare två breda kontroller stannade vid saknade spelresurser.
test_game_engine_atmosphere.py saknade vattenfallskatalogen på rad 64.
test_game_engine_qml_camera.py passerade musstyrningen men fick en tom
figurkälla på rad 131. Lokala authored/world/landscape och
authored/characters saknades. Inga ersättningsresurser skapades.
De sista yttre Qt-testkatalogerna för scenen och mätlistan städades
och frigjorde 202 811 respektive 83 022 byte. Endast testfallen och denna
notering behålls som provunderlag. Ingen användarmodell ändrades av proven.
Huvudprogrammet observerades på 147. En separat import gav 148.

Reproduktion med installerad Aquarius v5 från projektroten

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1';$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout
$env:GG_TEST_AQUARIUS='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_world_parallel_fire_matches_serial_pixels_and_bounded_rewind tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_gg_field_camera_uses_original_coordinates_and_perspective tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_pinned_crystal_sparsity_and_every_distinct_lesson_with_fixed_controls tests.test_floating_panel_focus tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_missing_webgl_explains_failure_and_preserves_benchmark_navigation tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_actual_cloud_render_edit_readback_and_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B -c "from backend.app_patch import LOADED_PATCH
assert LOADED_PATCH.number == 148
print('Diskpatch',LOADED_PATCH.number)"
```

## Patch 147 · Flytande modell och Aquarius-bild, 16 december 2026

Logiklabb flyttar den redan laddade WebEngine-vyn till samma lager i GG
som Wallet. Bildrutan visar den senaste lokala 320 × 180-bilden med
bevarade proportioner. Nya bilder överförs bara när rutan är öppen.
Ingen bildfil, extra modell eller extra träningskörning skapas.

Qt-provet öppnade båda rutorna, ändrade läge och storlek och jämförde
bilden med källan vid varje steg framåt och bakåt i World. Det verifierade
minst två ytterligare träningspass med labbet dolt, samma webbläsarinstans
efter dockning och exakt återläsning efter paus. Windows-webbytans placering
kontrollerades med den verkliga arbetsytan och ett kontrollerat webbinnehåll.
Den installerade webbläsarens bild på användarens skärm och den körande
Main-processen ingick inte. Det sista kombinerade bild- och modellprovet
frigjorde 194 611 byte i sin yttre testkatalog. Inga provbilder eller
råmodeller behölls. Endast testfallen och denna sammanfattning behövs.

35 unika kontroller gick igenom inklusive tre patchkontroller. Under arbetet
rättades en QML-namnkrock, avbrutna drag, en bindningsslinga vid stängning
och ett prov som väntade på ett returvärde från click(). En separat generell
källkontroll för dimning faller på OsintSurface.qml. Samma regel träffar
även ResearchExperimentSurface.qml och ResearchProsePane.qml. Dessa tre
dialoger är oförändrade. De nya rutorna är icke-modala.

Kör från GG Desktop 147 med Aquarius-installationen från 146. Sista kommandot
nedan reproducerar den separata avvikelsen.

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
& $py -X utf8 -B -m unittest tests.test_floating_panel_focus tests.test_popup_backdrop.PopupBackdropQtTests tests.test_game_engine_workspace tests.test_web_workspace_retention.WebWorkspaceRetentionTests.test_native_web_layout_keeps_the_same_pane_beside_a_floating_lab
& $py -X utf8 -B -m unittest tests.test_floating_panel_focus tests.test_window_chrome tests.test_web_workspace_retention.WebWorkspaceRetentionTests.test_native_web_layout_keeps_the_same_pane_beside_a_floating_lab
$env:GG_TEST_AQUARIUS='1';$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'; & $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_missing_webgl_explains_failure_and_preserves_benchmark_navigation tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_actual_cloud_render_edit_readback_and_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_flat_dashboard_tabs_real_telemetry_and_theme
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B -m unittest tests.test_popup_backdrop.PopupBackdropSourceTests.test_every_explicit_modal_disables_desktop_dimming
```

## Patch 146 · Aquarius och GG i Logiklabb, 16 december 2026

Målet var att göra hela [aquariuslab/computer](https://github.com/aquariuslab/computer)
tillgängligt lokalt och kombinera dess beräkningar med GG:s nio klot.
Källversionen är låst i `config/dependencies.json`. Git kontrollerade
objekten och byggsteget jämförde alla 1 298 arbetsfiler med trädet.
Den grunda utcheckningen innehåller hela denna version. Den behålls för
lokal läsning och ombyggnad. 191 504 510 byte inklusive Git och 9 000 735
byte för den härledda kördelen. Licenser följer originalen. 1 223 UTF-8-filer
(27 272 505 byte) kunde läsas genom GG:s register med kontroll av varje fil.
Övriga 75 filer finns i källträdet och förteckningen. Filnamn från
webbvyn öppnas aldrig som lokala sökvägar.

**Modell → Textminne → LADDA AQUARIUS · PLATO** läser kristallversion 5
vid behov. Identitetskontrollen gick igenom. 253 av 256 individuella
kopplingar klarade originalets kontroll. De tre avvikande ingår inte i
GG:s övningar. Orsaken är okänd. Operatorgrafen har 419 poster. Uppgiften
om 365 exekveringsverifierade operatorer kommer från originalet.
419 beskrivningar, 253 kopplingar och elva komponentbeskrivningar ger
683 rader och 676 unika träningstexter. Alla 676 kunde var för sig ge
ett extra exempel i första varvet på provpanelen. Kryssrutan roterar
ett teckenmål per vanligt pass med plats. Faktorsvep hålls fasta.
Alla ordinarie valideringsgrindar kvarstår. Varaktig kvalitetsvinst är
omätt. Lägg till en enskild övning för beständig repetition. En vald
källfil används som textminne tillsammans med operatörerna.

Aquarius väljer operatorer och genererar sitt svar. GG väger in sina
nio kontextblock och, när de finns, de laddade språkvikterna för att
välja en övning bland kandidaterna via de första fyra namnbyten.
Detta är en enkel rangordning. I provet gav en sorteringsfråga fel
operatörer. Kontrollen av namn mot sökord markerade missen och spärrade
övningsförslaget. Genererad kod visas som text. Ingen kompilering eller
korrekthetsgaranti. Kontrollen kan fortfarande missa felmatchningar.

I isolerad Qt med den ordinarie CPU-motorn gav ett prov 962 ms för
inläsning och 137,5 ms för en 320 × 180-bild av ängen inklusive
fråga och val av övning. Elva anrop till WASM-lagarna. Lins och
vätskeuppslag provades också. World gav en annan bild efter sex steg
och identiska bilddata efter återgång med dess ändliga XOR-historik.
Testet verifierade ett blandat lärpass, frigöring, bevarad övning och
exakt återläsning. 515 lyckade svar från den lokala CPU-motorn.
Medianen 43,3 ms och maximum 859,6 ms gäller de 155 visade passen i
hela provet, där även ett separat dokument på 4 000 000 byte byggdes.
Inget belägg för 60 Hz, funktionell likhet med samtliga verktyg eller
150 biljoner oberoende tränade vikter.

Gles radlagring upp till 131 072 nycklar i stället för 65 536 gav
7 158 128 mot 52 648 676 byte för samma 188 564 byte text inklusive
koordinater och index. I Node jämfördes de båda gränserna i RAM vid
var 217:e byte från position 1 i nio block med identitetsramar. Samtliga
7 821 svar och hela projektionen var identiska. 5,88 MiB WASM tillkom vid
start och WASM uppgick till 22,19 MiB efter World i det sista Qt-provet.
JS-objekt, moduldata och tillfälliga kopior tillkommer. Ursprungskoden
ändrades inte. Ingen användarmodell eller Main-process ändrades i proven.

### Reproduktion från GG Desktop 146

Kör från projektroten i PowerShell med den befintliga installationen.
Vid nyinstallation finns instruktionerna i README. Kört med Node 24.
De externa komponentproven använder originalets lokala demonstrationer.

```powershell
node packaging/build_aquarius.mjs
node .runtime/aquarius-computer/components/verify.mjs
$py = '.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_sparse_and_direct_sphere_readout_match_matrix_products_after_rotation tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_pinned_crystal_sparsity_and_every_distinct_lesson_with_fixed_controls
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_store.RelationCloudStoreTests.test_aquarius_only_reads_pinned_numeric_entries_and_never_touches_user_storage tests.test_game_engine_cloud_store.RelationCloudStoreTests.test_missing_read_requests_and_invalid_save_do_not_create_store tests.test_application_bundle.BundleTests.test_private_data_and_game_content_are_outside_source
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL='1'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_context_live_readout
& $py -X utf8 -B -m unittest tests.test_app_patch
```

33 unika GG-kontroller godkända över de berörda grupperna inklusive
tre metadatafall. Ett namn i testfixturen kolliderade vid första
körningen och rättades. De elva externa demonstrationerna gick igenom
med `runAllComponentDemos()`, samma ingång som originalets verifierare.
Separata verktyg, installerare, nätverkstjänster och samtliga
plattformsspecifika motorer täcks inte av dessa prov. En färsk import
visade 146. Omstart av användarens app återstår. De sex mätta Qt-proven
frigjorde sammanlagt 643 952 byte i ägda temporärkataloger. Inga
rådumpar eller separata modellkopior sparades.

## Patch 145 · Kortare modellvy i Logiklabb, 14 december 2026

I **Modell** syns sex av 80 mätvärden direkt. De övriga 74 har åtta
öppningsbara avsnitt. Träning, spel, modellprov och textminne kommer före
detaljerna. Molndata, arkiv och vald punkt använder de befintliga reglagen
med samma skrivspärrar under drift. Andra beräkningsuppgifter behåller
sin dataflik. **Avancerat → AI** visar program och extern referens.

27 unika kontroller godkända, varav nio i isolerad Qt. Första
synlighetstestet räknade även rader innanför stängda avsnitt med
getClientRects. Med checkVisibility visades sex. Med alla mätgrupper
öppna prövades samma 80 rader, långa värden och rullningsläge under
verklig träning. Byte av vy bevarade inmatningsfältet. Avbruten läsning
av en testfil behöll laddat textminne. Även start, paus, spel, lagring och
återläsning prövades. Separata förhandsvisningar vid 256 och 330 pixlars
bredd använde exempelvärden. Ingen omstart av Main eller mätning av
ny träningshastighet. Ingen fullständig 70B-fil användes.

### Reproduktion från GG Desktop 145

Urvalet nedan samlar körningarna utan att räkna omprov flera gånger.

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_computer_view tests.test_app_patch
$wb = 'tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests'
& $py -X utf8 -B -m unittest "$wb.test_four_real_improvements_schedule_one_matched_growth_iteration_with_fixed_holdouts" "$wb.test_rejected_growth_has_cooldown_and_does_not_duplicate_the_normal_learner" "$wb.test_inspector_coalesces_paints_but_keeps_all_progress_and_selected_geometry_rate"
$ui = 'tests.test_game_engine_cloud_ui.RelationCloudUiTests'
& $py -X utf8 -B -m unittest "$ui.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work"
& $py -X utf8 -B -m unittest "$ui.test_geometric_context_live_readout"
& $py -X utf8 -B -m unittest "$ui.test_same_geometric_model_program_native_checkpoint_and_reload"
& $py -X utf8 -B -m unittest "$ui.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint"
& $py -X utf8 -B -m unittest "$ui.test_flat_dashboard_tabs_real_telemetry_and_theme"
& $py -X utf8 -B -m unittest "$ui.test_one_computer_keeps_running_across_inspectors_and_drains_common_pause"
& $py -X utf8 -B -m unittest "$ui.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume"
& $py -X utf8 -B -m unittest "$ui.test_xyz_volume_preserves_legacy_learning_and_moves_one_real_memory_point"
& $py -X utf8 -B -m unittest "$ui.test_zero_budget_common_pause_structured_learning_and_real_checkpoint_reload"
```

Ägda testkataloger städades. Minst 485 678 byte redovisades i fyra
delresultat. Exakt totalsumma saknas. Bara källor, regressionstester
och denna korta notering bevaras för reproduktion.

## Patch 144 · Textminne i Logiklabb, 14 december 2026

Öppna **Modell → Textminne · nio klot**. Välj modellens träningstext
eller en lokal UTF-8-fil. Prova **Fortsätt texten**, **Mät hela matrisen**,
**Läs hela texten** och **Jämför på kontrolltext**. Textminnet byggs vid
valet och finns i RAM. Välj om texten efter en ändring. Ett svar använder
en kopia av språkvikterna vid frågetillfället. Inga nya faktorer sparas i
modellfilen. Stäng vyn eller frigör textminnet för att släppa dess arrayer.

### Vad som faktiskt kördes

I en separat Qt-instans med vanlig Start, kompilerad lokal motor och
339 godkända motorsvar mätte vi följande. Testet skapade ett eget
användartillstånd och skickade en File genom filväljarens ändringshändelse.
Det provade inte Windows dialogruta eller användarens pågående process.

| Prov | Resultat | Avgränsning |
| --- | --- | --- |
| 4 221 byte från modellens träningsurval | 40 717 faktorplatser med data. 0,18 MiB koordinater och 0,14 MiB index och text | Första versionens utspridda sidor tog 6,57 MiB enbart för koordinaterna. |
| Fortsättning, 32 läsningar | 55,2 ms totalt, 1,72 ms per steg i snitt | Separata körningar med samma slags ny modell gav även 2,37 och 2,55 ms per steg. |
| Kontroll av nästa byte vid 32 fasta positioner | AI 1 rätt, AI med textminne 8 rätt | Ny AI vid steg 0. Litet urval ur valideringstexten. Egen fil kan överlappa kontrollen. Generell förbättring återstår att visa. |
| 4 000 000 varierade ASCII-byte | 9,462 s bygge, 200 468 152 byte kvar i koordinater, index och källtext | 191,18 MiB. Processens topp, arbetskopior och JS tillkommer. Testet använde reproducerbara tecken från en slumptalsgenerator. |
| Multiplikation med ettor | 1,227 s. 12 544 958 127 071 nollskilda värden och 2 770 248 rader med utslag | Stödmaskerna för de två positiva faktorerna ger ett exakt antal utan att skriva ut matrisen. |
| Hel läsning | 1,789 s för en fråga | Första blockets sista fråga ser samtliga byte och inledningen. Andra frågor och senare block arbetar i ordinarie fönster. |
| Vanlig träning under provet | 92 observerade uppdateringar av passtiden. Median 67,5 ms, högsta 872,4 ms | Panelen kan utelämna pass. Hela träningspass når ännu inte 5–15 ms. |

De nio blocken med rang två använder befintlig sidkodning och aktuell
geometrisk orientering. Rader och kolumner väljs med hashade suffix.
Kollisioner kan förekomma. Två räknare per nyckel representerar observationer
före respektive efter en tidsgräns. Vid mättnad halveras räknarna uppåt.
Små uppsättningar packas med ett sorterat adressindex. Större texter
byggs i tre parallella grupper. Koordinatsidorna överförs en gång och alla
nio uppslag för nästa byte sker sedan i samma bakgrundsarbetare.
150 biljoner härledda matrisvärden delar 147 miljoner möjliga faktorplatser.
Detta ger varken 150 biljoner oberoende tränade vikter eller bevis på
språkförståelse över fyra miljoner token.

Den valfria referensen läser två positioner med
[Llama 3.1 70B:s dimensioner](https://huggingface.co/NousResearch/Meta-Llama-3.1-70B-Instruct/blob/main/config.json),
[Transformers rotationsordning](https://github.com/huggingface/transformers/blob/main/src/transformers/models/llama/modeling_llama.py)
och [safetensors](https://github.com/safetensors/safetensors).
Alla BF16-delar krävs. En körning läser 139 006 099 456 nyttobyte i
delar på högst 4 MiB. Testet kontrollerade små kända vikter och avvisade
ofullständiga filer. Förtränade 70B-vikter saknades. Denna separata
referens ändrar inga GG-vikter.

### Reproduktion från GG Desktop 144

Kör i PowerShell från projektroten med installerade verktyg.

```powershell
$py = '.\.venv-windows\Scripts\python.exe'
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_causal_register_integration
$ui = 'tests.test_game_engine_cloud_ui.RelationCloudUiTests'
& $py -X utf8 -B -m unittest "$ui.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work" "$ui.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume"
$env:GG_GEOMETRIC_FRAME_NATIVE_CAUSAL = '1'
& $py -X utf8 -B -m unittest "$ui.test_geometric_context_live_readout" "$ui.test_flat_dashboard_tabs_real_telemetry_and_theme"
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B packaging/catalog.py verify
```

130 unika godkända fall sammanlagt i berörda grupper efter riktade
omkörningar. Referensläsarens syntaxfel rättades. Stoppknappen fick en
stabil plats när rader ändras under bygge. Två registerprov fick börja
med färdig anslutning eftersom de först fångade migreringens sparning.
Det äldre sjusektionsprovet väntade på grundnätets koordinatändringar
under språkmodellens EMBED. Just det provet väljer nu uttryckligen
grundnätets befintliga startalternativ i en temporär testkopia av
startskriptet. Vanlig Start med språkmodell kördes separat utan den
ändringen, med paus, exakt återläsning av modell och övningar samt
fortsatt verifierat AI-arbete. Sista textminnesprovet frigjorde 202 492
byte temporärdata. Enbart källkod, kontroller och denna sammanfattning
behålls. En separat färsk import läste 144. Main startades inte om.

## Nine spheres and two independent decoder checks, 14 December 2026

These are separate experiments using the [GG Desktop 143](https://github.com/GoldGoblins/GG)
source tree. No production code, runtime limits, user checkpoints or installed
models changed. Runs used Windows, Node 24.20.0, an AMD Ryzen 7 7735HS and
the project's Python with NumPy 2.5.4. Use a fresh release checkout with the
companion scripts under tests. Run each command separately from the root.
The 150T test needs several GiB of free RAM. The optional 70B script writes
8,819,048,448 temporary bytes and requires another 10 GiB of free space.

```text
node --max-old-space-size=512 tests/verify_geometric_150t.mjs
node --max-old-space-size=512 tests/verify_geometric_independence.mjs
node --max-old-space-size=512 tests/verify_geometric_long_context.mjs
.\.venv-windows\Scripts\python.exe -X utf8 -B tests/probe_geometric_70b.py
```

### One matrix with 150,000,000,000,000 coupled entries

The nine simultaneous Node workers each own a different sphere and one
rank-two block. Three row groups of 4,000,000 outputs each share the input
split into 4,166,667, 4,166,667 and 4,166,666 elements. Each block computes
L(Rᵀx), and the main thread sums the three contributions to each output.
The full matrix has rank at most 18. The 147,000,000 signed 16-bit factor
slots use 294,000,000 payload bytes. All 71,784 allocated pages together used
294,027,264 bytes. The entire process including snapshots peaked at
2,222,992 KiB. No dense matrix was generated.

The synthetic target per output sums 16 input signs, scales by 2³¹ and
adds one half in numerator units to avoid zero residuals. Mean squared
errors are computed after division of residuals by 2³⁰. One signSGD step
using one training vector changed every factor by one. Training MSE fell
from 1206.728828 to 472.581110. MSE for one separately seeded held-out
vector went from 563.104406 to 562.802394. This single paired observation
does not establish generalization. For each block the count of unchanged
entries follows by taking dot products with the two update directions.
If ΔLᵢ=sᵢu and ΔRⱼ=tⱼv with sᵢ,tⱼ in {-1,1}, then
sᵢtⱼ ΔWᵢⱼ=sᵢ(Lᵢ·v)+tⱼ(Rⱼ·u)+u·v. Histogram matching gives 12,206,839,638
cancellations and 149,987,793,160,362 changed entries. This counts derived
effects algebraically. It does not claim that many independent gradients.

All 36 million post-update block numerators matched GG's exact multiplyAsync
with a new pose. Verification limited the extra snapshot calls to two
at a time. One measured forward scan including factor checks took 972 ms.
Updating, checking and evaluating again took 2,428 ms. The full run took
45,165 ms. The first held-out check failed because its oracle reused the
changed input for the old update. Fixing the oracle to regenerate training
signs and rerunning the whole test gave PASS. The separate independence
test changed one entry of a rank-two 3 × 3 minor and obtained determinant
one, reproduced exactly at rank three. A rank-two block cannot encode
that edit. Supporting all independent 16-bit assignments would require
32 TiB for 2⁴⁴ entries or 300 TB for 150 trillion.

### Four million byte positions in one final query

A research evaluator for one dense block makes three exact-order passes
over geometric byte pages and projects unrotated K and V by byte. Ten
short oracle cases matched all 2,580 logits against C.forward. A controlled
marker classifier used 4,572 parameters, designed features and 16 output
coefficients trained on 64 short examples. Four special bytes were each
tested at index 0, 2,000,000 and 3,999,998 on the same lowercase background
ending in a question mark. The correct digit ranked first in 12/12 trials.
Without the marker all scores tied. The minimum winning margin was only
4.12 × 10⁻⁷. In a separate ordinary one-step-trained block, changing only
the first byte changed the final logits by up to 1.14 × 10⁻⁶.
Input pages occupied 4,001,792 bytes and peak Node RSS was 122,996 KiB.
The 15 long queries took 58.52 s together. This does not establish a
19 MB process, multiblock language comprehension or 4M on a 70B decoder.

### Binary forward pass at 70B scale

The experiment uses the [published 70B configuration](https://huggingface.co/NousResearch/Meta-Llama-3.1-70B-Instruct/blob/main/config.json)
and [rotary scaling convention](https://github.com/meta-llama/llama-models/blob/main/models/llama3/model.py).
The test decoder has binary signs initialized as random packed geometric
cells and 1,318,912 float norm parameters. Its shape contains 70,553,706,496
parameters. No pretrained tensors were used. At two positions, 80 blocks
and 128,256 vocabulary entries, all 256,512 scores were finite. The test read
8,687,722,496 bytes, including all projections and only the requested input
embedding pages. It compared 9,088 row results with direct signed products.
The decoder took 106.94 s and reached 193,440 KiB Node peak RSS excluding
the separate Python launcher and OS file cache. At the same precision,
two positions of grouped-query K,V used 2,621,440 bytes versus 10,354,688
for 79 stored normalized inputs. Shared inputs cost 3.95 times more here.
The first fixture incorrectly shared page buffers and failed admission.
Separate 4 KiB buffers passed. Each attempt used an owned temporary bank
with a 9 GiB cap and cleanup. The successful run verified removal of
8,819,048,448 bytes. No weights, raw results or scratch files were kept.
The scripts and short report are the reproducible record.

## Reproducible checks of the Hyperspace report, 14 December 2026

The [first page of the original report](https://x.com/GoldGoblinsHB/status/2132121886415008134/photo/1)
specifies the shape, rank and scalar size. These checks use the Desktop 143
engine, with no change to the running app. The factor, page, causal decoder
and register modules match the published GG and GG-W patches line for line.
Run from the GG root with Node 24.20.0.

```text
node --max-old-space-size=512 tests/verify_geometric_factor_storage.mjs
node --max-old-space-size=512 tests/verify_geometric_kv.mjs
```

### Factor payload and geometric readout

For W = L Rᵀ with m = n = 4,194,304 and rank r = 2, the signed 16-bit
payload is 2r(m+n) = 33,554,432 bytes. W has 2⁴⁴ derived entries.
At fixed mn the square minimizes m+n. A hypothetical 2²¹ by 2²³ matrix
would cost 40 MiB at rank two and exceeds this implementation's side limit.
The low rank explains the saving. A nonzero 2 by 2 minor with determinant
5 before scaling rules out rank one in the test fixture.

The new deterministic fixture filled all 8,192 distinct 4 KiB page buffers
in one sphere through the engine's bulk writer. The earlier corner test
filled two pages. All 16,777,216 nonzero factors matched. In a separate
literal projection of all 8,388,608 local cells to Float32 world positions,
the matching inverse rotation recovered every cell. The old frame missed
8,388,604 cells. Normal engine reads can use the certified packed shortcut.
A full L(Rᵀx) visited every factor and matched all 4,194,304 exact integer
numerators computed from source pairs. One run took 9.163 s for multiplication
and reached 432,880 KiB process peak RSS including temporary copies. This
does not enumerate 2⁴⁴ products or store that many independent weights.

### Context memory in a separate incremental decoder experiment

We initialized fixed-seed test weights, applied one training step and held
weights constant for a prefix of distinct byte IDs. The reference was the
unmodified causal forward pass. The incremental implementations kept full
K and V, two latent vectors, or a shared normalized input per position in
the geometric page store. The shared version rebuilt block one from token
IDs and projected inputs from the other three blocks again on demand.
RoPE used each source position. All variants matched every reference logit.

| Width 16, 4 blocks, FFN 190 | Positions | Full K,V | Two latents | Shared input | Logits checked | Wrong key position mismatches |
|---|---:|---:|---:|---:|---:|---:|
| Rank 16, 52,016 parameters | 32 | 32 KiB | 32 KiB | 12 KiB | 8,256 | 7,998 |
| Rank 16, 52,016 parameters | 256 | 256 KiB | 256 KiB | 96 KiB | 66,048 | 65,790 |
| Rank 2, 10,240 parameters | 256 | 256 KiB | 32 KiB | 96 KiB | 66,048 | 65,790 |

Each row compares a model only with itself. Byte counts cover persistent
Float64 cache cells. All methods also use the same 64 or 512 bytes of IDs.
Weights, allocator overhead, temporary arrays and oracle logits are excluded.
The shared method exchanges compute for space. The result does not measure
quality, a speedup, a four-million-token context or a 70B model. Production
generation still recomputes the window. No user checkpoint was loaded.

Both standalone experiments passed. Temporary scratch directories were
removed with zero file bytes remaining at the final budget checks. No
raw arrays were saved. All 28 related regression tests passed with
the following command from the Windows source root.

```text
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_factorized_geometry tests.test_game_engine_cloud_tensor_codec tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_factorized_projection_loss_matches_independent_dense_expansion_and_both_factor_gradients tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_full_rank_identity_factorization_preserves_learned_logits_and_owned_conversion tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_selected_output_is_the_exact_full_forward_slice_for_dense_and_factor_projections
```

## Patch 143 — 102 egna ChatGPT-svar tillsammans med Qwen4, 2026-12-13

### Träning och avgränsning

I Logiklabb under Modell är båda svarskällorna förvalda vid laddning.
De kan ändras oberoende inför nästa pass. ChatGPT skrev 17 korta övningar
vardera för språk, aritmetik, logik, geometri, vetenskap och tillstånd.
Till exempel får eleven frågan `@l:plural:katt=` och tränas på att skriva
`katter`. Vid minst 29 byte kontext tas ett svar per område med i varje
vanligt pass. I fulla grupper ersätter det ett ordinarie exempel per
område. Minst ett ordinarie exempel per område finns kvar och högst 32
rader används. Kodade rättningar har företräde. Elevens filformat,
svarsgenerering och krav för att spara är oförändrade. Inga lärarvikter,
privata samtal eller nätanrop behövs.

### Jämförelse i minnet

Varje jämförelse utgick från en stabil läsning av samma lokala elev för
båda försöksgrenarna. Den körande appen kunde spara mellan jämförelser.
Vi mätte 52 016 språkparametrar. De tidigare kontrollerna omfattade 24
breda frågor med 12 ankare, 6 procedurfrågor och 64 rader i grundnätet.
Godkända ändringar packades och lästes tillbaka i RAM. 24 separata
frågor, fyra per område, användes bara för mätning efter träning. Rätt
kräver att alla svarsbyte förutsägs korrekt med rätt föregående byte givet.
Provserien är återanvänd och mäter varken fri chatt eller generell förmåga.

Vid språksteg 758 fick varje gren 153 vanliga enstegsförsök i nio
inlärningstakter. Alla 102 nya övningar förekom. Båda grenarna sänkte
träningsfelet i 97 försök. Inget försök klarade alla kontroller. Tid
8,66 s. Med sex fasta nya övningar per helt faktorvarv godkändes 1 av
1 344 i båda grenarna. Förlusten på de 24 frågorna sjönk från 4,959849
till 4,958810 med båda och 4,957058 med enbart Qwen4. Båda gav 0 rätt.
Tid 60,12 s.

Vid steg 759 provades därför en tätare rotation med enbart träningsmått
och gamla kontroller. Av 1 344 försök per gren godkändes 1 vid rotation
och 0 med fast urval. Tre ändrade koefficienter påverkade 498 matrisvärden.
Träningsförlusten på de 102 svaren sjönk från 4,883550 till 4,883548.
Tid 57,92 s. Den lilla skillnaden räcker inte för att avgöra vilken
metod som lär sig bäst. I en direkt jämförelse vid samma steg gav sex
roterande svar 2,957675 i brett kontrollfel mot 2,955708 med Qwen4 ensam.
På de 24 frågorna blev det 4,959833 mot 4,957054. Båda fick 0 rätt.
Tid 59,92 s. Dessa sex svar ersatte sex ordinarie frågor. Det tidigare
urvalet kan beskrivas som ett svar per område med index `(i+cycle)%17`
vid försök i, eller `cycle%17` i den fasta varianten. Varianterna är
historiska mätningar. Förproven behöll inga råkopior.

### Levererat urval

Vi provade därför att behålla hela det ordinarie urvalet i de riktade
proven. En ledig plats får ett ChatGPT-svar. Med 12 ordinarie frågor,
6 procedurfrågor, en användarrad och 12 Qwen4-svar blir det högst 32.
De sex områdena turas om och alla 102 svar får plats på 102 riktade
prov inom ett varv utan användarkonflikter. På samma elev vid steg 759
gav detta i förprovet 2,955609 mot 2,955708 på den breda kontrollen,
4,178628 mot 4,178080 på procedurfrågorna och 4,883065 mot 4,883078
på de 102 övningarna. Tid 57,85 s. Inga av de 24 separata svaren
användes vid beräkningen i detta förprov. Skillnaderna är små och
varierar mellan mått.

### Slutprov med koden till patch 143

Vid steg 760 gjorde varje gren tre varv med 448 faktorpar per varv.
Båda godkände ett försök av 1 344, ändrade 27 koefficienter och påverkade
250 matrisvärden. Tid 58,60 s. Den packade eleven gick från 275 026
till 275 028 byte i den gemensamma grenen, exklusive app och gäst.

| Förlust | Före | Qwen4 | Qwen4 och ChatGPT |
| --- | ---: | ---: | ---: |
| Bred kontroll | 2,955095 | 2,953087 | 2,952760 |
| Procedurfrågor | 4,178757 | 4,176678 | 4,177385 |
| Qwen4 träning | 5,005947 | 5,001189 | 5,001562 |
| ChatGPT träning | 4,880408 | 4,879885 | 4,879933 |
| 24 separata frågor | 4,960353 | 4,957426 | 4,957353 |

Alla tre fick 1 av 12 rätt på Qwen4 och 1 av 102 på ChatGPT. Ingen
fick något av de 24 separata svaren helt rätt. Vid steg 761 gav de
153 vanliga enstegsförsöken per gren 97 respektive 96 träningsvinster
med respektive utan ChatGPT. Inga godkändes. Tid 9,35 s. Detta visar
att svaren kan delta i verkliga viktändringar. Någon ökad träffsäkerhet
har inte visats. Försöken isolerar en typ av pass åt gången och
återskapar inte hela den pågående sökhistoriken.

### Reproduktion från projektroten

```powershell
$py='.\.venv-windows\Scripts\python.exe'
& $py -X utf8 -B -c "from tests.test_game_engine_cloud_causal_native import probe_native_factor_sweep as run; print(run(qwen4=True,chatgpt=True)); print(run(qwen4=True,chatgpt=True,ordinary=True))"
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_omni `
    tests.test_game_engine_cloud_causal_knowledge `
    tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_show_preserves_prior_modes_and_callbacks_without_replacing_stable_button_text `
    tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_real_causal_embedding_candidate_is_saved_only_when_the_primary_guard_accepts_it `
    tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_qwen4_switch_changes_the_next_real_training_batch_even_with_prefetch `
    tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_pipeline_reuses_only_an_unchanged_head_score_prefetches_next_rows_and_invalidates_on_material_change `
    tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_factor_sweep_continues_if_no_larger_projection_fits `
    tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work
& $py -X utf8 -B -m unittest tests.test_app_patch
& $py -X utf8 -B packaging/catalog.py write
& $py -X utf8 -B packaging/catalog.py verify
```

46 berörda funktionsfall godkändes. Vid ändringarna kördes 22 respektive
23 relevanta fall om med godkänt resultat. Tre separata patchfall
godkändes, totalt 49 unika. En färsk import visade 143. Qt-provet
körde nio AI-pass och ett grundpass med stabil rullning och fungerande paus.
De två Qt-körningarna rapporterade vardera 83 022 byte frigjorda i
yttre testkatalogen. Jämförelserna rapporterade 0 byte kvar före
städning och borttagna testkataloger. Endast källkod, tester och
denna sammanfattning behövs för omprov med den då aktuella eleven.
Ingen provvikt installerades och Main startades inte om.
Filkatalogen uppdateras efter denna notering.

## Patch 142 — fortsatt svarsdestillation från Qwen4-35B-A3B, 2026-12-13

### Vad eleven fick

Målet är ny kunskap i den befintliga geometriska modellen med en liten
elevfil. Vi använde de 12 jämna träningsfrågorna från den tidigare
[Qwen4-körningen](https://huggingface.co/spaces/akhaliq/Qwen4-35B-A3B-Studio).
Tjänsten uppgav Qwen4-35B-A3B-FP8. Alla svar är ett tecken långa. Ingen
ny fjärrkörning gjordes. Underlaget räcker bara för ett begränsat prov
av hur eleven lär sig av svar. Varken lärarens vikter eller dess
sannolikhetsfördelningar finns i eleven.

I Logiklabb är **Träna på 12 Qwen4-svar** förvalt vid laddning. Att
avmarkera rutan gäller från nästa pass, även med förhämtning. Vid minst
18 bytes kontext roterar ett svar per vanligt AI-pass. I riktade faktorprov
jämförs paren under ett varv med samma urval av 12 ordinarie frågor,
6 procedurfrågor och upp till 12 lärarsvar. Användarens tur för
återövning finns kvar. En egen kodad fråga har företräde. Den lokala
träningslistan kontrolleras byte för byte mot TRAIN i
`knowledge/datasets/geometric-teacher-seed.json`. Inga kontrollfrågor
läggs in i körkoden. Läsning av svar vid inferens saknas. Vanliga
kunskapskontroller avgör vilka nya träningsförsök som sparas.

Två fel upptäcktes och rättades. Ett kolon bland inmatningstecken kunde
tolkas som en extra JSON-nyckel. Dessutom kunde två material och tolv
rader ge bara sex åtkomliga rader när samma räknare valde både källa
och rad. Dubbla nycklar avvisas fortfarande. Med två, tre och fyra
material täckte testen alla tolv svaren. Vid testutvecklingen rättades
ett duplicerat övningsexempel och en namnkrock i testkoden.

### Två skilda jämförelser

Källan lästes stabilt till RAM vid respektive prov. Patchmarkören på disk
var 141 under arbetet med 142. Båda slutproven utgick från språksteg
753 och 52 016 språkparametrar. Äldre förprov vid steg 750–752 använde
endast träningsfrågor och befintliga skydd. Bland annat klarade inget av
448 rena lärarsteg den breda kontrollen. Den arbetande appens sparfil
kunde ändras mellan avläsningarna.

**Separat lärarprov.** Samma frysta källa gav 448 faktorpar × två
gradientmetoder, ett steg vid takt 0,1. Varje försök använde 18 ordinarie
och procedurgenererade exempel samt 12 Qwen-svar. 466 av 896 förbättrade
den blandade träningsförlusten. Två klarade även de gamla kontrollerna
med 24 breda frågor, 12 ingående historiska ankare, 6 procedurfrågor,
64 primära kontrollrader och kontroller av tillåtna viktändringar.
Urvalet gjordes på träningsförlust och gamla skydd före första mätning
på de 12 udda Qwen-frågorna och de 4 separata DeepSeek-frågorna.
Kontrollen tog samma steg utan lärarsvar. Körtid 18,45 s.

| Förlust | Fryst elev | Kontroll | Vald kandidat |
| --- | ---: | ---: | ---: |
| Qwen träning | 5,012273 | 5,012053 | 5,011146 |
| Qwen kontroll | 4,330787 | 4,330169 | 4,329428 |
| DeepSeek kontroll | 4,858348 | 4,857666 | 4,857516 |

Qwen gav 1 rätt av 12 i varje kolumn på både tränings- och kontrollfrågorna.
DeepSeek gav 0 av 4. Kravet på högre exakt träffsäkerhet uppfylldes
inte. Kandidaten antogs inte. En packningskontroll med alla tolv
övningarna i övningsminnet gav 276 054 byte mot 275 027 före. Exakt
återläsning och 12 av 12 åtkomliga rader verifierades utan bortfall av
äldre material. Qwen-frågorna kom från en gemensam körning. Frågorna
är nu mätta och kräver en ny oberoende provserie för nya slutsatser.

**Träningsflödet.** Ett enstaka lärarsvar per faktorpar gav samma
slutmått som kontrollen. Tolv tillsammans med skiftande återövning
gav inga godkända ändringar i första varvet. Med fast urval per varv
behöll RAM-kopian 1 av 448 steg med Qwen, mot 0 av 448 utan Qwen.
48 koefficienter ändrade 1 161 matrisvärden. Bred förlust sjönk från
2,960366 till 2,960050, procedurförlust från 4,182420 till 4,182060
och Qwen-träningsförlust från 5,012273 till 5,012112. Fortfarande 1 av
12 rätt på träningsfrågorna. Båda kompakta elevfilerna var 275 027 byte
i RAM, exklusive app, gäst och testminne. Det här provet använde bara
Qwen TRAIN. Det isolerar faktorvarvet, utan övriga pass som normalt
sker mellan försöken. Körtid 17,76 s. Ingen ny generalisering är visad.

### Reproduktion och lagring

Kör från projektroten med `$py='.\.venv-windows\Scripts\python.exe'`.
Källversionen är patch 142. Ett nytt prov läser den då aktuella eleven.
Faktorjämförelsen körs utan att öppna kontrollfrågorna.

```powershell
& $py -X utf8 -B -c "from tests.test_game_engine_cloud_causal_native import probe_native_factor_sweep as run; print(run(qwen4=True))"
```

Det separata historiska lärarprovet kördes i en egen process med dessa
val. Upprepning på samma frågor är ett regressionstest.

```powershell
& $py -X utf8 -B -c "import os,unittest; os.environ.update(GG_CAUSAL_OPEN_TEACHER_PILOT='1',GG_CAUSAL_QWEN_FACTORS='1'); unittest.main(module=None,argv=['unittest','tests.test_game_engine_cloud_causal_native.RelationCloudCausalOpenTeacherPilotTests.test_qwen4_teacher_on_saved_factors_without_adoption'])"
```

Övriga berörda kontroller kan köras tillsammans.

```powershell
& $py -X utf8 -B -m unittest tests.test_game_engine_cloud_omni `
    tests.test_game_engine_cloud_causal_knowledge `
    tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_show_preserves_prior_modes_and_callbacks_without_replacing_stable_button_text `
    tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_real_causal_embedding_candidate_is_saved_only_when_the_primary_guard_accepts_it `
    tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_pipeline_reuses_only_an_unchanged_head_score_prefetches_next_rows_and_invalidates_on_material_change `
    tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_optional_balancing_capacity_failure_keeps_the_head_and_continues_small_mean_trials `
    tests.test_game_engine_cloud_causal_omni_growth.RelationCloudCausalOmniGrowthWorkbenchTests.test_domain_anchor_cannot_be_bypassed_by_average_gain_or_repeated_allowance `
    tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work `
    tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_qwen4_switch_changes_the_next_real_training_batch_even_with_prefetch `
    tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_factor_sweep_continues_if_no_larger_projection_fits `
    tests.test_app_patch
```

Totalt 51 unika godkända kontroller inklusive lärarprovet och tre för
patchmarkören. Ett slutfört lärarprov betyder att metoden kontrollerats.
Qt-provet kördes separat från Main med mjukvarurendering och klarade 11
AI-pass, två grundnätspass, paus och stabil rullning. Det gav 83 017
återvunna byte. De två RAM-proven rapporterade 0 byte i respektive
arbetskatalog vid slutkontroll. Ägda testkataloger städades. Endast
koden, testen och denna sammanfattning behövs för fortsatt arbete.
Ingen privat kopia, provvikt eller ny lärarmodell sparades. Färsk import
visade 142. Användarens app startades inte om.

## Patch 141 — riktad träning i befintliga projektioner, 2026-12-12

Målet var att träna hela den egna modellens matris med litet minne.
Bankens 4 194 304 × 4 194 304 adresser beskrivs av högst 16 777 216
delade faktorvärden vid rang 2. Adresserna motsvarar inte lika många
oberoende vikter. Modellen i provet hade 52 016 språkparametrar varav
47 744 koefficienter i 28 aktiva projektioner (4 block, bredd 16, FFN 190,
rang 16). Ett varv täcker båda vektorerna för vart och ett av 448 par.
Embedding och normalisering har kvar sin vanliga träning.

Efter minst åtta uteblivna förbättringar kan balanserade enkla försök i
udda faser pröva ett par i taget. Ordinarie helnätsprov, parvisa
tillväxtprov och kvalitetskrav finns kvar. Vid platsbrist kan paren
fortfarande prövas. Ett avslutat prov flyttar räknaren även vid noll
ändringar. Endast verifierad sparning ökar antalet sparade försök.
Räknarna gäller aktuell nätform i pågående körning. De ökar inte filstorleken.

### Mätning i RAM

Förstudien gav 0 godkända av 192 bredare försök trots lägre träningsfel.
Tre av 448 enskilda par klarade kontrollerna med fryst utgångsläge.
Nedan mättes i stället två sekventiella serier från samma läge vid 748 steg.
Varje godkänd ändring packades och lästes tillbaka innan serien fortsatte.
Takt 0,1, balanserade gradienter, samma träningsurval per omgång, nivå 0.
Separata kontroller omfattade 24 valideringsexempel i sex områden, 12
historiska exempel, 6 upptäcktsprov och grundnätets 64 exempel.

| Prov | Försök | Ändrad kandidat | Lägre träningsfel | Godkända | Valideringsfel före → efter |
| --- | ---: | ---: | ---: | ---: | --- |
| Ett faktorpar | 448 | 209 | 206 | 2 | 2,961025 → 2,958750 |
| Enbart normalisering | 448 | 448 | 448 | 0 | 2,961025 → 2,961025 |

De två godkända ändringarna berörde sammanlagt 61 koefficienter och 326
projektionsvärden. Upptäcktsfelet sjönk från 4,183131 till 4,182114.
Inlärningsdelen med övningsminne var 275 028 byte före och efter i båda
serierna, exklusive gäst och filarkiv. Serierna tog tillsammans 21,60 s.
Detta är ett avgränsat metodprov. Det mäter varken hela appens blandade
schema, generalisering till nya uppgifter eller en jämförelse med Qwen4.
Ingen skrivning till användarens modell. Försöket läser aktuell sparfil,
så siffrorna är rapportbaserade och kan förändras vid ny körning.

### Återskapa från GG-roten i PowerShell

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_causal_native import probe_native_factor_sweep; print(probe_native_factor_sweep())"
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest `
tests.test_game_engine_cloud_causal_language `
 tests.test_game_engine_cloud_causal_machine `
 tests.test_game_engine_cloud_causal_workers `
 tests.test_game_engine_cloud_causal_binding `
 tests.test_game_engine_cloud_causal_native_client `
 tests.test_game_engine_cloud_causal_omni_growth `
 tests.test_game_engine_cloud_causal_parallel_workbench `
 tests.test_game_engine_cloud_training_policy `
 tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work `
 tests.test_game_engine_cloud_causal_native.RelationCloudCausalNativeTests.test_component_training_matches_core_and_cannot_change_adjacent_factors `
 tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_projection_counts_wait_for_verified_checkpoint `
 tests.test_app_patch
```

230 unika godkända testfall totalt i delkörningar. Första gruppen gav
222 av 224. Två tester rättades och passerade vid omprov. Den äldre
kvantiseringskontrollen hittade inte längre den verkliga tilldelningen,
och Qt räknade fortfarande med 77 rader. Qt mätte sedan 80 stabila rader,
65 rullningsprov och 0 px drift. Tilläggen avser ett native-fall, två
Workbench-fall för platsbrist och sparbekräftelse samt tre patchfall.
Berörda schemaprov kördes om efter justeringen vid platsbrist.
En separat import visade 141. Ingen omstart av Main gjordes.
Provets temporärkatalog var tom vid slutkontroll och togs bort.
Qt rapporterade 83 022 byte frigjorda. Ingen totalsiffra för övriga
testkataloger uppmättes. Endast testkod och denna sammanfattning behålls
som provunderlag, inga råmodeller eller loggdumpar.

## Verkliga Qwen4- och DeepSeek-lärare — 2026-12-12

**Mål och resultat.** Användaren vill träna samma geometriska modell från
starka öppna lärare och behålla en elevfil på några MiB. Qwen3 ersattes
uttryckligen med Qwen4. Riktiga lärarsvar samlades in och tre avgränsade
elevprov genomfördes:20 profiler/80 försöksuppdateringar i privata RAM-kopior.
Ingen kandidat gav både inlärningsvinst och bevarad tidigare kunskap.
Detta är inte en lyckad Qwen4-destillation; inga provvikter antogs eller
exporterades och proven skrev inte användarens checkpoint.

| Granskad modell | Officiell tillgång som hittades |
| --- | --- |
| [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) | Öppna vikter, Apache-2.0; [kod](https://github.com/QwenLM/Qwen4). |
| [DeepSeek-V4-Pro](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro) | Öppna vikter, MIT. |
| [Hermes-4-14B](https://huggingface.co/NousResearch/Hermes-4-14B) | Öppna vikter, Apache-2.0. |
| [Gemma4](https://blog.google/innovation-and-ai/technology/developers-tools/gemma-4/) | Öppna vikter, Apache-2.0. |
| [GPT-6 Astra](https://openai.com/index/gpt-6-astra/) | Officiell app-/API-distribution; ingen officiell nedladdningsbar viktutgåva hittad i granskningen. |
| [Gemini4 Neon](https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-neon/) | Officiell app-/API-distribution; ingen officiell nedladdningsbar viktutgåva hittad i granskningen. |

**Vad som faktiskt kördes.** Ett anrop mot den offentligt dokumenterade
`/chat`-funktionen i [Qwen4-demonstrationen](https://huggingface.co/spaces/akhaliq/Qwen4-35B-A3B-Studio)
gav24 korta svar. Publicerad kod och modellmetadata anger
`Qwen/Qwen4-35B-A3B-FP8`; detta är driftsättningens deklaration, inte en
oberoende attestering av fjärrserverns vikter. Temperatur0/effort off,
39,595s, normalt avslut utan trunkering,11484B SSE mottaget. Ingen
API-nyckel eller privat användardata skickades. Begäran, de egenförfattade
frågorna och de faktiska svaren bevaras i träningsunderlaget. Jämna
frågeindex ger12 TRAIN, udda12 hållna frågor; delningen låstes före
elevläsning/mätning. Alla24 hör till samma verkliga batch: frågehållet,
inte konversationsoberoende. Batch-ID:t är uttryckligen lokalt
innehållsadresserat; inget fjärrhändelse-ID är påhittat.

DeepSeek-delen kommer från [SmolTalk2](https://huggingface.co/datasets/HuggingFaceTB/smoltalk2),
config SFT/split smolagents_toolcalling_traces_think, som utgivaren anger
är genererad med DeepSeek-V3-0324. Det är alltså V3, inte granskade V4.
Apache2.0 gäller denna uttryckligen angivna nya delmängd, inte hela
datasetblandningen. Rader0–31 gav strukturerade assistentverktygsanrop,
inte fria slutliga svar. De används enbart som bokstavlig text och
exekveras aldrig. Första8 behöriga distinkta dokument ger TRAIN,
nästa4 hålls utanför. Prompt-/dokumenthashar skiljer delningarna åt.
Ur varje dokument tas ett oförändrat16-teckens ASCII-prefix och faktiskt
nästa tecken, utan urval utifrån elevresultat. README-revisionen kommer
från HTTP-svarets revisionshuvud; Dataset Viewer-raderna är inte
commit-attesterade. Radhänvisningar och dokumenthashar bevaras.

Den kuraterade filen `knowledge/datasets/geometric-teacher-seed.json`
är34929B inklusive ursprung, begränsningar, attribution och Apache2.0-text.
Qwen4-delen är korta fråge-/svarsetiketter, DeepSeek-delen strukturerade
textfortsättningar. Den interna bäraren är @r:prefix=; detta är inget
prov på fri chatt, hela lärarmodellens kunskap eller Doomförmåga.
Hermes och Gemma granskades men användes inte som lärare i proven.

**Befintlig elev och metod.** Ingen färdig lokal lärartjänst hittades;
konfigurerade Qwen-filer saknades och ingen llama.cpp/Ollama/Transformers-
miljö startades. Inga lärarvikter hämtades lokalt. Lärarens stora beräkning
kördes i den externa demonstrationen; MiB-målet gäller eleven, inte all
träningens RAM eller den externa läraren. Lokal elevträning använde den
redan verifierade native-kärnan utan bygge eller nytt nät/runtime.

Varje prov läser den riktiga sparade modellen en gång skrivskyddat
direkt till Node-RAM. Inom varje prov startar alla kandidater från samma
frysta källa. Mellan anrop görs nya stabila läsningar: det sista provets
språksteg var736 mot734 tidigare, så byte-identisk källa över proven
hävdas inte. Grundform hidden128, kausalt16 dimensioner/4 block/FFN186/
kontext32/faktorrang16,51248 kausala koefficienter. Ursprunglig checkpoint
754736B; första kompakta elevfilen med ursprungligt övningsminne275027B.
Den senare storleken omfattar inte gästens CPU/RAM/filer eller process-RSS.

TRAIN består av24 återövningsrader (18 ursprungliga och6 aktuella
procedurfrågor) plus8 lärarrader: Qwen-position0/3/6/9 bland12 TRAIN och
första4 DeepSeek TRAIN. Faktisk O.addMaterial/causalReplay-kod kontrollerar
exakt byteidentitet, representerbara symboler och ingen eviction.
Kandidater väljs enbart genom TRAIN-vinst och samtliga oförändrade gamla
skydd:24 breda frågor/samtliga sex områden,12 historiska ankare,
6 procedurfrågor,64 primära kontrollrader och bevis på tillåtna ändringar.
Tidigt avvisade kandidaters omätta efterföljande skydd räknas inte som PASS.

| Prov | Genomförda försök | Uppmätt utfall |
| --- | --- | --- |
| Oförändrad arkitektur | norm/all × takt0,1/0,025/0,00625/0,0015625;8 profiler/32 uppdateringar;2,585s |5 profiler lärde TRAIN men försämrade gamla kunskapsprov.3 klarade alla gamla skydd men skrev0 koefficienter. Bästa TRAIN3,72665→2,90938/rätt1→3 av8; avvisad för språk/aritmetik/geometri/vetenskap/tillstånd. |
| Funktionsbevarande FFN-tillväxt | add1/4 × samma4 takter, norm-growth, featureRow0, ursprungligt seed;8 profiler/32 uppdateringar;2,289s |192/768 nya parametrar gav51440/52016 totalt. Vid grövre takter aktiverades27/15 respektive94/30 nya utgångar;4 lärande kandidater försämrade aritmetik/logik/tillstånd, även vetenskap för add4. Säkra finprofiler aktiverade0 och lärde inget. Add4/takt0,00625 skrev2 normkoefficienter men aktiverade0 och avvisades. |
| Funktionsbevarande identitetsblock | add1 lager × samma4 takter, norm-growth, inget featureRow;4 profiler/16 uppdateringar;1,816s |Block4→5,11776 nya parametrar/63024 totalt. Takt0,1/0,025 aktiverade2843/1271 nya utgångar och förbättrade TRAIN3,73012→3,69814/3,72246; rätt stannade1 av8. Båda avvisades för språk/aritmetik/tillstånd. Finprofiler klarade gamla skydd men skrev0/aktiverade0. |

Alla kapacitetskontroller och bevis för faktiskt genomförda tillåtna
viktändringar passerade. Native-gränserna höjdes inte: högst100000
koefficienter och befintlig4MiB-arena; tillväxtpreflight högst4MiB
geometri/64MiB prognostiserade arrayer. Det observerade hindret här var
inte filstorleken: lärande kandidater förlorade gammal kunskap, medan
säkra fina inställningar gav0 ändringar. Detta bevisar inte att framtida
överföring är omöjlig eller att en särskild orsak ensam är isolerad.

Ingen kandidat kvalificerade. Qwens12 och DeepSeeks4 hållna kontrollrader
förblev helt omätta; ingen lika tränad kontroll behövde köras. Därför
hävdas ingen generalisering. Eventuella efterstorlekar är endast
preflightgränser, inte uppmätta filer från en kvalificerad kandidat.
En framtida kandidat måste slå både fryst baslinje och matchad kontroll
i Qwen-förlust och exakt korrekthet, samtidigt som DeepSeek åtminstone
bevaras separat. Elevfil med faktiskt admitterat TRAIN-material måste
vara högst4MiB och bevara alla tidigare material utan eviction.
Kontrollpanelerna bevisar inte varje tidigare användarfakta.

**Reproduktion och lagring.** Källversion runtime140 plus de nya opt-in-
fallen i `tests/test_game_engine_cloud_causal_native.py`. Kör från roten:
`.\.runtime\Python313\python.exe -B -m unittest tests.test_game_engine_cloud_causal_native.RelationCloudCausalOpenTeacherPilotTests`.
Sätt processavgränsat GG_CAUSAL_OPEN_TEACHER_PILOT=1; utan tillväxtflaggor
körs endast originalfallet. GG_CAUSAL_OPEN_TEACHER_GROWTH=1 väljer enbart
FFN; dessutom GG_CAUSAL_OPEN_TEACHER_LAYER=1 väljer enbart lagerprovet.
Återställ tidigare miljövärden i finally. Deadline90s/prov, högst15s per
operation,512MiB Node-heap och32KiB numerisk sammanfattning. Fullföljd
testhjälp betyder inte godkänd överföring. Inga modellfiler stegades.

Källmodell, originalsnapshot, session och övningsminne förblev oförändrade
av proven. Alla tre elevprov och lyckad rotinsamling bekräftade0B scratch
och städning. Tidigare insamlingsfel (globalt licensantagande/fel config/kommandoformat)
rättades före elevläsning; inget sådant underlag användes. En avbruten
agentinsamling avvecklades med fel utan städningsfel men dess temporära
sökväg loggades inte för separat efterkontroll. Endast det lilla
kuraterade träningsunderlaget, provhjälpen och denna rapport behålls;
inga råa modeller, hela dataset, SDK, stdout-/SSE-/bildarkiv sparades.
Ingen fjärde elevkörning eller omstart gjordes; programpatchen är fortsatt140.

## Kunskapsöverföring i befintlig modell — 2026-12-12

**Avsikt och metodval.** Återanvänd samma geometriska modell och dess lärande
för att ge den bättre förkunskaper. Befintligt materialintag stöder märkta
exempel; nätet har bytebaserad kausal avkodning, egna signed16-koefficienter
och ett anslutet primärnät. Svars-/exempeldestillation passar därför den
befintliga träningsvägen. Ingen kompatibel importerare för externa
GGUF/safetensors-vikter finns i den geometriska kärnan. Den stora
faktoriserade matrisens adressrymd är inte lika många oberoende tränade vikter.

**Faktiskt genomförda prov.** Två avgränsade jämförelser på den verkliga
sparade modellen, med en stabil skrivskyddad läsning per körning direkt till
Node via stdin. Ingen modellfil kopierades till scratch. Källversionen är
runtime140 plus den nya provhjälpen i
`tests/test_game_engine_cloud_causal_native.py`. Sparad källa754736B:
primärhidden128/18388 steg, kausalt nät16 dimensioner,4 block,FFN186,
kontext32,faktorrang16,51248 kausala koefficienter/734 steg; delad representation
ansluten. Ett aktuellt visuellt GG-fönster visade63760 aktiva AI-parametrar.
Den sparade modellen behöver inte motsvara alla senare ändringar i Main-RAM.

Läraren här är åtta uttryckligen assistentförfattade kompassuppgifter,
kontrollerade med fast kompassaritmetik. Ingen annan modells vikter eller
logits laddades. Åtta andra kompasspar hålls utanför träningen; båda panelerna
har fyra handlingar två gånger vardera och samtliga fyra riktningar.
Alla åtta träningsrader hämtas och kontrolleras genom `O.addMaterial` och
det faktiska `@r:`-formatet, utan trunkering eller kodningsöverlapp.
Varje lärargren tränar dessa8 plus6 ursprungliga exempel, ett per område.
Dess separata kontrollgren tränar enbart samma6 ursprungliga exempel.
Båda börjar från samma frysta källa och gör fyra uppdateringar; kontrollsvar
används aldrig för val av vikter, takt, mask eller antal steg.

| Åtta hållna svar, svarsförlust / exakt rätt | Fryst baslinje | Enbart grundträning | Med lärarens exempel |
| --- | --- | --- | --- |
| Full mask, takt0,1 | 3,729037 /1 av8 | 4,152885 /0 av8 | 2,709981 /2 av8 |
| Normmask, takt0,00625 | 3,729037 /1 av8 | 3,728442 /1 av8 | 3,727588 /1 av8 |

**Utfall: båda kandidaterna avvisades.** Fullmaskens lilla förbättring på
nya svar försämrade befintlig kunskap: bred förlust2,969922→3,173721,
regression inom aritmetik/geometri/tillstånd, ankarförlust2,479434→2,854365
och primärförlust1,567995→1,573371. Primärkorrektheten33→34 av64 upphäver
inte förlustregressionen. Upptäcktsprovet förbättrades4,189652→4,153095.
Två rätt av åtta är dessutom25%, samma nivå som likformig slump över fyra
handlingar; detta visar inte en allmän kompassförmåga.

Normprovet motiverades av första kandidatens glömska. Masken fryser delad
embeddingE och adapterB; endast avkodarens normaliseringsvikter kan ändras.
Primärresultaten förblev exakt1,567995 och33 av64. Åtta koefficientskrivningar
gav lägre sannolikhetsförlust men inga nya rätta svar. Bred medelförlust
förbättrades marginellt2,969922→2,969812, men språk och vetenskap försämrades
med0,000526 respektive0,000031; upptäcktsförlusten steg0,000293.
Vetenskapsankaret avvisades också. Baslinjen klarade alla sex historiska
ankargränser före denna uppdatering: vetenskap0,502124345 låg under sin
oförändrade gräns0,502131167; kandidat0,502465964 låg över den.
Detta är en uppmätt kandidatregression, inte belägg för ett redan trasigt nät.

**Kontroller och gränser.** Båda körningarna fullföljde samtliga paneler:
24 breda frågor/samtliga sex områden,12 ursprungliga ankare och sparade
ankargränser,6 stödda procedurfrågor vid nivå0 samt64 primära kontrollrader.
Nivå0 har inga tidigare procedurfrågor att återtesta. Fullständiga kontroller
av tillåtna viktändringar passerade för både kontroll- och lärargren.
Källmodell, originalcheckpointens RAM-kopia, övningsminne och native-session
förblev oförändrade. Primära historiska gränser i provet utgår från den frysta
modellen; Mains privata historik kan inte återställas genom denna läsning.
Sparade språkankare saknar panelproveniens; deras innebörd kan ändras vid
annan kontext/dataversion, men aktuell baslinje klarade de jämförda gränserna.

Varje prov hade90s totalgräns,15s per operation,512MiB Node-heap och32KiB
resultatgräns. Verifierad redan installerad native-kod återanvändes utan
bygge. Faktisk totalväggtid1,341s respektive1,359s; detta är provtider och
ingen ny genomströmningsmätning av Main. Båda gav COMPLETE/REJECTED:
fullföljd provhjälp betyder inte godkänd kunskapsöverföring.
Proven antog inga kandidater, skrev inga checkpointar och injicerade inget
material i Main. Ingen omstart behövs för denna diagnostik; programpatchen är fortsatt140.

**Återskapa.** Kör en profil åt gången från projektroten; återställ dess
miljövariabler i `finally` efter körningen:

```powershell
$compassPreviousPilot = $env:GG_CAUSAL_COMPASS_PILOT
$compassPreviousProfile = $env:GG_CAUSAL_COMPASS_PROFILE
try {
    $env:GG_CAUSAL_COMPASS_PILOT = '1'
    $env:GG_CAUSAL_COMPASS_PROFILE = 'full'
    .\.runtime\Python313\python.exe -B -m unittest tests.test_game_engine_cloud_causal_native.RelationCloudCausalCompassDistillationPilotTests.test_one_actual_checkpoint_compass_response_trial_without_adoption
    $env:GG_CAUSAL_COMPASS_PROFILE = 'norm'
    .\.runtime\Python313\python.exe -B -m unittest tests.test_game_engine_cloud_causal_native.RelationCloudCausalCompassDistillationPilotTests.test_one_actual_checkpoint_compass_norm_response_trial_without_adoption
} finally {
    $env:GG_CAUSAL_COMPASS_PILOT = $compassPreviousPilot
    $env:GG_CAUSAL_COMPASS_PROFILE = $compassPreviousProfile
}
```

Det sista kommandot kräver alltså normprofilen; fel profil avvisas innan
checkpointläsningen. Den var inställd korrekt och återställd efter den
faktiska körningen. Hjälpen behåller de bokstavliga exemplen och fasta
planerna för reproduktion. Endast källhjälp och denna sammanfattning behålls;
scratch0B vid slutkontroll och därefter bortstädad, återvunnet testdata0B.
Ingen rå modell-, stdout-, SDK- eller bildsamling sparades.

**Återstående hinder.** En överföring som både lär in nya svar och bevarar
befintliga kunskaper är ännu inte visad. `@r:`-svar testar inte Dooms
16-symboliga `do`/`da`-beslut. Sådan spelförmåga måste mätas separat med
verkliga observationer, tillåtna handlingar och utfall; programmerad
enhandlingsvägledning kan annars dölja oförändrade nätval. Proven motiverar
ingen import/adoption, ingen påstådd Doomförbättring och ingen aktivering av
biljoner oberoende parametrar.

## Patch140 — generell rumslig navigering — 2026-12-12

**Slutligt resultat.** Navigering, kroppskollision, aktuella mekanismer och
styrning är förenade i samma geometriska gästmaskin. Ingen kartaunik rutt,
ny AI, modellåterställning eller kopierad värld används. Efter ett misslyckat
kvalitetsprov isolerades och rättades en verklig orsak: upprepade USE vände
en öppnande dörr tillbaka. AI:n får nu en originalmotorsbaserad WAIT-roll
tills det finns verkligt kroppsligt utrymme.

| Slutprov, samma fixturer och gränser | Faktiskt resultat |
| --- | --- |
| E1M1, två deterministiska fulla genomspelningar | PASS/26,802s;sluttic1622,218 beslut/436 framräkningar per arm, inga dödsfall eller blockerade intervall. Armarnas väggtid11,267/10,945s och69654936 instruktioner. Sluthälsa51/ammo46/4 kills, råskada74/hälsovinst25. |
| E1M6, originalets seriekopplade reglage | PASS/6,724s, prov6,502s.823/tag1→mål600/tag3; fri sydportal979,51→43 vid tic96.13 beslut/26 framräkningar/91 speltics, full hälsa, inga dödsfall/skador/misslyckade rörelser eller HALT. Rumsprov, inte hel banvinst. |
| E1M2, efter verkligt rött kortupptag | PASS/7,802s, prov7,596s. Inventarie0→4 vid tic8 behålls;62/golv248→66/golv232 vid tic163.21 beslut/42 framräkningar/155 speltics, hälsa94, inga dödsfall/blockerade intervall/återhämtningssteg.1 null/23 referenser och14→13 målvägshopp. Röda låsdörren eller full banvinst har inte verifierats. |

E1M1 återhämtar rutten från954 beslut/fyra dödsfall till218/inga dödsfall,
men rå stridsskada74 är fortfarande högre än det tidigare202-beslutsprovets9.
Det är en förbättring av den felaktiga rutt-/dörrhanteringen, inte bevis på
bättre strid eller allmänt lärd Doom-mästerskap. Inga SGD-uppdateringar görs under
spelstyrningen. Före spelstart bygger de ägda fixturerna ett seed42-provhuvud
med32 isolerade träningssteg; användarens modell används eller ändras inte. E1M1:s fulla käll-/vy-/inlärningskontroller består; rumsprovens
mer begränsade viktskydd beskrivs nedan.

Slutbygge PASS/118,375s:573352B bild, memoryImageEnd1135372, fortsatt16MiB RAM
och oförändrad98990B koordinatkärna.33 kompilerade C-fall med61 faktiska
källfunktioner PASS. Slutlig policy44 PASS/26,809s, Workbench45 PASS/52,633s,
två protokoll-/bakåtkompatibilitetsfall PASS/0,564s och tre bild-/form-/
kärnbindningsfall PASS/0,609s. Tre patch-/Qt-metadatakontroller PASS/1,347s och en färsk separat
import visar140. Den redan körande Main-processens markör ändrades inte.

**Avsikt.** Användaren vill att samma AI navigerar från sin verkliga position,
med originalkartans rumsliga fakta och vanliga spelkommandon. Det konkreta
felet gäller E1M2 efter röda kortet, men lösningen får inte bero på en viss
karta eller ett visst kort. Befintlig modell, vikter och kontinuerlig VM ska
återanvändas. Ingen modellåterställning eller separat AI ingår.

**Verifierad orsak.** Ett ägt E1M2-prov ändrar bara player1-startens x/y/vinkel
i en 6B-ruta i en RAM-kopia av original-WAD (5B skiljer). Originalets idclev12
och en kort framåtrörelse är uttrycklig uppställning för faktiskt kortupptag,
inte autonom förmåga att hitta kortet. Därefter styr bara produktionspolicyn
med verklig inferens och originalfysik. Kortbitarna blir 0→4 vid tic8,
position1171,599/351,998, sektor62/golv248, hälsa100/ammo50. Före reparation
saknades delmål i alla69 observationer under64 beslut/128 framräkningar/
470 speltics. Spelaren lämnade aldrig rummet. Det var alltså inte förlorad
inventarie: utgångens mekanismkedja var ofullständigt beskriven i sökningen.

Originalets plattformar49/tag13 och137/tag11, fjärrdörrar124/129/tag12 och
103-reglaget778 gav konkreta diagnosreferenser. De är inte körvillkor i
produktionskoden. Enbart en plattform löste inte hela beroendekedjan.
Ett oberoende andra kartfall är E1M6: reglage823/tag1 öppnar37;600/tag3 öppnar28
men nås först efter tag1; utgång628 kräver båda i den statiska kartanalysen.
Den analysen är ingen bevisad spelvinst.

**Generell reparation.** Samma C-gäst läser originalets sektorer, linjer,
blockmap, objekt, inventarie, golv och tak. En begränsad fixpunktssökning
återanvänder BFS-tabellerna och bär det första verkligt aktiverbara reglaget
eller kortupptaget genom serieberoenden. Aktuell fysisk BFS körs om innan ett
delmål får lämnas ut. Framtida öppningsmöjlighet får inte utges för en redan
gåbar väg. Självlåsta kontroller och cirklar får inget falskt förmål.

Dekodern omfattar manuella dörrar, 103/63-användning, 2/86/90-korsning och
62/88-plattformar. Linje-ID:n behåller hela16bitar; nyckelfärger är separata. Allmänna referens-ID:n är32bit.
8192B nya effektlinjereferenser är söketiketter, inte en kopierad karta.
Gränsen262144 debiterar sökarbetsmoment, inte alla CPU-instruktioner eller
hjälparnas grannskanningar. Lokal sökning har48 noder/512 färska riktade
kanter. Budgetbrist redovisas som ofullständig i samma observation.

Kroppsvägen använder originalets väggar och MF_SOLID-objekt, inklusive
spelarens radie, verkliga hörnomvägar och återkontroll av flyttade/borttagna
föremål. Originalets vanliga spelarkollision använder strikt XY-AABB utan
höjdundantag; missilernas Z-regel har inte lagts på spelaren. En8-posters,
35-tics positions-/inventarie-/höjdbunden felcache lagrar bara verifierat
ogiltiga ändpunkter och frågar om objektet igen. Sökbudgetfel svartlistar
inte en portal. Inga muterande P_CheckPosition/P_TryMove används för frågor.

Avståndsstrålar följer golvet vid varje laglig trappkorsning. Hela trappan
jämförs inte längre som ett enda höjdsteg från ursprunglig Z. Stoppdetektorn
jämför föregående observation av samma delmål, så en giltig omväg behöver
inte först slå ett historiskt minimum. Belöningsskyddens targetBest kvarstår.
Explicit ofullständig rutt utan delmål eller hot ger stillahållning och
fortsatt VM-fråga. Riktiga mål, strid och giltiga referenser maskeras inte.
139:s kontinuerliga VM, lokala16-handlingsomplanering och kunskapsskydd behålls.

**Fångade regressioner och rättningar under arbetet.**

| Källa/prov | Faktiskt resultat och slutsats |
| --- | --- |
| Första trappbild562104B | 12 C-fall PASS; E1M1-rumsprov gav korrekta nya strålar men både gammal/ny motor lämnade redan rummet. Ingen förbättrad rumsförmåga eller matchad hastighetsvinst hävdas. |
| Generell bild569944B | 22 C-fall PASS. E1M2 lämnar62→66 på25 beslut/183 tics. E1M1 FAIL vid8192 tics: felaktig sektorbaserad ogiltigförklaring bröt en verklig omväg via tredje sektor. Den kontrollen togs bort; ett faktiskt tre-sektors C-fall lades till. |
| Separat E1M6-stopp | Första riktiga USE gav HALTED/exitCode3 i fastläge. Returregistera0=0 bevisade inte exit0; den tidigare tolkningen drogs tillbaka. Samma USE i realtime nådde nästa tic. Originalets wipe_doMelt har ett klibbigt false under stora tickanrop. En extra1-ticks avslutningsfråga endast efterfalse låter originalägaren frigöra korrekt. Inga extra fixtureväntor eller spelregler ändrades. |
| Bindning+wipe,570248B | E1M1 två identiska segrar,1503 tics/202 beslut/404 framräkningar, hälsa91,3 kills, inga dödsfall. E1M6 överlever wipe men fastnar mot verklig solid candelabra vid ursprunglig portal978; aktörskroppar saknades i navigeringen. |
| Aktörsbild573048B | E1M6 tar fri södra portal979 och lämnar51→43 på14 beslut, full hälsa/inga dödsfall. E1M2 lämnar62→66 på25 beslut, hälsa91. E1M1 klarar båda armarna men försämras materiellt:5346 tics/719 beslut/1438 framräkningar, två dödsfall, sluthälsa60. Detta räknas inte som en godkänd kvalitetsreparation bara för att tidsgränsen klaras. |
| Punktstrålsrättning572872B | Blandade punktavstånd och radieutökade kroppsavstånd gav dubbel marginal. Endast kroppsavståndets förifyllnad togs ur stråldata; PT_ADDTHINGS och alla kroppsvägskontroller kvarstår. 30 kompilerade C-fall/57 faktiska funktioner PASS; bygge102,945s. Slutliga spelprov väntar. |

Punkt-/kroppskontraktets regressionsfall använder produktionshjälparen och
originalets fasta skärningsmatematik. Vid genererat aktörshörn38/-38 är
rakt fram kroppsgiltigt; diagonalens punktavstånd är cirka54 men utökat
kroppsavstånd cirka8. Policyns befintliga24-gräns skulle felaktigt stoppa
vägen om båda blandas. Ett separat test använder samma riktiga nät: två
inferenser per fall väljer framåt vid53 och visar vetot vid8, utan
uppfunna utfall eller ändrade vikter. Policy42 fall PASS/23,388s.

Slutgranskningen fångade dessutom ett äldre sanningsfel: nav_edge kunde
avvisa en oprövad sträcka vid mer än512 samplingssteg utan att sätta
ofullständig. Flaggrättningen är färdig. Ett extraherat produktionsprov
verifierar en tom plan sträcka:4096 enheter godtas med513 positionskontroller,
4097 avvisas innan höjdprov med ofullständig=true. En verklig solid aktör
före gränsen ger i stället verifierad blockering utan budgetflagga eller
felcachepost. Det är inte orsaken till rumsfelen ovan.

Mellanbygge PASS/102,240s:572904B bild, memoryImageEnd1134924,16MiB RAM,
oförändrad98990B koordinatkärna.31 kompilerade C-fall/58 faktiska
källfunktioner PASS. Tre bild-/form-/kärnbindningsfall PASS/0,586s.
Återprov på572904 visar att kvalitetsregressionen kvarstår och är värre:
E1M1 två identiska segrar inom samma gränser (PASS som genomförande/96,391s),
men7096 tics/954 beslut/1908 framräkningar och4 dödsfall per arm, sluthälsa58,
ammo43,2 terminala kills/8 sammanräknade kills, råskada446,5 blockerade
intervall och317563435 instruktioner. Armarnas väggtid45,541/46,212s.
Fulla käll-/vy-/inlärningskontroller är oförändrade. Detta är INTE godkänt
som kvalitetsreparation mot202 beslut/inga dödsfall före aktörsändringen.
E1M6/E1M2-återprov och leverans hölls tillbaka tills orsaken hade isolerats
och rättats. Inga kravgränser ändrades.

**Avgörande orsaksprov efter kvalitetsfelet.** På572904 stoppades ett
avgränsat originalstartsprov vid första uthålliga återhämtningen:150 beslut/
300 framräkningar,1107 faktiska tics, hälsa80,1 kill/inga dödsfall, arm8,086s.
Worldbitarna var7 och fokusn stabilt. Felet var alltså inte de föreslagna
stridsväxlingarna eller ofullständig rutt. Vid manuell dörr341 upprepades
USE/förflyttning medan kroppen klämdes vid y=-3999,983. Faktiska USE-tider
1016/1030/1051/1072/1086/1100 låg14 eller21 tics isär.

Originalets manuell1-dörr går2 enheter/tic och ett nytt USE kan vända dess
pågående öppning till stängning. Originalgeometri/strålanalys pekar mot rätt
dörr från rätt sida via den vanliga öppna linjen311. Ett separat verkligt
motorkontrastprov gav avgörande stöd: samma kanoniska tillstånd före det
första applicerade USE vid tic1027, x3040,589/y-3999,933, hälsa80, delades i
identiska armar. A fick ett SPACE vid0, släpp vid7 och därefter inga nya
kommandon. B fick inspelningens tryck vid0/14/35/56/70/84 med släpp+7.
Båda observerades98 originaltics utan rörelse, vridning, inferens eller SGD.
A blev gångbar vid+28: referens1/341→6/311, nytt mål326, framåtavstånd24→162.
B behöll1/341/avstånd24 under alla98 tics. Originalmotorns öppningsrörelse
avbröts alltså av de återkommande kommandona; siktet eller en kartaunik rutt
behövde inte ändras. DIAGNOSTIK/14,348s, inte autonom vinst. Fulla käll-/vy-/
inlärningskontroller bestod; ägd scratch städades och ingen spelkopia behölls.

Den riktade reparationen återanvänder referensens åtta fält med v4-roll7.
Den ges vid den valda manuella ytan inom originalets64-enheters område,
på framsidan, med verifierad T_VerticalDoor/direction1, otillräcklig aktuell
öppning och möjlig topphöjd som kan ge kroppen utrymme. V3 behåller sitt
gamla rolltak. Policyn släpper USE; hot prioriteras som tidigare. Ingen
uppfunnen väntetid, nya nätverksdimensioner eller WAIT-framstegsbelöning
används.7→6 får öppningskredit endast med befintligt linje-/mål-/
strålbevis. En separat resultatslivslängdsbugg rättades genom att bevara
vägg-/aktörsträffen före nya kandidatfrågor. De två nya C-fallen exekverar
produktionsfunktionerna för kvitto och mekanismövergång.

**Verifieringsomfattning och gränser.** De två rumsfixturerna använder endast
6B-startuppställning (E1M6:4B skiljer), ursprunglig meny/warp och i E1M2 det
verkliga kortupptaget. Efter uppställningen inga skriptade ruttkommandon,
RAM-teleportering, inventariegrants, SGD eller användarskrivningar. Rumsproven
kontrollerar primärmatriserna och nolluppdaterade framräkningar; de utgör inte
oberoende fullständiga faktor-/orsakshashar. E1M1 använder två identiska armar
och fulla käll-/vy-/inlärningstillståndskontroller utan SGD.

GuestWorkbench45 fall PASS/51,992s gällde mellanpolicyn; slutpolicyn och
integrationen verifierades igen enligt resultaten överst. Inga påståenden görs om
alla kartvinster, alla Doom-mekanismer, nya lärda vikter eller60Hz. Okända
skotteffekter, andra golv-/trappbyggare och teleportering behandlas inte som
bevisat öppna kanter. En effektlinje per sektor modellerar inte varje
kombination av samtidig golv- och takverkan. En generell algoritm är inte
samma sak som verifierad täckning av varje bana.

**Återskapa.** Från projektroten, installerade Node/Python och verifierad WAD:

- Bygg: `.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --present60`.
- Policy: samma Pythonprefix, `-m unittest tests.test_game_engine_cloud_doom_policy`.
- Bild/kärnbindning: `-m unittest tests.test_game_engine_cloud_doom.GeometricDoomImageTests`.
- Riktiga E1M1: `-m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_autonomous_goal_policy_completes_real_e1m1_deterministically_from_frozen_shared_head`, med `GG_DOOM_OBSERVATION_PROBE=1`, `GG_DOOM_OBJECTIVE_PROBE=1`, `GG_DOOM_OBJECTIVE_CONTINUOUS=1`. Oförändrade8192 tics/1171 beslut per arm och180s provgräns.
- Riktiga E1M2: motsvarande `test_real_e1m2_red_card_room_uses_actual_inventory_and_leaves_autonomously`, med observationflaggan samt `GG_DOOM_REDKEY_PROBE=1`, `GG_DOOM_REDKEY_STRICT=1`. Oförändrade256 beslut/60s.
- Riktiga E1M6: motsvarande `test_real_e1m6_serial_gate_room_has_an_actual_original_world_goal`, med observationflaggan samt `GG_DOOM_SERIAL_GATE_PROBE=1`, `GG_DOOM_SERIAL_GATE_STRICT=1`, `GG_DOOM_SERIAL_REALTIME_ISOLATION=0`. Oförändrade64 beslut/60s och riktig fastläges-tic5.
- Första-försämringsdiagnostik: samma Pythonprefix, `-m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_diagnostic_first_actor_aware_flow_degradation_from_original_e1m1_start`, med observationflaggan, `GG_DOOM_OBJECTIVE_CONTINUOUS=1`, `GG_DOOM_FLOW_DIAGNOSTIC_PROBE=1`.
- Dörrkontrastdiagnostik: motsvarande `test_diagnostic_manual_door_use_retriggers_contrast_same_native_snapshot`, med observationflaggan, kontinuitetsflaggan och `GG_DOOM_DOOR_MECHANISM_PROBE=1`. De ovan rapporterade utfallen avser den historiska572904B-versionen; inga äldre bilder eller fulla källträd behålls.

**Testdata och observation.** Alla byggen/prov använder ägd budgeterad scratch
och finally-städning. De sju lyckade byggena återvann totalt
2498788339B över separata körningar, inte samtidig diskförbrukning; varje
bygge höll sig inom512MiB. Även det tidiga misslyckade C-fixturbygget städades;
DOOM_MAXINT saknades där i testet, inte i produktionsmotorn. En595088B ägd
historisk jämförelsereferens togs bort. Inga SDK-träd, extra binärkopior,
RAM-bilder, stdout-dumpar eller användarfiler behålls. Endast aktiv motor,
regressionstester och denna rapport bevaras. Mellanresultat är rapportbaserade.

En kort gg-live-eyes-kontroll fick timeout/åtkomstfel för fönsterfångst;
explicit helskärmsfångst visade modellvyn utan Doom. Det är ingen observerad
spelrörelse och inget enminutsprov. Ögonkod ändrades inte; flödet avslutades
med off/0 aktiva/0 buffertbyte. Spelfynden ovan kommer från motorns faktiska
observationer. Main, användarmodeller och checkpoints är orörda. Diskmetadata är140;
ingen140-observation i Main påstås före vanlig omstart. Processens
frysta titelmarkör höjs inte av en diskskrivning. Äldre Doom måste
stängas och öppnas igen efter appomstart för att få den nya motorn.

**Slutleverans140.** Sammanlagt100 unika Python-fall och33 kompilerade
C-fall PASS i de ovan angivna slutliga grupperna. Äldre omkörningar och de
uttryckliga orsaksdiagnostikerna läggs inte till som nya spelvinster eller
extra funktionella PASS. Metadata/README är140; alla källändringar är färdiga.
Filkatalogen skrivs och verifieras efter denna sista rapportnotering.

## Patch139 — spel vidare under lärprov — 2026-12-12

**Ursprunglig avsikt.** Användaren ser bättre spel men återkommande
batcher i stället för kontinuerligt arbete. Åtgärden fortsätter samma
modell och befintliga numeriska arbetare; ingen återställning, ny AI,
världskopia eller användarcheckpoint används i proven.

**Verifierad orsak.**138:s policy begärde stopp efter16 nätbeslut när
replay fanns. Workbench exporterade CPU/RAM, tränade/kontrollerade,
serialiserade, sparade, publicerade och återadmitterade hela gästen.
I ett riktigt48-beslutsprov var luckorna16→17 och32→33
2303,250 respektive2269,547ms. Själva SGD hade44ms median. Export
259–329ms, nästa admission206–283ms, packning390ms median och
codec+RAM-lagrings-ACK553ms median förklarade merparten av avbrotten.
Ingen observation kom under SGD. Tre checkpoints omfattade två
replaygränser och explicit PAUSA.

**Genomförd ändring.** Produktionspolicyn väljer explicit
continuousLearning; standardlägets ändliga diagnostik behålls.
En och samma VM och frysta verifierade läsvy används under väntande
eller avvisade prov. Högst ett bakgrundsprov pågår samtidigt;
efter avvisning kan ett senare ändligt prov återanvända samma vy.
Replay och läroplanssteg fryses för varje prov. Verklig SGD,
symbol-/områdeskontroll samt språkets breda paneler och ankare
är kvar. Nyare uppmätta spelrader samlas separat inom den befintliga
begränsningen och följer med nästa verkliga sparningsgräns.

Kvalificering returnerar ingen gammal gäst-RAM. Först en godkänd
kandidat begär export av den senast körda gästen. Befintlig exakt
läsvybindning kontrollerar vikter, steg, RNG, tensor och språk;
uppdateringen förenas med den senaste CPU/RAM-bilden. Privat
workerägarskap avvecklas med false, eftersom en lärarkandidat inte är
den sammanslagna gästen. Endast verifierad checkpoint-ACK behåller
uppdatering och ankare. Paus, manuell styrning, nytt material,
fråga, lägesbyte eller stängning återkallar väntande prov och inväntar
dess avveckling före läsvyn frigörs. Redan påbörjad lagringsskrivning
fullföljer befintlig exakt ACK-semantik. Godkända viktbyten, gästfiler
och explicita kommandon har fortfarande verkliga synkroniseringsgränser.

**Upptäckt och reparerad regression.** Första kontinuerliga varianten
tog även bort styrningens16-handlingsomplanering. Ett fryst E1M1-prov
utan SGD klarade då banan två gånger först vid tic6151/878beslut,
hälsa37 och två dödsfall; PASS på den oförändrade8192-ticgränsen
innebar alltså en klar försämring mot138:s tic1482/199beslut/hälsa100.
Den tidigare frysta referensen hade redan en enda VM: dess test
översatte replaystopp till stop:false och släppte tangenterna med
en7-tic broms-/omplaneringsperiod. Det var därför inte VM-exporten
som behövdes för de bättre vägvalen.

Slutlig rättning behåller denna lokala omplanering i den levande VM:n.
En separat handlingsräknare är oberoende av takeReplay och arbetarens
sluttid. observe krediterar först den verkligt utförda handlingen;
därefter släpps tangenter och last/trace/navigation.lastAction töms
med stop:false, utan ny prediktion på just den observationen.
Navigationens objekt, återhämtning, besökta platser och målbästan
bevaras. Det är ingen modellåterställning eller inlagd väggtidsväntan.
Någon enskild del av det gamla beteendepaketet har inte isolerats som
ensam orsak; inga nya navigationsheuristiker infördes.

**Slutlig riktig före/efter-mätning.** Samma frysta initiala H16/context16,
seed42, faktiskt ansluten primär/E/B och kausalt huvud8/1/2/8/context32
används med verifierad installerad WAD och ordinarie kompilerad motor.
48 verkliga nätbeslut gör96 framräkningar. Efter omplaneringsrättningen
är antalet verkliga tics350, mot336i138-baslinjen; de två lokala
omplaneringarna förklarar skillnaden. Utfallen får därför inte beskrivas
som en exakt matchad336-tic-benchmark.

| Mått |138 | Slutlig139 |
| --- | --- | --- |
| Lucka efter nätbeslut16 |2303,250ms |46,872ms |
| Lucka efter nätbeslut32 |2269,547ms |50,815ms |
| Ordinarie beslutslucka median/p95 |43,461/102,289ms |39,367/111,712ms |
| Speldelens väggtid |9,309s |5,113s |
| CPU-anrop/läsvyer |3/3 |1/1 |
| Checkpoints |3 |1, vid PAUSA |
| Verkliga fullständiga SGD-uppdateringar |2 |2 |

Slutlig AFTER0 PASS/10,928s. Båda SGD-resultaten avvisades korrekt av
symbolskyddet; inga språkpaneler nåddes i dessa två prov, ingen grind
kringgicks och inga vikter behölls. Ett separat250ms-fördröjningsprov
PASS/11,112s utförde verklig SGD på303,702/314,062ms inklusive den
avsiktliga väntan. Spelet hann6 respektive7 nätbeslut vid skilda
verkliga speltics medan dessa anrop pågick. Luckorna var46,475/65,859ms,
med en VM, en läsvy och en PAUSA-checkpoint även där. Slutlig modell
och begränsad replay-session stämde exakt med bekräftad checkpoint;
fryst ursprungskälla bevarades. Tidigare mellanresultat31/40ms från
varianten utan korrekt omplanering ersätts av ovanstående slutvärden.

**Spelresultat och dess gräns.** Slutligt fryst kontinuitetsprov
PASS/18,979s behåller oförändrade8192verkliga tics per arm,180s totalt
och krav på två identiska avslut. Båda når exakt den tidigare referensen:
tic1482,199beslut/398framräkningar, hälsa100, ammo42,3kills,
0dödsfall,9skada och44735299instruktioner. Armarnas väggtider var
7,569/7,435s. Faktisk terminal återkoppling completed1/reward99,995
gav fem replayrader för redan utförda handlingar. Inga replaydräneringar,
SGD, viktändringar eller användarmodeller ingår i just detta frysta
banprov. Det verifierar återställd styrning, inte inlärd banförmåga.

Längre Workbench-prov med verklig onlineinlärning gav inget godkänt
banavslut inom det separata256-besluts-/60s-provet. De första två
FAIL/25,746s och25,904s i mellanvarianten hann7SGD-uppdateringar,
21språkpoängsättningar och3behållna uppdateringar/checkpoints;
senaste nivåobservationen var tic1790/sektor74. Det gamla7KiB-felet
klippte bort exakt assertion/hela slutdiagnosen; det har rättats till
kort felmeddelande och begränsat senaste tillstånd, utan modelldump.
Slutvarianten FAIL/28,488s nådde diagnostikens för låga callbacktak
272observationer vid255nätbeslut, eftersom omplanering och fyra
behållna viktbyten också ger callbacks. Senaste tic1888/sektor3 var
efter en död/respawn, med100hälsa, totalt1kill/89skada/1död och inget
avslut.6SGD-uppdateringar,24språkkontroller och4verifierade merges
visar att lärandet inte stängdes av. Diagnostiktaket är nu begränsat
till2×maxDecisions+32;256handlings-/60s-kravet ändrades inte och
ingen ny sådan helkörning gjordes efter denna diagnosrättning.
Förbättrad spelförmåga från behållna onlineuppdateringar är alltså
fortfarande en öppen fråga; replay-fit och kunskapsskydd bevisar den inte.

**Funktionell verifiering.** Slutlig policy39fall PASS/20,796s och
GuestWorkbench45fall PASS/49,183s:84unika funktionella fall, utan
att upprepade prov eller mätarmar dubbelräknas. Det kompilerade
policyfallet kör68observationer,64verkliga nätbeslut och4lokala
omplaneringar i en VM med faktiskt konsumerade keyup/keydown.
Pausgräns17, ren readiness, verklig utfallskredit över en keyless
period, sena resultat, väntande/avvisade prov, senaste CPU/RAM och
ny replay, exakta ACK och kommandorevokering kontrolleras. Två
befintliga hjälparprov migrerades till verklig qualify/apply med
samtliga sex symbol-/kausala skydd. Guest-harnessen använder stdin
för att inte överskrida Windows kommandoradsgräns. Oberoende färsk
kodgranskning fann ingen stale-RAM-, replayförlust- eller worker-
adoptionsblockerare; ett prov åt gången är samtidighetsgränsen,
inte ett enda prov totalt per VM-epok. Båda ändrade JS-filerna
klarar node --check.

**Återskapa på slutkällan139.** Från projektroten, med installerad WAD:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom_policy -v
.\.runtime\Python313\python.exe -B -m unittest tests.test_game_engine_cloud_guest_workbench
$env:GG_DOOM_OBSERVATION_PROBE='1'
$env:GG_DOOM_WORKBENCH_PROBE='1'
$env:GG_DOOM_WORKBENCH_DELAY_MS='0'
$env:GG_DOOM_WORKBENCH_COMPLETE='0'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_real_workbench_doom_learning_pipeline_reports_continuity
$env:GG_DOOM_WORKBENCH_DELAY_MS='250'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_real_workbench_doom_learning_pipeline_reports_continuity
$env:GG_DOOM_OBJECTIVE_PROBE='1'
$env:GG_DOOM_OBJECTIVE_CONTINUOUS='1'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_autonomous_goal_policy_completes_real_e1m1_deterministically_from_frozen_shared_head
```

Det längre ännu ej godkända onlineprovet väljs separat med
GG_DOOM_WORKBENCH_COMPLETE=1 och DELAY_MS=0.138-baslinjen använde
GG_DOOM_WORKBENCH_SNAPSHOT mot en då fryst ägd källfil. Den247156B
kopian städades och baslinjen är nu rapportbaserad historisk evidens,
inte en kvarliggande fullt återverifierbar138-kopia. Övriga spelarmar
använde stdin/data-URL/RAM-brygga och lämnade0Bbeständiga testartefakter.
ArtifactBudget med512MiB scratch och10GiB fritt, TemporaryDirectory
och slutstädning gäller även misslyckade prov. Bara den kanoniska
rapporten och nödvändiga tester/källändringar behålls, ingen rå RAM-,
stdout-, SDK- eller extra verktygskopia. Node --max-old-space-size=256
är en heapinställning, ingen uppmätt process-RSS-kvot.

Mätningen använder riktiga Workbench-/Core-/codecvägar i Node med
kooperativ numerisk reservväg och en ägd RAM-lagringsbrygga; den är
ingen live-Qt-, native-disk-, GPU- eller fulltransformerbenchmark.
5–20ms hela lärpass,60Hz och sömlösa kvalificerade checkpointbyten
är inte uppnådda här. Användarens Main, modeller och sparade spel
har inte startats om eller skrivits av dessa prov. Titelnumret för
en redan körande process ändras inte genom uppdateringen på disk.

**Slutleverans139.** Tre separata patch-/Qt-metadatakontroller
PASS/0,990s; färsk separat import visar139. Provet kontrollerar bland
annat att en diskändring inte kan höja den redan laddade processens
nummer. Det är ingen observerad omstart av användarens Main.
Ingen ny C-, WASM-, gästbilds- eller manifeständring ingår i139.
Rapporten är under1MiB; endast funktionella källor/tester och denna
kanoniska sammanfattning behålls. Filkatalogen skrivs och verifieras
efter denna sista källanteckning.

## Patch138 — målstyrt Doom och verkligt banprov — 2026-12-12

**Ursprunglig avsikt.** Användaren bekräftar att137:s Vanligt spel/Snabb
träning kan växlas under spel. Nästa krav är meningsfullt deterministiskt
agerande mot utgången, förståelse för nödvändiga delmål, nycklar, dörrar,
resurser och faror, och att faktiskt klara banan. Hastighet eller antal
handlingar får inte ersätta ett sådant resultat.

**Verifierade luckor.**137:s nät kunde ignorera referensriktningen och
välja en motsatt rörelse eller upprepade svängar, inklusive10% utforskning.
De tidigare riktiga proven omfattade105/112tics eller16 beslut, inte en
avklarad bana. Motorns BFS hade också en konkret geometrisk brist: från
E1M1:s spawn(1056,-3616), sektor38, gick det raka segmentet till första
portalens mitt(1280,-2880), id150, genom solida linjer24/25. En grafkant
mellan sektorer var alltså inte en gåbar lokal väg.

**Genomförda ändringar.** Samma befintliga policy får programmerad
målvägledning för v3/v4. Samma primär-/E/B-huvud gör två verkliga
prediktioner och rankar målkompatibla handlingar. Tvingade delval skiljs
från nätprioriteringar; detta får inte beskrivas som redan inlärd
spelförståelse. Legacy v1/v2 och uttryckliga NN-diagnostikprov behåller
tidigare beteende. Vägledning använder aktuell referens, användningsavstånd
och pulser, begränsad frigörning och närstrid. Faktiska utfall krävs
fortfarande för replay. En kompletterande rättning förbjuder att C:s
syntetiska intermission-/finale-position0,0 räknas som utforskad karttile.

I gästens befintliga C-plattform tillkommer en begränsad lokal
synlighetsväg över originalets linjer/blockmap/vertices.48 nodetiketter
och en kort väg ryms under2KiB; ingen host-karta eller separat AI skapas.
Rörelsesegment prövas med svept spelar-AABB samt golv-/höjd-/24-unit-
stegkontroller. Mellanpunkter får stabila vertexhärledda identiteter.
Öppna portaler får mål på bortre sidan; stängda dörrar och användnings-
utgångar får närsidesposer inom räckvidd. Misslyckad lokal sökning ger
null, inte en obevisad riktning genom en vägg. Ammo väljs för det aktuella
vapnet. Rörliga solida objekt/fjärrströmbrytare och generell all-map-
förmåga är inte därmed lösta.

**Första faktiska resultat.** Första bildbyggningen PASS/92,752s:
559928B, memoryImageEnd1112620, koordinatkärnan oförändrad;
356217669B ägd byggscratch städades. Fyra image-/världskontroller
PASS/4,944s. E1M1 ger nu en kroppsprövad hörnpunkt, inte det felaktiga
portal-mittsegmentet; E1M2 visar en hörnreferens mot den verkliga röda
nyckeln. Det är ingen banavslutsdemonstration.

Alla36 policyfall PASS/18,511s; därefter utökades och kördes befintligt
terminal-kreditfall ensamt PASS/0,458s för den falska0,0-tile-rättningen.
Guest-Workbench44-fallskörningen hade43 PASS och en gammal UI-textassert
FAIL/36,728s. Den assertens nätval-text uppdaterades till den sannare
nätprioriteringar + målstyrda delval; berört fall PASS/1,451s. Det var
inte ett funktionellt modell-/gästfel. Oberoende färsk kodgranskning fann
utöver UI-ordvalet och tile-rättningen ingen blockerare inom policy/
credit-/waypoint-identitetsområdet; det ersätter inte spelprovet.

Det nya strikta spelprovet kräver två autonoma E1M1-avslut från samma
frysta ägda16/context16-huvud med faktisk ansluten E/B, samma handlingar
och terminaltillstånd, och verklig levelComplete från Doom. Endast
menyn startas med Enter; ingen skriptad väg, warp, fusk, SGD eller
användarcheckpoint används. Hela provet har180s väggtid och varje arm
8192 faktiska speltics. Första anropet SKIP på felplacerad befintlig
decorator rättades utan någon spelkörning. Första riktiga provet
**FAIL/95,786s**: första armen nådde8192tics utan avklarad bana; andra
armen kördes aldrig. Sista observationerna hade hälsa15 och ett
hälsomål med portalsteg11→10→12. Detta är inte godkänt banresultat.
Ägd scratch städades även vid felet. Utökad begränsad diagnos får visa
högst64 vägbyten,128 besökstupler och sista8 observationer, inte råa
RAM-/bildserier. Acceptansgränserna höjs inte för att få ett PASS.

Ett omprov med den utökade diagnosen nådde samma8192-gräns och FAIL,
inte ett nytt PASS. Verkliga ackumulerade utfall:9 kills,346 skada,
2 dödsfall,48 minskad ready-ammo,60 hälsa hämtad,5 dörröppningar,
31946,75units väg och0 banavslut.1108 beslut/2216 framräkningar och63
replaydräneringar med936 rader utfördes utan SGD. Bara ett intervall
markerades lokalt rörelseblockerat. Långa sträckor saknade i stället
referens, särskilt sektor56(197 intervall/10 återinträden). Portal195:s
sektor60/61-växling hade672→565→470→383 i avstånd och var därför inte i
sig bevis för en loop. Diagnosen skiljer dessa framsteg från borttappade
delvägar. En medikit gav hälsa6→31; därefter växlade bonusmål och
referenser blev null före senare död. Det formade belöningsvärdet var
positivt trots uteblivet banavslut och får inte presenteras som löst spel.

Ny oberoende C-granskning hittade också en konkret ofullständighet:
nav_plan stängde söknoder trots att senare upptäckta hörn utökade grafen.
En ny punkt som bara kunde nås från en redan stängd nod kunde därför
förbli onådd. S→T blockerad upptäcker A, S→A fri, A→T blockerad upptäcker
B och A→B blockerad ger felaktigt null även om S→B→T är fri. Reparation
behåller de fasta nod-/kantgränserna och riktade höjdvillkor. En
kompileringsstyrd, ägd felsökningsbild får högst16 felposter och stannar
vid första sektor56-null; den är diagnostik, inte ett godkänt banprov.

Exakt diagnos: tic862, sektor56, hälsa87, OPENLISTEMPTY med28 noder/
15 nådda/stängda/179 kantfrågor. Portal311:s generiska bortrepos
(3008,-4024) låg i nästa stängda dörr341/sektor76 (golv=tak=−24), efter
bara16units i sektor75. Fler söketiketter hade inte gjort punkten gåbar.
Reparationen exponerar först dörrens verkliga användbara framsida och
kroppsgiltiga närpos(3008,-3992). Vanlig USE öppnar dörren; inga dörrar,
nycklar eller koordinater skrivs om av styrningen. Riktad kantcache576B,
återöppnade etiketter vid hörnupptäckt och supportprövade linjeposer
behåller48/512/96-gränserna. Hälsovärdering skiljer stora påfyllningar
från enstaka bonuspoäng och väger omvägen mot en närmare utgång.
Diagnosens356247997B SDK-scratch och680482B yttre ägda artefakter städades.

Första reparerade bild561864B/memoryImageEnd1115148: fem extraherade
produktions-C/WASM-fall PASS (sen hörnupptäckt, riktad engångskantcache,
96 diagonala supportposer, finit passage, verklig hälsovärdering).
Native6: fyra image-/världsfall PASS/6,311s, två spatial-/normal-snabb-
paritetsfall PASS/44,626s, utan överlapp. Lika105 speltics gav lika
speltillstånd, exakt återladdning/inert paus/normal återritning.
Motor-only snabbmedian13,8275ms/p9519,0503ms; det är inte NN-/SGD-tid.

Strikt tvåarmsprov PASS/21,280s på denna mellanbild. Båda autonoma E1M1-
armarna slutade identiskt vid gametic1482/intermission/hälsa100/ammo42/
kills3/ingen död/verklig levelComplete, med identisk handlingshash.
199 beslut/398 riktiga primär-/E/B-framräkningar,382 vägledda delval/
16 nätprioriteringar/0 slumpval;12 replaydräneringar/192 rader utan SGD.
Råutfall per arm:3 kills/9 skada/0 dödsfall/1 målgång,5349,69units väg,
2 observerade dörröppningsutfall,9 hälsa hämtad,0 blockerade intervall.
Armtid8,440/8,321s. Policyn observerade också den verkliga målgången:
completed1, terminalbelöning99,995 och16 replayrader inklusive fem
tidigare utförda actionrader; nya terminaltangenter exekverades inte.
Källa, vikter och lärvy var exakt oförändrade; Main/användarcheckpoint
skrevs inte. Detta är programmerad målvägledning med riktiga nätanrop,
inte bevis på inlärd Doom-lösning. Före leverans kompletterades mellanbilden
med två kontinuitetsrättningar (alternativ entré i portalens bortre sektor,
vägåterkallelse vid död). Exakt slutverifiering efter dem följer här.

**Slutlig138-verifiering.** Slutbild561896B/memoryImageEnd1115180 har
oförändrad16MiB RAM/koordinatkärna. Sex extraherade produktions-C-fall
(tio funktioner) PASS, nu även faktisk bortresektor ELLER finit korsning
och döds-/nullåterställning. Färsk granskning av båda rättningarna fann
ingen blockerare. Byggning PASS/110,076s;356340891B ägd SDK-scratch
städades. Slutliga sex nativeprov PASS/51,176s, inklusive verkliga
världsreferenser, lokal hälsosyn, lika105 normal-/snabbtics, exakt
checkpoint, inert paus och normal återritning. Senaste korta engine-only-
snabbprov gav15,217ms median/25,501ms p95. Detta verifierar inte5–20ms
för varje arbete, hela AI-kedjan eller ett skyddat SGD-/valideringspass.

Exakt slutkälla körde det oförändrade strikta tvåarmsprovet på nytt:
**PASS/21,426s**. Båda avslut: E1M1/gametic1482/intermission/hälsa100/
ammo42/kills3/deadfalse/levelComplete, identisk terminal och handlingshash.
Per arm199 beslut,398 riktiga primär-/E/B-framräkningar,382 vägledda
delval/16 nätprioriteringar/0 slumpval,12 replaydräneringar/192 rader.
Råutfall:3 kills/9 skada/16 minskad ready-ammo/0 dödsfall/1 målgång,
5349,6888units gångväg,2 observerade dörröppningsutfall,9 hälsa hämtad,
0 blockerade intervall. Armarna tog8598,0603/8359,2215ms och44735299
verkliga RV32-instruktioner vardera; en riktig bild/211 markörer.
Policyn observerade verklig målgång och gav99,995 i terminalbelöning
till16 replayrader, inklusive fem tidigare exekverade actionrader.
Två terminalprediktioner kördes men deras nya tangenter exekverades inte.
Källmodell/lärvy/vikter förblev exakt oförändrade. Ingen SGD genomfördes
i detta styrprov; förbättrad inlärd spelförmåga på andra banor påstås inte.
Användarens Main/checkpoint förblev orörd och all ägd scratch städades.

Återskapande med projektets Python/installerad Node24 och redan verifierad
WAD, utan hämtad test-WAD eller användarcheckpoint:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --present60
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom_policy -q
$env:GG_DOOM_OBSERVATION_PROBE='1'
$env:GG_DOOM_OBJECTIVE_PROBE='1'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_autonomous_goal_policy_completes_real_e1m1_deterministically_from_frozen_shared_head -v
Remove-Item Env:GG_DOOM_OBJECTIVE_PROBE
Remove-Item Env:GG_DOOM_OBSERVATION_PROBE
```

De övriga sex nativefallen är GeometricDoomImageTests(3),
test_real_engine_observations_and_scripted_movement_share_current_frame_and_canonical_ram,
test_real_spatial_sweep_sees_local_item_and_actual_wall_orientation och
test_matched_fast_geometry_steps_preserve_real_gameplay_pause_and_exact_reload;
de två sista använder dessutom GG_DOOM_SPATIAL_PROBE=1 respektive
GG_DOOM_FAST_PROBE=1. Alla ligger i tests.test_game_engine_cloud_doom.
Den temporära gamla null-diagnosen kräver separat explicit
GG_NAV_DIAGNOSTIC_PROBE och ägd diagnosbild; den räknas inte som ett
godkänt banprov. Historiska mellanbilder/VM-dumpar är inte bevarade:
mellanresultaten ovan är rapportbaserade, slutkällan kan byggas om.

Begränsningar: sektorgrafen/lokalsökningen är begränsad och allmän
fjärrströmbrytar-/lift-/dynamisk-solidobjektnavigering är inte verifierad.
E1M1-provet startar från en fryst ägd ny bana, inte användarens exakta
historiska lärvikter. Samma nät används med programmerad förkunskap;
banresultatet får inte tillskrivas ny inlärning utan ett separat kvalitetsprov.
Slutändringarna behåller befintliga pauser, material, spelfiler och båda
hastighetslägena. Vanlig omstart och stäng/öppna av äldre laddat Doom
behövs för138:s frontend och nya gästinstruktioner.

Slutlig patch-/titelmetadata och det berörda Workbench-spel-/replayfallet
PASS:4 fall/2,728s; separat färsk import läser138. Det Workbench-fallet
överlappar tidigare körning och räknas inte som nytt funktionellt fall.
Rapporten är under1MiB; inga råa VM-/bild-/SDK-dumpar behålls. Main har
inte startats om och ingen ny laddad Main-markör påstås observerad ännu.
Filkatalogen skrivs och verifieras efter denna sista källanteckning.

## Patch137 — normalt spel och beräkningsstyrd snabbträning — 2026-12-12

**Avsikt.** Samma geometriska AI ska kunna spela i vanlig takt och samla
erfarenheter i beräkningstakt under lärande. Användarens mål är5–20ms per
arbete. Verkliga spelsteg, nätbeslut, bildleveranser och hela skyddade
lärpass mäts separat. Ett större tillståndsutrymme eller en animerad
rotation räknas inte som utfört lärande.

**Genomförande i samma maskin.** Doomhastighet väljer Vanligt spel eller
Snabb träning medan samma gäst kör. Snabbläget används bara med aktiv AI;
manuell inmatning/TA ÖVER återgår till normal spelklocka. Ingen ny AI,
världskopia eller separat träningsruntime införs. Samma primärnät,
anslutna kausala kunskapsmodell, erfarenhetsminne, kunskapsskydd och
checkpointbekräftelse används. Bytet dränerar aktuell operation och
bevarar CPU, RAM, spelfiler, modell och material. PAUSA gäller hela maskinen.

V4 behåller v3:s världsfakta och tillför `execution:[mode,7,frameKind]`
inom samma768B-gräns. Reserverade, förmågekontrollerade inmatningsvärden
begär snabb/normal/förhandsbild innan vanliga Doom-tangenter hanteras.
Snabbläget ger200ms simulerad tid inför nästa CPU-arbete och utför upp
till sju riktiga35Hz-speltics. Ingen ny tid krediteras under nätväntan,
paus, export, avbrott eller bara för att ett framtida steg planerats.
Utanför snabbläget finns den normala spelklockan och bildtakten kvar.

Mellan förhandsbilder körs verklig spellogik utan bildrendering och ger
en1×1-protokollmarkör med aktuella geometriska observationer. Den räknas
aldrig som visad spelbild/FPS. Förhandsbilder begärs normalt högst var250ms;
renodlade deterministiska prov stänger av dem. Fiende-/föremålssyn i
snabbläget läser aktuella thinkers, synfält och begränsade LOS-frågor,
inte gamla renderade sprites. Lokala strålar och världsreferenser kvarstår.
Aktiv wipe avslutas genom originalmotorns cleanup före växling; normal
återgång ritar det aktuella tillståndet utan ny catch-up-animation.

En ny Workbench som återläser en sparad snabb gäst kan sakna föregående
telemetri. För den befintliga verifierade Doom-tillgången väntar fysisk
inmatning därför på färsk normalbekräftelse. Äldre gäster med observation
får inga v4-kommandon; äldre manuella gäster utan observation släpps efter
två fullbordade bildgränser. Gammal telemetri och AI utan färsk observation
stoppas fortfarande. En mode-/materialväxling återkallar också färdiga
men ännu inte utförda AI-förslag, så att senare framsteg inte krediteras
en handling vars tangenter aldrig nådde gästen.

**Spelmotorprov med lika arbete.** En ägd fryst16-neurons/context4-modell
med2304 punkter körde105 verkliga speltics med samma15 fasta
tangentintervall, efter menyns wipe. Båda grenarna fick exakt samma
slutliga speltic117, position, riktning, hälsa100, ammunition47 och kills0.

| Mått | Renderad normal referens | Snabb, utan förhandsbilder |
|---|---:|---:|
| Median per sjuticsintervall,14 efter första |303,72ms|7,35ms|
|95:e percentilen|326,21ms|11,03ms|
| Första intervallet | — |9,44ms|
| Hela körningen inklusive admission/export|4898,06ms|499,93ms|
| Riktiga renderade bilder|181|1|
| Geometriska markörer|0|16|
| Utförda RV32-instruktioner|108805236|3205305|

Normala referensen använder injicerad60Hz-klocka och rendering; kvoten
är inte ett allmänt produktions-FPS-löfte.5–20ms uppnåddes här för själva
spelberäkningen med fasta handlingar. Det är inte ett mått på nätinferens,
SGD, validering, sparning eller förbättrad spelförmåga. Exakt checkpoint-
återladdning, inert paus och samma-tillstånds normal återritning PASS.
Detta prov PASS/11,060s. Fem andra distinkta slutliga image/kernel/world/
lokal-synkontroller PASS/16,340s. Den riktiga hälsopickupen behåller sin
identitet även vid renderlös v4-syn; positiv fiendesyn är ännu inte visad.

**Nätet i den verkliga sparade modellen.** Det installerade checkpointet
öppnades skrivskyddat en gång per prov med stabil filidentitet och64MiB-
tak.746513B lästes till ägd ArtifactBudget-scratch, aldrig tillbaka till
användarens fil. Samma primärvikter, anslutna E/B- och kausala vikter samt
sex kunskapsankare kopplades till en privat ny v4-gäst. Modellen hade122
primärneuroner/context16/6624 punkter/18217 primärsteg samt kausal
width16/layers4/heads2/FFN166/context32/rank16/691 kausala steg. Endast
menystarten styrdes av provet. Därefter kördes16 produktionspolicybeslut,
32 riktiga scoped framräkningar och105 verkliga speltics. Vikter, källa
och tidigare gäst-RAM förblev exakt oförändrade; ingen SGD utfördes.
Beslutsvägen kör primärhuvudet med delade E/B-bytefeatures. De fyra
kausala transformerblockens vikter bevaras/admitteras men en full kausal
transformerframräkning utförs inte av denna spelpolicy. Dess tid eller
generell språk-/AI-träningstakt får inte tillskrivas detta prov.

En konkret dubbelkontroll hittades i beslutets kopieringsväg:
`cloneModel→validateModel` observerade hela tensorbanken, varefter
`cloneMatrix` observerade samma bank igen innan den kopierades. Endast
det privata predictorscopet kopierar nu direkt efter den oförändrade
fullständiga kontrollen, före scen-/metadatakopiering. Detta är en
begränsad operation, ingen beständig parametercache eller publik flagga
för att hoppa över kontroller. Vanliga codec-data får exakt samma
tensorbeskrivning och oberoende sidkopior; exotiska accessorer/kopierings-
hooks behåller den gamla kopieringsvägen. Alla dynamiska geometriska
INPUT/HIDDEN/OUTPUT-skrivningar och återläsningar kvarstår.

Granskningen hittade två verkliga nya risker innan slutleverans: en egen
scen-array-slice kunde mutera padding efter admission, och en egen
pages.every kunde köras av den nya villkorskontrollen för snabbkopian.
Den första använder nu ursprunglig kontrollerad fallback; den andra
anropas aldrig eftersom kontrollen använder arrayens intrinsics.
Exakta regressioner, korrupt padding/alias, källmutation och lika utdata
täcks. Sex fokuserade predictortestmetoder PASS/2,044s, varav tre nya och
tre tidigare parity/lifetime/ownership-fall. Oberoende slutgranskning av
den rättade koden fann ingen kvarvarande blockerare inom detta område.

Före kopieringsoptimeringen gav ett första prov35,763ms median/51,177ms
p95 för15 hela NN+motorintervall. Ett instrumenterat omprov gav43,028/
48,305ms; dess två faktiska framräkningar tog sammanlagt13,130/18,459ms,
hela predictorscopet26,209/47,350ms och residualen för förberedelse/kopia/
cleanup12,168/29,778ms. Policyarbete utanför scopet var0,185ms i median.
Skillnaden mellan körningar redovisas, inte göms genom ett valt snabbaste
resultat. Hela körningarna inklusive admission/export tog1276,893 och
1303,328ms. Proven PASS/5,373s respektive5,490s är samma unika testfall.
Den första felaktiga sökvägsuppslagningen gav uttrycklig SKIP utan att
läsa ett checkpoint och rättades till CloudStores befintliga katalog.

Slutligt omprov efter kopieringsrättningen PASS/5,483s på samma sparade
storlek/topologi/steg: hela NN+motorintervallet45,642ms median/46,839ms
p95; nätinferens26,815/62,427ms, två framräkningar sammanlagt14,921/
28,242ms och residual kopia/förberedelse/cleanup11,116/33,358ms.
Hela körningen tog1346,371ms, varav admission293,704ms, kernel121,862ms,
beslutsväntan434,698ms och export284,673ms. Utfall och sex väntande
erfarenhetsrader var desamma. Hela den leasade källvyn, vikter, seed,
RNG och steg jämfördes exakt och var oförändrade. Ingen allmän
väggtidsvinst av den borttagna dubbla tensorobservationen är visad i
dessa korta prov;5–20ms för hela primärbeslutet är fortfarande inte
uppnått. Alla tre746513B-provens ägda råkopior städades,2239539B totalt.

I det instrumenterade provet valdes24 handlingar genom modellval och8
genom befintlig utforskning. En ny tile och sex väntande erfarenhetsrader
observerades; kills/skada/ammunition/banavslut/död och uppmätt nyckel-/dörr-
eller resursframgång var0. Detta visar utförda och observerade beslut,
inte bättre spelresultat eller godkänd inlärning. Hela skyddade SGD-/
kunskapskontroll-/sparningspass har inte demonstrerats på5–20ms.

Återskapa med `GG_DOOM_OBSERVATION_PROBE=1`,
`GG_DOOM_CURRENT_MODEL_PROBE=1` och
`-m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_current_checkpoint_ai_fast_turns_keep_actual_weights_and_measure_whole_decisions -v`.
Varje framtida körning läser då aktuell sparad version. Råkopiorna från
dessa historiska prov är städade; resultaten är rapportbaserade, inte ett
bevarat exakt historiskt användarcheckpoint. Ingen syntetisk modell ersatte
det verkliga nätet när mätningen gjordes.

**Klockgräns och byggning.** Spelplattformen ackumulerar nu ECALL11:s
32-bitars millisekunddeltan till sekunder/rest i befintlig gäst-RAM.
Åtta fasta wrap-/carry-vektorer kör samma hjälpfunktion i verklig RV32 vid
start. Doom-motorns egen ändliga32-bitars spelticgräns utökas inte här.
Den oförändrade koordinatkärnan används. Slutlig doom.bin är547960B,
memoryImageEnd1099536 (+2080/+2116B från136).

Första compilerhämtningen nådde180s-gränsen och misslyckades; en identisk
långsam omhämtning avbröts. Dessa räknas inte som lyckade byggningar.
Endast den redan hash-/storlekslåsta compilerhämtningen får nu600s;
övriga hämtningar behåller180s. URL, hash,79163968B-tak och512MiB/10GiB
ArtifactBudget är oförändrade. Slutlig byggning PASS/364,118s och dess
356030718B ägda scratch städades. Även tidigare ofullständiga hämtningar
städades; ingen exakt sammanlagd bytebesparing för dem hävdas. Ingen SDK,
WAD, råmodell, bildserie eller stdoutdump behålls i källträdet.

**Kontroller och återskapande.** Installerad Node24 och projektets Python
används. Källversion:137, PureDOOM355cfbd och v4. Alla kommandon
nedan använder `.\.venv-windows\Scripts\python.exe -X utf8 -B`:

- `-m unittest tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_doom_policy -q`:
  den ursprungliga slutkörningen42 PASS/16,794s. Därefter tillkom ett
  äldre-manual-fall; dess tre berörda handoffkontroller PASS/0,680s.
  Totalt14 clock-/29 policyfall finns; överlappande omkörningar räknas inte
  som nya fall.
- `-m unittest tests.test_game_engine_cloud_guest_workbench -q`:
 43 PASS/28,114s efter race-rättningen. Ny fresh-owner-regression plus
 fyra befintliga mode/material/pause-fall PASS/3,200s. Nu44 fall; nya
 fixturet är en ägd IWAD-header + nollor av rätt storlek, ingen Doom-kopia
 eller spelprestandademonstration. Sparad faktisk mode1→ny Workbench→
 fysisk tangent65 kräver mode0-bekräftelse och förbrukar tangenten en gång.
- `-m unittest tests.test_game_engine_cloud_guest_kernel tests.test_game_engine_cloud_geometric_workbench -q`:
 111 fall,110 PASS/1 uttrycklig original-C-SDK/header-SKIP/75,725s.
- Predictorns sex riktade fall körs från
 `tests.test_game_engine_cloud_geometric_computer.RelationCloudGeometricComputerTests`:
 `test_primary_predictor_admitted_copy_observes_tensor_once_and_owns_captured_matrix`,
 `test_primary_predictor_admitted_copy_keeps_padding_alias_and_coordinate_rejections`,
 `test_primary_predictor_admitted_copy_retains_old_observer_for_custom_scene_copy`,
 `test_primary_predictor_scope_matches_independent_dependent_predictions_exactly`,
 `test_primary_predictor_scope_bounds_lifetime_concurrency_cancellation_and_budget`
 och `test_primary_predictor_scope_owns_inputs_and_prepares_one_coordinate_operation`.
 De tre sista är tidigare fall och räknas inte igen vid upprepningar.
- `GG_DOOM_OBSERVATION_PROBE=1`, `GG_DOOM_FAST_PROBE=1` och
 `-m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_matched_fast_geometry_steps_preserve_real_gameplay_pause_and_exact_reload -q`
 återskapar det matchade motorprovet ovan med redan installerad verifierad
 WAD, utan hämtning. `GG_DOOM_SPATIAL_PROBE=1` aktiverar befintligt
 `test_real_spatial_sweep_sees_local_item_and_actual_wall_orientation`.
- `tools/build_geometric_doom.py --present60` återskapar den låsta v4-bilden.

Oberoende kodgranskning av clock/C samt ny-ägare-handoff fann ingen
kvarvarande blockerare. Användarens Main har inte startats om eller
modifierats av proven. En vanlig omstart behövs för137; äldre laddat Doom
stängs/öppnas därefter för att använda v4-koden.

Slutlig patch-/titelmetadata: tre fall PASS/0,876s och en separat färsk
import läser137. Den redan körande Main-processens markör ändras inte av
diskändringar;137 har inte observerats i Main före vanlig omstart.
Filkatalogen skrivs och verifieras efter denna sista källanteckning.

## Patch136 — samma AI använder spelmotorns världsreferenser — 2026-12-11

**Avsikt och senare förtydliganden.** Användaren vill ge AI:n referenser
från den spelvärld som samma maskin redan kör, så att den kan använda mer
än kamerabilden.135:s begränsning till lokalt synliga objekt ersätts därför
av tillgång till auktoritativa referenser från hela den laddade banan.
Under arbetet förtydligas vanliga spel, any% och100% som önskade mål.
Vanligt spel ska vara en flexibel blandning där samma AI väljer information
och delmål. Användarens »medvetande« avser denna självständiga prioritering.
Det är inte ett belägg för subjektiv upplevelse.136 levererar världs-
referenser och observerbara prioriteringar; speedrun-/100%-lägen eller
motsvarande framgång har inte implementerats/verifierats som färdiga lägen.
100% behöver även korrekta separata kills/items/secrets-acceptanskriterier.

**Fakta och faktiskt genomförande.** Spelmotorn äger redan sectors/lines,
thinkers, objekt och sex kort/skallnycklar i samma geometriska gästs RAM.
Den nya C-frågan läser dessa befintliga strukturer. Ingen kopierad värld,
host-karta, separat AI eller ny runtimefil läggs till. En28KiB arbetsyta
för kö/djup/första-portal/saknade-nycklar stöder högst4096 sektorer; linjer
begränsas till65535 och thinkergenomgång till8192. Sökningen visar sin
täckning när gränserna nås i stället för att påstå att allt är genomsökt.

V3 behåller fem aktuella lokala väggstrålar/synliga entiteter och tillför
två strikta arrayer inom768B: `world` har sektor-/linje-/fiende-/föremåls-/
utgångstriggerräkning, aktuell nollbaserad sektor, verkliga sex nyckelbitar,
täckningsbitar och mätt speltic. `reference` skiljer nästa dörr/portal från
slutmålet, med relativ riktning/avstånd, identiteter, önskad/saknad
nyckelfärg och portalsteg. Ett osynligt mål blir aldrig ommärkt »synligt«.
Kart-/objektsökningen uppdateras efter sju tics eller ändrad sektor/karta/
nycklar. Referensens riktning/avstånd räknas ändå mot den aktuella posen
vid varje observation. Sampletic/ålder gör den cachade urvalstidpunkten
synlig. Nyckelinnehav normaliseras till verkliga färgförmågor i nätindatan,
medan råa sex bitar bevaras i faktaunderlaget.

Sektorsökningen återanvänder `sector->lines` och faktiska öppningar/manuella
dörrar. Den föreslår en möjlig portal, inte en bevisad kroppssvept rutt.
Icke-konvexa/delade sektorer, hissar och fjärrströmbrytare är kvarvarande
begränsningar. Bit4 betyder att den begränsade grafens arbetskö blev klar,
inte att alla sektorer nåddes eller att banan är löst. E1M8:s faktiska
sector.special11 räknas som finalmål och får företräde framför hälsa/ammo
när spelaren är i den sektorn. Både lokal och global fienderäkning använder
samma levande shootable COUNTKILL-eller-MT_SKULL-regel. Inga muterande
`P_CheckPosition`/`P_TryMove` används för att gissa nåbarhet.

**Samma näts val och lärande.** Samma16-symbolers primärhuvud väljer m/n/p:
synlig strid, världsreferens eller utforskning. Saknas synlig fiende men
finns en världsreferens väljer det mellan n/p. En `r`-markör skiljer
världsreferensen från den lokala bilden; ett av de befintliga24 tecknen
kodar nyckelfärgförmåga + uppmätt rörelse i samma kontext. Fokus, mål och
världsfakta visas. Vid v3 tvingar en synlig låg-resurs-pickup inte över
alla fokus till hälsa; nätet kan välja strid, referens eller utforskning.
Motorn föreslår fakta/delmål, nätet väljer handlingen. Det är ingen
förskriven tangentsekvens, ny modell eller dold direktstyrande spelbot.

Lärandet får0,001 per grad nytt bästa uppmätt riktningsläge (max45 per
intervall),2 per faktisk ny färgnyckelförmåga och0,5 för samma dörrs
observerade closed-door→portal-förändring med minst24 units ökad lokal
klarering. Detta kompletterar135:s verkliga avstånd/hälsa/utfall. Spår,
identiteter och nya bästa-värden gör att rotation bort/tillbaka, paus,
nytt mål, respawn eller ny karta inte skapar samma framsteg på nytt.
En referens eller föreslagen handling ger inga framgångsetiketter innan
handling och observerad förändring. Kort/skalle av redan ägd färg ger
inte ännu en ny färgförmågebelöning.

Referensmasken kan beskriva en senare låst dörr eller färgen på nyckeln att
hämta. Den får därför inte felaktigt förbjuda USE på en omedelbar vanlig
dörr. Saknad nyckel begränsar USE bara där en enportalig exit-dörrreferens
knyter kravet till den dörren; längre/key-goal-referenser tillåter ett
försök utan att påstå att dörren därmed öppnats.16 rader/8KiB, alla sex
kunskapsområdens och kausala/historiska kontroller, samma gäst-RAM/spelfiler
och exakt checkpoint-ACK före behållen förbättring kvarstår.

**Verkliga spelbevis.** Installerad Node24/projektets Python och redan
installerad verifierad IWAD användes i ArtifactBudget-miljöer, aldrig Main
eller användarens checkpoint. Den nya E1M1-faktan är85 sektorer/475 linjer,
6 levande fiender/52 föremål/1 utgångstrigger, nycklar0 och täckning7.
Synlig fiende och lokalt mål var båda null men en portalreferens pekade
mot den verkliga osynliga utgången med20 portalsteg. En teststyrd vanlig
gästinmatning `idclev12` bytte endast den ägda testgästen till E1M2:
200 sektorer/1033 linjer,41 fiender/106 föremål och en global referens mot
den verkliga röda nyckeln. Nyckelinnehavet var fortfarande0; mask4 beskrev
målnyckeln, ingen nyckel hittades på i spelarens inventarie. Oberoende
IWAD-läsning bekräftade banans enda nyckel som redcard/thing13.

En första strikt E1M2-kontroll misslyckades därför att reservnyckelgrenen
skickade mask0. Den räknades inte som PASS. Grenen rättades och slutlig
binär testades på nytt. Slutliga fem distinkta image/kernel/world-/lokal-
synkontroller PASS/17,982s. Ett senare skärpt samma-tic/urvals-cacheprov
kördes om ensamt PASS/3,476s (inte ett sjätte unikt fall): referensen ändras
med aktuell pose trots samma cacheurval och waypoint. Den lokala704-frame-
kontrollen verifierade åter en synlig hälsopickup med stabil identitet,
faktisk framåtstall/front16 och riktning/strålförändring. Positiv lokal
fiendesyn är fortfarande inte demonstrerad i realprovet.

Samma befintliga frysta primär16/delade E/B-huvud spelade sedan252 riktiga
Doom-frames med16 nätbeslut/32 inferenser och manuellt övertagande:
PASS/7,543s.13 verkliga tangenttryck, ändrad x/y och släppt AI-tangent
verifierades. Ingen inlärning/adoption/Main-skrivning gjordes i provet.
Detta bevisar inkopplad referens och styrning, inte bättre vinstfrekvens,
speedruns,100%, subjektivt medvetande eller60Hz.

**Återskapande och funktionella kontroller.** Källversion: disk136 med
PureDOOM355cfbd och v3. Kommandon använder
`.\.venv-windows\Scripts\python.exe -X utf8 -B`:

- `-m unittest tests.test_game_engine_cloud_guest_kernel tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_cloud_geometric_workbench -q`:
 150 fall,149 PASS/1 uttrycklig original-C-SDK/header-SKIP/105,685s.
  SDK-skip är inte PASS och något sådant rendererprov hävdas inte här.
- `-m unittest tests.test_game_engine_cloud_doom_policy -q`:
 29 PASS/14,144s. De sista avgränsade användarstyrningarna verifierades
  därefter i endast berörda befintliga fall: längre väg-/önskad-nyckelmask
  blockerar inte fel dörr PASS/0,625s; verkliga tre primärhuvuden kan under
  hälsa1/ammo0 välja strid, hälso-referens respektive utforskning
  PASS/0,494s. Ingen föreslagen prioritet blir en framgångsetikett.
- Sex fokuserade parser/compiled-ägarskaps-/v1/v2/v3-fall PASS/1,461s,
  överlappande med den breda körningen. V3 har exakta19 fält, sektorn är
  nollbaserad eller−1, referens/samplingsgränser ägs och kontrolleras,
  partiell täckning går inte att misstolka som fullständig, och nästlade
  callbackarrayer kan inte ändra kanonisk RAM/källa.
- Riktiga världsprov: `GG_DOOM_OBSERVATION_PROBE=1` och
  `-m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_real_engine_observations_and_scripted_movement_share_current_frame_and_canonical_ram -q`.
  Lokal704-frame-regression har dessutom `GG_DOOM_SPATIAL_PROBE=1` och
  `test_real_spatial_sweep_sees_local_item_and_actual_wall_orientation`.
  Nätprovet heter
  `test_existing_shared_head_selects_real_doom_actions_after_scripted_menu_setup_and_manual_stop`.
  Image/kernelkontroller finns i `GeometricDoomImageTests`.

Ingen summerad unik totalsiffra skapas från överlappande omkörningar.
Vanligt spel är nu styrt av nätets valbara referens/strid/utforskning;
any% och100% är uttryckligen noterade kommande mål, inte färdiga nya
valbara spellägen. Full fysisk ruttkontroll och oberoende förbättrad
spelförmåga är öppna frågor trots fullständig begränsad motorgenomgång.

**Lagring och leverans.** Byggkommando
`python -X utf8 -B tools/build_geometric_doom.py --present60`.
Första och slutliga tillfälliga pinnade kompilatormiljön använde355987503
respektive355986107B och städades, tillsammans711973610B återlämnade.
Varje miljö höll egen512MiB-budget; inga SDK-/källträd eller råa modeller/
stdout-dumpar behålls. Slutbygget tog208,531s inklusive nedladdning/extrahering.
Aktiv doom.bin545880B (+7488 från135), memoryImageEnd1097420 (+36252);
befintlig geometry_cpu.wasm/json är oförändrade. Bara aktiva källor,
artefakter och befintliga testfiler/denna rapport behålls. Annan testdata
och användararkiv rördes inte. Oberoende färsk slutgranskning hittade inget
blockerande fel i C/JS/parser. Disk136 kräver vanlig omstart och äldre
laddat Doom behöver stängas/öppnas för v3; Main har inte startats om eller
påståtts ändrat laddad markör. Samma befintliga väg bevarar lärda vikter,
material och namngivna spelfiler.

Slutlig patch-/startfrysnings-/titelkontroll3 PASS/0,879s och separat färsk
import läser136. Filkatalogen skrivs och verifieras efter denna anteckning.

## Patch135 — koppla omgivning och lokala mål till samma AI — 2026-12-11

**Ursprunglig avsikt.** Användaren bekräftar att134 spelar kontinuerligt,
men ser inget grepp om mål, kanter eller omgivning. Att samma maskin kör
hela spelmotorn betyder inte att dess neurala beslutsindata automatiskt
innehåller motorns geometri. Reparationen ska koppla befintliga funktioner
och samma nät till informationen, utan återställning eller separat spelbot.

**Verifierad lucka.**134 reducerade synen till åtta medelljusfält och
status-/koordinatsiffror. Det fanns ingen blickriktning, väggklarering eller
riktning till en fiende/dörr/utgång i nätets indata. Dess positiva16-raders
replay kunde också fyllas av äldre0,095-nyhetsrader som helt uteslöt nya
svagare men användbara rumsliga framsteg. Ett generiskt huvud kunde välja
tomgång genom hela provet; snabb inferens löser inte dessa informationsluckor.

**Implementerat i befintliga vägen.** Gästens C-kod producerar v2-telemetri
omedelbart före motsvarande bild: gamla fält plus vinkel, fem avstånd i
ordningen vänster90/45°, framåt, höger45/90°, närmaste synliga fiende samt
lokal dörr/utgång/nyckel/hälsa/ammunition. Linjer provas av motorns egna
P_PathTraverse/P_LineOpening med öppning,24-unit-steg och avsatskontroll.
Objekt kommer från aktuellt renderade kandidater med motorns siktkontroll:
högst fyra fiender och fyra föremål prövas. Ingen kartomfattande utgångs-
eller rutt-orakel används. Strålarna är mittlinjemätningar; ett fritt värde
bevisar inte att hela spelarens bredd ryms. Avstånd till objekt använder
motorns approximativa plana avstånd, relativ positiv vinkel betyder vänster.
Fiende/target kan vara null om inget sådant observeras.

Den lilla spatiala cachen ligger i gästens befintliga RAM och gäller en
verklig speltic/pose/karta/vy. Identiska60Hz-presentationer upprepar inte
fem strålar för samma35Hz-tillstånd. En hashbunden, verifierad transform av
det pinnade PureDOOM-huvudet knyter renderade sprites till sina faktiska
gästobjekt med512B fast pekarutrymme. Inga hostpekare läses/gissas som
världstillstånd. Target har lokal identitet för säkra avståndsjämförelser.
v2 är strikt högst768B. Parsern äger nästlade arrayer och avvisar även
Unicode-escapade dubbla JSON-nycklar; gamla v1 accepteras utan påhittad syn.

Samma16-symbolers primärnät får fas, mål, resurser, föregående handling,
faktisk rörelse och alltid fem aktuella väggstrålar samt en relativ entitet.
Nätets m/n/p-fokus väljer fiende/lokalt mål/utforskning, med synliga akuta
resursbehov i målindatan. Näravstånd kodas runt16/24/48/64/96 units, inte
grova128-/256-unit-buntar som sammanblandar vägg24 med fri passage120
eller dörr32 med dörr200. Alla mål/fokus delar samma vikter och två-
prediktionsoperation från134. Affordansmasker tar bort nära blockerad
framåtrörelse, skott utan observerad fiende/ammunition och oanvändbar USE;
det är ingen ruttväljare. Vid aktivt v2-spel väljer nätet en faktisk handling
i stället för tomgång. Menyer, PAUSA, manuell kontroll och v1 bevaras.

Nytt bästa avstånd till samma observerade target-id/kind ger högst32 units
framsteg per intervall ×0,002; återvunnen hälsa ger0,1 per poäng. Uppmätt
fastnad rörelse kostar0,02. Ingen extrabelöning ges bara för högre aktuell
vapenammo, som kan bero på vapenbyte. Högst tre faktiskt utförda beslut
får diskonterad positiv kredit. Kart-/livsövergångar baslinjeras och menyer/
interna handoffs får inte skapa falska utfall. Best-distance-tabellen har
högst64 poster, ingen växande historik; att gå bort och tillbaka eller
träna/återuppta förnyar inte samma framsteg.

Samma ägda replay reserverar nu två platser per rumslig roll, totalt
fyra garanterade platser när exemplen finns. Övriga platser prioriterar
starkare verkliga utfall. Testet genererar fyra faktiska nya0,059-rader via
nätstyrda RAM-trajectories och visar att de når SGD-urvalet trots fullt
äldre0,095-replay. Sällsynt10-poängsutfall och användarmaterial bevaras.
16 rader/8KiB, alla kunskapsskydd, samma CPU/RAM/spelfiler och ACK före
behållen förbättring kvarstår. Detta är positiv utfallsvald korsentropi
med kort kreditspår, inte full negativ-advantage-RL eller tränad banplanering.

**Verkliga prov och deras praktiska gränser.** Allt kördes i ägda temporärer
med installerad Node24 och projektets Python; Main och användarmodellen
lästes/skrevs inte. Källa: disk135, pinnad PureDOOM355cfbd, ny doom.bin
538392B (+4512), memoryImageEnd1061168 (+5128). Samma geometry_cpu.wasm/
manifest är oförändrade. Byggkommando:
`.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --present60`.
Byggverktyg/källheader levde i ArtifactBudget-scratch,128,962s;355830679B
städades. Endast aktiva gästbinären/manifestet och befintliga källor/prov
behålls. `--output` binder bara en redan verifierad kernel i sin faktiska
utmatningskatalog, aldrig en saknad fil i en annan destination.

- Faktisk E1M1: ursprunglig vinkel90°, väggavstånd138/693/736/407/138.
  Efter sju framåttics162/671/717/407/163.77 dubbla presentationer gav
  exakt samma spatiala värden inom samma tic. Kanonisk RAM och lärda vikter
  bevarades; telemetri/rörelse + tre image/kernelkontroller4 PASS/4,476s.
- En avgränsad utforskande fienderutt missade avsedd korridor och nådde
  ingen fiende/target under764 frames/400 tics/24,665s. Dess positiva
  acceptanskriterium underkändes och räknas inte som PASS. Den efterföljande
  behållna regressionen avgränsas uttryckligen till föremål/vägg/riktning:
 704 frames/365 tics, verklig synlig hälsa vid tic349 med42°/580 units,
  stabil identitet över flera tics, faktisk framåtstall och frontavstånd16.
  **PASS/21,587s**. Positiv fiendedetektion i ett riktigt spelprov är kvar
  som okänd; parser/nätväg har testade RAM-fiender. Reproduktion:
  `GG_DOOM_OBSERVATION_PROBE=1`, `GG_DOOM_SPATIAL_PROBE=1`, sedan
  `python -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_real_spatial_sweep_sees_local_item_and_actual_wall_orientation -v`.
- Befintligt fryst16-primärhuvud med aktiv delad E/B gjorde16 riktiga
  modellbeslut/32 inferenser i Doom och manuellt övertagande PASS/14,856s.
  Före sista tomgångsreparationen ändrades inte x/y i detta prov; det är
  inte ett bevis på gångförmåga eller förstådda mål.
- Efter tomgångsreparationen jämfördes tre seeds42/12345/20261204 från
  samma ägda spel-/näthuvud med112 tics/264 frames/32 inferenser per arm.
  Referensen är bevarad v1-observation i samma nuvarande controller, inte
  en historisk133/134-källcheckout. Gångsträcka v1/v2:50,63/97,93;
 57,76/0;0/148,33 units. Ammunitionsminskning7/0,6/0,6/0. Kills, skada,
  död och banavslut0 i alla sex armar. Blandat rörelseresultat, ingen
  verifierad vinstförmåga. Väggtider och instruktionsarbete skiljer sig,
  så ingen FPS-/hastighetskvot hävdas. **PASS/52,078s**. Kommandot är
  `GG_DOOM_OBSERVATION_PROBE=1`, `GG_DOOM_POLICY_OUTCOME_PROBE=1`,
  `python -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_three_seed_policy_outcomes_from_one_frozen_real_level_head -q`.

**Funktionell verifiering.** Körningar överlappar; ingen summerad unik
PASS-siffra konstrueras. Guest-kernel + guest-WB + geometric-WB:145 fall,
144 PASS/1 explicit SDK/header-SKIP/145,105s. Efter parserhärdning gav de
tre nya spatiala parser/ägarskap/PAUS-fallen PASS/1,291s och fem gamla
besluts-/backpressurefall PASS/2,105s. Original-C-renderauditens saknade
transienta compiler/header är inte ett PASS. Hela Omni/codec50 PASS/
16,352s efter replay-ändringen. Slutlig policyfil efter näravstånd,
replaykvot och tomgång23 PASS/13,517s, där nio nya spatiala fall ingår.
Sista image/kernel-bindning3 PASS/0,600s. Reproduceras med
`python -X utf8 -B -m unittest` och respektive modul
`tests.test_game_engine_cloud_guest_kernel`,
`tests.test_game_engine_cloud_guest_workbench`,
`tests.test_game_engine_cloud_geometric_workbench`,
`tests.test_game_engine_cloud_omni`,
`tests.test_game_engine_cloud_model_codec`,
`tests.test_game_engine_cloud_doom_policy`; verkliga spelprov kräver de
uttryckliga flaggorna ovan. Inga råmodeller, stdout-dumpar eller SDK-träd
behålls. Övriga gamla testdata/användararkiv rördes inte.

**Leverans.** Slutlig patch-/startfrysnings-/titelkontroll3 PASS/1,135s;
separat färsk import läser135. Filkatalogen skrivs och verifieras efter denna
anteckning. Diskmarkör135 kräver vanlig omstart; Main har inte startats
om eller påståtts bytt markör. Äldre laddat Doom fortsätter accepteras som
v1 men behöver stängas/öppnas efter omstart för nya gästbinären/sensorerna.
Detta använder samma befintliga stäng/öppna-väg med bevarade lärda vikter,
material och namngivna spelfiler. Strategisk planering, högre oberoende
spelförmåga, positiv fiendedetektion i realprovet och60Hz återstår att visa.

## Patch134 — längre AI-spel, billigare beslut och nya riktiga lärförsök — 2026-12-11

**Avsikt och beslut.** Användaren bekräftar att samma AI spelar Doom och
begär bättre/snabbare spel samt fortsatt körning tills PAUSA; tre omstarter
av AI-styrningen hade krävts. Fortsätt från befintlig geometri, nät, minne
och checkpoint. Ingen återställning, separat spel-AI eller ny modellfil.

**Fynd och ändringar.** Den uttryckligen startade produktionspolicyn hade
ett avsiktligt tak på256 beslut/120s. Den använder nu `untilPause:true`;
diagnostikens ändliga standard kvarstår. PAUSA, manuell tangent, stängning
och fel tar fortfarande över och släpper AI-tangenter. Enhetstest gör300
beslut efter över300s simulerad tid och fortsätter tills explicit stopp;
detta är ingen uppmätt flertimmars Doom-körning i Main.

Ett sensorval följt av ett handlingsval ersätter två sensorval där det
andra helt skrev över det första. Två beroende prediktioner delar nu en
privat, strikt livstidsbegränsad `withPrimaryPredictorAsync`-operation.
INPUT/HIDDEN/OUTPUT projiceras och läses geometriskt; källan ändras inte.
Gäst-RAM/assets kopieras inte per prediktion, inget avkodat viktcache eller
andra nät sparas. Operationen öppnas först för ett faktiskt beslut, inte
överhoppade bildrutor/träningsgränser. Konkurrenta/rymda anrop avvisas,
pågående arbete dräneras vid fel/avbrott. Beslutstid omfattar förberedelse,
prediktioner och avslut; enskild forward-tid redovisas separat. Oförändrade
hållna tangenter ger inga onödiga upp/släpp-händelser. Besökta rutor överlever
en intern träningspaus, men återställs vid verklig ny bana/liv; spawn ger
inte falsk nyhetsbelöning när man står stilla.

Avvisad SGD behöll tidigare samma RNG och kunde därför välja samma enda
träningsrad igen trots många anrop. Sökningen väljer nu uttryckligen en
verklig sparad rad, prövar0,01/0,005/0,0025 och växlar sensor/handlingsrader.
Alla sparade rader används för replay-fit, följt av samma oberoende64-
symbolpanel,24/12/6 språk-/förmågepaneler och historiska ankare. Verkligt
sparad förbättring räknas först efter exakt ACK. Sökningen fortsätter på
befintliga erfarenheter även utan nya positiva utfall. Övningsminnets16
rader/8KiB ändras inte; minsta utfallsvärdet ersätts först, inte blint äldsta
raden. Därmed kan ett sällsynt starkt kill-/banutfall överleva svag nyhet.
Inga nya etiketter uppfinns när nya utfall saknas.

Utan ändrade vikter, replay eller kapacitet kan en avvisad träningsgräns
publicera aktuell CPU/RAM i samma arbetsminne utan att serialisera hela
gästen till disk. Högst sju sådana gränser skjuter upp skrivning; den åttonde
skriver genom befintlig writer/ACK. Filcommit, ny replay, behållen inlärning,
material och PAUSA använder samma hållbara sparning. En paus som anländer
efter RAM-publicering sparar även då den senaste CPU:n. Sparfel/osäker ACK
räknas inte som inlärning och startar ingen automatisk om-/överskrivning.

**Mätningar, separerade källor och begränsningar.** Installerad Node24 och
projektets `.venv-windows` användes; källan är disk134, Doom/Wasm-binärerna
är oförändrade från133. En faktisk fryst H119/context16-källa med18069
primärsteg,689 kausala steg och aktiv E/B mättes med12 beslut per ABBA-arm:
två oberoende forwards medel47,04/45,87ms, samma två i operationen15,93/
14,13ms, matchad kvot3,09×. Sex exakta sannolikhets-/svars-/hidden-/logit-
jämförelser passerar; källan oförändrad, ingen adoption. Den gamla separata
tre-forward-arbetsmängden gav76,31ms men har annan sensorsemantik och får
inte användas som en extra matchad hastighetsvinst. Render, Doom, träning
och checkpoint ingår inte i dessa forward-tider.

En tidigare fryst källa med18065 primärsteg gav ingen godkänd standard-
enstegsvinst i replay-provet. En senare separat källa med18068 steg gav48
privata förslag från16 verkliga rader × tre hastigheter: alla förbättrade
replay-fit,11 klarade även de oberoende symbol-/kausala kontrollerna och37
stoppades av symbolskyddet. Privata historiska symbolankare initierades från
den aktuella frysta kontrollen, som vid färsk controller; Mains befintliga
privata ankare var inte tillgängliga. Källorna skiljer sig och detta är
inte ett matchat före/efter-utbyte, inte11 verkliga Main-adoptioner och inte
bevis på högre vinstfrekvens i spelet. De kausala panelerna var exakt lika.

Riktigt Doom jämfördes från samma ägda frysta banhuvud för seeds42/12345/
20261204,112 speltics/264 bilder per arm. Referensen rekonstruerar öppet
133:s tre policybeteenden i nuvarande skal; det är ingen komplett gammal
källcheckout. Båda använder oberoende forwards i detta prov, inte den nya
operationen. Nätanrop144→96, tangenttryck83→40. Kills, skada, död och
banavslut var0 i samtliga armar. Gångsträcka gammal/ny31,93/50,63;
0/57,76;0/0 units. Shaped return−0,145/−0,035;−0,135/−0,035;
−0,135/−0,135. Väggtid blandad:5325/4780,4876/4929,4926/6248ms och
instruktionsarbete skiljer sig. Första armen kan överlappa ett kort
funktionstest; ingen övergripande FPS-/hastighets- eller vinstförmågekvot
hävdas. Main spelades, startades eller skrevs inte av dessa prov.

**Kontroller och återskapande.** Berörda körningar överlappar; siffrorna
nedan summeras inte till en påhittad unik total:

- Första Omni/codec/WB/guest/policy-körningen165 PASS/89,073s.
- Core utan tre äldre historiska timingbenchmark + guest/policy127 PASS/
  63,024s. Core omfattar exakt utdata, delade vikter, operationens avbrott/
  ägarskap och befintlig gästsammanfogning. Senare kommentarändringar ändrar
  ingen Core-logik.
- Efter sista periodiska checkpoint-ändringen hela
  `python -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_workbench -q`:
  **39 PASS/32,927s**. Ägd140-frame-fixtur gör åtta oförändrade avvisade prov,
  skjuter upp exakt sju checkpointskrivningar och skriver vid åttonde plus
  HALT. Separat PAUS efter första defer sparar exakt senaste CPU/RAM/session.
  Fixturerna är gränssnittsprov, ingen uppfunnen Doom-prestanda.
- Riktig installerad Doom-policy med16 beslut/32 nätanrop PASS/6,795s;
  tre-seed-prov PASS/33,622s. Det senare reproduceras med
  `GG_DOOM_OBSERVATION_PROBE=1`, `GG_DOOM_POLICY_OUTCOME_PROBE=1` och
  `python -X utf8 -B -m unittest tests.test_game_engine_cloud_doom.GeometricDoomObservationTests.test_three_seed_policy_outcomes_from_one_frozen_real_level_head -q`.
- Fasta Qt-inspektorn med verkliga kausala pass/primärprov/PAUS PASS/14,084s:
 77 rader,0 scrollförskjutning, verifierade geometriska registerobservationer.
  Offscreen/software, ingen påstådd Main-/FPS-observation.
- Matchat avläsningsprov kan återskapas mot då aktuell stabil checkpoint:
  `python -X utf8 -B -c "from tests.test_game_engine_cloud_geometric_computer import probe_primary_predictor_scope; print(probe_primary_predictor_scope(decisions=12))"`.
  Senare resultat kan skilja sig när Main tränat vidare; gamla exakta
  modellkopior behålls inte.

**Lagring och leverans.** ArtifactBudget/ägda temporärer städades i finally.
Slutlig patch-/startfrysnings-/titelkontroll3 PASS/1,081s; separat färsk
import läser134. Oberoende slutgranskning av checkpoint-defer hittade inget
blockerande fel. Filkatalogen skrivs och verifieras efter denna anteckning.
De två lärprovens tillfälliga frysta källkopior återlämnade33 784 536B;
övriga prov städade sina egna scratchområden. Endast kort rapport och
återanvändbara prov i befintliga testfiler behålls, inga modeller, SDK-träd
eller råa stdout-dumpar. Användarens checkpoint/arkiv och annan tidigare
testdata berördes inte. Diskmarkör134 och vanlig omstart behövs för den nya
JS-koden; Mains startfrysta nummer är oförändrat tills dess. En redan laddad
133-gäst har rätt telemetri och kräver ingen ny Doom-binär i denna patch.
60Hz, flertimmars spelstabilitet och förbättrad oberoende spelförmåga är
fortfarande inte verifierade.

## Patch133 — samma nät väljer spelhandlingar och lär av avgränsade utfall — 2026-12-11

**Ursprunglig avsikt och beslut.** Efter granskningen begär användaren att
fyndens lösningar implementeras i nästa patch. Fortsätt från samma geometri,
vikter, minne och sparning. Koppla information → val → handling → utfall →
träning, med explicit användarstart och övertagande. Lärutbytet ska kunna
bedömas från verkliga behållna resultat. Negativa träningshypoteser får inte
levereras som bevisat förbättrat lärande.

**Leverans på disk:133.** Förändringarna och berörda prov är färdiga.
Patch-/frysnings-/titelprov gav3 PASS/1,098s, separat färsk import läser133.
Main startades inte om och dess laddade markör har inte påståtts ändrad.
Ordinarie omstart laddar133. Ett redan laddat äldre Doom-program saknar
telemetrin: AI-provet bevarar då spelet och återgår till manuell körning med
en synlig uppmaning att stänga/öppna Doom för den nya programkoden. Spelfiler
och lärda vikter bevaras genom den befintliga stäng/öppna-vägen.

**Faktiskt implementerat.** Den nya lilla `RelationCloudDoomPolicy.js` är
en operationscontroller, inte ett andra nät. Den anropar befintligt primärt
huvud och samma delade E/B. Två nätval väljer bild-, status- eller cache-
information, följt av ett maskerat nätval av spelhandling. Befintliga
symboler och kontext16 används. Bilden kodas i åtta grova luminansfält;
status innehåller riktiga spelvärden. Högst ett handlingsbeslut per sju
speltics,256 beslut eller120s per explicit AI-start. Tio procents begränsad
utforskning redovisas separat från nätval. Ingen färdig spelbot väljer en
vinnande väg. Knappen »LÅT SAMMA AI PROVA DOOM« finns i samma modellpanel;
manuell styrning, PAUSA, stängning och avbrott återtar kontrollen.

Dooms riktiga engine producerar en versionsmärkt, högst512B observation
omedelbart före motsvarande bild: sekvens, speltic, fas, episod/karta,
hälsa, ammunition, dödade fiender, död, banavslut och koordinater.
Gästkärnans `onDecision` inväntas på en färsk exakt sekvens-/tic-parning.
En första oparad bild tillåts endast för återupptagning mellan telemetri och
present; den ger inget AI-beslut. Gamla/felaktiga observationer används inte.
Intermission/finale läser inte en eventuellt frigjord `player->mo`-pekare.
Beslutsväntan debiteras inte som speltid. AI-hållna tangenter släpps vid
avslut, medan mänskliga tangenter bevaras. En full tangentkö ger en
kontrollerad arbetsgräns med aktuell spelposition, ingen partiell AI-inmatning.

**Samma vikter och aktuellt gästtillstånd.** Core har nu en kompakt leased
lärvy utan CPU/RAM/spelfiler/assets. Prediktioner och SGD kopierar därför
inte hela gästens RAM per beslut. Endast vid en verkligt tömd beslutsgräns
får en validerad lärdelta sammanfogas med aktuellt gästtillstånd. Vyns källa,
alla tillåtna inlärningsord och E/B måste fortfarande stämma exakt;
förfalskad/klonad/muterad/stale/återspelad/återkallad vy avvisas. Den
framåtkörda CPU:n, RAM, spelfiler och aktuell pose/tid kommer från den
aktuella gästen, inte en äldre träningssnapshot. Själva sammanfogningen
äger och verifierar en gästkopia; den kostnaden är kvar vid träningsgränsen.
Inget huvud ersätts mitt i en levande Wasm-instans.

**Utfallsvalt övningsminne och kvalitet.** Råa kill-/skade-/ammo-/ban-/döds-
utfall och nya besökta64-unit-rutor rapporteras separat. Den fasta första
målregeln är10 per kill,−0,1 per förlorad hälsopoäng,−0,01 per använd ammo,
+100 för banavslut,−25 för död,+0,1 per ny ruta och−0,005 per intervall.
Endast verkliga positiva intervall kan ge måletiketter till de föregående
nätvalen. Träningsgränsen inträffar före nästa tangenttryckning, så väntan
eller återupptagning inte ger dubbel eller felaktig utfallskredit.

En uttryckligen ägd materialpost med högst16 unika rader och deras
utfallsvärden kan ersätta sämre tidigare val för samma observation. Den
ryms i befintliga8KiB/revision/material-array, med oförändrade16 material/
4KiB-per-materialgränser. Den får inte kasta användarens material för att
själv få plats; full session ger avslag. JS och Python verifierar ägare,
radformat, unika observationer, antal och finita positiva utfallsvärden.
Kopiering/roundtrip bevarar de ägda värdena oberoende av anroparens arrayer.

Ett spelträningsprov gör ett riktigt0,01-SGD-steg på dessa utfallsvalda
etiketter och måste förbättra deras fit. Därefter körs de oberoende symbol-
och språk-/ankare-/förmågekontrollerna. Historiska bästa-värden skärps efter
behållen vinst. Samma befintliga writer och exakta checkpoint-ACK avgör
adoption. PAUS/stängning/budget/manual takeover före skrivstart återtar
kandidaten och sparar i stället den redan framåtkörda gästen. Osäker ACK
ger ingen automatisk om-/överskrivning. Detta är övervakad policyförbättring
med utfallsvalt replay; lägre replay-fit bevisar inte bättre spelresultat.

**Lärsökning och redovisning.** Den befintliga privata sökningen väljer nu
oprövade hastigheter inom samma mask/strategi/stegbudget. Två fullständigt
uppmätta försök med noll koefficientskrivningar kan undanta en fin hastighet
för just det oförändrade huvudet/läget. Okända, partiella, avbrutna och
budgetbegränsade observationer kan inte göra det; saknad legacy-statistik
behandlas inte som noll. Grövre hastigheter och nya TRAIN-rundor finns
kvar, och verkligt nytt huvud/materialrevision återställer evidensen.
Tillståndet har fasta108 celler och en senaste-post, ingen växande historik.
Den faktiska första avvisningsorsaken och antalet skrivningar visas i
uppdateringsradens tooltip. Samtliga kunskapsgrindar är oförändrade.

En ny fast inspektorsrad räknar verkligt sparade symbol-, byte- och spel-
förbättringar i ett gemensamt fönster sedan arbetsytan laddades. Endast
bekräftad adoption räknas, inte steg, checkpoint-filer eller tillväxt igen.
Deluppgifternas gamla räknare behåller sin betydelse. Radens tooltip visar
fördelning och tidsomfattning; det är ingen rekonstruerad livstidsräknare.

En sista privat48-kedjors undersökning prövade2/4 olika offentliga TRAIN-
rundor i följd,144 riktiga SGD-steg, från samma frysta huvud.34 kedjor
förbättrade TRAIN men ingen klarade breda24; den varianten levererades inte
som en lösning. Inte heller tidigare blandnings-/gradient-/fryst-norm-
hypoteser läggs in som påstått bättre lärande. Den sällsynta vinsttakten i
användarens modell är ännu inte visad löst av denna patch.

**Verifiering och praktiska gränser.** Berörda prov kördes i ägda miljöer:

- Core:3 nya gästvy-/sammanfognings-/callbackfall PASS/1,802s och7 befintliga
  kompositions-/delade-viktsfall PASS/5,554s. Riktiga24 SGD-steg ändrar E/B;
  en nyare CPU/RAM/filer och annan pose bevaras exakt vid sammanfogning.
- Policy/replay:6 PASS/3,665s, inklusive verkliga sannolikhetsstyrda olika
  tangenter, inga etiketter utan positivt utfall, sen paus/expiry, ersättbara
  bättre val och en riktig kvantiserad SGD-vinst genom samtliga kunskaps-
  kontroller. Ett förslag utan ACK ökar inte spelräknaren.
- Bred befintlig Omni/codec/WB/guest/policy-körning:169 fall,168 PASS och
  ett fel i testets extraherade show-scope som saknade nya `doomPolicy`.
  Det scope-felet rättades och samma test passerade. De berörda nio
  policy-/WB-integrationsfallen passerade därefter/6,919s; senare skärpt
  metricsComplete/late-save-kontroll gav8 PASS/6,625s. Inget fel bokfördes
  som PASS före rättning.
- Hela kausala parallell-WB:35 PASS/146,348s. Två särskilt utökade ACK-
  räknarfall kördes efter tillagda assertions:2 PASS/22,402s. De bevisar
  bland annat0 före/vid dålig ACK,1 verklig primärvinst trots0 bytevinster,
  och5 sammanlagda vinster med en tillväxt utan att räkna den en sjätte gång.
- Hela gäst-WB efter huvudsakliga integrationen:36 PASS/28,110s. Ett senare
  separat material-under-inferens-prov PASS/1,815s verifierar samma fortsatt
  aktiva policy, inkommet användarmaterial, tom kö och exakt återläsning.
  Ägda21-frame-gränssnittsprov täcker även sparning av avancerad CPU/RAM vid
  PAUS under SGD; de är inte Doom-spelförmåga eller belöningskausalitet.
- Python modelstore:75 fall OK/16,962s,74 PASS/1 tidigare opt-in SKIP.
  Ett senare specifikt Python→JS-codec→Python-prov PASS/0,272s verifierar
  att muterade returns-arrayer inte ändrar sparade byte. Policyplan:13 PASS.
- Slutlig kärna/klocka/Doom med riktiga Doom-prov påslagna:51 fall/52,253s,
 50 PASS/1 uttrycklig opt-in SKIP för oberoende upstream-C-rasterreferens.
  Inga delar av de nya AI-/telemetri-/övertagningsproven hoppades över.
- Riktig Qt/Chrome-inspektor:1 PASS/20,816s,77 fasta19px-rader,0px scroll-
  drift och verkligt kausalt/primärt arbete. Första körningen föll endast
  på ett kvarvarande yttre76-raderskrav; det uppdaterades till den nya
  uttryckliga raden. Tid-, scroll- och funktionskraven behölls.

Det riktiga Doom-provet startade menyn med skript under sex inledande
frames. Därefter använde den riktiga produktionspolicyn samma anslutna
E/B-nät:16 policyvarv,48 riktiga prediktioner,44 nätval,4 utforskningar,
28 tangenttryckningar och252 spelbilder. Spelets tic4→109 och riktiga
x/y ändrades; manuellt stopp gav två kvarlagda AI-keyup. Källans CPU/RAM
och lärda huvud/E/B var oförändrade. Ett separat90-frame-prov verifierar
samtliga observationer mot den aktuella bilden och kanoniskt RAM. Dessa
är styrnings-/integrationsbevis, inte förbättrade oberoende spelresultat,
generell AI-förmåga, högre förbättringstakt eller60Hz.

Återskapning använder installerad Python/Node och befintliga provmoduler:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_doom_policy tests.test_game_engine_cloud_training_policy tests.test_game_engine_cloud_guest_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_model_store -q
$env:GG_DOOM_OBSERVATION_PROBE='1'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_kernel tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_doom -q
Remove-Item Env:GG_DOOM_OBSERVATION_PROBE
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work tests.test_app_patch -q
```

Doom/XYZ-artifakter byggdes med befintligt pinnat verktyg och bundna källor;
slutlig Doom-image533880B och kärna98990B. Två nödvändiga byggen använde
var sin högst512MiB ägd scratch och städade358412437B respektive358412220B
efteråt. Varken SDK, headerkopia, råmodell, bildarkiv eller stdout-dump
behålls. Endast aktiv verifierad runtime, källor/tester och denna rapport
bevaras; användarens WAD och checkpoint skrevs inte. Ingen annan uppgifts
äldre blockerade katalog rensades. Filkatalogen skrivs och verifieras efter
denna sista källanteckning.

## Lärutbyte och avgränsad spelautonomi efter132 — 2026-12-11

**Avsikt och status.** Användaren bekräftar bättre arbetsflöde men rapporterar
en behållen förbättring efter ungefär11000 pass och ingen synlig tillväxt.
Undersök det verkliga lärandet samt hur samma nät kan välja information,
spela, observera utfall och förbättra sina iterationer. Autonomi betyder här
den återkopplingen, inte ett påstående om medvetande. Nedanstående är
kodgranskning och privata numeriska försök på källversion132. Ingen Main-
omstart, spelstyrning eller skrivning av användarens checkpoint gjordes.

**Verifierad räknarskillnad.** Inspektorns rubrik är redan »Gemensam AI ·
byteuppgift«. Dess generiska rad »Förbättringar« visar bara byteuppgiftens
`service.acceptedPasses`. Symboluppgiftens verkliga behållna förbättringar
visas separat under `service.primary.acceptedPasses`; båda ökas först efter
validering och exakt sparningsbekräftelse. Två stabila läsningar hade
språksteg687 men primärsteg17992 respektive18008. Det är16 ytterligare
behållna primära SGD-steg, inte bevis för ett bestämt antal godkända pass.
Den lästa kopplingen E/B var aktiv, med24 av32 adaptervärden skilda från
noll. En tidigare hypotes om helt neutral B=0 förklarar alltså inte denna
modell. Primära och kausala servicestatistik kan omfatta olika START-fönster;
en rå summa av deras historiska räknare skulle också bli missvisande.

**Mätt målkonflikt i aktuella TRAIN-riktningar.** Den frysta byteformen var
D16/L4/H2/FFN166/rank16/context32,47408 koefficienter. Nuvarande balanserade
TRAIN har24 författade och6 procedurgenererade uppgifter. Validering består
av24 breda fall,12 ursprungliga historiska ankare och6 separata nya
förmågeprov på nivå0; samtliga är uteslutna från TRAIN. Hela den gemensamma
modellen skyddar dessutom symboluppgiftens64 kontrollfall. Dessa kontroller
ändrades inte för att få privata kandidater att passera.

| Privat undersökning | Faktiskt resultat | Begränsning |
|---|---|---|
|256 förslag med nuvarande TRAIN/riktningar|5 klarade både breda24 och historiska12|Första urvalet saknade ännu förmåge-/symbolkontroll; dessa5 var inte godkända adoptioner.|
|9 normförslag, round37, tre hastigheter och1/2/4 steg|8 klarade breda24, alla9 klarade ankare men försämrade nya förmågeprov|Ingen klarade hela kontrollkedjan. Symbolpoängen var bitexakt oförändrade.|
|144 förslag med2+3 eller1+4 författade/proceduruppgifter per område|140 förbättrade TRAIN;0 klarade breda24|Att bara öka andelen procedurträning löste inte konflikten.|
|144 förslag med författad/proceduriell TRAIN-gradient som separata mål|9 klarade ursprungligt TRAIN, breda24 och ankare; samtliga9 försämrade förmågeproven|Sju privata gradientmål; befintlig replay-etikett var endast en experimentell alias, ingen ändrad produktionsmetadata.|
|90 tillväxtförslag där gamla vikter och normer frystes|Alla90 förbättrade TRAIN och aktiverade verkliga nya utgångar;0 klarade breda24|FFN+1/2/4/8 eller lager+1; gamla koefficienter och delad E/B verifierades exakt oförändrade. Hypotesen gav ingen levererbar lösning.|

För ett faktiskt normförslag med rate0,1 och ett steg förbättrades breda
kontrollens medelfel från3,005529685 till3,004404260, men förmågefelet ökade
från4,228851288 till4,234749121. De ändrade45 q16-koefficienterna var
verkliga. Detta avslag berodde varken på oförändrade vikter, en låst
passräknare eller att symbolkontrollen stoppade kandidaten. Det visar en
konflikt mellan den prövade träningsriktningen och generalisering på andra
uppgifter. Det bevisar inte att varje möjlig riktning är låst; användarens
enda behållna förbättring är förenlig med ett mycket lågt lärutbyte.

I sista tillväxtprovet var bästa lilla regressionsfall FFN+1, round1,
rate0,1, ett steg: TRAIN-delta−0,000104811 och bred medelförbättring
−0,000026661, men aritmetik ökade+0,000026712 och språk+0,000000027.
De övriga fyra områdena förbättrades.15 koefficienter ändrades och27 nya
effektiva utgångar var skilda från noll. Ankare passerade och symbolpoängen
var exakt oförändrade, men även förmågefelet ökade+0,000013773. Att frysa
gamla koefficienter fryser alltså inte hela nätets svar när nya residualer
läggs till. Körningen avslutade90 av90 förslag på4,979s; detta är diagnostik,
ingen hastighetsvinst. Första importförsöket misslyckades före alla numeriska
förslag på grund av en relativ sökväg i RAM-omslaget. Efter uttryckligt
avgränsad säker retry verifierades importen utan användardata, sedan gjordes
en ny stabil frysning. Felet bevaras som initialiseringsfel, inte som PASS.

Försöken använder samma offentliga uppgiftsgenerator, fasta skyddade
kontroller, installerad verifierad native-runtime och ArtifactBudget-ägda
frysta kopior som städas i finally. Inga kontrollsvar eller kandidat-
förutsägelser används som nya TRAIN-svar. Återtestade planer och dessa
diagnostiska förslag räknas inte som nya unika funktionstester. Sökningens
tider är inga nya påståenden om Main, inlärningshastighet eller5–15ms-pass.
Historiska primära bästa-värden i den körande controllerns RAM kan inte
återställas från enbart checkpointen; privata fullkontroller anger därför
uttryckligen ett färskt kontrollfönster, inte godkännande i användarens Main.

**Färdigt diagnosverktyg, ingen ny motorpatch.** Befintliga
`probe_native_learning_directions` i
`tests/test_game_engine_cloud_causal_native.py` använde tidigare bara
breda/historiska poäng och utelämnade procedurnivån trots en för bred
beskrivning av kontrollernas omfattning. Nu används checkpointens riktiga
övningssession, nivå0 och nuvarande `AUTOMATIC_RATES`, med separata
första-avslag för TRAIN, breda områden, historik, nya/tidigare förmågor och
delad symbolkontroll. Även Core-deltagränsen kontrolleras för fullständigt
kvalificerade privata kandidater. Den installerade verifierade native-
binären återanvänds i stället för en ny runtime-kopia i scratch. Källans
gamla privata primärankare påstås inte återställas; räknare och testresultat
skiljer förslag från faktisk adoption.

Det riktade ägda provet gav1 PASS/1,904s: ett faktiskt numeriskt förslag
passerade alla relevanta paneler inklusive verklig primär64-kontroll och
Core-deltakontroll. Ett separat RAM-omslag försämrade endast den verkligt
beräknade kandidatens procedurpoäng, konsekvent i grupper/medel, och måste
avvisas före primärkontroll. Samma ägda källa var oförändrad efter båda.
Rate>1/NaN/bool/dubbletter och ogiltiga rundor avvisas före källäsning.
Detta är ett funktionstest med positiv/negativ gren, inte två nya godkända
modeller eller ett prov på användarens checkpoint.

Återskapa kontrollverktygets prov och en ny begränsad läsande diagnos:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_native.RelationCloudCausalLearningDiagnosticTests -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import json; from tests.test_game_engine_cloud_causal_native import probe_native_learning_directions; print(json.dumps(probe_native_learning_directions(max_cases=432), ensure_ascii=False))"
```

Den andra raden läser då aktuell checkpoint; den återger inte en historisk
modell som fortfarande vore sparad här. Tidigare tillfälliga blandnings-/
gradientmåls-/maskomslag och deras modeller är rensade; deras numeriska
fynd ovan är rapportbaserade. Blandnings- och målproven använde rounds
1/7/37/97, rates0,1/0,05/0,2 och steg1/2/4 med norm/all; tillväxtprovet
använde rounds1/7/37, samma rates, steg1/2 och fem former. I det sista
RAM-omslaget uteslöts normernas include-anrop endast vid norm-growth före
Gram/minnorm; nya o/down-utgångar tilläts enligt befintlig tillväxtmask.
Inga gamla normvärden återställdes i efterhand för att förfalska riktningen.

Alla nya frysta modell-/testkopior städades av ArtifactBudget. Två redan
införlivade små numeriska sammanfattningar togs bort med vanliga, verifierade
enskilda filkommandon:26916B återvanns. Den äldre blockerade katalogen och
dess andra filer lämnades kvar. Endast detta kanoniska underlag och befintligt
förbättrat testhjälpmedel behålls. Produktionsläraren och modellen är
oförändrade på132; ingen omstart eller133-markör behövs för denna diagnos.
Filkatalogen skrivs och verifieras efter den sista rapportändringen.

**Doom körs, men AI väljer ännu inte dess handlingar.** Verifierad kedja är
UI-tangent → Workbench `inputGuest` → gästkärnans tangentkö → Doom.
Spelbilden går från gästens frame-anrop till canvas. Frame-hooken anropar
ingen policy, belöning eller SGD. START väljer för närvarande gästarbete
eller lärarbete; anpassning av gästkvantum är schemaläggning, inte att nätet
lär sig spela. Befintliga Doom-prov använder skriptade Enter/framåt och
verifierar att de lärda vikterna bevaras; de bevisar inte självspel.

**Konkret integration med samma nät, ännu inte implementerad.** Återanvänd
det primära huvudets verkliga token-sannolikheter och delade E/B för både
val av observation och val av spelhandling. Ett litet versionsmärkt
observationsformat kan använda befintlig kontext16 och befintliga symboler.
En ändlig handlingsordlista mappar valda symboler till tangenter; högst två
informationsval före en handling för ett bestämt antal speltics förhindrar
en oändlig intern frågeloop. Laglighetsmasken begränsar valen, men ska inte
ersätta nätets beslut med en färdig spelbot. Börja med explicit användarstart
och begränsade egna provspel; befintligt spel eller checkpoint ska inte
startas, ersättas eller styras av denna undersökning.

Tre nödvändiga anslutningar är identifierade:

1. En väntad, avbrytbar beslutsgräns med färsk spelbild/speltic och riktig,
   versionsmärkt Doom-telemetri för hälsa, ammunition, död och banutfall.
   Nuvarande `onFrame` inväntas inte, och den publika modellens gäst-RAM är
   gammalt medan den privata kärnan arbetar. Gissa inte privata PC-/RAM-adresser.
2. Utfallsbaserat urval av ett litet ersättningsbart replay inom befintligt
   övningsminne, med användarmaterial kvar. Omni behåller annars första
   mål för samma indata och kan inte revidera en sämre tidigare handling.
   Dagens SGD har hårda måletiketter, ingen reward/advantage-gradient:
   utfallsvalt replay är ett experiment med övervakad policyförbättring.
   Självimitation eller lägre klassificeringsfel bevisar inte bättre spel.
3. En källbunden uppdateringsgräns som sammanfogar endast de lärda
   koordinaterna och bevarar aktuell CPU/RAM/filer. Befintlig
   `applyPrimaryUpdateAsync` avvisar uttryckligen gäster; en gammal tränad
   snapshot får inte ersätta ett spel som gått vidare. Per-beslutspredict
   kopierar dessutom nu gästens RAM, vilket först måste mätas och undvikas
   genom en operationslokal vy av samma koordinater vid tätare beslut.

PAUSA och manuellt övertagande måste avbryta väntande AI-beslut, släppa
AI-hållna tangenter och bevara samma spel och lärda tillstånd. »Klara banan
och överlev« är en möjlig inledande målregel, inte en redan överenskommen
belöningsdefinition. Råa utfall måste redovisas separat från den regeln.
Acceptans behöver verkliga nätval, färska observationer, resultatvald
viktuppdatering, bevarat gästtillstånd, övertagande/återupptagning och bättre
utfall i oberoende egna provspel. Ingen andra AI eller ny modellfil behövs
för denna avgränsade koppling;60Hz eller kapabelt Doom-spel är ännu inte
visat av en sådan loop.

## Flödesreparation efter131 — 2026-12-11

**Leverans:132 på disk.** Patchmetadata och README uppdaterade efter
ändringar/prov. `tests.test_app_patch` gav3 PASS/0,840s och färsk separat
import läser132. Den observerade Main var131; ingen agentomstart gjordes.
Filkatalogen skrivs efter denna sista källanteckning och verifieras separat.

**Avsikt.** Användaren visar snabba20–130ms-jobb i grupper om ungefär10,
följda av10–12s utan avslutade arbeten. Fortsätt från samma modell och
reparera hela flödet, inte bara kärntiden eller grafens utjämning.

**Verifierade kodfynd.** Var åttonde byteförsök startar ett privat8-SGD-
symbolförsök. Dess tidigare färdigsignal kom före gemensam språkvalidering:
nästa bytejobb väntade därför på upp till åtta seriella score-anrop och
eventuell checkpoint. Dessutom använde NativeClient en append-summa för
registerkapacitet trots att C redan återanvände döda register. Den kunde
felaktigt välja JavaScript. Nästa lager efter modellens fyra block gick
alltid utanför native-taket4 och hamnade också i JavaScript; tillväxtprovet
väntade på kandidaten inom sin15s-budget. En snabb native-kontroll var alltså
inte bevis att hela försöket eller mellanrummet var snabbt.

**Reparation i befintliga vägar.** Det privata symbolförsökets läsande
språkvalidering sker före färdigsignalen, på en redan befintlig ledig kausal
lane (sista lane vid minst fyra; små pooler har kooperativ inline-fallback).
Bytejobb fortsätter under kontrollen. Den enda skrivgränsen behåller full
käll-/delta-/historisk kontroll, stale-avslag och exakt ACK före adoption.
Även läroplansnivån binds till förkontrollen: ett bibehållet bytehuvud kan
ha klarat nästa nivå utan modellbyte; gammal nivå ger STALE_CURRICULUM och
nytt privat försök. Bytekandidaters symbolkontroller använder befintlig
score-worker i stället för Main, med källsnapshot, verkliga kontrollerade
per-exempeltermer och gruppvärden rekonstruerade på Main. PAUS/cancel äger
den workerns livstid; timeout kan inte anta en ofullständig kandidat.

Native-klientens kapacitetsgräns följer nu C:s maximalt levande spann och
domänackumulatorer. Fem lager är uttryckligen implementerade i alla berörda
fasta C-arrayer och vakter samt bridge/klient, inte bara en höjd UI-siffra.
Övriga gränser behålls:100k koefficienter,D64,FFN256,kontext32,4MiB scratch.
Den lästa aktuella formen var H119/context16 och byte-D16/L4/H2/FFN166/r16/
context32/steg686. L4 har47408 och nästa L5 har58224 bytekoefficienter.
L5/G7 kräver931584 av1048576 registerord; full-gradienten rymmer ärligt en
avrundad TRAIN-slot. Sex lager använder fortsatt säker fallback; ingen
obegränsad native-kapacitet eller fysisk extrakärna påstås.

**Observation och mätning.** Explicit skärmfångst via gg-live-eyes/GDI
levererade112 frames över5,931s,19,7 mottagna fps trots25 begärda, största
gap71ms. Fönsterfångstens separata WGC-försök misslyckades med AccessDenied;
eyes-kod ändrades inte. Bilderna är visuellt underlag, ingen minut eller
kontinuerlig25fps-analys påstås. Verklig kadens mäts separat med befintliga
operation-hook-tidsstämplar, inte med rAF:s tidiga pass-start-räknare.
Proben skiljer nästa hela pass från väntan utanför det samt primärens
numerik och språkvalidering. Grafens befintliga funktion/kurva ändras inte.

**Funktionsprov hittills.** `tests.test_game_engine_cloud_geometric_workbench`
gav64 PASS/53,989s. `tests.test_game_engine_cloud_causal_parallel_workbench`
gav34 PASS/108,131s inklusive tre nya riktiga8-SGD-vinnarprov: bytejobb
avslutas medan språkvalideringen hålls, ingen adoption före ACK, säker
pause/cancel och exakt sex verkliga24/24/12/12/6/6-score-anrop i poolens
fjärde befintliga worker. Native/client har101 distinkta godkända fall;
senaste native+korrigerade gränsprov gav77 PASS/89,904s. L5 är bitexakt mot
Core för båda matematiklägen, all/norm,1/2/4 steg och L4→5-tillväxt, med
gräns-/OOM-/återhämtningsprov. Första nya gränsfixturen var själv över100k
och misslyckades; den rättades till två giltiga separata gränsfall utan
höjd produktionsgräns. Qt-fakta+instrumentering gav2 PASS/12,747s och
fortsatt stabila76 rader/0px scrollglidning. Ytterligare riktade säkerhetsprov
och före/efter-fönstret slutförs innan leveransmarkör/katalog.

Det första30s-referensfönstret i den ägda Qt-kopian misslyckades: efter
mätningen gav pausens DOM-fråga inget svar inom oförändrade5s. Det är FAIL,
inte en godkänd kadensmätning. Därefter kompletterades enbart testharnessen
så att en högst några KiB stor, uttryckligt INCOMPLETE sammanfattning från
det redan mätta fönstret skrivs före samma fel; inget acceptanskrav höjdes.
Den nya jämförelsen fryser en enda aktuell584507B-checkpoint i ägd
ArtifactBudget-scratch för båda armarna, bevarar alla gamla kvalitetsprov
och rör inte Main/användarens checkpoint. Referensen återinför endast131:s
barriär/Main-score/kapacitetsval i en RAM-/scratch-modulkopia och använder
dess verifierade installerade native-binär. Resultat redovisas nedan när
båda fönstren och paus/återläsning är avslutade.

**Slutligt30s-fönster efter rättningen.** Samma584507B frysning gav278
avslutade bytejobb (208 träning,70 tillväxt),30 avslutade symbolspann och
ett uttryckligen censurerat pågående spann vid fönsterslut.229 bytejobb
avslutades under symbolspann. Inga poster tappades. Hela bytepassets
median80,2ms/p95178,2ms/max695,4ms; mellan faktiska avslut median100,6ms,
p95198,8ms/max354,9ms. Sista byteavslutet var29982,5ms, alltså inget dolt
flersekundersglapp vid fönstrets slut. PAUS och exakt nytt checkpoint-
roundtrip för primärord, filer, tensor och språk passerade.0 förbättringar
antogs,0 tillväxter behölls; detta visar kadens, inte nytillkommen kunskap.
Ingen vinnande symbolkandidat nådde språkförkontrollen i just denna källa
(dess uppmätta guardMs var0); den vägen täcks av de separata riktiga
vinnar-/hold-/ACK-proven, inte av ett påhittat täckningspåstående här.

Den matchade131-referensen gav INCOMPLETE/FAIL även i omtaget:35 faktiska
byteavslut,4 avslutade symbolspann och pausens oförändrade5s DOM-gräns
överskreds. Bland redan avslutade intervall var största glapp4887,1ms,
varav nästa bytejobb självt4881,1ms. De fyra avslutade symbolspannen låg
före8364,1ms i ett30039,7ms-fönster; den långa ofärdiga slutdelen får inte
utelämnas och presenteras som normal drift. Hela referensen är INTE PASS,
och inga8×-/10×-kvoter eller generell regressionsfri throughput härleds
från den. Målet5–15ms/60Hz är fortfarande inte uppnått. Efterfönstret
visar däremot att de rapporterade10–12s-gruppglappen inte uppstod i denna
30s-körning. Detta är den ägda testkopian, inte den ännu laddade Main131.

**Slutprov och avgränsning.** De ytterligare riktade testen passerade:
läroplansdrift1 PASS/2,931s (samma modellhuvud0→1 måste avvisa gammal
kontroll och pröva ny nivå), score-worker3 PASS/1,529s (äkta Core-poäng,
förfalskade gruppsummeringar ersätts med kontrollerade termer; saknade,
NaN/feltyp/inkonsistenta termer avvisas; pause/cancel och gamla epoker).
Ingen full omkörning av oförändrade grupper gjordes efter dessa lokala
kantfallsfixar. Qt-gästlivstid passerade26,207s: öppna/stäng under drift,
material och indata, full32-filsstore, exakt återläsning och oförändrat
lärande; PAUS840,60ms. Det är gränssnittsfixture, inte uppmätt Doom-FPS.
Alla nya testkataloger inklusive den gemensamma nya frysningen städades
av ArtifactBudget även vid referensfelet; inga nya råmodeller, bildarkiv,
stdout-dumpar eller testbinärer behålls. Endast installerad verifierad
runtime och denna kanoniska rapport bevaras. Den tidigare uppgiftens
blockerade2,3MB-katalog berördes inte av någon ny radering. Eyes avslutades
med statusoff/0 aktiva fångster/0 bildbufferbyte.

Återskapning: vanliga `-X utf8 -B -m unittest` med
`tests.test_game_engine_cloud_causal_native`,
`tests.test_game_engine_cloud_causal_native_client`,
`tests.test_game_engine_cloud_geometric_workbench`,
`tests.test_game_engine_cloud_causal_parallel_workbench`. Riktade nya
WB-/Qt-fall ligger kvar i samma testmoduler. För30s-kadensen används
`RelationCloudUiTests(methodName='runTest').run_qt_check('geometric-frame-rate')`
med `GG_GEOMETRIC_FRAME_PRIMARY_COMPARISON=1`, `GG_GEOMETRIC_FRAME_SECONDS=30`,
NATIVE_CAUSAL/NATIVE_GPU/HOST_RHI=1, HIDDEN119, POINTS_PER_CLOUD736,
SOURCE_FILE till en ägd fryst kopia och NATIVE_BINARY till verifierad
installerad binär. `GG_GEOMETRIC_FRAME_SHARED_131_REFERENCE=1` väljer det
uttryckliga testomslaget för barriär/Main-score/gammal kapacitetskontroll;
den armen använder131:s installerade binär. Övriga FRAME/CPU-diagnostik-
flaggor rensas. Andra användarprocesser och Main fortsatte; inga andra
agenttester kördes under de två mätfönstren. Tidigare första referensfel
bevaras som fel, inte extra godkända försök.

## Pågående modelloptimering efter129: minst tio gånger kortare hela pass — 2026-12-09/11

**Status: kopplings-/kontrolländringen levererad på disk som131; prestandamålet inte uppnått.** Användaren begär minst10×
kortare JOBBTID, fortsatt från befintlig modell, och frågar om1–2/9 aktiva
bakgrundsarbetare betyder outnyttjad beräkning. Samma frysta modell gav
293,9ms median före ändringarna; gränsen för10× är därför29,39ms. Senaste
normala kompletta kontroll efter gemensam nätkoppling gav73,8ms, cirka3,98×;
föregående gav109,3ms och dessförinnan83,2ms. Det nya nätet har större
valideringskontrakt; en enda arm visar inte orsaken till skillnaden. Vi har inte uppnått60Hz
eller påvisat astronomisk virtuell beräkningskraft. Main har inte startats
om inom denna uppgift. Vid återupptagandet11/12 innehåller metadata på disk
130 för en separat SITE-uppdatering. Den bevaras; detta prestandaarbetes
slutliga leveransnummer bestäms från aktuell metadata vid färdig leverans.
Slutleveransen bevarar SITE130:s källändringar och README-rad.131 anger den
nya sammanhängande Logiklabb-funktionaliteten, inte uppnådd10×-prestanda.

Slutmetadata: `tests.test_app_patch` gav3 PASS/0,798s med riktig isolerad
Qt-titel och fryst processmarkör. En färsk separat Python-import läser131.
Användarens Main startades inte om och dess laddade markör har inte påståtts
ändrad. De berörda funktionsfallen är verifierade enligt grupperna nedan;
två uttryckliga miljöberoende prov hoppades över. Inga upprepade prov eller
native-par räknas som nya funktionella fall. Filkatalogen uppdateras efter
denna sista källanteckning och verifieras separat före leverans.

**Mätkontrakt.** En412300B frysning av då aktuellt checkpoint,107 primära
neuroner,6624 punkter/736 per klot,35 872 aktiva AI-parametrar, bredd16,
tre block, två huvuden, FFN161, rang16, AI-kontext32 och behållet AI-steg658.
Alla normala armar använder samma bytes,12s, Windows QtQuick D3D11 RHI,
ursprunglig klippt960×720 testvy, aktuell Chromium WebGL och Main-timers.
Testfönstret tar inte fokus eller mus/tangentbord. Detta är inte den laddade
Main-processen eller en isolerad fysisk GPU. Main startades inte om och
användarens checkpoint skrevs inte. JOBBTID är hela controllerns avslutade
`lastLanguageTimings.totalMs`, inte bara C-kärnan eller nästa rAF-intervall.

|Arm, stegvis källversion inom denna uppgift|Hela pass n|Median ms|p95 ms|Missade kompletta passtider|
|---|---:|---:|---:|---:|
|Fryst utgångspunkt129|32|293,9|823,9|0|
|1 kompakt projektion/SIMD/kontrolltransport|41|195,8|540,7|0|
|2 radarenor/packad tillväxt/utelämnad avvisad kropp|51|131,9|623,8|0|
|3 radkö, nio möjliga exekutorer|80|83,8|278,7|0|
|4 budget från fysiska kärnor, sex på denna dator|87|87,0|214,1|0|
|5 exakta SIMD-matrisplattor|93|80,4|199,0|0|
|6 första layoutgränser|100|72,3|210,3|0|
|7 en slutlig statusuppdatering och fasta layoutområden|126|68,6|159,9|0|
|8 prov med separat faktaradsgräns, senare borttaget|114|72,4|196,5|0|
|9 exakta ändlighetskontroller och fem textvakter|120|71,7|199,4|0|
|10 sista TRAIN_AFTER per privat flerstegsförsök, observation efter efterfrågan|95|83,2|168,2|0|
|11 återanvändning av döda tillfälliga register|77|109,3|233,2|0|
|12 gemensam E/B-koppling och tvåsidigt kunskapsskydd|113|73,8|159,3|0|

Arm7/8/9:s rAF-avlästa dashboard missade4/2/2 jobb. Tabellen använder den
kompletta controllerbufferten; dashboardens delmängd får inte ersätta den.
Tidiga Main/Host-steg behåller högst64 observationer per steg och redovisar
överskjutande antal, medan hela jobb-/pass-/dispatchbuffertarna redovisar
sina egna missar. Medianer för olika nästlade steg är inte additiva.
Ingen normal arm behöll en förbättring, tillväxt eller checkpoint i
mätfönstret: samma behållna huvud och kunskapsgränser ligger kvar. Fler
avslutade privata försök är alltså inte ett påstående om ny inlärd kunskap.
PAUS och exakt sparning/återläsning av ord, filer, tensor och språk passerade.

**Sammanhängande ändringar hittills.** Kompakta valda gradientkoordinater
behåller full kontroll av materialiserade derivator; helt uteslutna linjära
derivator får bara hoppas över när befintlig ändlighetsgräns bevisar säkerhet.
Geometrins faktiska skrivning, verifieringsläsning och operandläsning finns
kvar. Tillfälliga radarenor nollställs för varje operand och frigörs efter
ansluten grupp. Radkön reducerar i ursprunglig ordning. SIMD håller varje
ackumulators ursprungliga skalära additions-/multiplikationsordning utan FMA.
Direkt V8-exp/log har samma resultat och kontrollordning som tidigare.
Den nya `finiteD`/`finiteSpan` ersätter CRT-klassificeringsanrop med exakta
binary64-exponentkontroller, även för alla fulla N derivator och återlämnade
callbackvärden. Nollor/subnormala/ändliga extremvärden accepteras; alla NaN
och båda oändligheter avvisas. Produktionsassembly har noll `_dclass`-anrop
mot tidigare18 statiska anropsställen. Fulla28 nativefall och36 alternerande
gamla/nya jämförelser bevarar modell, numerik, arbetsräknare och callbacks.
I det separata30-radsprovet gav normkärnan11,556→10,456ms median; andra
masker gav inte någon säker stor vinst. Sex observationer är inte ett p95-prov.

Befintlig NativeClient/ValidationClient/Workbench återanvänder endast ett
exakt kvalificerat varmt huvud. Wide/ankare använder entydig förekomstmappning
även vid dublettlika rader. Avvisad kandidatkropp får bara utelämnas efter
förhandlad funktion, faktiskt native-slutresultat och oberoende Main-kontroll
av avslagskvittot. Den kan aldrig antas eller sparas. Kvalificerad/deferred
kandidat och äldre/browservägar behåller full kropp och admission. Tillväxt
byggs packat från oberoende antagen källa, noll utvidgning och bevarade
grannhalvord; inget avkodat viktminne sparas mellan jobb. Alla ursprungliga
kvalitets-, områdes-, upptäckts-, retention- och sparningsgränser finns kvar.

**Arbetare.** Räknaren1–2/9 gäller logiska jobb, inte fysiska CPU-trådar.
Den befintliga C-poolen mätte sex samtidiga radintervall i projektionsjobben
på denna8-fysiska/16-logiska dator; all-koefficient-jobb använder tre TRAIN-
exekutorer när geometrins kapacitetsgräns kräver det. Nio radexekutorer gav
inte konsekvent högre hastighet och krävde50% större radarbetsminne. Exakt
topologi/affinitet avgör budgeten, med konservativ fallback och högst nio.
PROFILE-only tidslinje, högst256 poster/<32KiB, skiljer verklig radberäkning
från färdiga slots som väntar medan arbete ännu inte tilldelats. I30-rads
norm/tillväxtproven var den väntan9,5–11,5% av TRAIN-kapaciteten och
16,1–20,4% av SCORE-kapaciteten; största enskilda väntan0,84ms. Summan av
överlappande slot-ms är inte återvinningsbar hel-jobbtid. Ingen spekulativ
ny scheduler byggdes på detta. Deferred exp/log-väntan var noll.

**UI och negativa kontroller.** Status beräknar slutvärdet före DOM-skrivning;
generell→specialiserad→gemensam text och dold→synlig mellanstatus tas bort.
Exakt tidigare slut-DOM matchar i14 lägen, med noll text-/synlighetsbyten vid
oförändrat nästa anrop och färska byteantal direkt. Ytterligare fem texter
använder befintlig likhetsvakt:420 ComputerView- och84 Workbench-tillstånd
behåller text, egenskaper och callbackordning. Befintliga Qt-prov behåller
76 faktarader à19px, noll scrollglidning, verkligt AI-/primärarbete och PAUS.
Containment för fast tilldelade områden jämförs på/av/återställt i fyra
viewportar och flera verktyg: identiska mått och scroll. Grafdata, fjäder,
kurvor, synlighet och upp till60Hz uppdateringstakt ändrades inte.

Avgränsade diagnostikfönster är separata från normala hastighetsarmar.
CDP/OS bekräftade stor layoutkostnad, även utan V8-sampling. Enbart
SVG-geometriskrivningar avstängda, enbart fastlåsta exakta SVG-mått, och båda
tillsammans tog bort många invalidationer men inte den dominerande kvarvarande
kostnaden. De infördes inte som produktfunktion. En direkt callback vann
0 av199 lopp mot befintlig WebChannel och infördes inte i produktion.
Ett separat faktarads-containmentprov gav ingen vinst och togs bort.
En utökad diagnostik överskred först befintliga60000B sammanfattningsgränsen;
det misslyckade provet gav inga siffror. Detaljer komprimerades därefter med
redovisade utelämnade exempel, utan höjd gräns eller ändrat acceptanskrav.
V8-profilerarens klockmappning var ogiltig; inga enskilda glapp attribueras
utifrån den. CDP-kategorier och trådtider får inte summeras till en helhet.

**Booleska DOM-sättare, avslutat negativt prov efter avbrottet.** Två matchade
6s-armar med samma frysning och installerade efter9-binär behöll verkliga
kurvor, uppdateringar och kvalitetskontroller. Utan proxy:57 kompletta pass,
73,7ms median/151,7ms p95, layout1,572789 CPU-s och Main5,421875 CPU-s.
Enbart i diagnostiken hoppades19789 identiska booleska native-sättningar
över; med proxy:54 pass,80,4/162,5ms, layout1,565907/Main5,375 CPU-s.
Alla nio prototyper återställdes. Inga missade kompletta poster, exakta
checkpoint-/återläsningsprov passerade, noll behållna förbättringar i båda
fönstren. Ingen användbar hastighetsvinst visades och ingen produktproxy
eller utökad egenskapsändring införs. Första försöket stannade före START
och mätning då en ny wrapper saknade frysta fixturens HIDDEN107/POINTS736:
befintlig kontroll väntade2304 i stället för6624 punkter. Bara väljarnas
miljö återställdes till ursprungligt mätkontrakt; modell och krav ändrades inte.

**Adressalt, avslutat negativt prov.** Ett avstängt, begränsat cacheprov i
befintlig geometrigrupp klarade exakta modell-/metrik-/preview-/arbetsräknar-
och callbackjämförelser, inklusive SIMD0 och allokeringsfel. Det använde
enbart adressalt, inte avkodade modellvärden. Sex balanserade OFF/ON-par per
mask och fixtur gav4,6–14,9% långsammare ON-kärnor och1,8–2,7MB extra
tillfälligt minne. Optimeringen förkastas och tas bort. Ett verkligt separat
räknarfel repareras och behålls: efter delvis misslyckad radallokering måste
föräldrarnas minnestopp ta med faktiskt redan allokerade buffertar före
städning och seriell fallback. Normal numerik och lyckad grupps topp ändras
inte. Tidigare cache-felprov hade felaktigt jämfört arbetsräknare mot en
annan exekveringsplan; det rättades till samma injicerade fel på båda sidor.
Nytt exakt toppvärdesprov fångade dessutom den verkliga underräkningen.

**Fortsättning11/12.** Det förkastade adressaltprovet är helt borttaget.
Separat OOM-/återhämtningsprov verifierar den riktiga allokeringstoppen;
29 nativefall passerade efter städningen. Därefter infördes en förhandlad,
strikt privat flagga för mellansteg: alla SGD-uppdateringar utförs, men bara
det sista steget får en TRAIN_AFTER-utvärdering. Core gjorde redan så;
övriga mellanresultat användes inte. Slutlig TRAIN_AFTER, alla kontrollpaneler,
ordkontroller och antagningsbeslut kvarstår. Äldre binärer följer sin gamla
väg. Fulla31 nativefall passerade på26,362s, inklusive steg1/2/4, båda
matematikvägar, masker, tillväxt, fel, avbrott och kompatibilitet; fristående
statisk granskning fann inga konkreta fel. Inre kandidatord verifieras genom
exakt framåtkodning; gränshalvord och utanförliggande ord kontrolleras som förut.

36 alternerande nativepar med samma frysta modell och30 TRAIN/24 VALID gav
exakta modeller, förlustvärden och uppdateringar. Normförsök med två steg
gav32,471→26,289ms median inklusive sessionens arbete och med fyra steg
57,224→40,608ms; fulla masker gav47,459→43,564 respektive97,707→85,754ms.
Enstegsvägen har ingen säker vinst: norm15,592→15,774 och all25,188→27,991ms.
Detta är sex par per fall, ingen p95- eller hel-Qt-vinst. Färre borttagna
score-callbacks är avsiktligt; avbrott kontrolleras fortfarande före/efter
nativeanrop och mellan steg. Ingen slutmetrik hämtas från ett borttaget prov.

Grundnätets underhåll saknade geometrimottagare men producerade ändå fulla
scenförhandsvisningar som Main granskade före sin valfria callback. En intern
boolesk efterfrågeflagga härledd från den riktiga callbacken stoppar dessa
oanvända förhandsvisningar. Progress, score, kredit/ACK, residentbeslut och
full slutlig antagning körs fortfarande. Saknad flagga behåller äldre beteende;
standarden60Hz ändras inte för en riktig observatör. Ett verkligt workerprov
passerade på1,652s: exakta tränings-/tillväxtresultat, observerad/ej observerad
väg, äldre paket, avvisat felaktigt slutresultat och felaktiga flaggtyper.
Hela befintliga validerings-/workergruppen passerade därefter48 fall på
42,265s utan överhoppade fall; fristående statisk granskning fann inga fel.

Arm10 hade95 kompletta pass utan missar, median83,2/p95168,2ms;94 dashboard-
jobb observerades och ett missades.200 uppdateringar prövades,28 återförsök
och24 tillväxtprov, noll behållna förbättringar/tillväxter/checkpoint i fönstret.
PAUS och exakt sparning/återläsning av ord, filer, tensor och språk passerade.
Denna senare arm kan inte användas för att hävda att helheten blev snabbare.

**Återanvändning av träningsrader, negativt fynd.** En ren offentlig generator-
och policygranskning läste ingen modell. Inom satserna fanns inga identiska
hela rader. Över64 behållna rundor var intilliggande överlapp3/1890 rader.
En hypotetiskt oförändrad källa genom alla64 rundor gav41,04% historiska
radträffar, men första åtta rundorna gav inga. Med faktisk maskrotation i en
villkorad uppstart var fulla maskmatchande radträffar31,66%. Omedelbar retry
har samma30 rader men byter norm→all, så0/30 kompletta efterfrågade gradienter
kan återanvändas från normresultatet. Antagning, underhåll, tillväxt och
läroplansbyte bryter dessutom källbindningen. Ingen gradientcache införs
utifrån dessa siffror och ingen hastighetsvinst har påståtts.

**Tillfälliga register, verifierad numerik och blandad prestanda.** Återanvändning
av döda tillfälliga geometriska register inom varje rad är nu implementerad.
Alla befintliga spaner skrivs, verifieras och läses färskt; ingen numerik eller
kontroll tas bort. Endast sista gradientens celler läses senare, före slotens
återanvändning; domänackumulatorernas levande celler ligger utanför radarenan.
Kontrollbygge, återanvändningsbygge och skalär återanvändning passerade71 fall
på57,395s, inklusive exakta slutmodeller, fel/avbrott, OOM, nya livslängds-
och kapacitetsprov och ärlig sampel av det senaste spannet.36 alternerande
OFF/ON-par på samma frysta modell behöll numerik och faktiska arbetsräknare.
I30-radsprovet ökade full-gradientens TRAIN-exekutorer3→6 inom samma4MiB
koordinatreserv. Kärnmedian24,336→18,826ms; norm14,855→13,509ms och
normtillväxt14,149→12,659ms. Faktiskt tillfälligt operandminne ökade för
fulla gradienter3 954 192→7 464 096B; normens operandminne ändrades inte.
Detta är ingen fysisk minnesminskning eller extra virtuell beräkningskraft.

Efter11:s normala12s-Qt-arm var däremot långsammare:77 kompletta pass,
109,3ms median/233,2ms p95,165 prövade uppdateringar och noll behållna
förbättringar. PAUS och exakt återläsning passerade. Isolerad kärnvinst får
alltså inte presenteras som förbättrad hel-jobbtid. Ingen10×- eller60Hz-vinst
har visats; nytt sammanhållet prov återstår efter den nu begärda integrationen.

**Ny uttrycklig styrning11/12: ett sammanhängande geometriskt AI-nät.**
Användaren klargör att olika arbetsdelar och uppgifter är tillåtna, men att
geometrin skall vara ett och samma nät och befintlig kod skall kopplas ihop.
Primär-MLP och byte-transformer delar hittills bärare men inte lärda familjer.
Den valda lilla kopplingen återanvänder transformerns befintliga byte-inbäddning
E i symbolhuvudets indata, genom två residualprojektioner B[2,D]. MedD16
tillkommer32 q16-vikter,64B logiska koefficienter; en ny fysisk sida kan kosta
4KiB. B lagras i en ledig, strikt skyddad region i samma högra faktorbank,
offset=(rows+32)*rank, och flyttas inte vid FFN-/lagertillväxt. Nollinitiering
bevarar tidigare svar. B0 ensamt får inte kallas aktiv kunskapskoppling: prov
måste visa icke-noll B, primärgradient till samma E samt påverkan mellan
uppgifternas verkliga inferenser. Tvåsidigt kunskapsskydd krävs före samma
checkpoint/ACK. Gamla vikter, filer och lärda tillstånd återställs inte.
Kopplingen är implementerad och kontrollerad i Core, controller, transport
och filformat. Ingen ny laddad Main-markör påstås. B[2,D] och E får verkliga
analytiska gradienter från symbolförlusten; bytehuvudets befintliga in- och
utmatning använder samma E. Ett RAM-prov med H107/context16/D16/L3/FFN161
och16 vanliga SGD-steg, takt0,1, aktiverade31/32 B-koefficienter och ändrade
224/4128 E-koefficienter. Symbolkontrollförlust4,1489215364→3,6644637021.
Detta bevisar verklig förbindelse och delad träning, inte generell intelligens
eller en uppmätt hastighetsvinst. Källmodellen i provet var oförändrad.

**Ömsesidigt kunskapsskydd.** Symbolkandidater valideras även på bytehuvudets
24 breda fall,12 historiska ankare, aktuell upptäckt och tidigare exakt
förmåga. Bytekandidater måste även bevara symbolhuvudets fullständiga
kontrollpanel och historiska ankare. Förbättrade byteankare sparas även när
symbolträningen vinner. Ett gammalt symbolgradientprov får inte komponeras
med nyare E; det kasseras och prövas från färsk källa. Efter gemensam
symboladoption måste bytebaslinjen räknas om. Samma befintliga checkpoint-
skrivare och exakt native-ACK avgör publicering, även när språklig metadata
ändrats och arbetarens ursprungliga helmodellskvitto därför kasseras.

Core, ValidationClient/Worker, ModelCodec och Python-store validerar det
valfria deskriptorn oberoende. Kopplingshalvord får inte överlappa biasrader
eller gamla värden. v1-bindning, FFN-/lagertillväxt, gästanslutning och
återläsning bevarar kopplingen. En upptagen tät äldre tensor migreras inte
över användarens data: BANK_LAYOUT/REGION_OCCUPIED skjuter upp en omöjlig
koppling och den giltiga gamla modellen fortsätter. Ingen återställning sker.

**Holistisk kontroll av Logiklabb11/12.** Den gemensamma maskinägaren och
geometribäraren är redan befintlig arkitektur; den nya E/B-kopplingen ger
specifikt huvud-AI:ts två uppgifter delade lärbara vikter. Följande distinktioner
är granskade, inte nya lager:

|Del|Verifierad koppling|Avgränsning|
|---|---|---|
|Geometriskt huvud-AI|Symbol- och byteuppgift delar E, B, carrier, livstid, revision och checkpoint|B0 är neutral migration; antal reserverade adresser är inte antal tränade fria vikter|
|Doom/gäst|Samma maskinägare, verkligt koordinatminne, indata, bevarat lärande och filminne|Programmerad RV32IM-gäst, inte bevis att AI spelar eller lär sig Doom|
|DATA/rotor|Färsk gemensam geometri, revision, readback, program/invers och avbrott|Inversen gäller definierade symboloperationer, inte godtycklig förlustfull numerik|
|Replay|Befintligt RV32I-ankare och begränsat omräkningsarbete|Inte gästklocka, externa indata, inverterad SGD eller noll minne|
|Matrisverktyg|Härledd operator från verklig geometri och kontrollerad handoff|En härledd implicit matris är inte själv huvud-AI:ts tränade viktbank|
|Äldre språk/neural/AI-diagnostik|Gemensam registry/bärare och kontrollerade ägarbyten|Egna experimentregler; inga bevis att dessa automatiskt ingår i samma backprop-graf|
|Relations- och additionsvyer|Befintliga benchmark-/kretsverktyg med lifecycle-kontroll|Benchmarkresultat räknas inte som förvärvad AI-kunskap|

**Sammanhängande verifiering hittills.** Alla nedanstående körningar använde
installerad `.venv-windows` Python med `-X utf8 -B -m unittest`, befintliga
små fixtures och ägd scratch med slutstädning. Ingen agentskrivning i
användarens checkpoint eller omstart av Main gjordes.

|Moduler efter `tests.`|Fall / verkligt resultat|Omfattning|
|---|---|---|
|test_game_engine_cloud_geometric_computer test_game_engine_cloud_factor_learning|83 PASS /58,090s|Aktiv E/B, analytiska derivator, exakt neutral migration, v1, stale/utanförband, preview och rollback|
|test_game_engine_cloud_validation|49 PASS /45,685s|Verklig worker, transport, delad kandidats fulla tensor, falskt delta, ägarskap, efterfrågad observation|
|test_game_engine_cloud_causal_language test_game_engine_cloud_causal_native_client|65 PASS /26,466s|Byte-matematik, nya featurederivator och native-klientens kontroller|
|test_game_engine_cloud_model_codec test_game_engine_model_store|103 fall:102 PASS,1 explicit SKIP /21,856s|Exakt filroundtrip, deskriptor/tamper/dependencies, ägarskap, tillväxt, äldre format och isolerad store|
|test_game_engine_cloud_geometric_workbench|64 PASS /55,631s|Tvåsidigt verkligt kunskapsskydd, ACK, avbrott, historiska ankare, baslinjeinvalidering och befintlig controller|
|test_game_engine_cloud_causal_parallel_workbench|31 distinkta fall verifierade:29 PASS i86,873s-grupp, två kvarvarande PASS i riktade omkörningar|Befintlig parallellitet, stale/färsk källa, verklig primärtillväxt och exakt checkpoint; ingen ny full gruppkörning efter de två lokala testkorrigeringarna|
|test_game_engine_cloud_computer test_game_engine_cloud_computer_view test_game_engine_cloud_data test_game_engine_cloud_rotor test_game_engine_cloud_rotor_geometry test_game_engine_cloud_rotor_workbench test_game_engine_cloud_replay test_game_engine_cloud_matrix test_game_engine_cloud_matrix_workbench test_game_engine_logic_lab|124 PASS /29,430s|Ägarskap, logiska inverser, revision/readback, cancel, replay, matris-orakel, QML-panel/lifecycle|
|test_game_engine_cloud_guest_workbench test_game_engine_cloud_guest_files test_game_engine_cloud_guest_codec test_game_engine_cloud_guest_active_clock test_game_engine_cloud_guest|84 fall:83 PASS,1 explicit SKIP|Gästlivstid/filer/klocka/codec;34 guest-workbench-fall passerade15,048s efter två rättade DOM-fixturankare. Originalmotorns externa save/load-bevis kräver uttrycklig testavbild och hoppades över. Inga hämtade assets eller Main-start|
|test_game_engine_cloud_causal_omni_growth|20 distinkta fall verifierade:14 PASS i första gruppen, sex berörda PASS efter riktade fixturrättningar|Alla sex områden/heldout,32 verkliga lärförsök, exakt16-rundors avslag/retention, faktorregression, arbetsbudget/cursor, curriculum och riktig growth-ACK|

Det nya native-fallet
`test_native_shared_network_preserves_adapter_and_matches_causal_core_after_primary_training`
passerade i båda klasserna `RelationCloudCausalNativeTests` och
`RelationCloudCausalRegisterReuseTests`:2 PASS/13,968s. Full/norm och ett/två
steg gav exakta Core-modeller och bevarad koppling efter verklig symbolträning.
Det är ett funktionsprov, inte en extra oberoende prestandamätning.

Utökad aktiv-E/B-kontroll av gästanslutning→stängning→Codec-roundtrip
passerade i det befintliga factor-learning-fallet0,576s: exakta B/E/tensor,
språkmetadata, primärord och verklig inferens samt oberoende ägda buffers.
Första tillagda assertionen jämförde felaktigt även gästens200 extra device/
kontrollord med primärens130 ord och misslyckades; nu jämförs primärbandet
under installerad gäst och samtliga ord efter stängning/återläsning. Ingen
produktionsändring eller tyst borttagning av motsvarande kontroll gjordes.

Äldre causal-parallel-fixturer fångade huvud/antal skrivningar före den nya
neutrala migrationen. De förbereder nu kopplingen före sin fångst. Ren
primärcadence använder en uttryckligt testägd E0/B0 med verklig nollgradient
för decoder, uppmätta ankare och oförändrad verklig MLP-SGD/tillväxt. Det
isolerar livstid/scheduler utan att kringgå något av de två skydden; aktiva
icke-noll-kopplingar testas separat. Två gamla kompositionskrav ersattes
med stale-avslag och ny källberäkning eftersom deras gamla separata E-band
inte längre är oberoende. Resursprovet kräver fortfarande verkligt positivt
registerminne; en begränsad20ms testobserverkostnad gör mätningen oberoende
av om en rad annars hinner sluta före nästa60Hz-sampel. Inga sådana fördröjningar
eller påhittade byte/provresultat finns i produktionen.

Omni-growths sex berörda fixturer migrerar nu sin ägda källa innan exakt
källfångst/spargrind. En dubblerad assert-import i ett kontrollerat testmodul-
omslag togs bort. Upptäcktsprovens källidentitet kontrolleras även för de
verkliga symbolkandidater som det nya tvåsidiga skyddet måste mäta; exakta
retentions-/scorekrav behålls. Första riktade sexkörningen gav5 PASS/1 FAIL
på16,533s; återstående32-försöksfall passerade9,416s efter denna uttryckliga
proveniensanpassning. Ingen ny full gruppkörning eller produktionsändring
gjordes för dessa testjusteringar. En oberoende läsgranskning av båda
Workbench/Validation-skydden fann inga kvarvarande konkreta fel i källbindning,
avbrott/deadline, historiska ankare, ACK eller stale-avvisning.

Qt-fallet `test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work`
i `tests.test_game_engine_cloud_ui.RelationCloudUiTests` passerade12,423s:
76 stabila rader,0px scrollglidning, korrekt unikt parameterantal utan dubbel E,
gemensamma byte-/symbolrubriker,9 avslutade AI-försök och1 primärförsök med8
SGD-steg. Common-owner- och shared-verktygsfallen passerade också. Gästens
verkliga Qt/WebChannel/store-fall passerade27,164s med sparning/återläsning,
tangentbord, öppna/stäng under drift, fullt32-filarkiv och annan data bevarad.
PAUS869,55ms; canvas-pixlar är verifierade, faktisk compositor/Doom-FPS är inte.
Det äldre gästprovets64-MLP-uppdateringsgräns misslyckades två gånger efter
START:s nya byte/symbol-uppstart: efter10s körde9 verkliga byteförsök och13
uppdateringar fortfarande kontinuerligt, utan fel. Provet har därför explicit
bytt arbetsenhet till8 avslutade byteförsök OCH1 verkligt8-SGD-symbolförsök,
med samma10s-gräns och oförändrade lagrings-/livstidskrav. Ingen sådan ändring
används som bevis för den separata prestandamålsättningen.

**Logiklabb/reversibilitet.** Befintliga SHIFT/ADD/CSWAP har symbolinverser.
RelationCloudReplay har ett fast ankare och nuvarande RV32I-tillstånd i stället
för växande steghistorik, men bakåtsökning räknar om; det är inte en O(1)-invers
eller0B totalt och vägen omfattar inte Dooms gästklocka/externa indata.
CPU-fasernas kommentar om alla godtyckliga Float32-bytes var för stark:
importerat-0 kan bli+0 även när symbolerna återställs. Kommentaren rättas,
ingen dold historik eller ny avvisning av användardata införs.

**Hela pass efter integration, arm12.** Normal12,0378s QtQuick-D3D11/native-arm
med samma412300B frysning och vanliga aktuella kontroller gav113 kompletta
pass,73,8ms median/159,3ms p95, inga missade passtider och248 privata
uppdateringar.29 tillväxtprov/39 återförsök gav ingen antagen förbättring
eller tillväxt; detta är fortsatt inte en framgångsrik inlärningsmätning.
Exakt PAUS och återläsning av ord/filer/tensor/språk passerade. Nya
checkpointen i ägd scratch var412482B; migrationen sparar deskriptorn och
befintliga ord, inte ett extra tränat nät. Kausal kontrolls verkliga worker-
median15,576ms men hela kontrollens roundtrip40,3ms och hela pass73,8ms;
det är fel att redovisa kärntiden som uppnådd jobbtid. ACK-paketens köväntan
hade median23,8ms i29 observerade poster. Färsk visad geometri15,04Hz,
faktiska draw18,44Hz;60Hz uppnåddes inte. Andra användarprocesser och Main
fortsatte; ingen annan agenttest körde under detta fönster.

Återskapning av arm12: sätt `GG_GEOMETRIC_FRAME_NATIVE_CAUSAL=1`,
`GG_GEOMETRIC_FRAME_NATIVE_GPU=1`, `GG_GEOMETRIC_FRAME_HOST_RHI=1`,
`GG_GEOMETRIC_FRAME_SECONDS=12`, `GG_GEOMETRIC_FRAME_MAIN_PROFILE=1`,
`GG_GEOMETRIC_FRAME_HIDDEN=107`, `GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD=736`,
`GG_GEOMETRIC_FRAME_SOURCE_FILE` till en ägd fryst testmodell och
`GG_GEOMETRIC_FRAME_NATIVE_BINARY` till `native_binary()`s verifierade
installerade binär. Rensa övriga diagnostiska FRAME/CPU-variabler. Anropa
`RelationCloudUiTests(methodName='runTest').run_qt_check('geometric-frame-rate')`
från `tests.test_game_engine_cloud_ui` med samma Python. En annan modell
är ett nytt prov, inte återverifiering av just den historiska frysningen.

**Kvarvarande prestandamål.**10×,5ms och60Hz för kompletta arbeten är inte
uppnådda. Det verifierade nya nätets kopplingar får inte presenteras som
obegränsad virtuell kapacitet eller att alla fristående experiment blivit
samma lärande algoritm. Användarens Main och aktiva installerade runtime
bevaras; ingen laddad ny markör påstås före vanlig omstart.

**Tillfälligt underlag11/12.** Den exakt upplösta ägda temporära katalogen
kontrollerades:52 filer/2 304 273 logiska B, inga länkar/reparse-punkter och
inga barn utanför målet. Vanlig rekursiv PowerShell-städning av just detta
mål avvisades före exekvering av verktygets automatiska policykontroll;
inga filer raderades och ingen alternativ raderingsmekanism användes.
Frysningen och små sammanfattningar ligger därför tillfälligt kvar inom
16MiB-gränsen som reproducerare för det ännu olösta prestandamålet.
Kanonisk rapport och nödvändig installerad runtime bevaras. Detta är inte
en påstådd lyckad slutstädning eller frigjort diskutrymme.

## Patch 129: ta bort väntan som tillkom efter 125, med fortsatt primärt lärande — 2026-12-08/09

**Avsikt.** Användaren såg samma glapp efter128, hänvisade till fungerande125
och bad uttryckligen om kodgranskning. Reparera vidare från nuvarande modell;
återställ inte125 och ta inte bort grundnätets fortsatta lärande/tillväxt.

**Verifierad kodorsak.**126 lade ett bokstavligt `await runPrimaryService`
efter vart åttonde avslutat AI-försök, sedan alla kausala grenar dränerats.
Nästa AI-jobb fick inte starta innan primärens kompletta förevalidering,
SGD, eftervalidering och eventuell matchad tillväxt var färdiga. N8 med64
fall före/efter gör384 kontrollfaser av418 totala faser, inte bara8 steg.
Detta förklarar ett nytillkommet periodiskt glapp;127/128:s lokala besparingar
tog inte bort den seriella väntan.125:s text-/FFN-träning gick däremot förbi
primärträningen helt. Vi återinför inte det bortfallet eller en gammal modell.
Den kontrollerade jämförelsen nedan är128→129 på samma aktuella bytes,
inte en påstådd körning av en bevarad fullständig125-binär.

**Sammanhängande reparation i befintlig kod.**

- Samma controller behåller högst ETT privat primärförsök med fångad modell,
  session, revision, generation och deadline. AI-pass fortsätter medan dess
  numeriska arbete pågår. Den heta AI-loopen väntar aldrig på ett ofärdigt
  primärprov. Ett färdigt prov lämnas tillbaka vid en avslutad kausal gräns;
  bara den befintliga ägaren får då välja, spara och publicera. En ändlig
  maxPasses-anropare dränerar sitt sista prov; PAUS/kommando avbryter det.
- Samma primärservice utför8 uppdateringar per gren, alla64 före-/efterfall,
  befintligt områdesskydd, återkoppling och matchad tillväxt. Det finns ingen
  ny modellfil, beständig scheduler, träningskorpus eller avkodad viktcache.
  Cadence-skulden är begränsad till8; fler försök köas inte obegränsat.
- Färdiga primärresultat får inte skriva över senare AI-lärande. Core-funktionen
  `applyPrimaryUpdateAsync` fångar alla tre indata före callbacks och gör
  full admission. Den kräver samma bas/current-layout, literal primärscen,
  färska LOGISKA primärord (även faktorvikter), pose, filer och fasta metadata.
  Primärkandidaten får inte ändra språk/decoder/filer/processor eller seed;
  räknarna får inte gå bakåt. Ett nyare AI-huvud får ha växt i sitt eget band,
  med tom utvidgning i basen och bevarade grannhalvord/övriga tensorvärden.
- Generiskt lager behåller senaste AI-tensorn och språkmetadata tillsammans
  med primärens nya scen/bredd. Bundna vikter projiceras genom befintliga
  geometriska halvordstransaktioner; packed/saltade celler bitmaskas inte ihop.
  Slutlig full admission kräver exakta primärord samt senaste språk/filer.
  Samma pose med större primärscen stöds. Inkompatibel källa ger STALE och
  inget tillstånd adopteras. Ingen beskrivning/räknare eller publik trust-flagga
  används som ersättning för de färska bevisen.
- Samma `commitSaved` och exakta ACK avgör publicering. En kombinerad kandidat
  kan inte accepteras som den gamla arbetarens exakta helmodell: det gamla
  artefaktet kasseras och samma arbetare får sedan den aktuella källan på nytt.
  Befintliga kausala kontrollrapporter återbinds ENDAST efter bevisad kombination
  och exakt ACK, för samma gamla cachehuvud/revision. Alla ordinarie exempel-,
  kontext- och provplanskontroller gäller fortfarande. Fallet med samma huvud
  använder fortsatt vanlig återbindning; ingen ny rapportauktoritet införs.
- Bakgrundsprimären får inte flush:a, publicera, hålla kvar eller rensa den
  kausala arbetsvyn under ett pågående AI-pass. Verklig primärtid redovisas
  fortfarande separat; inga snabba konstgjorda deljobb eller grafvärden skapas.
  Gamla generationers cleanup får inte avbryta/frigöra en ny arbetare eller
  återställa dess cadence. PAUS, frågor, material, utgången budget och sena
  kvitton dränerar privata försök genom samma livstid.

**Kontrollerad faktisk jämförelse.** En enda ägd kopia av den då aktuella
checkpointen lästes:412299B,107 primära neuroner, context16,6624 punkter
(736/klot),35872 AI-parametrar, bredd16/3 block/FFN161,655 AI-steg. Primärens
4759 använda punkter låg under triggern, så båda armarna behöll samma arena.
Samma installerade verifierade native-binär, verklig QtQuick-D3D11 och AMD
Radeon/ANGLE,960×720 exponerat ickeaktiverande testfönster.12.081s före och
12.076s efter. Ingen Main-input, omstart eller agentskrivning i originalmodellen.
Inga andra agenttester kördes under de två GODKÄNDA mätfönstren; användarens
Main och annan okontrollerad värdlast fortsatte. En mellanliggande efterarm
överlappade Core-tester och uteslöts uttryckligen; inga fartslutsatser från den.

| Samma frysta modell |128, seriellt primärprov |129, privat primärarbete parallellt |
|---|---:|---:|
| Slutförda AI-försök |29|34|
| AI-försök under avslutade primärlivstider |0|7 (4+1+2)|
| Median mellan AI-slutföranden, ms |313.4|342.4|
| Mellan AI-slutföranden, p95/max, ms |1403.0 /1497.3|602.8 /771.1|
| Största AI-gap som skär primärlivstid, ms |1497.3|602.8|
| Median helt AI-försök, ms |234.4|277.2|
| Färsk rendering, median gap, ms |166.6|200.0|
| Färsk rendering, p95/max gap, ms |466.5 /650.0|350.0 /399.9|
| Antal färska renderade tillstånd |65|60|

Det finns alltså faktisk AI-progress under primärarbetet och färre stora
gap. Det är INTE en förbättring av alla medianer, alla jobbtider eller
bildfrekvensen. Ingen20×/200×-vinst,6–15ms eller jämnt60Hz hävdas.
Primärjobbet utför fortfarande sitt fullständiga arbete; det är den tidigare
globala väntan på det numeriska provet som har tagits bort.

Båda fönstren hade tre avslutade primärlivstider med8 uppdateringar vardera,
ingen adopterad primärändring. Efterarmen hade dessutom en öppen/censurerad
livstid vid mätgränsen; räknarsnapshoten var då4 pass/32 uppdateringar. Den
öppna livstiden räknas inte som en avslutad och dess hela tid uppskattas inte.
Alla rapporterade områdesfel var exakt lika mellan armarna; inga
instrumenteringsdrops eller native-terminalfel. PAUS och exakt återläsning
av ord, filer, tensor och språk PASS i båda. Detta är inte bevis för nya
neuroner eller förbättrad kunskap på användarens107-modell under just12s.

**Funktionell evidens.** Full Core72/72 PASS,0skips,75.953s. En sammanhängande
Workbench/kausal-parallell/gemensam-tillväxtkörning108/108 PASS,0skips,
273.928s. Ett ytterligare resident-fall PASS7.929s efter den körningen.
Sista observatörs-/metadata-gruppen4/4 PASS1.624s; separat färsk import visar
disk129. Totalt185 distinkta unittest-PASS,0skips. Fokuserade mellanprov
räknas inte dubbelt. Filkatalogen skrivs och verifieras efter denna slutnotering.

- Ett faktiskt N8-prov med384 scorefaser kan hållas medan minst12 kausala
  försök avslutas. Ett färdigt primärresultat får inte spara medan ett kausalt
  kvitto hålls. Nästa serialiserade gräns publicerar genom korrekt ACK.
- Verkliga senare AI-uppdateringar, FFN-tillväxt och historiska ankare bevaras
  tillsammans med primärändringen. Felaktigt ACK publicerar inte kandidaten.
  De författade lifecycle-TRAIN-fixturerna är uttryckligen märkta som sådana;
  riktig områdesvalidering är kvar, och full gemensam inlärning testas separat.
- Core testar generiskt/bundet lager, tom tillväxtsvans, delade packed-halvord,
  äkta accepterad4→5-primärtillväxt med större scen, stala primärord/pose/filer/
  konfiguration, främmande payload, alias, mutation efter callback och cancel.
- Ett41-pass controllerprov behöll fyra verkliga N8-förbättringar och sedan
  matchad tillväxt4→5:48 försökta uppdateringar,40 behållna primärsteg och5
  checkpoint-ACK. Tillväxtkontroll3.431693936, kandidat3.406995138,16 faktiska
  uppdateringar/768 scorefaser över båda grenarna. Decodern bevarades exakt.
  Detta är en liten syntetisk testmodell, inte ett påstående om ny bredd i Main.
- Det extra resident-fallet håller arbetarens äkta8-SGD/384-score-resultat
  medan16 verkliga AI-försök och senare AI-ACK sker. Den gamla residenta
  kandidaten får decision.accepted=false. SAMMA arbetares nästa request har
  residentSeed=true och exakt aktuell, ACKad kombinerad helmodell. PAUS/cancel
  frigör ägare och alla arbetare. Första försöket hade en felplacerad
  testspärr som stoppade nästa kausala gräns; den flyttades till andra
  primärstarten. Inga produktionsgrindar eller numeriska kriterier sänktes.

Exakta funktionella körkommandon från projektroten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_geometric_computer
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_omni_growth
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_composed_primary_discards_its_exact_resident_artifact_and_reseeds_the_current_combined_head
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_primary_cadence_shadow_keeps_source_identity_and_bounds_exact_completion_samples tests.test_app_patch
```

**Mätmetod.** Återanvänd
RelationCloudUiTests.run_qt_check('geometric-frame-rate') med scoped
GG_GEOMETRIC_FRAME_SOURCE_FILE (EN ägd kopia), SECONDS12, härledda HIDDEN107/
POINTS_PER_CLOUD736, PRIMARY_COMPARISON1, NATIVE_CAUSAL1, NATIVE_GPU1,
HOST_RHI1 och NATIVE_BINARY från native_binary()[1]. Alla envnamn ovan har
GG_GEOMETRIC_FRAME_-prefix. CPU-/Main-profil och PRIMARY_REFERENCE är av.
Primär/cadence-instrumentet fick nya promise-ankare och TVÅ överlappsräknare
(totalt och per avslutad livstid) inom samma numeriska reservoar1024×4+64×10
Float64. Samma observatör i båda armarna. Tidstämplade operation-hookar mäter
verkliga slutföranden, inte rAF-samplade gissningar. Livstiden innefattar
förberedelse, numerik, admission, väntan på publiceringsgräns, ACK och cleanup;
överlappsräknaren hävdar inte exakt fysisk CPU-samtidighet. Ett separat
observatörsprov skapar ett riktigt tidstämplat avslut inne i ett öppet spann.
Befintlig komprimerad stdout behåller aggregat/drops inom64KiB, explicit
räknade exempelstrykningar gäller även PRIMARY-läget. Core-/codec-modulernas
ursprungliga identitet och privata ägarregister forkades inte.

**Lagring och begränsningar.** HISTORICAL_REPORT_ONLY: fryst modell, JSON-
sammanfattningar och alla ägda Qt/native/Node-barn är nu rensade. Slutlig ägd
katalog mätte545213B; de två rena Qt-armarna rensade412380B vardera, minst
1369973B uppmätt frigjort underlag. Kontaminerad arm städades också, utan
ytterligare bevarad totalsiffra. Installerad aktiv native-binär och samtliga
användarmodeller behölls. Endast denna kurerade kanoniska rapport och berörda
befintliga käll-/testfiler finns kvar. En ny körning på då aktuell checkpoint
återskapar metoden men inte de historiska modellbytesen.

Medel-/medianhastighet, Main:s verkliga bildfrekvens, snabbare numeriska
primärprov och millisekundmålet återstår att förbättra.128:s övriga diagnostik
och begränsningar gäller fortfarande; denna patch gör inga nya GPU- eller
oberoende parameterkapacitetsanspråk. Ingen Main-omstart eller observation av
laddad129 hävdas före användarens vanliga omstart.

## Patch 128: billigare privat admission, men återkommande hack kvarstår — 2026-12-08

**Ursprunglig avsikt.** Användaren såg fortfarande kraftiga glapp efter127 och
bad att jobbtiden skulle observeras på riktigt. Behåll fortsatt primär- och
AI-inlärning, tillväxt, samma modell, alla kvalitetsgrindar och checkpoint-ACK.
Ingen återställning, färre kontrollfall, påhittad rörelse eller grafutjämning.

**Utfall.** Lokal dubbelkontroll är reparerad, men det beslutade målet om ett
jämnt snabbt flöde är INTE uppnått. Ingen generell hastighetsvinst eller60Hz
hävdas. I det första parade slutprovet blev hela jobbtiden snarare längre.
Detta är en sammanhängande admissions-/livstidsreparation, inte ett kvitto på
att den stora hackigheten är löst. Användarens Main och checkpoint ändrades
inte av agenten; dess laddade127-markör uppdateras inte av skrivningar på disk.

**Faktiskt observerat.** gg-live-eyes fångade huvudfönstret utan fokus/input.
Utöver en detaljbild granskades tre2s-klipp av jobbpanelen:121 bilder över
5.583s faktisk täckning,19.4/21.1/22.8 mottagna bilder/s, största gap85/69/68ms.
Kategorierna omfattade vanlig AI-träning, grundnätsträning710.6ms och
grundnätstillväxt1121.8ms långt efter start. Modellen hade vuxit till100
primära neuroner i detaljbilden. En6s-leverans blev trunkerad och användes
inte som bildbevis. Detta var inte en kontinuerligt granskad minut/25fps.
Ögonflödet stoppades; ingen bild/video sparades av testharnessen.

**Sammanhängande ändringar.**

- Förhandsmeddelandet får endast tillföra en självständigt fångad scen. Efter
  befintliga strikta schema-, språk-, tensor-, fil-, pose-, tids-, bredd- och
  räknarbindningar avläses primärgeometrin på nytt utan att återavkoda den
  EXAKTA privata oförändrade generiska tensorn varje bild. Bundna/mappade
  tensorer, offentliga tensor-kopior och terminala kandidater behåller full
  admission. Felaktiga primärord/padding/marginaler kan fortfarande inte döljas.
- En asynkron generell ägare kontrollerar ursprunglig aliastopologi och fångar
  alla bytes före callbacks. Den gör en full oberoende admission och använder
  befintligt opakt ägarskap. Rapporter läser färska primärord och exporterar
  oberoende kopior; privata validerade snapshots kopierar packed pages utan
  ännu en tensoravkodning. Ingen offentlig trusted-/skip-parameter tillkom.
- Ett gammalt arkivvittne kan inte certifiera ett nytt AI-huvud efter inlärning:
  återbruk av en generisk tensor kräver alla tensor-/minnesheaders, ordnade
  sidindex, VARJE Uint32-cell och byteexakt observerad pose. Ändrad/bunden
  tensor eller pose får vanlig full kontroll. Exporter/callbacks delar inga
  auktoritativa buffertar och sena mutationer kan inte ändra den fångade källan.
- Client använder samma befintliga arkivvittne för den kalla asynkrona källan.
  Ett giltigt varmt residentjobb behåller sin omedelbara väg. Om accepterad
  tillväxt ökar scenens punktantal förnyas vittnet kooperativt utan att kasta
  den färdiga arbetaren. Avbrottsguarden och post kontrollerar jobbid/livstid
  igen EFTER återinträdande shouldCancel-callbacks. En gammal callback får inte
  överföra/frigöra en ersättningskörnings vittne eller publicera ett sent jobb.

**Mätning och dess gränser.** Befintlig opt-in Main-profil fick enbart
begränsade förhands-/callbacktimer i de fyra befintliga testskuggorna. Core,
codec och privata ägarregister behöll ursprunglig modulidentitet.112 Main-
och16 Host-stadier behåller högst64 numeriska sampel vardera, totalt64KiB
numerisk reservoar; inga modell-/sid-/radpayloads. Kompakt JSON behåller
aggregat och explicita räknare inom befintlig64KiB stdoutbudget; utelämnade
dubbla exempel räknas öppet. Inga acceptanskriterier ändrades.

En fryst377739B modellkopia hade104 primära neuroner,35872 AI-parametrar,
16 dimensioner,3 block, FFN161,652 AI-steg och14 filsidor. Samma verifierade
installerade native-binär användes. Ett tidigt35728-parameternamn var en
gammal anteckning och korrigerades mot faktisk header innan slutsatserna.
Parade12s-fönster: software QtQuick-host, faktisk AMD/Direct3D11 ANGLE,
native AI. Main fortsatte arbeta; annan värdlast är inte kontrollerad.

| Mått | Ursprunglig127 | Admissionsreparation128 |
|---|---:|---:|
| Slutförda AI-försök i fönstret |22|18|
| Median helt AI-försök, ms |275.9|344.9|
| Två primärjobb, medel Core-tid, ms |553.9|755.2|
| Primär post till terminal, medel/max, ms |736.4 /1076.2|1055.8 /1726.8|
| Preview describe, median/max, ms |7.2 /8.3|5.0 /6.3|
| Rita / färska tillstånd, Hz |7.82 /4.04|6.40 /3.08|

Det lokala previewarbetet blev mindre; hela flödet blev inte bevisat snabbare.
TRAIN-parentadmission hade median6.5 men p95218.1/max246.4ms före ändringen;
efteråt kvarstod svansen. Native-signalens Main-sida hade en kalibrerad
inleveransuppskattning omkring40.6ms med4.15ms osäkerhet. Host-signal till
QML låg omkring1.3ms i median. Långa50–148ms-taskar återkom både under och
utanför primärprov. Statusobservatören kostade1.5ms median/3.5ms max i slutarmen.

Dispatcherprovet gav13 enpakets-ACK med köväntan217.1ms median/513.1ms max,
mot8ms median/13.4ms max för15 observerade synkrona admission/callbacktaskar.
Köväntan räknas från worker-ingress och kan inkludera tidigare köarbete;
runMs omsluter ENBART synkron run, inte async admissionfortsättningar. Dessa
mått isolerar alltså inte själva OS/browser-schemaläggaren som orsak.
En oberoende färsk kodgranskning hittade ingen verifierad dispatchbugg:
befintlig user-visible postTask tävlar redan med8ms timer och ordningen/
kreditgränserna bevaras. En timer gör arbetet körbart, inte garanterat kört.

Ett befintligt6s CPU-prov dominerades av program/native/okänt, cirka4450ms
av3903 sampel, inte en namngiven JS-funktion. Klockmappningen var OGILTIG
(startkommandot blockerade1612.5ms), varför inga enskilda gap får tillskrivas
stackar. GC uppskattades till69.1ms. Ett första riktigt QtQuick-D3D11-prov
passerade funktionellt, men överlappade Core-regressionen genom en
koordineringsmiss; dess hastigheter är uttryckligen belastningsstörda.

En sista SEKVENTIELL6s+6s hypotesjämförelse utan samtidiga agenttester använde
en enda färsk377740B modell med107 primära neuroner/35872 AI-parametrar.
Normal headroom-reservation gav5184→6624 punkter i BÅDA armarna. Samma
native-binär, verklig QtQuick-D3D11 och AMD ANGLE,960×720 exponerat,
ickeaktiverande/inputtransparent testfönster. Bara childenv i befintlig
run_bounded ändrades i B: --disable-renderer-backgrounding,
--disable-background-timer-throttling, --disable-backgrounding-occluded-windows.
Flaggorna tillfördes; att Chromium erkände var och en verifierades inte.

| Mått | Vanliga flaggor | Tre tillagda flaggor |
|---|---:|---:|
| Slutförda AI-försök |14|13|
| Rita / färska tillstånd, Hz |10.55 /4.95|9.43 /4.46|
| Median ACK-köväntan, ms |164.4|213.9|
| Median synkron callback, ms |7.3|9.0|
| Längsta slutförandegap, ms |1766.6|1933.2|

Ingen användbar vinst: INGA bakgrundsflaggor infördes i produktion. Båda
armarna hade0adoptioner, inga instrumenteringsdrops och sexområdes-discovery
med samma rapporterade medelfel4.249513522492324 och accuracy1/6, samt lika
historiska anchorobjekt. De ursprungliga12s-armarnas kompletta per-domänfel
bevarades däremot inte; vi kan INTE retroaktivt hävda sex numeriskt lika
domänresultat från dem. Exakt checkpoint/reload är ett separat bevis.

Ett litet RAM-prov på104-kopian visade N8/418 verkliga faser,384 scorefaser,
bevarad källa/tensor/filer: första async tensorclone3.31ms; privata exporter/
rapporter0fulla tensoradmissioner; kvarvarande tre sync clones och en full
slutkontroll sammanlagt cirka7.9ms. Hela ordinary-realm Node-körningen var
439.64ms och är INTE Qt-workerprestanda. Ytterligare tensorcache motiveras
inte av detta som lösning på700ms-stoppen.

**Verifiering och återskapning.** Kör från projektroten med installerad Python:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_geometric_computer
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_validation
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_native_client tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_omni_growth
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_main_profile_shadow_modules_keep_real_native_admission_and_bounded_timing_only tests.test_app_patch
```

De tre första grupperna:67/67 på69.182s,47/47 på55.483s och102/102 på208.035s.
Sista profil-/metadata-gruppen:4/4 på2.045s; separat färsk import visar disk128.
Totalt220 olika PASS, inga skips. Fokuserade mellanprov räknas inte igen.
Ingen omstart/observation av laddad128 i användarens Main hävdas. Omfattar full Core,
verklig train/grow/checkpointparitet, reentrant cancel, accepterad förstoring
9×128→9×256, stale decoder/pose/padding/alias, native Client samt gemensam
sexområdesinlärning och residenta samtidiga arbetare.

Qt-kommandot är befintlig
tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence
med scoped GG_GEOMETRIC_FRAME_SOURCE_FILE (EN ägd kopia), NATIVE_BINARY från
native_binary()[1], HIDDEN/POINTS_PER_CLOUD efter faktisk inläst headroom,
SECONDS12, NATIVE_GPU1/NATIVE_CAUSAL1/MAIN_PROFILE1 för första paret.
CPU-diagnosen: SECONDS6/CPU_PROFILE1 utan MAIN_PROFILE. Sista paret:
HIDDEN107/POINTS_PER_CLOUD736/SECONDS6/HOST_RHI1/NATIVE_GPU1/NATIVE_CAUSAL1/
DIAGNOSTICS1, utan övriga profiler. Använd GG_GEOMETRIC_FRAME_-prefix på
samtliga dessa envnamn. Kör en arm i taget med samma ägda bytes/binär och
alltid ArtifactBudget/finally. Att nu läsa en fortsatt tränad checkpoint
återskapar metoden men inte de historiska siffrorna.

Initialt profilförsök överskred stdoutgränsen och användes inte som PASS;
kompakt leverans behöll gränsen. Två setupförsök stoppades FÖRE START vid
felaktigt förväntat punktantal; de städades och har inga hastighetssiffror.
Det sista paret använde verifierad faktisk headroom i stället för en gissning.

**Lagring och kvarvarande hinder.** HISTORICAL_REPORT_ONLY för mätningarna:
råmodeller, profiler och full stdout behölls inte. Alla ägda testkataloger,
Qt/native/Node-barn och ögonstöd avslutades. Enbart kurerad text i denna
kanoniska rapport och berörda befintliga testhjälpare behålls. Uppmätt
frigjort underlag omfattar377739B fryst huvudkopia plus1202502B för sista
parets kopia/två tillfälliga stores, minst1580241B; övrig rensad scratch har
ingen bevarad totalsiffra. Inga SDK/binärträd eller användarmodeller raderades.
Huvudhindret är fortfarande långa uppdaterings-/arbetsspänn; deras exakta
synkrona/async/native-orsak är inte säkert lokaliserad. Nästa reparation måste
kunna visa en faktisk helhetsvinst, inte bara billigare preview eller jämnare graf.

## Patch 127: mätt skillnad mot 125-flödet och jämnare grundnätsarbete — 2026-12-08

**Avsikt.** Användaren upplever hackigare/långsammare jobbtid efter126 och vill
jämföra mot125 som fungerade bättre. Behåll126:s fortsatta grundnätsträning,
tillväxt, samma modell och checkpoint; felsök och optimera utan nollställning.

**Verifierad skillnad.**126 lade ett helt primärprov efter vart åttonde
slutfört AI-försök. N8 med64 kontrollfall före/efter gör136 framåtberäkningar,
inte bara8 träningssteg, och418 geometriska faser vid nonzero sampleRound.
Matchad tillväxt gör båda grenarna. Dessutom stängdes den verkliga primära
arbetaren efter varje sådant prov och nästa redan förberedda TRAIN-plan
slängdes. De vanliga kausala kernel-/passalgoritmerna ändrades inte i126.
Tidigare125-rapporters mindre modell och andra last får inte användas som
versionsbenchmark mot dagens större modell.

**Kontrollerad jämförelse.** Befintlig Qt/native-cadencefixtur fick ett opt-in,
begränsat instrument: verkliga recordOperation-ankomsttider för de första1024
slutförda jobben och64 kompletta primärspänn. De är inte rAF-samplade.
Referensen är126 med ENBART primärdispatch avstängd i en ägd testkopia, inte en
fullständig historisk125-binär. Båda använder samma observatör, övriga moduler,
modellbytes, sessionsdata och verifierade native-binär. Produktionsflödet och
användarens Main återställdes inte.

En enda läsning av den verkliga modellfilen frystes:377 739 B, primär97,
context16,17 184 behållna primärsteg; AI35 728 parametrar, bredd16,3 block,
FFN160,647 behållna AI-steg och14 filsidor. Samma installerade native-binär
om79 360 B användes i alla armar. Nominella12s-fönster, software QQuick-host,
WebGL via AMD/Direct3D11 ANGLE. Annan värdlast är inte kontrollerad. Inga
samtidiga tunga agentprov kördes i mätfönstren.

| Mått | Primärarbete undanhållet | Ursprunglig126 | Slutlig127 |
|---|---:|---:|---:|
| Exakt slutförda AI-försök |32|23|26|
| Primärprov / faktiska privata uppdateringar |0 /0|2 /16|3 /24|
| Primärarbetare skapade |0|2|1|
| Första kalla primärspänn, ms |—|1778.5|1629.3|
| Följande varma primärspänn, ms |—|1785.3|532.1 /591.9|
| AI-mellangap med primärarbete, ms |—|2129.3 /2401.8|2124.9 kall;1103.1 /923.5 varm|
| Median AI-mellangap utan primärarbete, ms |332.9|336.8|334.6|
| Median helt AI-försök, ms |248.3|242.8|258.6|
| Rita / färska tillstånd, Hz |8.52 /4.63|8.43 /4.55|8.51 /4.30|

Således förklarar primärblocken de NYA periodiska glappen; de vanliga jobben
var ungefär lika långsamma i båda basarmarna. De varma primärblocken blev
ungefär3 gånger kortare i det slutliga provet.26 mot23 är cirka13% fler
slutförda AI-försök samtidigt som24 mot16 är fler faktiska privata
träningsuppdateringar. Uppdateringarna är försök, inte behållna lärsteg:
ingen kontroll eller kandidat adopterades i dessa fönster. Alla sex kausala
och alla sex primära BEHÅLLNA kontrollresultat var exakt lika mellan armarna.
Dessa små matchade fönster visar ingen allmän stabil hastighetsfaktor.

Ett mellanprov med bara varm arbetare/ordbuffert gav24 AI-försök och varma
primärspänn1150.6ms. Detta var endast en delvinst; den motiverade vidare
optimering av upprepade parameteravläsningar, inte ett påstående om jämnt flöde.
Det första referensförsöket fullföljde sitt Qt-fönster men en felaktig
sammanfattningsnyckel avbröt paret före andra armen. Det städades och räknas
inte som en jämförelse. Ett nytt fullständigt par användes ovan.

**Sammanhängande reparation.**

- Samma START behåller en färdig, avgjord primärarbetare och dess privata
  käll-/admissionsvittnen. Oavgjorda kontexter/beslut vid deadline/fel stängs
  fortfarande; slutligt START-avslut och cancel frigör arbetaren. Befintlig
  idlegräns gäller. Inget gammalt resultat får publiceras efter ett nytt huvud.
- Den enda begränsade nästa TRAIN-planen behålls över primärgränsen. Dess
  befintliga token-/sessions-/context-/runda-/nivå-/urvalskontroller avgör
  fortsatt om den kan användas. I slutprovet blev det25 prefetchträffar och26
  återanvända oförändrade källpoäng. Ingen snapshotgren slås ihop med en annan.
- Privata MLP-operationer återanvänder en Uint32-utbuffert för FÄRSK geometrisk
  avläsning. Typens interna brand, längd och buffertalias kontrolleras med
  intrinsics; gamla ord utanför scopet nollställs. Writable originalWords och
  projektionsvittnet är oberoende; en targetlease hindrar återanvändning före
  konsumtion/release. Offentligt standard-API ger fortfarande fristående
  observationer. CPU/gäst använder oberoende läsningar så att villkorligt
  övergivna styrkällor inte låser en återanvändbar buffert.
- Endast evalOnAsync:s exklusiva kontrollkopia med högst64 rader läser sina
  fyra OFÖRÄNDRADE parametersegment en gång från verklig geometri och kopierar
  dem omedelbart till privata operandskopior. Dynamiska input/hidden/output,
  projektioner, alla36 grannbitar, kvantisering och skalär summeringsordning är
  oförändrade. Parameterskrivning är förbjuden i panelen. Cachet delas aldrig
  med SGD, andra paneler/poser/huvuden eller callbacks/resultat och släpps i
  finally. Referensexekvering fortsätter färsk avläsning per fas. Detta ändrar
  parameterobservationens livstid, inte antalet faktiska418/836 faser eller
 64 kontrollfall. Kanonisk lagring ligger fortsatt i koordinaterna; de små
  fysiska operandsbuffertarna är tillfälliga.

Det är ingen oändlig virtuell beräkning eller extra beständig modell.
Antal uppdateringar, kvalitetsgrindar, matchat tillväxtprov, sparnings-ACK,
maskin-/fil-/AI-skydd och geometriutdata behålls. Ingen graf filtrerades för
att dölja långsamma prov.

**Attribution och begränsningar.** Varma Core-elapsed blev221.4/155.6ms, mot
840.1ms i basarmen; cold592.9ms. Post→result766.0/282.4/251.7ms och full numerisk
rundtur1533.6/400.7/480.1ms visar att förberedelse/admission fortfarande kostar.
Sex befintliga Core-räknare registreras utan nya kernelklockor: median
coordinateRead80.4, writeVerify38.8, neural10.7, phase127, validation25.3,
unclassified0ms. Validation överlappar phase; summera dem inte som exklusiv
CPU. Parameterns panelinitiering ligger i hela Core-elapsed men utanför
fasräknarna. Det är förfluten tid inklusive awaits, inte fysisk CPU-belastning.

Varken64-kontrollreduktion, sänkta lärkrav eller träning av tomma neuroner
används. Verklig DedicatedWorkerGlobalScope/instanceof i Qt bekräftades; en
misstänkt realm-/timerfallback var alltså INTE felet och dess guard sänktes
inte. Det större första kallstartsglappet kvarstår. Gemensam värdlast och
transport/rendering ger även en långsam referensarm.60Hz och5/6–15ms hela
arbetspass är därför INTE visade, och laddad Mains förbättring är ännu inte
observerad efter vanlig omstart.

**Verifiering.**141 distinkta berörda unittestfall PASS i avgränsade slutkörningar,
inte en påstådd enda141-fallskörning: Core65, Volume22, fyra separata
validator-/residentfall, gemensam tillväxt20, parallell Workbench24, två
gästlivscykelfall, instrumentets identitet/budget1 och patchmetadata3.
Två extra97-fokuskörningar och tidigare miniprov ingår redan i modulerna och
räknas inte igen. Slutliga Core+Volume87/87 på66.905s; tillväxt20/20 på60.483s;
parallell+gäst26/26 på96.019s; patch3/3 på1.227s. Samtidiga funktionella prov
görs inga hastighetspåståenden från.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_volume_geometry -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_omni_growth
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_same_start_pauses_and_resumes_guest_with_one_checkpoint_and_unchanged_learned_material tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_explicit_close_releases_guest_ram_and_continues_the_same_learned_model
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_primary_cadence_shadow_keeps_source_identity_and_bounds_exact_completion_samples tests.test_app_patch
```

De riktade fallen kontrollerar ord/faser/XYZ/metrics/counters mot oberoende
referens,63/64-cache mot färsk65-kontroll, generiskt/faktorbundet97-nät,
processor/gäst/clock/tomt input, käll- och callbacks-isolering, typförfalskning,
pose-/adressalias och writable leases. Granskningen fann två prototypfel
(övergivna processorleases och prototype-swapped Uint8-brand); båda rättades
före slutmätningen och täcks av regressionsfall. Varm-arbetarprovet visar EN
arbetare för två fulla prov, exakt ACK-/nästa-huvud, prefetch9/17, deadline,
sena svar, felaktig ACK, PAUS, frågor och slutlig resursstädning.

För matched Qt används befintliga
`RelationCloudUiTests.run_qt_check('geometric-frame-rate')` på samma frysta
modell med GG_GEOMETRIC_FRAME_SOURCE_FILE, SECONDS12, HIDDEN97,
POINTS_PER_CLOUD576, NATIVE_CAUSAL1, NATIVE_GPU1 och samma NATIVE_BINARY från
`backend.game_engine_cloud_causal.native_binary()`. Alla namn har prefix
GG_GEOMETRIC_FRAME_. PRIMARY_COMPARISON1 aktiverar exakt begränsat instrument;
endast referensarmen sätter PRIMARY_REFERENCE1. HOST_RHI/andra profiler är av.
Testkällan är en ägd Workbench-kopia med absolutimporter till originalmoduler.
Observerdrops0; PAUS och native exakt checkpoint/återläsning av ord, språk,
tensor och filer PASS i alla fullständiga armar. Historiska råkopior är städade:
rapporten är rapportbaserad, inte löfte om reproduktion av gamla modellbytes.

**Visuell observation och städning.** Laddad Main126 observerades med namngiven
GG-window-capture, utan input/fokusbyte. Två separata klipp:39 bilder/1.884s
vid20.2fps,35 bilder/1.918s vid17.7fps; begärt25fps uppnåddes inte. Klippen
visade rörelse och skiftande jobbtid men används inte som exakt tidsmätning.
Ögonen stoppades, RAM-kontroll visade off/0 aktiva. Inga bildfiler skapades.
Endast denna uppgifts ägda temporärer rensades. De två verifierade
377 739B-snapshot-hållarna städades vid överlämning/slut (åtminstone755 478 B
återtagna där); alla Qt-/unittest-scratch och arbetare städades via finally.
Ingen rå modellhistorik eller profildump behålls. Installerad nödvändig native
runtime behålls. Ingen Main-omstart eller testskrivning i användarens modell
utfördes. Färsk import/titelmetadata verifierar disk127; ordinarie Main-markör
ändras först vid vanlig omstart. Filkatalog skrivs/verifieras efter denna
slutnotering.

## Patch 126: grundnätets 97 neuroner får fortsatt träning i samma körning — 2026-12-08

**Ursprunglig avsikt och fynd.** Användaren avsåg uttryckligen de97 primära
neuronerna; AI-blockens FFN-enheter/parametrar växte redan. `learn()` gick direkt
till `learnKnowledge()` när språkmodulen fanns. Därmed kördes inte längre den
befintliga primära MLP-träningen/tillväxten under vanlig START. Det betyder inte
att grundnätet aldrig tränats: den verkliga filkopian hade17 088 behållna steg.

**Sammanhängande reparation.** Den befintliga primära servicekroppen återanvänds
som privat `runPrimaryService`, både för äldre modeller och vid avslutade
AI-passgränser. Varje åtta slutförda AI-försök får samma startade maskin ett
primärprov med högst8 uppdateringar, mindre vid uttryckligt lägre stegantal.
Primärträningens sex kunskapsområden, TRAIN-feedback, fasta kontroller,
lärhastigheter, skydd och matchade tillväxt om1/2/4/8 enheter återanvänds.
Ingen ny modell, användarinställning, inferensarkitektur eller daemon skapas.
Primärnätets befintliga128-gräns ändras inte.

AI-försökens kandidater, pipeline och datakopior dräneras innan primärarbetet.
Samma generation, controller, enda skrivare, modell och rullande checkpoint
behålls. Ingen oberoende helmodellgren slås ihop med en annan. Primärens båda
spekulativa överlappsvägar stängs för denna användning. Resultat måste vara
fullständigt, ge makrovinst över.0005 och klara primärens befintliga aktuella
och historiska områdesskydd före det exakta sparningsbeskedet och publicering.
Grundnätets äldre skydd med max(.05,10%) per område är oförändrat; AI:ns
striktare aktuella och separata historiska/förmågegrindar är också kvar.
Tillväxt jämför samma TRAIN, hastighet och stegantal mot ett tränat kontrollnät.
Punktutvidgning för tillväxt använder `capacityScene` endast i kandidaten;
reservkapacitet publiceras inte i förväg under primärunderhållet.

Språkmetadata/koefficienter förblir exakta. För obundet generiskt tensorlager
jämförs hela tensorn; vid faktorbindning används den befintliga avgränsade
deltakontrollen och separata koefficientband. Arbetarens fil-, processor- och
posebindningar behålls. Kommandon och PAUS avbryter privata primärförsök och
går genom samma befintliga dränering. Primärens passgräns är relativ till dess
egen räknare, inte AI:ns. Små separata primärmetadata överlever START och
fråge-/gästövergångar inom samma runtime. Den varma AI-arbetarpoolen behålls;
fullständig källjämförelse kräver ny bindning efter en publicerad primärändring.
En redan ägd modell återavläses inte från presentationskopian vid varje prov.

76 fasta19px-rader visar primärpass, förbättringar, kontrollfel, skydd och
provtid. Grundnätets tillväxträknare använder primärresultaten; tidigare var de
vid gemensam körning dubbletter av AI-tillväxten. Behållna steg, bredd och
AI-parametrar kommer fortsatt från verkligt behållen geometri. Grundnätet är
fortfarande en context16→ett-av64-symboler-prediktor i den undersökta filen.
Standardtextgenerering använder fortfarande det befintliga kausala AI-huvudet.
Fler grundneuroner innebär därför inte automatiskt bättre textsvar eller fler
kausala AI-parametrar. Ingen sådan kapacitetsvinst eller generell intelligens
hävdas här.

**Verifiering och reproduktion.**105 distinkta berörda unittestfall PASS över
avgränsade körningar, inte en påstådd enda105-fallskörning:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_geometric_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_omni_growth -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_parallel_workbench -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_app_patch
```

Primär Workbench59, gemensam tillväxt20, parallell Workbench22, native/Qt1
och patchmetadata3. Primärserien gav58PASS/1 källutdragsfel på CRLF; just den
oförändrade skyddsgrinden passerade efter att testets läsning normaliserats.
Tillväxt20/20 passerade i75.044s. Parallellserien gav19PASS/3 fel i gamla
fixturer som förutsatte oföränderlig helmodell över8/18 pass. Enbart dessa tre
kausala källbindningsprov kör nu det riktiga primära Core-anropet med uttömd
budget; alla deras ursprungliga käll-, kunskaps- och sena-kvittogrindar är kvar.
Berörda omkörningar PASS, inklusive den nya verkliga primära ACK-vägen på den
slutliga varma arbetarpoolen. Omkörningar räknas inte som nya testfall.

Två verkliga Core-fall tränar97 och behåller97→98 med nya icke-noll-utvikter,
för både generiskt kompakt lager och primär faktorbindning. Verkliga kausala
koefficienter, forwardlogits, sexområdespoäng,14 filsidor, CPU/RAM, pose och
källan kontrolleras exakt. Dessa är syntetiska provmodeller, inte användarens
behållna97-nät. Det verkliga32-passprovet spårar varje sparad primärändring
till ett faktiskt numeriskt resultat och kräver fortsatt AI-vinst i alla sex
ursprungliga och breda kontrollområden samt de nya förmågegrindarna.

Nya controllerprov använder verkliga numeriska arbetarkvitton och kausala
trådar: noll aktiva AI-jobb vid primärstart, både korrekt och felaktigt
sparningsbesked, exakt nästa kausala källa, verkligt utebliven vinst/BUDGET och
PAUS/textfråga efter en faktisk privat SGD-uppdatering. Inga förfalskade poäng
eller framtvingad adoption används för dessa fall. Oberoende läsgranskning
hittade inget konkret fel i den avgränsade controllerändringen.

Slutligt native/Qt-prov PASS22.245s i software/offscreen med vanlig START,
åtta avslutade AI-försök, ett primärprov om8 uppdateringar, native checkpoint,
korrekta nya mätvärden och PAUS.76 rader behöll identitet/höjd/ordning,
scrollförskjutning0,75 verifierade registerobservationer. Det är funktionell
UI-evidens, inte en skärminspelning eller hastighetsmätning av laddad Main.
Qt-provet städade sina82 920 B egna diskdata.

**Riktat prov på verklig modellkopia.** Opt-in:
`tests.test_game_engine_cloud_causal_omni_growth.frozen_primary_growth_probe(source_file)`
under samma Python/Node. Helpern fryser lästa bytes i ägd ArtifactBudget,
har90s gräns och gör exakt åtta fördeklarerade privata matchade jämförelser:
rundor1/4, lärhastigheter.1/.05/.025/.00625, tillväxt1/2/4/8 respektive,
8 steg per gren,64 verkliga TRAIN och64 fasta primära valideringsfall över
alla sex områden. Ingen checkpoint eller kandidat skrivs till originalet.

Den lästa filen var377 738 B: primär97/context16/vokabulär64/17 088 steg,
AI35 728 parametrar/645 steg. Baselinefel1.7568152669. Alla åtta jämförelser
slutfördes, men ingen kontroll eller större kandidat kvalificerade sig för
adoption. Närmast låg kandidat+8 på runda4/hastighet.00625 med1.7620144534,
fortfarande sämre än originalet. De högre hastigheterna försämrade flera
skyddade områden; de två.00625-proven klarade områdestoleransen men saknade
makrovinst.97 behölls alltså korrekt i detta prov. Alla privata resultat
bevarade språkmetadata, kausala koefficienter/logits/12 kontrollpoäng, filer,
processor och pose. Dataset, källa och originalfilens bytes var oförändrade.
Kopian och egna scratchdata är städade; ingen rå användarmodell behålls här.
Resultatet är rapportbaserat; en ny körning läser då aktuell modellfil.

Ett tidigare bredare opt-in64-AI-passprov på en filkopia nådde240s timeout
utan slutresultat. Det räknas INTE som PASS, hastighetsvinst eller bevis för
användarens neurontillväxt. Det riktade primärprovet ersätter inte det okända
utfallet för hela64-passkörningen. Inga prestandapåståenden dras från dessa
funktionella prov eller samtidig testlast. Ingen modell nollställdes och Main
startades inte om. Separata titeltester och färsk import verifierar disk126;
redan laddad Main får sin nya frysta markör först vid vanlig omstart.

## Patch 125: fortsatt lärande, verklig tillväxt och begränsat övningsminne — 2026-12-08

**Ursprunglig avsikt.** När samma startade maskin får stå igång skall den
fortsätta lära, pröva större användbar AI-kapacitet och undvika onödig fysisk
lagring. Bevara befintlig modell, gemensam geometri, interaktion och checkpoint.
Biljonstor logisk adressrymd får inte räknas som oberoende tränade AI-vikter.

**Helhetsfynd.** Den kontinuerliga lärloopen fanns redan. Vid platå skapades
emellertid tillväxtprov ofta på pass1/5/9/13…; normRecovery skrev då över ALLA
planerade större steg/lager med FFN+1. Runda, mask, stegantal och viss lärhastighet
var också kopplade. TRAIN-poolen var fast. De97 primära neuronerna är den
bevarade geometriska MLP:ns bredd; AI-träningen ändrar språkblockens FFN/lager
och deras koefficienter. Att förstora oanvända97 enheter skulle inte i sig
ge språk-AI:n större kapacitet.

**Sammanhängande ändring.** Befintlig TrainingPolicy innehåller nu en liten,
begränsad planeringstabell: FFN1/2/4/8/lager1. Endast faktiskt startat arbete
avancerar markörerna; utrymmesplanering och inställda förslag gör det inte.
Mask-/1/2/4-stegsplanen förskjuts mellan cykler, oberoende av TRAIN-rundan.
Primärmodellens gamla rate-lista och funktioner behålls. Lovande normförsök
med faktisk TRAIN- och makrovinst men avvisat område kan få ETT fullständigt
omförsök från exakt samma källa, TRAIN, hastighet och stegantal. Det kräver
stagnation, tid för arbetet/finalisering och att inget kommando väntar.
Ingen mellanmodell publiceras. PAUS, sena kvitton och checkpoint-ACK behåller
sina grindar. Även startade fel i browserns gradientblad räknas vid planering.

Omni får ett opt-in progressiveStage0–3. Workbench använder det för sex nya
kontrollerbara TRAIN-uppgifter/pass: strängkopiering, heltalsaritmetik,
bitlogik, modulär geometri, avgränsad skalär kraft och modulärt tillstånd.
De rätta svaren räknas fram från uppgiften, inte från modellens egna svar.
Balanserad TRAIN24+6+max1replay ryms i32-radsgränsen. Uppgifter regenereras;
ingen växande syntetisk korpus eller ny modell-/sessionsschema sparas.
Standard-API:t, författade TRAIN/TEST, bred24 och historiska12 är oförändrade.
Alla24 fasta nivåprovens indata reserveras från genererad TRAIN/replay.
Replay med överlapp hoppas över för den här valfria träningsplanen och räknas,
men material raderas inte. Små kontexter får explicit ofullständighetsstatus
och fortsätter med sin ursprungliga plan.

Varje nivå har sex separata fasta förmågeprov. Tidigare nivåer ger ytterligare
0/6/12/18 rader. Bred24 kräver fortsatt icke-försämring i varje område, gamla12
behåller sina gamla historiska gränser, nya förmågeprov får inte försämra sitt
makrofel och tidigare klarade svar måste fortsatt vara exakta. Även den sista
nivåns egna svar skyddas när de väl klarats; lägre medelfel kan inte köpa ett
förlorat redan korrekt svar. Inom dessa grindar vägs24 gamla +6 nya prov för
kandidatjämförelsen, så ny förmåga kan motivera större kapacitet. Nivån stiger
bara vid alla sex exakta svar och noll överlapp; efter omstart återprövas
förmågan i samma modell. Nivå och markörer är konstant liten runtime-metadata,
inte en påstådd allmän intelligensnivå. Källa och alla FYRA provplanerna binds
exakt till den befintliga baselinecachen. Felaktig äldre förmåga återställer
bara träningsnivåns plan; den inlästa modellen nollställs aldrig.

Core återanvänder Language-kärnans verkliga exekveringsgränser i en read-only
förhandsplan utan vikt-/kandidatskapande. Planen räknar verkliga FFN-enheter,
koefficienter, sidutvidgning och geometribytes.16MiB geometrigräns och en
uttryckligt UPPSKATTAD64MiB buffertbudget kan avvisa valfri tillväxt, medan
vanlig träning fortsätter. Prognosen summerar snapshot-/proof-kopior,
register/cache, arbetsvektorer och fullkontextcache. Den är inte process-RSS,
V8/JSON-heap eller GPU-mätning och ger ingen oändlig beräkning. Final Core-
kontroll prövar fortfarande upptagna celler, geometri och verklig allokering.
Befintliga2M exekverade koefficienter och övriga transport-/cachegränser är
kvar; detta är INTE biljoner oberoende tränade parametrar i kilobyte.

71 permanenta19px-rader visar verkliga AI-FFN-enheter (lager×FFN), träningsnivå,
nya prov och den tydligt märkta buffertprognosen.97-räknaren ligger kvar som
primärnätets uppgift. Toppkortet visar också FFN-enheter. Antalet beskriver
arkitekturen; det innebär inte att varje enhet avfyras på varje indata.
Ingen extra viktmatris, parallell modell, databas eller självständig daemon
har lagts till. Samma START/tills-PAUS och en rullande checkpoint används.

**Funktionell verifiering.**90 distinkta berörda unittestfall PASS över
redovisade fokuserade körningar, inte ett påstått enda90-fallsprov: Policy10,
Omni/kunskap34, fyra nya Core/Language-kapacitetsfall, gemensam tillväxt18,
parallell Workbench19, UI/profil2 och patchmetadata3. Omkörningar räknas inte
som nya fall. Terminalnivåns sista skydd lades till efter den sammanhängande
tillväxtkörningen och verifierades i sitt berörda policyfall (PASS2,633s).
Ett relevant startat-fel/fallbackfall kördes efter bladens finally-rättning
(PASS1,991s). Icke-native profilspecifikation fick anpassat källankare efter
startbokföringen (PASS0,531s). Tidigare testfel var gamla FFN1-förväntningar,
för stora Windows-argv-strängar, otillräcklig explicit pipelinegeometri eller
lifecycle-fixturer vars handvalda TRAIN utelämnade nya uppgifter. De senare
är tydligt lifecycle-only med generering avstängd bara i testshim; gamla24+12
är verkliga. Full produktionsgenerering/prover testas separat.

Testharnessens exakta Node-program matas nu genom stdin, med samma tids- och
ArtifactBudgetkontroller; detta undviker Windows argv-gräns. Inga kriterier
eller arbetsbudgetar sänktes för att dölja ett fel.19-falls parallellkörning
PASS51,868s,18-falls tillväxt PASS41,504s. Dessa är funktionstider under annan
verifiering, inte fartmätningar. Held-retry-testet håller ett verkligt full-
retry-kvitto, pausar och levererar det sent: ingen modell/checkpoint adopteras.
Kontrollerade progressions-/rankingfall är märkta policyfixturer, inte bevis
för faktiskt inlärd förmåga. Native-kärnans matematik/ABI ändrades inte här.

**Verkligt lärprov.** Det befintliga lilla32-passprovet, med vanlig produktions-
TRAIΝ/generering och båda gamla panelerna, behöll7 AI-uppdateringar och två
verkliga tillväxter av10 körda tillväxtförsök;8768 koefficienter till slut.
Original12:5,793874860860075→5,7595983803577875. Bred24:
5,648536422381889→5,625042044300987; alla sex områden förbättrades på båda.
Nya sex prov:5,68399057747957→5,653514628076873. Exakt svarsnoggrannhet
förblev0 procent; nivå0 är alltså INTE bemästrad. Inget TRAIN/provöverlapp.
Detta verifierar förbättrade sannolikheter och kapacitet, inte allmän AI.

En separat skrivskyddad aktuell kopia (21072 koefficienter,524 steg) stod kvar
under32 browserpass:0 förbättringar,8 verkliga tillväxtförsök,14 fulla retries,
nytt provfel4,4163/exakt1 av6. Originalfilen var identisk under den körningen.
Detta negativa utfall är kvar som fynd; korta körningar garanterar inte vinst.

**Native/Qt och kontinuitet.** Riktig native transport +Software/SwiftShader,
aktuell modellkopia,6,050s:24pass,46 försökta uppdateringar,0 godkända,
8 retries/7 tillväxtförsök.242FFN-enheter, prognos25,74MB/64MiB. Paus,
materialcheckpoint och exakt ord-/fil-/tensor-/språkåterläsning PASS.
Ett därefter avgränsat60,096s-prov på en SENARE kopia behöll4 förbättringar
av203 pass och två tillväxter av50 faktiska tillväxtförsök;421 försökta
uppdateringar,61 fulla retries. Slutligen258FFN-enheter/22224 koefficienter.
Nytt provfel4,418907417111796, exakt1 av6; fortfarande nivå0. Före-värdet
för just den senare kopians nya prov loggades inte, så ingen exakt ny-provs-
differens från minutprovet hävdas. Original24/historia12/nytt makro och
gamla exakta prov har samma produktionsgrindar före varje adoption.

Slutfilen var349122 B (cirka341KiB), inklusive provets EFTERFÖLJANDE extra
materialcheckpoint; inläst kopia349040 B. Tillväxten rymdes i befintliga
geometrisidor; detta är använd redan allokerad kapacitet, inte gratis minne.
Buffertprognos25 898 080 B/64MiB; själva koordinatmodellen346356 B.
JOBBTID median173,9ms, p95 489,2ms/max1764,8ms (202 observerade jobbpunkter).
Detta är inte ett parat hastighetsprov. Mjukvarurenderingen nådde inte60Hz;
loaded Main, Doom FPS, fysisk RSS och hårdvarurendering verifierades inte.
Paus och exakta ord/filer/tensor/språk efter native återläsning PASS.

Appens ordinarie körande modell fortsatte skriva sin EGEN checkpoint under
minutprovet, så dess originalfil var inte längre byteidentisk vid slutet.
Testkoden läser originalet en gång; alla dess modellskrivningar använder den
ägda Qt-butikens separata katalog. Ingen Main-omstart, direkt modellskrivning
eller nollställning utfördes. Provernas ingångstillstånd skiljer sig och är
inte parat före/efter. Råkopior, native binär och alla ägda temporärdata rensades;
Qt återvann349122 B i slutkörningen, förutom separat yttre kompilatorscratch.
Inga stdout-/bild-/SDK-arkiv behålls; bara befintlig kod och denna sammanfattning.
Originalkörningarnas rensade råtillstånd kan inte återverifieras exakt.

**Återskapa på källa125:**

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_training_policy tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_parallel_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language.RelationCloudCausalLanguageTests.test_execution_capacity_reuses_actual_parameter_and_context_guards_without_allocating_operands tests.test_game_engine_cloud_causal_binding.RelationCloudCausalBindingTests.test_growth_preflight_matches_real_ffn_and_layer_layouts_pages_and_retains_source_geometry tests.test_game_engine_cloud_causal_binding.RelationCloudCausalBindingTests.test_growth_preflight_rejects_coordinate_working_parameter_context_and_address_limits_without_candidate_allocation tests.test_game_engine_cloud_causal_binding.RelationCloudCausalBindingTests.test_growth_preflight_has_tighter_only_options_strict_shapes_and_never_admits_occupied_coordinates
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_main_profile_shadow_modules_keep_real_native_admission_and_bounded_timing_only tests.test_app_patch
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from backend.application_paths import STATE_ROOT; from tests.test_game_engine_cloud_causal_omni_growth import frozen_checkpoint_learning_probe; r=frozen_checkpoint_learning_probe(STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel',passes=32); r.pop('trials',None); print(r)"
```

Native/Qt-provet använder ArtifactBudget för fryst källa och
native_binary(cache_root=scratch). Sätt GG_GEOMETRIC_FRAME_SOURCE_FILE till
den kopian, GG_GEOMETRIC_FRAME_HIDDEN/POINTS_PER_CLOUD från dess manifest,
GG_GEOMETRIC_FRAME_NATIVE_BINARY till dess ägda binär,
GG_GEOMETRIC_FRAME_NATIVE_CAUSAL=1 och GG_GEOMETRIC_FRAME_SECONDS=60; kör
RelationCloudUiTests().run_qt_check('geometric-frame-rate'). Låt harnessens
separata egna state-/datakataloger och städning vara kvar. Slutkörningen använde
ingen RHI/profilomdirigering eller skärminmatning i Main.90-testantalet omfattar
inte experimentens pass/förslag som nya testfall. Patchens tre frysta titelfall
PASS1,056s, färsk separat import läser125. Den körande processen behåller sin
laddade markör tills vanlig omstart; laddad Main125 påstås inte observerad.
Filkatalogen skrivs och verifieras efter denna slutnotering.

## Patch 124: balansering, spritt TRAIN och bevarade kunskapsankare — 2026-12-08

**Avsikt.** Fortsätt samma modell från 123. Förbättra försöksmetoden bakom de
många skyddade proven, bevara snabb normal drift och förklara vilken kontroll
eller kandidat som underkändes. Ingen användarmodell har återställts, skrivits
av testerna eller startats om. Modellformatet är oförändrat.

**Fynd och ändring.** Domänbalanseringen byggde sitt Gram-system från hela
viktgradienter och maskerade först efteråt. I normförsöken balanserade den
alltså också koordinater som aldrig uppdaterades. JS och C observerar nu de
maskerade domänmedlen före Gram/reduktion. Medelgradient och full uppdatering
behåller sina regler. Fyra intilliggande TRAIN-fall var dessutom starkt
korrelerade. Balanserad träning väljer nu fyra spridda fall per område med
reproducerbar fasgång med steg relativt primt med TRAIN-poolens längd. Alla rader
förblir nåbara; antal, replay och skyddade splitar ändras inte. Sekventiellt
urval förblir Omni-API:ts standard; Workbench begär spritt urval explicit.

De flesta pass gör en uppdatering. Vid platå provas periodvis två/fyra privata
uppdateringar på samma fångade TRAIN-batch, med tillväxt högst en gång före
sekvensen och slutlig validering. Begärt antal binds oberoende på föräldern.
Avbrott/budget kasserar hela arbetskopian; ingen delsekvens publiceras. C:s
befintliga uppdateringsanrop gör fortfarande sin TRAIN-efterkontroll mellan
stegen; endast heldoutkontrollen skjuts till slutet. Faktiskt extra arbete
räknas. En separat native framåtriktad score-väg undviker bakåtarbete när
försöket bara skall kontrolleras. Källa, steg och checkpoint ändras inte av score.

Kontrollunderlaget är nu 24 fasta fall (fyra per område), med strikt
icke-försämring av varje aktuellt områdesmedel. De ursprungliga tolv fallen
ligger kvar exakt och kontrolleras separat mot sina befintliga historiska
ankare: max(0,05, 5 procent av ankaret), utan uppåtriktad ombasering.
De nya 24-fallsmedlen får aldrig skrivas som gamla 12-fallsankare. Enstaka
historiska delpanelsmedel kan röra sig inom denna redan befintliga gräns;
alla sex bredare medel måste klara den strikta aktuella kontrollen. Ett
underkänt kontrollförsök används inte som konkurrent som en godkänd tillväxt
måste slå; då jämförs tillväxten med den faktiskt behållna modellen.

Inspektorn behåller nu 67 permanenta rader med 19 px höjd. Bred kontroll,
historiskt skydd, kontrollens stoppade områden och tillväxtens stoppade
områden redovisas separat. Tidigare "Grundnätets kontroll" kunde återge
samma AI-kontroll en gång till. Fält för kontrollernas omfattning och
privata uppdateringar gör försöken lättare att läsa. Ingen grafutjämning
eller ändrad tidsdefinition används för att framställa arbetet som snabbare.

**Verifiering och faktisk kvalitet.** 181 distinkta berörda fall har passerat
över de redovisade fokuserade körningarna: språk 37, causal binding 35,
native client 20, parallell Workbench 18, Omni/kunskap/tillväxt 44, native
C/bridge/riktig worker-pipe 19, tre berörda vanliga Workbench-fall, två
UI/profilfall och tre patchmetadatafall. Detta är inte ett enda sammanhängande
181-fallsprov. Tidigare underkända testförväntningar gällde den ersatta
fullrumsbalanseringen, gamla 12-fallspaket eller gamla antal score-anrop;
nya förväntningar kontrollerar verklig kandidathärkomst och båda panelerna.
Inga underkända fall redovisas som PASS. Standardens enstegsresultat,
verkliga 2/4-stegsmodeller, tillväxt-en-gång, avbrott, budget, förfalskade
kvitton, score utan modell/delta och exakta sparningsbeslut ingår.

I det befintliga lilla 32-passprovet förbättras alla sex områden på BÅDA
panelerna: original12 5,793874861 → 5,573827470; bred24 5,648536422 →
5,459790364. Fem AI-steg behölls, slutligen 8624 parametrar. Detta är ett
litet RAM-prov med författade kontrollfall, inte en extern AI-benchmark.

Två separata skrivskyddade ögonblicksbilder från den löpande användarmodellen
provades. Före spritt urval gav 17040 parametrar/403 steg noll godkända av
32 pass. Den senare kopian hade redan 17136 parametrar/404 steg och är alltså
INTE ett parat före/efter-prov. Slutlig Workbench med spritt urval behöll en
förbättring under 32 pass: steg 404 → 405; alla sex breda områdesmedel
förbättrades, totalfel 3,513427589 → 3,511246429. Historiska gränser höll;
ingen av nio tillväxtkandidater behölls. Originalfilen var identisk efter
provet; alla arbetsmodeller och skrivningar låg i ägd scratch/RAM.

En separat native riktningsdiagnostik startade 768 privata förslag från
EN fryst kopia med 17136 parametrar/404 steg. Fasta diagnostiska hastigheter
0,1/0,03/0,01/0,003, åtta TRAIN-rundor, norm/full mask, medel/MGDA och
1/2/4 uppdateringar provades. Dessa är inte exakt automatikens hastighetslista.
15 förslag klarade TRAIN-förbättring och alla sex breda områden; tolv klarade
också nya score-anrop på de historiska tolv fallen. Spritt MGDA gav nio,
sekventiellt MGDA tre, medelgradient inga kvalificerade förslag. Starkaste
spridda fulla förslaget: runda37, hastighet0,03, fyra uppdateringar,
brett totalfel −0,158621 med förbättring i varje område. Ingen kandidat
sparades. Dessa förslag är inte 768 nya testfall eller hastighetsbevis.
Fortsatt mask-/batchkorrelation kan fortfarande begränsa vilka riktningar
levande automatik prövar; det ändrades inte till en ny extra retry-motor.

**Hela gränssnittsflödet.** Isolerat Qt, aktuell källkopia (17136 parametrar,
405 AI-steg, 97 grundneuroner, 5184 punkter), riktig native transport och
Software/SwiftShader: 20 hela pass under 6,030 s, 28 försökta uppdateringar,
en behållen förbättring (AI-steg406). JOBBTID median83,1 ms, p95/max1361,9 ms;
kontrollens rapporterade worker-tid median17,06 ms. Paus, materialcheckpoint,
exakta ord/filer/tensor/språk efter native återläsning och städning PASS.
Detta verifierar funktion men är inte ett parat fartprov eller laddad Main.
Detta mjukvarurenderade prov nådde INTE 60 Hz. Hardware/RHI-proven gav timeout,
inte ett godkänt hastighetsresultat. Första felkonfigurationen väntade på2304
punkter i en5184-punktskopia; senare korrekt dimensionerat RHI-prov stannade
också och räknas inte som verifierad hårdvaruprestanda. Testets native väntor
använder nu samma GIL-frisläppande QEventLoop som skrivbordsappen. Opt-in
diagnostik skriver bara feltyp och kodposition före lång cleanup, aldrig modeller
eller interna identifierare. Ett separat riktigt Qt-layoutprov verifierade
67 stabila rader, 19 px höjd, noll scrollglidning, tre pass och paus.

**Återskapa på aktuell kod124 (resultaten beror på aktuell modellhistorik):**

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_native_client tests.test_game_engine_cloud_causal_parallel_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_native
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_main_profile_shadow_modules_keep_real_native_admission_and_bounded_timing_only tests.test_app_patch
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from backend.application_paths import STATE_ROOT; from tests.test_game_engine_cloud_causal_omni_growth import frozen_checkpoint_learning_probe; r=frozen_checkpoint_learning_probe(STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel',passes=32); r.pop('trials',None); print(r)"
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_causal_native import probe_native_learning_directions; print(probe_native_learning_directions())"
```

Qt-fartprovet körs med ägd kopia via GG_GEOMETRIC_FRAME_SOURCE_FILE,
GG_GEOMETRIC_FRAME_HIDDEN och GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD från just
den kopians manifest; native_binary(cache_root=ägd scratch) väljs genom
GG_GEOMETRIC_FRAME_NATIVE_BINARY och GG_GEOMETRIC_FRAME_NATIVE_CAUSAL=1.
Den redovisade slutkörningen använde6 sekunder och ingen RHI/profilomdirigering.
Alla nya harness använder ägd ArtifactBudget/TemporaryDirectory och finally.
Ingen rå modell, SDK, binärkopia, bild- eller stdout-arkiv behålls. Bland annat
återvanns layoutprovets82730 B och varje fryst modellkopia om cirka340837 B;
någon totalsiffra för alla övergående kompileringsfiler har inte sparats.
Kvar är befintlig testkod och denna korta rapportbaserade sammanfattning.
Originalkörningarnas råtillstånd är rensade och kan inte återverifieras exakt.

Tre frysta patch-/titelfall PASS på1,158 s. Separat färsk import läser124;
redan körande Main behåller sin laddade markör till vanlig omstart. Ingen
Main-omstart eller observation av laddad124 påstås. Filkatalogen skrivs och
verifieras efter denna slutnotering.

## Patch 123: fast modellista och full jobbtidshistorik — 2026-12-08

**Avsikt.** Behåll hastigheten från 122. Ersätt den gröna, hoppande texten med
DAGoblins etikett–värde-lista och åtgärda jobbtidskurvan som bara syntes vid
högerkanten. Ändringen gäller presentation; lärregel, kernel, modellformat och
användarens modell har inte ändrats.

**Fynd och ändring.** Hela sammanfattningsstycket ersattes vid statusändringar;
villkorliga rader och radbrytning ändrade dess höjd. Nu ligger 64 permanenta
etikett/värde-rader kvar i DOM. Etiketter är vänsterställda, värden högerställda,
radhöjden fast 19 px. Bara ändrade värden/tooltip uppdateras. Långa värden
ellipseras med full text i tooltip; rubriken kan inte radbryta vid fasbyte.
AI-/grundnätsmått, kunskapsområden, tillväxt, tider och minne behåller sina platser.
Nollvärden är riktiga värden, inte saknade uppgifter.

Jobbtidsgrafens axel var 10 s men dess indata bara de senaste 32 jobben. Vid
30 ms/jobb återstod cirka 0,96 s, alltså omkring en tiondel av grafbredden.
Grafen har nu en separat begränsad tidsindelning: första/minsta/största/sista
verkliga slutförda jobb i 62 tidsfack, högst 248 punkter och 10424 B fasta arrayer.
Varje representerad punkt behåller faktisk tid och varaktighet; toppar/dalar
bevaras. Befintlig diagnostikhistorik om 32 jobb, räknare, kurvornas dämpade skala,
uppdateringstakt och arbete är oförändrade. Grafens arbetsnamn är svenska.

**Verifiering.** 13 dashboardfall PASS på 1,397 s: 500 jobb med 30 ms intervall
fyller hela tidsfönstret; 5000 tätare jobb förblir begränsade; alla ändpunkter
matchar verkliga jobb och extrema värden bevaras. Även gles historik, luckor,
3 s bildgrafer, dämpad skala och 60 Hz ritbegränsning passerar.
Nio berörda Workbench-/Guest-/Omni-fall PASS i två grupper, 3,028 och 3,707 s:
bland annat värden, bibehållen träningskvalitet, tillväxt, minnesreserv och att
fasta rader inte ersätts vid progress. Ingen modell-/algoritmändring ingår.

Nya fokuserade `geometric-facts` i befintlig Qt-fixtur PASS på 4,709 s:
960×720 offscreen/software, 64 oförändrade radidentiteter/ordning, 19 px rader och
rubrik, inspector 296×328 px. 22 layoutkontroller, 15 live-observeromgångar och
19 scrollprov genom sex status-/fassträngar gav **0 px scrollavvikelse** och
oförändrad höjd, topposition, bredd och innehållsoffset. Långa nummer/full tooltip,
ellips, långa fasnamn och nollvärden passerar. Tre faktiskt avslutade causala pass,
tre försöksuppdateringar och tre verifierade 256-cells arbetsbilder
(EMBED/FFN/ATTENTION) observerades; PAUSA stoppade arbetet.
Ingen skärmbild eller laddad Main-ändring påstås verifierad av denna DOM-kontroll.

**Misslyckade prov och avgränsning.** Två äldre fulla `geometric`-försök föll på
krav om ändrade primära bärarpunkter/scenbaserat checkpoint efter att vanlig
START numera kör causal i tensorregister. De kriterierna lämnades kvar; inga
modellkrav sänktes för att passera. Den fokuserade GUI-kontrollen använder samma
normala startup/START/PAUSA men mäter faktiska causala pass/register och layout.
Dess första fixturfel var saknad scenarioalias och för tidig avläsning före första
UI-presentation; alias och begränsad väntan på verkligt nollvärde rättades.
Det äldre helprovet är fortfarande ett separat overifierat legacy-antagande.

Återskapa huvudkontrollerna med installerad Python/Node/Qt:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_dashboard -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_inspector_keeps_fixed_rows_and_scroll_during_real_causal_work -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_inspector_coalesces_paints_but_keeps_all_progress_and_selected_geometry_rate -q
```

Qt-provet äger sin isolerade ArtifactBudget-miljö; dess 82730 B testinnehåll och
övrig scratch är städade. Inga bilder, användarcheckpoint eller råloggar behålls.
Endast befintlig testkod och denna kanoniska notering sparas. Tre titel-/patchfall
PASS på 1,308 s; färsk separat import visar 123 och fryst laddad markör bevaras.
Filkatalog skrivs och verifieras efter noteringen. Main startas inte om av agenten;
vanlig omstart behövs för att ladda 123 och dess laddade markör återstår att se.

## Patch 122: samma modell, lägre passkostnad; cirka 5 ms återstår — 2026-12-08

**Ursprunglig avsikt och oförändrat mål.** Fortsätt befintlig modell och kod.
20 gånger från cirka 100 ms betyder omkring **5 ms för ett helt pass**,
ungefär 200 gånger från 1 sekund. Den sammanhängande koduppdateringen är
verifierad för laddning, men hastighetsmålet är **inte uppnått**. Main har inte
startats om och användarens checkpoint har inte skrivits av proven. Nya
backend-/native-koden kräver vanlig omstart; Main-markören efter den är ännu
inte observerad.

**Källa och mätgräns.** En enda skrivskyddat läst checkpoint frystes i ägd
ArtifactBudget-scratch: 336732 B, primär hidden97, 5184 punkter, 14 arkivsidor,
9 tensorsidor, **14352 aktiva AI-parametrar** (bredd16, lager2, FFN47,
kontext32, rang16, 334 AI-steg). Proven startar från samma huvud men kontrollern
roterar sedan ordinarie TRAIN-rader. Snabbare körningar hinner fler och delvis
längre uppgifter; fönstren är inte identiska fasta benchmark-batcher. Kvoterna är
inte generella prestandalöften. De nominella 17,6 biljonerna matrispositioner är
reserverad adressrymd, inte aktiva tränade parametrar.

**Utförd ändring.** Samma lärregel körs som strikt Float64 C/N-API med
installerad MSVC/Node och faktisk packad cellkodning. Upp till sex begränsade
trådar beräknar domäner parallellt i disjunkta delar av samma 4 MiB virtuella
arbetsarena; reduktionsordningen bevaras. Guardad AVX2 gäller heltalskodningen,
med scalar fallback. Installerade V8-exp/log jämförs bitvis; annars används
fångad JS-matematik. Main behåller val, sex områdesgrindar och sparauktoritet.

Befintlig sista-block-DAG räknar bara observerade frågor/FFN/finalnorm, med full
prefix-K/V och bakåtpåverkan. Befintliga sigmoidbuffertar återanvänds inom samma
rad. Endast när alla kvantiserade koefficienter faktiskt är oförändrade
återanvänds TRAIN-föremåtten, precis som i Core; alla held-out-rader beräknas
färskt. Vanliga runda1/37-kontroller ändrade 1939–2028 koefficienter och fick
ingen vinst av den grenen. Räknare anger utfört arbete och använda observationer.

Fulla frysta runda1/37-prov omfattar 24 TRAIN-bakåtpass, 24 TRAIN-efterkontroller
och 12 held-out-kontroller. Hela modeller, sex före/efter/held-out-mått,
gradientnorm och nya effektiva utgångar matchar Core exakt för all/norm/norm-growth,
tät/faktoriserad konfiguration. Alla faktiska Core-exp/log-indata jämfördes bitvis.
Sista kärnproven: **6,08–6,52 ms median**, native-kontrollsessioner **7,88–8,30 ms**,
varm tillväxt 17,91–20,70 ms. Detta exkluderar Qt/Main/sparning och är inte hela
pass på 5 ms. Explicit clipNorm förs nu vidare till befintlig Core-validerare;
.23/.7-kontroll ingår i exaktjämförelsen.

**Överlämning och kontinuitet.** Native-källor är privata, fullständigt antagna
kopior. Endast identiskt antaget huvud återanvänds. Kompakta svar transporterar
ändrade viktsidor; Main observerar hela aktiva viktbandet färskt och verifierar
oförändrad scen/primärmodell/arkiv, gränshalvord, metadata och tillväxt. Adoption
sker efter ordinarie grindar och exakt native-ACK. Arbetsbilden visar verkliga
observerade native-celler, inte fabricerad rörelse.

Signalbryggan saknar 16 ms pollningsloop. Strikt base64-avkodning använder linjär
kontroll och ägd buffert. En ägd trebytejusterad Blob kodar modellbuffertarna i
ett asynkront FileReader-anrop: faktisk Qt-källkodning cirka 25 till **1,9–2,5 ms
median**. Scalars/bytes fångas före första externa callback/await; kanonisk wire
är identisk. För stor base64-expanderad källbegäran väljer befintlig browser-väg
före native-dispatch; ett legitimt cirka 12 MiB glest källprov verifierar det.
Ofullständig UTF16 i uppgiftssträngar får samma tidiga reservväg så originaltext
och TextEncoder-beteende bevaras. Giltig Unicode använder fortsatt native.

Köer/meddelanden/arena/källor är begränsade. Påbörjat arbete spelas inte om
automatiskt efter fel. Sista källstängning sammanfogar/frigör trådpoolen och
återställer INIT_ONCE under samma upptagetsskydd först efter sammanfogning.
Fyra stäng/reseed/kör-cykler verifierar faktisk återställd parallellitet och
exakta resultat. Paus/stängd vy/sena svar kan inte återuppliva gammalt arbete.

**Hela Qt-pass.** Ägd 960×720 QtWebEngine-vy; faktisk AMD/ANGLE D3D11 för
Chromium WebGL men yttre Qt Quick offscreen/software. 60 Hz mål, tolv sekunder:

| Exekvering | Hela pass | Median | p95 | Sparade förbättringar |
| --- | ---: | ---: | ---: | ---: |
| Tidig nuvarande browser-referens, profilerad | 15 | 868,6 ms | 1146,5 ms | 0 |
| Seriell native, varm binär | 80 | 90,2 ms | 499,4 ms | 2 |
| Tidig parallell native + sparfixar | 138 | 49,8 ms | 234,1 ms | 2 |
| V8-direktmatematik + snabb wire | 155 | 38,2 ms | 230,3 ms | 3 |
| Domänparallellitet + privat tillväxt + sparfixar | 157 | 37,5 ms | 240,1 ms | 3 |
| SIMD + async ägarfabrik + typad källa | 199 | 28,4 ms | 153,8 ms | 4 |
| Sigmoidåterbruk, före sista livscykelfixen | 201 | 27,9 ms | 124,5 ms | 4 |
| **Sista frysta koden, inklusive livscykelfix** | **192** | **30,0 ms** | **154,5 ms** | **4** |

Sista körningen gjorde 242 försöksuppdateringar; kontrollens rundtur 29,4 ms
mot 8,42 ms native-session median. Tillväxtrundtur 40,4 ms mot 18,58 ms native.
Största hela pass 642,9 ms; största checkpoint-del 171,3 ms. Fyra skrivningar gav
fyra slutpollningar efter ready-signal; faktisk native start-till-ACK 35,4–39,1 ms.
Paus och exakt återläsning av ord, arkiv, tensor och språkmodell passerade.
Vyn ritade 26,51 bilder/s och 19,03 nya observerade geometribilder/s. **60 Hz är
inte verifierat och glappen är inte borta.** Försök, behållna uppdateringar,
förbättringar och bilder är separata mått.

**Kvarvarande uppmätt kostnad.** Separat instrumenterat tolvsekundersfönster:
194 hela pass, fyra förbättringar, 30,7 ms median. Bunden Main/host-profilering
behåller 64 KiB numeriska prover, 128 sammanlagda stadier och 64 prover per
stadium; bortfall räknas. Fyra UI-moduler får endast ägda temporära timingkopior;
Core och privata ägarregister behåller ursprunglig identitet.
TRAIN-medianer: native 8,565 ms, Python-slot till färdigt svar 11,848 ms, extra
sammanlagd Qt/WebChannel-tid 5,577 ms, emit till extra QML-observatör 0,514 ms,
wire-avkodning 0,8 ms, parent-admission 3,5 ms, hela terminalen 4,8 ms. Delarna är
nästlade och får inte adderas som fysisk CPU. Kombinerad bryggrest bygger på
varsin klockas varaktighet; envägsestimat har ±1,536 ms osäkerhet. Ingen fast
16 ms-gräns hittades.

Ett enda opt-in-försök med Windows/RHI/D3D11 för yttre Qt Quick nådde 120 s
process-trädsgränsen innan diagnostik/mätning. Ingen fallback eller omkörning.
Ägd process/scratch städades. Faktisk RHI-initiering och prestanda är okända;
mjukvarufixturens bryggrest kan inte tillskrivas laddad Main. Den lilla opt-in-
grenen i befintligt test är kvarvarande diagnostisk reproducerare; inga råloggar,
modeller eller binärer från misslyckandet sparas.

**Sparning.** ModelStore återanvänder ett begränsat privat oföränderligt fullbyte-
vittne, högst 512 KiB. Oförändrad scen/arkiv kontrolleras exakt; varje ny tensorsida
avläses färskt med befintlig exakt NumPy-väg eller scalar fallback. Avvikande filer
får full admission. Relevanta diskavläsningar är kompletta med identitets- och
ändringskontroll. `_read_raw` begär faktisk storlek plus EOF-sentinel i stället
för att allokera 64 MiB för en 336 KiB-fil. Atomisk ersättning och exakt ny
återläsning före slutkvittens behålls. Fem alternerande verkliga skrivpar gav
**54,686 → 26,299 ms median** för checkpoint-komponenten, identiska skrivna bytes
och oberoende full återläsning. Vittnesvarianten ensam gav tidigare 68,5→67,9 ms,
vilket inte räknas som säker vinst.

**Verifiering.** Fristående grupper; överlappande omkörningar summeras inte:

- Native: 14/14 PASS, 8,12 s, inklusive poolåterstart, callback/direct,
  omspelning/avbrott/reentry, detach/resize, bitmönster, odda gränser och inga
  delpubliceringar samt all faktisk V8-matematik.
- NativeClient: 15 samlade PASS, 5,796 s; nytt UTF16-fall separat PASS, 0,449 s.
  Async browser-wire-ägande/alignment/canonicalitet/avbrott/Reader-fel ingår.
  Oberoende granskning fann/fixade storleks- och UTF16-transportgapen; ingen
  ytterligare konkret ägar-/publiceringsbrist hittades.
- Binding/ägarfabrik: 32 berörda PASS i tidigare samlad 46-fallskörning;
  genererad senaste Main-profileringshjälp separat PASS, 0,404 s.
- ModelStore/tensor: 87 PASS och en befintlig SKIP, 88 fall på 13,730 s,
  inklusive korruption med återställd mtime, identitetsbyte, padding,
  scalar fallback och läsgränser.
- ModelCodec: 28 PASS; dessa och dåvarande 14 NativeClient gav 42 PASS, 13,009 s.
- Host/kö/cache: 14 PASS; checkpoint-jobb: 9 PASS; tre signalbryggfall PASS.
  Senaste signalbryggor plus runtime-katalogselektion: 4 PASS, 0,549 s.
- Språk/register/vyer verifierades tidigare under samma arbete med 79 berörda
  PASS. Katalogen inkluderar nu `.mjs`, så faktisk Node-arbetare och relativa
  källberoenden följer med export; kompilerade provbinärer gör det inte.

**Återskapa.** Använd ägda frysta kopior och installerade verktyg:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_native tests.test_game_engine_cloud_causal_native_client tests.test_game_engine_cloud_causal_binding -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_model_store tests.test_game_engine_cloud_tensor_codec tests.test_game_engine_cloud_model_codec -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_causal_native import probe_native_causal_session; print(probe_native_causal_session(r'<egen fryst kopia.ggmodel>',rounds=3,round_number=37,_direct_math=True))"
```

Qt: `GG_GEOMETRIC_FRAME_SOURCE_FILE` pekar på ägd fryst kopia;
`GG_GEOMETRIC_FRAME_HIDDEN=97`, `GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD=576`,
`GG_GEOMETRIC_FRAME_SECONDS=12`, `GG_GEOMETRIC_FRAME_NATIVE_GPU=1`,
`GG_GEOMETRIC_FRAME_NATIVE_CAUSAL=1`; kör
`RelationCloudUiTests().run_qt_check('geometric-frame-rate')` och läs
`causalPasses.stageMs/roles`, paus och exakt återläsning.
`GG_GEOMETRIC_FRAME_NATIVE_BINARY` är endast testfixturens ägda frysta binär;
produktion accepterar ingen binärsökväg från begäran. Main-profilering:
`GG_GEOMETRIC_FRAME_MAIN_PROFILE=1`. RHI: dessutom
`GG_GEOMETRIC_FRAME_HOST_RHI=1`, uttryckligen ännu misslyckat/overifierat.

**Lagring och leverans.** TemporaryDirectory/ArtifactBudget med 512 MiB tak och
minst 10 GiB ledigt. Råmodell/jämförelsebinärer/kompilatorscratch rensas; bara denna
kanoniska rapport och testkoden behålls. Avslutningen rensade 17 ägda filer med
907300 B modell-/binärinnehåll; katalogens frånvaro verifierades. Sista appfixturen
rensade separat 336814 B. Andra prov städade sin scratch direkt och summeras inte
utan underlag. Ögoninsamlingen är avstängd, RAM-bufferten 0 B.

Diskmarkören är 122. Tre titel-/patchmetadatafall PASS på 0,938 s verifierar att
en redan laddad process behåller sin markör; en färsk separat import visar 122.
Detta är inte en observerad omstart av användarens Main. Filkatalogen skrivs och
verifieras som sista leveranssteg efter denna slutnotering.

**Öppet nästa steg.** Hela pass nära 5 ms och 60 Hz återstår. Större poster är
överlämning/admission samt fulla antagningar/sparningar vid nya modellhuvuden.
Laddad Main måste mätas med nya koden efter vanlig omstart. Delkärnans 6 ms
ersätter inte det saknade hela 5 ms-resultatet.

## Fortsätt befintlig modell: träningstäckning, verklig tillväxt och privat arbetsåterbruk — patch 121

**Avsikt och beslut.** Fortsätt den befintliga modellen och koden; ingen återställning,
modellnollning eller ny parallell modellarkitektur. Målen är förbättrat lärande,
aktiv parametertillväxt och kortare hela pass. 6–15 ms och 60 Hz är fortfarande
inte uppnådda och får inte ersättas med tider för enstaka deloperationer.
Main var laddad120 före arbetet; denna uppdatering startar inte om Main eller
skriver till användarens checkpoint.

**Verifierat fel.** Causal-datasetets privata seed frös ett enda redan balanserat
legacy-TRAIN-urval:42 exempel per område,252 totalt. Det utelämnade1466 authored
TRAIN-exempel, inklusive1059 språkexempel. Nu används alla1718 verkliga TRAIN-rader
(språk1101, aritmetik93, logik42, geometri158, vetenskap170, tillstånd154).
Batchen behåller6 eller24 exempel plus eventuell replay. Samma tolv held-out-rader,
testreservationer och skyddade inputs behålls; inget tränas på held-out-gradienter.
Full täckning, deterministisk rotation, synk/async-likhet och avbrott är testade.

**Reparation av platån.** Fulla TRAIN-gradienter och samma områdesbalansering
beräknas före en explicit normfinjustering. Vektorn skrivs till/läses från
geometriska arbetsregister före klippning och kvantisering. Återhämtning börjar
först efter befintlig stagnationsgräns; vart åttonde pass prövar alla vikter igen.
Normalstor återhämtningshastighet växlar med den befintliga finare sökningen:
inga små lärhastigheter förbjuds. Det motverkar att nya utgående kopplingar alltid
avrundas till noll.

Tillväxt prövar en enda FFN-enhet vid återhämtning. Inkommande gate/up kan kopieras
från en redan tränad rad, medan dess utgående kolumn börjar i noll: gammal funktion
bevaras exakt före träningen. En återkommande referensrad och andra tränade rader
prövas. Både kontroll och kandidat får samma TRAIN, held-out och lärhastighet.
Kandidaten måste förbättra träningen, skydda samtliga sex nuvarande områden och
bästa ankare, samt slå den matchade kontrollen. Den får inte räknas som aktiv
tillväxt med noll nya effektiva utgångar: signerade kvantiserade faktorsummor räknas
om oberoende vid Main-admission. Modellen publiceras först efter samma exakta
native-sparningskvittens.

**Faktiskt resultat på den frysta modellen.** Källan var332633B, hidden97,
5184 scenpunkter, språk width16/layers2/FFN42/context32/faktorrang16,
13872 parametrar och322 språksteg;14 arkivsidor. Ett sammanhängande40-passprov
med riktiga Node-arbetstrådar och Workbench, residenta privata källor och
RAM-sparningskvittens behöll på pass37 en verkligt större kandidat:
13872→13968 parametrar,322→323 språksteg, validering3.6100328893→3.6058768728.
Alla sex områden förbättrades:
språk3.3942675511→3.3914637185; aritmetik5.7260358128→5.7223098269;
logik2.7678883737→2.7595343772; geometri2.8762723324→2.8753227848;
vetenskap2.1409131229→2.1322405200; tillstånd4.7548201430→4.7543900092.
Den statiska matchade kontrollen gav3.6058851542; kandidatens23 effektiva nya
utgångskoefficienter verifierades separat. Källa och ursprunglig användarfil
ändrades inte.40 pass tog13.727s i detta RAM-prov; sista pass263.4ms är ett
enskilt sista värde, inte en median eller Qt/Main-prestanda.

**Återbruk inom samma exekvering.** Den befintliga opaka Core-ägaren kan nu hålla
en antagen causal källa. Varje kandidat exporteras som oberoende snapshot och
förkastas i arbetaren före svaret. Endast Main väljer/sparar. Identiska
byte-för-byte källor kan återanvändas mellan förkastade försök; antagning, ändrade
ankare, siddata eller pose kräver ny källa. Ingen ny accept-ACK-genväg införs.
Den gamla READY-signalen och vanliga paket är oförändrade; residenta paket är
uttryckliga och bundna till arbetargeneration/källa. Avbrott, timeout, idle och
fel släpper källan; råa käll-, ägar-, kandidat-, register- och cachebuffertar
redovisas var för sig i de befintliga RAM-mätarna.

Core markerar bara en oexponerad privat arbetsminneslivstid. Registermodulen
kan läsa medlemskap men inte skapa det. Inom denna livstid kan egna
sidgenerationer ersätta upprepade cellinnehållsjämförelser. Aktuell sida,
cellbuffer, exklusiv ägare och pose kontrolleras fortfarande. Delade halvord,
andra skrivningar på samma sida och återkallad livstid invaliderar vittnen.
Publika/egna/inlindade bryggor behåller fulla cellkontroller. Close, fel och
cancel återkallar medlemskapet; inget publikt trust-alternativ har tillkommit.

**Mätt fartvinst och gräns.** Fem växlade, varmkörda par med hela24 TRAIN+12
held-out på samma frysta källa gav median294.52→258.73ms,1.138× kvot mellan
medianerna. Median av de individuella kvoterna var1.054×, spann0.979–1.315×:
variation finns. Referensen är samma Core-kod med separat privat ägarmängd, så
produktionsregistren använder sin fulla cellkontroll; ingen ändrad aritmetik,
data, fasföljd eller kvalitet. Hela modell-/metrik-/fasresultatet jämförs exakt
efter varje jobb. Initial källadmission, Workbench, tillväxt, checkpoint och UI
ingår inte i denna motormätning. Jämförelsen bevisar inte6–15ms eller en
generell10×-vinst.

Tidigare verklig profil på samma24+12 visade cirka1.98 miljoner skrivna och
6.70 miljoner vittneslästa celler,899 gränser och438 faser. Privat återbruk
tar bort upprepade kontroller, inte den kvarvarande matematikens kostnad.
Separata RAM-försök med kompakt norm-MGDA och norm-medelgradient klarade inte
alla oförändrade områdeskrav och lades inte in. En liten Wasm-codec med
kopiering blev långsammare; installerad MSVC gav vissa snabbare f64-delar men
inget komplett exekverat snabbare jobb. Ingen sådan delvinst marknadsförs
som helmotorns hastighet och inga verktyg laddades ner.

**Reproducering.** Kör från projektroten med installerad Python/Node. Följande
är opt-in-hjälpare och räknas inte som ytterligare enhetstestfall. Ersätt
`fryst.ggmodel` med en ägd fryst källa; källan läses bara, modellen körs i RAM
och ArtifactBudget städar försöksfiler.
```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_causal_binding import compare_private_causal_registers as p; import json; print(json.dumps(p(r'fryst.ggmodel',pairs=5)))"
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_causal_language import probe_causal_learning_repair as p; import json; print(json.dumps(p(r'fryst.ggmodel')))"
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_causal_omni_growth import frozen_checkpoint_learning_probe as p; import json; print(json.dumps(p(r'fryst.ggmodel',passes=40)))"
```
Den andra kommandoraden avser ett fast matchat återhämtningsprov; en annan
modell kan korrekt misslyckas mot de strikta kraven. Dessa historiska
modellresultat är rapportbaserade efter rensning av råkopian, inte löfte om
samma utfall på en senare tränad checkpoint. Numeriska standardfall använder
små egna modeller. Sex livscykelfixturer frös sex verifierade authored
TRAIN-rader sedan den fullständiga urvalskorrigeringen ändrat deras första
batch; samma tolv held-out och alla gamla kvalitets-/ACK-assertioner behölls.

**Verklig Qt/native-verifiering.** Isolerad30.009s-körning i ordinarie QtWebEngine,
AMD Radeon D3D11, samma frysta modell och nio klot:37 slutförda tidprov,
ett godkänt förbättrings-/tillväxtpass,13968 aktiva parametrar och323 språksteg.
Native-checkpoint skapades inne i mätfönstret; start-till-kvittens388.1ms
(inklusive pollning, inte ren disktid). Hela passets median824.1/p951174.3/
max1471.1ms; förberedelsemedian0.1ms, arbete/urvalmedian824.0ms,
kontrollens workerElapsed-median784.9ms. Ett sparningspass hade503.1ms
checkpointfas; överlappande grenars tider är inte summerbara.
40.45 faktiska ritytor/s och37.09 färska geometriska renderingar/s mättes.
Paus stoppade arbetet. Native-återläsning bevarade ord, arkiv, tensor och
språkmodell exakt. Detta är inte användarens öppna Main, garanterad60Hz eller
300ms för hela Qt-passet. Ovanstående259ms gäller det separat avgränsade
motortestet. Inga andra arbetsprov kördes under Qt-mätfönstret.

**Kontroller.**249 unika berörda enhetstestfall verifierade över:
```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_paged_geometry
```
Den sammanhängande körningen hade244 PASS/fem fixturfel på160.871s.
Två ytterligare authored-TRAIN-fixturer korrigerades med bevarade assertioner
och passerade i riktad återkörning; tre RAM-modulimporter behövde absolutifiera
den nya Core-importen och hela33-falls registergruppen passerade på4.586s.
Återkörda fall räknas inte dubbelt. De fem felen och deras korrigeringar döljs
inte som ursprunglig grön körning. Det separata Qt-fallet räknas en gång trots
olika mätfönster. Titelfrysningens tre metadatafall passerade på0.972s;
en separat färsk import läser diskpatch121. Main har inte startats om och dess
laddade markör påstås inte ändrad. Totalt253 unika PASS inom denna omfattning
(249 enhetsfall, ett Qt-fall, tre metadatafall); opt-in-benchmarkar räknas inte.
En separat sexsekunders Qt-körning på liten egen modell verifierade den
anpassade mätinstrumenteringen:29 kompletta spår, inga ogiltiga/förlorade spår,
paus och städning PASS. Dessa mindre jobb jämförs inte med det tränade
332633B-underlaget ovan.

**Lagring och överlämning.** Den enda långlivade ägda råkopian332633B är
rensad med ArtifactBudget; katalogen kontrollerades borttagen.30s-Qt-provets
332716B-checkpoint och alla övriga provkataloger/kompilerade försöksfiler
städades av respektive ägare. Ingen modell-, stdout-, profil- eller
skärmbildsarkivering tillkom. Endast korta historiska resultat i denna
kanoniska rapport och reproducerbara testhjälpare behålls; rapporten är under
1MiB. Ingen vanlig applikations-/användarfil raderades. Filkatalogen skrivs
och verifieras efter denna sista källanteckning. Vanlig omstart behövs för121.

## Hela jobbets kostnad och färre geometriska överföringar — patch 120

**Avsikt.** Följ hela händelseförloppet, kategorisera mätbar tid och åtgärda
orsaken till långa pass. Behåll 118:s bättre lärande/tillväxt och 119:s
begränsade arbetsminne. Inga färre exempel, sänkta områdeskrav eller omdöpta
deljobb får ge en påstådd fartvinst. Main visade laddad119 i den semantiska
skrivbordssnapshoten; ingen omstart eller användarcheckpoint-skrivning utfördes.

**Mätgränser.** Workbench mäter förberedelse, överlappande före-/kontroll-/
tillväxtgrenar, urval, checkpoint inklusive native-kvittens/presentation,
avveckling och total jobbväggtid. Grenarnas tider får inte adderas som om de
vore sekventiella. En fryst332633B-kopia hade13872 parametrar, width16,
två block, FFN42, context32, faktorrang16, steg322, primär hidden97 och14
arkivsidor. Alla försök använder egna ArtifactBudget-kataloger; originalet
lästes bara vid frysningen. Pågående Main och andra program stoppades inte.

Första tolvsekundersfönstret på119:12 hela tidprov, median1149.3/p951468.7ms,
kontrollens workerElapsed-median1078.7ms, förberedelsemedian0.1ms och ingen
checkpoint inne i fönstret. I detta fönster ligger alltså huvuddelen inne i
arbetaren. Separat Node-instrumentering kör verklig Core i en riktig separat
tråd med uttrycklig browser-roll/scheduler-shim. Den mäter källkloning,
viktsläsning, hela träningskärnan, efterpoäng, tolv held-out-frågor, viktskrivning
och slutadmission, samt verklig väntan i shimmens uppgiftsturer. V8-profiler
hålls endast i RAM och reduceras till kategorier/namn; de är självstackprover,
inte en full fysisk CPU/GPU-mätning. Långa samplingsluckor redovisas okända.

Ett före-prov gav utan/med instrumentering690.5/756.0ms. Inklusiv kärntid456.8,
källkloning85.8, efterpoäng126.4, held-out46.6 och slut17.5ms; väntan23.2ms
över139 turer. Andra profiler hade9.5–37.8% mätpåslag och varierande fysisk
belastning. Koordinat-I/O, vittnes-/cachegångar och gränsvalidering står för
mycket av kostnaden, utöver matematiken. Det är inte stöd för att all väntan i
Qt är lika liten som i Node; den verkliga Qt-väntan undersöks separat.

**Genomfört i befintliga moduler.** Varje verifierat skrivet spann fångar sitt
fysiska cellvittne omedelbart efter Paged-commit, före nästa callback eller
yield. En avslutande färsk kontroll av pose, ägarskap, sididentitet och varje
cell måste matcha innan en privat operandkopia får återanvändas. Ändrade
koordinater läses med den normala avkodaren. Udda halvordsstarter, för stora
poster och avstängd cache behåller färsk läsning. Inget värdecertifikat gäller
över en extern tur. Ett odelat sidspann får inte välsigna en tidigare sida
som en senare callback ändrat; fångsten görs därför per faktisk commit.

Första versionen gav bara147 återanvändningar: efter korta Uint16-sekvenser
började även stora Float64-register ofta på udda halvord. I slutkandidaten
celljusteras icke-tomma32/64-bitarsregister med högst två byte, debiterade i
samma cursor/kvot och återtagna med scopet. Endast fysiskt intilliggande sidor
samlas inom det befintliga8KiB-spannet. Alla korsade skrivsidor måste vara
lånade; hål/original-/viktsidor korsas aldrig som om de vore sammanhängande.
Pageds128-cells avbrottsfästen och maxspann är oförändrade. Vittnesfångsten
hanterar hela den atomiska flersidescommiten före nästa callback.

Kärnan slipper dessutom en andra numerisk genomgång av hela viktvektorn
endast för den verkliga registerfabrikens privata läsarklosur, vars färska
Int16-avkodning/skala redan garanterar intervallet. Identiteten lagras i en
privat WeakSet; indatans flaggor ger ingen sådan rätt. Klosuren anropas direkt
så att dess publika `.bind` inte kan ersätta läsaren. Egna, bundna, inlindade
och Proxy-läsare behåller full numerisk validering. Typ/längd kontrolleras
fortfarande. Den invarianta områdesstorleken slås upp en gång per exempel;
divisionernas och summornas numeriska ordning ändras inte.

**Kontrollerad växlad jämförelse.** Två bestående riktiga Node-arbetare,
två uppvärmningsjobb vardera och fem växlade par på samma källa/urval:24
träningsexempel,12 held-out, sex områden, domain-minnorm, inga bildcallbackar
i någon väg. 119-referensen återställer alla fem mekanismerna: ojusterad
allocator, separata sidspann, färsk avkodning, full viktscan och Map-uppslag
per koefficient. Modeller och samtliga kvitton/poäng matchade exakt i alla14
jobb, bortsett från klocktid. Inget lärsteg eller kvalitetskrav togs bort.

| Mått | 119-referens | Kandidat |
|---|---:|---:|
| Median helt Core-jobb | 694.112ms | 527.337ms |
| Fysiskt lästa halvord | 4988220 | 721614 |
| Verifierade skrivåterbruk | 0 | 1149 |
| Registerpeak | 1015808B | 1015808B |
| Cachepeak | 1043978B | 1043962B |
| Registerövergångar / faser | 899 /438 | 899 /438 |

Alla fem par var snabbare,1.305–1.446×; kvoten av medianerna är1.316× och
medianen av parkvoterna1.430×. Läsningarna minskar85.5%.55 faktiskt utförda
utfyllnadshalvord var110B. Räknaren observedScalars minskar1297768→1228839
när tidigare avkodningar ersätts av cellkontroller; den är inte antalet
AI-parametrar eller lärsteg. Oförändrade stores som kan återbrukas ökar116→121
och fysiska skrivhalvord minskar3989019→3982747. Samma slutmodell/poäng och
instruktionsfaser är det semantiska paritetskravet, inte samma antal onödiga
fysiska läsningar. Peakmåtten är register-/cachearrayer, inte total heap/VRAM.

**Qt-helheten och kvarvarande osäkerhet.** Första slut-till-slut-provet efter
de två första ingreppen blev1911.1ms, jämfört med det tidigare119-provet1149.3;
ett närliggande119-referensprov gav2027.4ms. Därför används inte dessa skilda
belastningsfönster som en exakt kodkvot. Den växlade varma Core-jämförelsen
ovan infördes i stället. Den färdiga kandidaten och119-referensen mättes även
tolv sekunder var med samma verkliga AMD D3D11-renderare, samma frysta modell
och det vanliga oförändrade Workbench-flödet. Sju hela prov vardera: median
1810→1336.9ms, p952598.2→2560ms; ritningar32.04→32.88/s, färska glapp p95
83.3ms i båda och max416.7→283.3ms. De sista breda passen tog fortfarande
omkring2–2.6s. Detta är korta sekventiella Qt-fönster på en delad dator, inte
en garanti om viss hastighet eller60Hz. Ingen snabbare tillväxt/generaliserad
AI-kunskap hävdas från dessa korta försök.

Båda AMD-proven verifierade paus och exakt native-återläsning av huvudord,
arkiv, tensor och språk. Inget lärresultat sparades inne i tidsfönstren; den
vanliga material-/kvittensvägen kördes separat efter fönstret,332714B fil/
330060B modelBytes. Den kan alltså inte användas som ett uppmätt medianmått
för checkpoint i dessa fönster. De opt-in-referenserna ligger endast i ägd
scratch, aldrig i Main.

**Verkliga Qt-arbetarturer.** En ytterligare12s-körning på aktuell kod med
samma AMD-adapter gav13 skalära spår:1 poängsättning,9 träningar och3
tillväxt/träningar. Noll ogiltiga, tappade eller felterminaler; tre faktiska
arbetare och13 resultat observerades. Träningens median/p95 worker wall var
1400.7/2253.5ms; kärnan1095.1/1641.4, källkloning42.4/99.7, efterpoäng plus
held-out206.7/465.5, slut35.9/47.9 och worker-föradmission1.2/4.6ms. Dessa
inklusiva väggtider överlappar och ska inte summeras till en CPU-budget.
Faktisk cooperative Promise-väntan var median113.6ms över283 turer,
p95196.3ms över425; enskild tur högst5.5ms. Native background-postTask var
29.3ms över70 anrop, p9563.7ms/109 anrop, samma max5.5ms. PostTask ingår i
cooperative-tiden där de överlappar. Scheduler.yield var0. Tillväxtspårens
median wall1297.7ms/cooperative112.9/postTask30.7ms. Schemaläggaren bidrar
alltså men förklarar inte huvuddelen av det återstående1.4s-jobbet.

Denna mätning använder riktiga Chrome-turer, oförändrad prioritet och de
vanliga arbets-/geometrifunktionerna. Fem ägda tillfälliga moduler totalt
305516B inkluderar en642B Paged-shim som delegerar alla ägar-/minnesoperationer
till samma ursprungliga modul. Inga produktionsprotokoll ändras. Ett privat
spår med endast kända skalärfält sänds en gång per färdigt jobb och fångas
alltid före produktionsklienten, även efter observationsfönstret. Högst128
poster behålls i RAM. Core/kernel-/taskklockorna är väggtid, inte fysisk
CPU-användning; Node-profilerna ovan har annan scheduler/JIT-/bildmiljö.
Aktuell Qt-spårning är körd; kompositionen119-referens+taskprofilering är
implementerad men inte körd. Den vanliga119-referensen är separat verifierad.

**Återskapa.** Med en egen fryst checkpointkopia som argument:
`profile_causal_job(path,repeats=1)` och
`compare_causal_job_versions(path,pairs=5)` i
`tests.test_game_engine_cloud_causal_binding`. Profileringshjälpens baseline
är aktuell Core utan instrumentering, så dess kvot anger mätpåslag;
jämförelsehjälpens referens är119. Qt kör samma befintliga
`RelationCloudUiTests().run_qt_check('geometric-frame-rate')` med
`GG_GEOMETRIC_FRAME_SOURCE_FILE`, hidden97, pointsPerCloud576, seconds12,
causalLanes9. `GG_GEOMETRIC_FRAME_119_REFERENCE=1` väljer den ägda119-kärnan;
`GG_GEOMETRIC_FRAME_NATIVE_GPU=1` väljer installerad D3D11-adapter i stället
för SwiftShader. Båda jämförelsevägarna måste ha samma rendererinställning;
faktisk adapter återges i resultatet. Qt-ytan förblir ägd/offscreen och tar
inte över användarens fokus.

`GG_GEOMETRIC_FRAME_TASK_PROFILE=1` lägger till ovanstående mätning av riktiga
Qt-arbetarturer och stadier i samma fixture. Resultatets
`instrumentation.workerTaskProfile` anger antal, bortfall, stadier och
väntetider. Utan flaggan finns inga privata mätmoduler/spår i den vanliga vägen.

**Sammanhängande verifiering.** Alla261 berörda funktionsfall PASS249.050s:
samma14 testmoduler som119-kommandot nedan. Fem nya registerfall och tre nya
läsar-/Core-fall ingår; benchmarks, omkörningar och de olika Qt-fönstren räknas
inte som fler unika testfall. Separata hela Language29PASS13.334s och slutliga
Registers33PASS5.593s ingår redan. Ett första nytt språkprov hade en lokal
fixturvariabel med samma namn som en befintlig hjälpfunktion; den namnkonflikten
rättades. Tre äldre registerprov krävde en onödig fysisk avkodning; de provar
nu i stället färska faktiska cellvittnen och samma resultat. Den tidigare
Float64-grannfixturen var inte längre udda efter den avsiktliga justeringen;
en verkligt udda Uint16-fixtur kontrollerar fortfarande båda delade kanterna.
Inga numeriska, kvot-, avbrotts- eller godkännandekrav togs bort.

Den oberoende granskningen kontrollerade per-commit-fångst, ändringar mellan
spann/chunks/sista yield, sidgap, grannhalvord, signed zero, budgetens två
utfyllnadsbyte, återtagning samt den privata läsarklosurens `.bind`-angrepp.
Enbart verkliga klosurer känns igen; egna flaggor/wrappers/Proxy/bundna läsare
kan inte hoppa över kontroller. Hela källmodellen och alla slutbytes/poäng
matchar jämförelsereferensen.

**Slutleverans120.** Tre metadata-/titelfall PASS1.651s; separat färsk import
visar diskmarkör120. Totalt264 unika PASS över261 funktionella och3 metadata,
utan dubbelräkning av omkörningar eller profilfönster. Användarens Main har
inte startats om eller påståtts laddad120. Filkatalogen skrivs/verifieras efter
denna sista notering.

Alla egna frysta källkopior, native-stores och referensmoduler städades av
ArtifactBudget/finally. Den långlivade frysta kopian332633B avslutades nu med
en fil, budget512MiB och cirka383.9GB ledigt; processen avslutades normalt och
tog bort sin ägda katalog. Tillsammans med den första lika stora kopian, vars
indata-EOF rättades, är minst665266B identifierade egna källkopior återtagna;
övriga testers native-/modulkataloger ingår inte i denna begränsade delsumma.
Inga råprofiler, modell-/gradientdumpar, SDK-kopior eller bildfiler behålls.
Endast befintliga källor/testhjälpare och denna korta kanoniska redovisning
behålls. Rapporten är under en MiB.

Windows-capture kördes i RAM (bland annat41 bilder över1.903s,21.0fps av
begärda25, maxlucka67ms), men bildblocken blev inte tolkningsbara i modellens
verktygssvar. De används därför inte som visuellt orsaksbevis. Den semantiska
snapshoten verifierade Main119; Qt:s egna klockor, riktiga arbetare och
koordinat-/native-paritet står för mätbevisen. Capture-stop verifierade
active_count0/buffer_bytes0. Inget löfte om leverantörens bildhistorik ges.

## Behåll lärandet, minska arbetskopior och glapp — patch 119

**Ursprunglig avsikt och förtydligande.** Användaren rapporterar att 118 är
hackigare, med arrayer som växlar från cirka 600 KiB till 10 MiB och jobb kring
1 000 ms. Användaren förtydligar samtidigt att modellen nu förbättras mycket
mer och faktiskt växer i parametrar. Målet är jämnare körning med samma breda
lärande och tillväxt, inte att återgå till den tidigare svagare träningen.

**Observation.** gg-live-eyes användes med en native-detaljbild och en 1.92 s
RAM-sekvens, 40 bilder, faktisk 20.3 fps av begärda 25, största lucka 68 ms.
Main visade laddad 118, 13 872 parametrar, två block, FFN42, steg306, 42 pass,
tre förbättringar och senaste hela jobb 1 149.2 ms. Arbetskopiorna växte under
sekvensen och graferna hade återkommande toppar. Det är kort visuell observation,
inte fullständig rörelse-/orsaksanalys eller en minut i 25 fps. Första
CLI-adaptern fick trunkad JSON/varning och gav inget bildbevis; nästa native-
bild och sekvens inspekterades. Stop bekräftade active_count=0/buffer_bytes=0.
Inga egna bild-/videofiler skapades och analysens RAM-referenser släpptes.

**Verifierad orsak och ändring.** Ett brett pass behöll varje exempels
derivattape och gradientregister i samma växande arena ända till operationens
slut. Upp till nio arbetare multiplicerade källkopior och arbetsytor. 119
initierar de bestående medel-/områdesvektorerna före en LIFO-scope per exempel,
och återtar den förbrukade tapens och gradientens logiska adresser efter
ackumuleringen. Kontrollfrågornas forward-ytor återtas likadant efter poängen.
Redan lånade fysiska sidor behålls som operationens högvattenarbetsyta och
återanvänds; original- och viktsidor lämnas intakta. Gamla registerposter
pensioneras, deras cache tas bort och gamla arrayer samt fördröjda generatorer
avvisas. Avbruten async-körning stänger den suspenderade generatorn så att
scope-finally körs utan att maskera det ursprungliga felet.

Register-I/O flyttar åtta KiB per logiskt spann i stället för två. Pageds
128-cells avbrottsfästen finns kvar; oförändrade värden jämförs fortfarande i
de ursprungliga två-KiB-bitarna. Ordning, signed zero, marginalkontroll,
grannhalvord och alla observerade bytes förblir exakta. CPU-beräkningen,
områdesbalanseringen, samtliga 24/25 träningsrader, tolv kontrollrader och
tillväxtprovens urval/hastighet/kvittens är desamma som i 118.

Controller börjar med direkt utförda, uppmätta prov vid ny form och begränsar
samtidiga gradientarbetare till två. Den uppskattade kopiemängden
`rader * 2 * (källarrayer + gradientbytes)` måste rymmas inom fyra MiB för
uppdelning. Detta är en planeringsgräns för överföringsarbete, inte en kvot
för all fysisk RAM. Stora batcher som överskrider gränsen gör fortfarande
hela samma lärsteg direkt i en arbetare. En tydligt långsammare första
parallellmätning upprepas inte omedelbart. Tidsmätningarna håller bara skalärer,
inte extra gradientreferenser; färdiga lane-promises tas bort. Ett verifierat
engångskvitto lämnar över sin redan privata kopia i stället för att skapa en
tredje. Råa apply-underlag behålls tills apply är avgjort, eftersom en tillåten
asynkron fallback före post annars skulle läsa redan borttagna underlag.

**Bitexakt faktisk modell.** En fryst kopia med 13 872 parametrar, width16,
två block, FFN42, context32 och faktorrang16 körde full riktig Core med fyra
träningsexempel per område och samma tolv kontrollfrågor. Scopad respektive
oscopad registerbrygga gav exakt samma modeller, före-/efterpoäng, normer,
uppdateringar och övergångar, både för kontrollen och en FFN+1-kandidat med
13 968 parametrar. Kontrollens makrofel var identiskt 3.5861157244119117;
kandidatens identiskt 3.5860122052834953. Dessa poäng visar paritet, inte att
Workbench behöll en större modell. Peak/reserverade registerbytes var
1 024 000 mot 4 894 720: cirka 79 procent mindre registerarbetsyta. Källan till
varje Core-anrop var oförändrad efteråt. Ingen användarcheckpoint skrevs.

**Qt/native och gränser för jämförelsen.** Första exakta parningen använde en
och samma frysta 332 630 B-modell, steg311/FFN42/13 872 parametrar, tolv sekunder
per väg på en delad dator. 118 gav tio färdiga tidprov, median 1 497.2 ms,
p95 1 858.6 ms, 31.68 ritningar/s och 28.94 färska ritningar/s. Färska glapp
var p95 83.3/max266.7 ms. Summan av rapporterade parent-/worker-arrayer hade
median 5 256 384 B och topp 17 017 672 B; nio arbetare observerades samtidigt.
Den första scope-/två-lane-versionen gav median 1 025.6 ms och topp 7 764 104 B,
men p95-jobbet blev 2 842.2 ms vid ett långsamt uppdelningsprov. Det var därför
inte slutligt godtagbart; den breda kopiebudgeten lades till.

Ett slutligt tolvsekundersfönster efter kopiegräns/åtta-KiB-I/O använde en
ny fryst kopia med samma dimensioner men steg317, 332 634 B. Tolv hela pass,
median 1 157.7/p95 1 524.7 ms; 39.83 ritningar/s och 36.58 färska ritningar/s.
Färska glapp var p95 50/max216.7 ms. Rapporterade parent-/worker-arrayer hade
median 2 122 698 B, p95 4 490 140 B och topp 5 014 614 B. Högst två aktiva
arbetare observerades i fönstret. Planeraren utförde hela batchen direkt:
uppskattade kopior 21 165 504 B mot budget 4 194 304 B, noll råa gradientleaves.
Paus och exakt native-återläsning av ord, arkiv, tensor och språk passerade;
slutfil 332 715 B/modelBytes330 060. Noll behållna förbättringar i det korta
fönstret. Eftersom källvikterna skiljer sig från steg311 är detta inte en
exakt före-/efterkvot för hela bygget. Bild-/arraymåtten är verkliga observerade
delmått, inte processens totala heap/VRAM eller en garanti om 60 Hz.

Ett senare sexsekundersfönster på steg320 visade median 702/p95 1 554.3 ms
för sju hela jobb. Kontrollens workerElapsed var median 480.8 ms och dess
round-trip626.1 ms. Färska glapp var fortfarande p95 50.1/max216.7 ms, och
hold/övergångar tog synlig tid. Förbättrat minnesbeteende betyder därför inte
att hela tidsmålet är uppnått; hundratals millisekunder och långa svansar
återstår. Ingen 6–15 ms-/60 Hz-seger hävdas.

**Avgränsade försök som inte behölls.** En högre worker-prioritet gav i ett
exakt sexsekunderspar median 812.9 → 635.1 ms, men p95 1 385.1 → 1 724.4 ms,
ungefär samma 38–39 ritningar/s och samma p95-glapp50 ms. Det räckte inte som
stabil förbättring av svans/flyt; ursprunglig bakgrundsprioritet återställdes.
En privat, exakt bytejämförd källadmissionscache med högst en MiB per lane
prövades också. Den hade egna korrumperings-/ägar-/återställningskontroller,
men i ett exakt tolvsekunderspar gav avstängd/aktiverad cache median
1 122.8/1 189.5 ms, p95 1 511.7/1 769.8 ms, topp 5 129 846/6 048 408 B och
samma p95-glapp50 ms. Tolv återbrukade källkontroller mot tre fulla påvisade
mekanismen, inte en total fartvinst. Cachekod, redovisning och dess nya
testhjälpare togs bort; full källadmission gäller fortsatt. Referensens
tillfälliga cachebudget0 återställdes bevakat i finally före nästa prov.

**Verifiering och testfynd.** Scopes, stalerade arrayer/generatorer, LIFO,
partialgrannar, bitexakta gradienter/modeller och avbrott kontrollerades i
54 fokuserade fall: PASS9.350 s. Tidiga chunk-fixturer krävde felaktigt samma
antal fysiska delgränsläsningar; logiska bytes/poäng ska vara lika medan färre
halvsidesanrop är avsikten. Den oförändrade jämförelsevägens avbrottscadens
behölls explicit. Samlad berörd körning hade 253 fall på158.759 s,251 PASS och
två testfixturfel: det tidigare lilla cacheprovet nådde inte längre en MiB
efter återtagningen; ett resursprov bad aldrig om geometri-events. Cacheprovet
utökades till en riktig bred, tvåblocksmodell som faktiskt når kvoten, med
samma strikta numeriska-/I/O-krav. Resursprovet aktiverar nu verkliga events.
De två fallen PASS7.434 s. Ytterligare slutkontroller redovisas sist.

Alla frysta källkopior, ägda native-stores och tillfälliga moduler ligger i
ArtifactBudget/TemporaryDirectory och städas i finally. Inga råmodeller,
stdout-, gradient- eller SDK-dumpar eller bilder/videos behålls. Main kördes
samtidigt; originalcheckpointen ändrades mellan vissa efterkontroller när
dess steg räknades vidare. Proverna läste den endast vid frysningen och skrev
bara till egna kataloger. Ingen Main-omstart eller observation av laddad119
hävdas. Den kanoniska rapporten är fortsatt under en MiB.

**Slutlig sammanhängande kontroll.** Efter att cache-/prioritetsförsöken
avlägsnats kördes alla 73 berörda worker-/Workbench-/bindnings-/Core-fall:
PASS61.467 s. Därmed är samtliga 253 unika funktionella fall i slutversionen
verifierade; tidigare omkörningar och experiment räknas inte som nya testfall.
Ingen cachekod eller dess testhjälpare ligger kvar. Den ursprungliga fulla
källadmissionen och bakgrundsprioriteten gäller. Exakta kommandon från roten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_throughput tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_causal_state_kernel tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_geometric_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_binding.RelationCloudCausalBindingTests.test_one_mib_register_cache_cap_keeps_exact_training_metrics_weights_and_transition_counts tests.test_game_engine_cloud_causal_parallel_workbench.RelationCloudCausalParallelWorkbenchTests.test_adaptive_routes_measure_small_batches_and_keep_large_batches_inside_the_copy_budget
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_machine
```

De nya scen-/registerparitetsregressionerna och den befintliga opt-in-hjälpen
för fryst modell används för matematik/återläsning; Qt-körningen återskapas med
`GG_GEOMETRIC_FRAME_SOURCE_FILE` pekande på en ägd fryst kopia och
`GG_GEOMETRIC_FRAME_HIDDEN=97`, `GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD=576`,
`GG_GEOMETRIC_FRAME_SECONDS=12`, `GG_GEOMETRIC_FRAME_CAUSAL_LANES=9`, följt av
`RelationCloudUiTests().run_qt_check('geometric-frame-rate')` som i 118-noten.
Qt-sammanfattningen redovisar nu råa, rAF-samplade parent-/worker-arraybyte,
gradientbyte och kopiebudget, med uttrycklig scope som inte är fysisk heap.
Enbart identifierade frysta källkopior i första exakta Qt-paret, det slutliga
Core/Qt-provet, sexsekundersdiagnostiken, prioritets- och cacheparen samt
deras kända native-store-filer översteg tre MiB logiska filer som städades;
övriga testers scratch ingår inte i denna delsumma. Endast kort dokumentation
och befintliga källor/tester behålls. Patch-/titel och filkatalog följer sist.

**Slutleverans119.** Tre patch-/titelfall PASS0.876 s och färsk separat import
visar diskmarkör119. Totalt256unika PASS över253funktionella och3metadatafall;
omkörningar och benchmarkfönster räknas inte dubbelt. De kända misslyckade
testpremisserna, bortvalda experimenten och tidsbegränsningarna är redovisade
ovan. Ingen användarmodell har ersatts och ingen ny laddad Main-markör har
observerats. Filkatalogen skrivs och verifieras efter denna sista notering.

## Färre upprepade avslag och faktiskt AI-lärande — patch 118

**Ursprunglig avsikt.** Användaren uppger över 7 000 pass utan en förbättring
före omstarten till 117. Målet är bättre verklig inlärning och utveckling av
AI-parametrarna i samma geometriska maskin, inte högre försöksräknare. Den
historiska körningen återskapades inte; följande fynd gäller kod och frysta
kopior av den aktuella sparade modellen.

**Verifierade hinder.** Workbench adderade `passes + languageTrials` vid
träningsurvalet. Faktiska omgångar blev 1,3,5,... och nådde bara 21 av 42
förberedda träningsexempel i vart och ett av de sex områdena. Prefetch använde
samma +2. Kontrollen av alla 42 rader och verkliga worker-paket visar nu
fortlöpande +1 utan ändrade kontrollfrågor. Det större ursprungliga materialet
är fortfarande begränsat av den befintliga balanserade seedförberedelsen;
detta hämtar inte ny extern kunskap eller gör seedkorpusen obegränsad.

På en fryst 332 635 B-kopia, 13 008 aktiva parametrar, width16/två block/
FFN33/context32/faktorrang16, steg296 och inga extra material, sänkte vanliga
steg träningens och kontrollens medelfel men försämrade språk/geometri.
Exempel, round0/rate.1: träning 3.75458 → 3.45138, kontroll 4.40111 → 4.25168,
men språk +0.23231 och geometri +0.65415. Det strikta områdeskravet avvisade
korrekt. Vid .003125 ändrades bara 6 av 13 008 koefficienter; .0015625 och
.00078125 ändrade inga. SCALE1024 och rundning gör de små stegen verkningslösa.
Ingen felaktig gradientriktning påvisades. En separat begränsad feasibility-
sökning över 54 kandidater gav vanlig medelgradient 0/18 godkända, enkel
halvrumsprojektion 0/18 och minimum-norm-balansering 5/18. Samtliga fem använde
fyra träningsexempel per område. Det är utforskning på samma kontrollmängd,
inte ett oberoende generaliseringsbenchmark eller integrerad rendererbevisning.

**Genomfört.** Efter fyra avslag prövar Workbench fyra exempel per område
(24, eller 25 med separat användarmaterial). Varje område får sin egen
medelgradient från endast träningsdata. Kärnan bildar Gram-matrisen och söker
en konvex minimum-norm-kombination med högst 2 048 Frank-Wolfe-iterationer.
Gradientvektorer, Gram, koefficienter och slutlig riktning lagras/avläses i
de riktiga geometriska registren. Avlästa värden används faktiskt, inklusive
koefficienterna efter sökningen. Samma clipping, Int16-kvantisering och
geometriska viktskrivning följer. Standardanrop använder fortfarande vanlig
medelgradient; Workbench begär den nya strategin explicit och samma strategi
når både direkt väg, worker-reducering och större kandidat.

En balanserad lärhastighet får nio olika avvisade urval innan nästa prövas.
Det bryter den tidigare låsningen där både data och hastighet byttes varje
pass och bara ett fåtal kombinationer återkom. En kvitterad förbättring
nollställer denna försöksräknare. Strategin är en begränsad förbättring av
sökningen, inte en uttömmande sökning eller löfte om ständiga vinster.

Ingen kontrollgradient används. Kravet på träningsvinst, kontrollens medelfel,
oförsämrat aktuellt resultat i varje område, historiska ankare och samma enda
native-sparkvittens finns kvar. Inga andra modeller, nya gränssnittslägen,
permanenta optimizerarrayer eller checkpointscheman infördes. Panelen visar
senaste konkreta avslag och berörda områden. Optimerarens per-områdesvektorer
har en explicit 16 MiB-gräns. Workbench förkontrollerar utrymmet; ett valfritt
privat försök som når registergränsen avvecklas och fortsätter från samma
behållna huvud med den mindre ordinarie planen. Riktiga avbrott och andra
fel döljs inte.

**Integrerat prov på fryst modellkopia.** Första 24-passprovet med varierad
hastighet varje pass behöll en förbättring, 4.4011139 → 4.3981353, 18.69 s.
Efter att hastigheten fick flera olika urval behöll samma 24-passprov tre
förbättringar på 18.56 s. Alla körde riktig Workbench/Core/geometri och upp
till nio native Node-arbetare, med RAM-fixturens exakta lagringskvittens:

| Mått | Före | Efter |
| --- | ---: | ---: |
| Behållna gemensamma AI-steg | 296 | 299 |
| Aktiva parametrar | 13 008 | 13 008 |
| Kontrollens makrofel | 4.4011139 | 4.0834214 |
| Språk | 3.8609218 | 3.6474908 |
| Aritmetik | 6.3479705 | 6.0947010 |
| Logik | 4.2077856 | 3.6276131 |
| Geometri | 3.4778073 | 3.1396470 |
| Vetenskap | 3.3572333 | 2.9511361 |
| Tillstånd | 5.1549649 | 5.0399407 |

Fem jämförelser med större kandidater behöll ingen breddning. Senaste hela
jobbet tog cirka 741 ms; fyra exempel per område är mer arbete och detta är
ingen sänkt jobbtids-/60 Hz-garanti. Makrofelet sjönk cirka 7.2 procent på de
befintliga kontrollfrågorna. Det visar faktisk uppdatering av samma vikter,
inte nya parametrar eller allmän AI-förmåga. Exakt codec-återläsning av
modellen/poängen, en enda lagringspost och samtliga områdeskrav passerade.
Modellfilen i RAM-provet blev 332 587 B. Källfilen var oförändrad efter båda
körningarna; Main startades inte om och dess checkpoint skrevs inte.

Återskapa det opt-in-bundna provet från projektroten mot en egen modellkopia:

```powershell
$env:GG_CAUSAL_LEARNING_SOURCE_FILE='C:\egen-testkopia\geometric-checkpoint.ggmodel'
@'
import json, os
from tests.test_game_engine_cloud_causal_omni_growth import frozen_checkpoint_learning_probe
print(json.dumps(frozen_checkpoint_learning_probe(os.environ['GG_CAUSAL_LEARNING_SOURCE_FILE'], 24)))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Hjälpen läser källan en gång, äger sin ArtifactBudget/TemporaryDirectory,
stänger alla workers i finally och behåller endast den korta returrapporten.
Ingen användarmodell eller råa gradienter läggs i källträdet.

**Fynd under verifiering.** Färsk granskning fann att renderer-validatorn
saknade DOMAIN/BALANCE och att valfri balansering kunde överskrida tidigare
exekverbara modellstorlekars registerbudget. Båda vägarna rättades och fick
regressioner. Kapacitetsprovet hittade också ett verkligt null.toFixed-fel i
den nya reservvägens tidrapportering; beräkningstiden sätts före RETAINED.
Ett äldre 50 s-test för åtta verkliga jämförelser hann inte med det utökade
25-radsarbetet. Just det provet har nu en uttrycklig 180 s-harnessgräns, med
samma åtta jämförelser och kvalitetskrav; jobbens 15 s-gränser är oförändrade.
Tidiga nya testfixturer rättades för namnkonflikt, separata sharders verkliga
fasräkning och att apply-paket också innehåller verifierade gradientkvitton.
Första Qt-omslaget väntade felaktigt på stdout trots att hjälpen returnerar
sin sammanfattning; dess mätvärden användes inte. Slutresultat redovisas nedan
efter den sammanhängande verifieringen.

**Slutlig funktionell verifiering.** Samlad körning: 247 fall på 157.855 s,
246 PASS och ett fel i den nya testfixturens antagande att varje fas måste
publiceras under ett litet jobb. Produktionens visning är frekvensbegränsad;
den separata register-/rendererregressionen verifierar redan DOMAIN/BALANCE
direkt. Den felaktiga publiceringsförväntningen ersattes med verkliga
verifierade arbetssamples; riktiga koefficienter/poäng/shardparitet och
återläsning kontrolleras fortfarande. Just det berörda fallet kördes om:
PASS på 0.688 s. Totalt 247 unika aktuella funktionella fall verifierade,
inga överhoppade fall; omkörningar och benchmarkfönster räknas inte som nya.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_throughput tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_causal_state_kernel tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_geometric_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_machine.RelationCloudCausalMachineTests.test_domain_balancing_uses_real_registers_and_exact_ordered_shards
```

Reproducerarhjälpen kördes också separat med ett pass: PASS, noll behållna
steg, källan oförändrad och ägd kopia 332 635 B städad. Det provar hjälpvägen,
inte ytterligare inlärning.

**Qt/native.** Slutligt 12 s-fönster på samma frysta källkopia, upp till nio
adaptiva kanaler, riktig browser/renderer/Core och ägd native-store, PASS.
367 färska fasframes, 31.44 ritningar/s, 30.44 färska fasframes/s, 13
försöksuppdateringar och noll behållna förbättringar i det korta fönstret.
Ingen checkpoint skrevs inne i just fönstret. Efter fönstret provades vanlig
materialväg med riktig native-ACK; paus och exakt återläsning av modellord,
arkivsidor, tensor och språkmetadata passerade. Slutfil 332 716 B,
modelBytes 330 060. Ägd Qt-scratch städades, redovisade 332 716 B logiska
filer. Källan var oförändrad. Detta är funktionell integrering, inte ett
isolerat CPU-/GPU-prestandabevis; en kort fokuserad Node-regression kördes
i närheten av fönstret. Lärvinsten ovan kommer från 24-passprovet, inte Qt.

```powershell
$env:GG_GEOMETRIC_FRAME_SOURCE_FILE='C:\egen-testkopia\geometric-checkpoint.ggmodel'
$env:GG_GEOMETRIC_FRAME_HIDDEN='97'
$env:GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD='576'
$env:GG_GEOMETRIC_FRAME_SECONDS='12'
$env:GG_GEOMETRIC_FRAME_CAUSAL_LANES='9'
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_ui import RelationCloudUiTests; print(RelationCloudUiTests().run_qt_check('geometric-frame-rate'))"
```

Alla nya testdata ägs av ArtifactBudget/TemporaryDirectory och städades även
vid de redovisade felen. Identifierade källkopior i de två slutliga 24-pass-
proven, sista Qt-provets kopia/store och det korta hjälpprovet utgjorde
1 663 256 B logiska filer som städades; tidigare mellanprov/övriga tester
ingår inte i denna delsumma och den är inte allokerade NTFS-block. Ingen
råmodell, gradientdump, profil, SDK-kopia, bild eller video behålls. Endast
befintliga källor/tester och denna korta kanoniska rapport utökades. Main
startades inte om och dess redan laddade patchnummer är fortfarande en
fryst processmarkör. Slutliga tre patch-/titelfall PASS på 0.877 s och en
färsk separat import visar diskpatch 118. Totalt 250 unika PASS över de
berörda funktionella och metadatafallen; Qt-fönster och omkörningar räknas
inte dubbelt. Ingen laddad 118-markör i användarens Main har observerats;
vanlig omstart återstår. Filkatalogen skrivs och verifieras efter denna
sista notering.

## Mindre faktiskt arbete och väntan per AI-pass — patch 117

**Ursprunglig avsikt.** Användaren ser fler AI-försök per sekund efter 116,
men fortfarande omkring 400–500 ms per helt jobb, och begär fortsatt faktisk
optimering. Användaren ber också om en kort visuell observation av körningen.
Målet gäller samma maskin, kunskapskontroller, checkpoint och responsiva drift.

**Observation, inte hastighetsbevis.** gg-live-eyes användes med Windows native
window capture: två kronologiska klipp täckte 1.903 respektive 1.885 s med
34/42 bilder, faktisk 17.3/21.8 fps av begärda 25 och största lucka 68 ms.
En native-detaljbild visade 406 ms senaste hela pass, 34.4 bilder/s, 3.1
AI-försök/s, 296 behållna AI-steg och noll nya förbättringar i den pågående
körningen. Glöden hade synliga arbetspulser och bildgrafen återkommande toppar.
Det är en kort observation, inte kontinuerlig 25-fps-analys eller bevis för
orsaken till varje hack. Stop verifierade active_count=0 och buffer_bytes=0;
inga egna bild-/videofiler skapades och RAM-kopior för analys släpptes.

**Genomfört.** Knowledge scoring beräknar fortfarande hela det kausala
sammanhanget genom varje attention-/FFN-block och läser fullständigt slutligt
hidden state geometriskt vid OUTPUT enter. Endast svarsradernas RMS/logits
projiceras och lagras sedan. De övriga utdata användes aldrig av den faktiska
svarspoängen. forwardSelectedAsync returnerar kompakt output med exakt samma
radvisa aritmetik; Core använder UTF-8-byteindex, rätt första-maximum-regel
och samma frågor/mål. Vanlig full forward, generering och full mask bevaras.

Samma döda huvudberäkning tas bort i maskad träning: OUTPUT-logits, LOSS-dy
och embedding-headens bakåtberäkning omfattar bara övervakade svarsrader.
Full sista RMS/cache och full RMS-backward behålls. Kompakta head-derivator
läggs i den ursprungliga fulla positiv-noll-bufferten före RMS-backward, så
prefixets signed-zero-beteende, alla attention-/FFN-gradienter och ordningen
för bundna embeddingvikter blir exakta. Hela prefixet kan fortfarande påverka
svaret och få gradienter från attention. En fryst tidigare derivatives-funktion
är ett oberoende byteorakel för förändringen. Ingen extra clipping eller
uppdatering läggs till, och geometrins returnerade dy/cache konsumeras faktiskt.

Om det slutliga Int16-viktfältet exakt matchar det faktiskt avlästa ursprungliga
fältet kan trained.before återanvändas som efterpoäng på exakt samma träningsrader.
Vikterna skrivs/verifieras ändå geometriskt, oberoende held-out-validering körs
fortfarande och offentliga metricgrupper kopieras så att de inte aliaserar.
En ändrad vektor får sin nya train-after-körning. Borttagna faser ger inga
påhittade övergångar eller bildhändelser. Avbrott under skrivning publicerar
ingen kandidat och påverkar inte källan. Alla områdeskrav och samma sparkvittens
gäller fortfarande; detta är ingen sänkning av kvalitetskraven.

Paged bulk-store projicerar inte längre noll i en ny privat sidas span som
omedelbart ska ersättas av redan verifierade förslag. Alla orörda celler och
padding får fortfarande kanonisk noll; förslagen installeras före samma slutliga
identitetskontroll/publicering. Varje cell lagras och observeras fortfarande
geometriskt. Marginaler, callback-/avbrottsordning och atomisk rollback bevaras.
Ett litet test räknar verkliga projectioner och visar att endast den ersatta
spannen hoppar över den dubbla nollprojektionen. Scalar-/load-vägar är oförändrade.

**Väntan och ett avvisat försök.** createCooperativeTask hade även i dedikerade
beräkningstrådar Main-trådens timer-escape var 16.7 ms. Core och varje kernel-
operation hade egna sådana klockor. En ren MessageChannel-variant tog bort
timerkostnaden, men riktiga ACK-meddelanden föll till 5–7 per jobb från 25–31.
Den varianten behölls inte. Den slutliga kausala worker-vägen använder vanliga
channel-turns och periodiskt en background scheduler.postTask, eller native
scheduler.yield när endast den finns. Main och andra roller behåller tidigare
fairness. Saknade worker-kapabiliteter använder tidigare timer-reservväg.
Main kan alltid terminera workern oberoende av dess meddelandehantering.

I tre växelvis ordnade uppvärmda native-worker-par tog hybriden
348.52/465.28/462.08 ms mot 573.64/566.04/613.65 ms för äldre reservväg:
median 462.08 mot 573.64 ms, cirka 19.5% kortare. ACK-tätheten var
48.8/53.7/51.9 Hz mot 47.1/49.5/44.0 Hz; ingen timer-escape i hybriden.
Exakta modeller, mått och övergångar matchade. Node-bootstrap använder riktig
setImmediate som scheduler-ersättning här: detta är en I/O-/ägandejämförelse,
inte bevis för native browser-API:ns fart eller 60 Hz ritning. Reella ACK/ping
under beräkning, alla kapabilitetsreservvägar, noll öppna ports och avbrott
testas separat. Ingen snabbare kö får köra numerik i en tight oschemalagd loop.

En tidigare 3-warmup/6-par Node/RAM-jämförelse av enbart Paged-projektionen,
innan huvudändringarna, gav 196.017 → 177.181 ms median för riktig Core med
13 008 koefficienter, två block, FFN33 och sex domäner plus efterkontroller.
Brusiga intervall 147–226 respektive 162–185 ms överlappade. Det är ett modest
delprov, inte en kvot som får multipliceras med Qt-resultat.

**Funktionell verifiering.** Den första sammanhängande körningen gav
325 PASS i 178.937 s, noll SKIP, över de berörda kausala, geometriska, paged-
och checkpointfallen. Efter kompakt träningshuvud kördes samtliga 153 berörda
kausala fall igen: PASS i 73.609 s. Efter worker-schemaläggningen kördes 100
berörda worker-/paged-/bindings-/Workbench-/Core-fall: PASS i 55.555 s.
Tillsammans täcks 330 unika aktuella funktionella fall; omkörningar räknas inte
som nya fall. Exakta kommandon från projektroten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_throughput tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_paged_bulk tests.test_game_engine_cloud_paged_geometry tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_causal_state_kernel tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_geometric_computer
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_throughput tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_causal_state_kernel tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_paged_bulk tests.test_game_engine_cloud_paged_geometry tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_causal_machine
```

Byteoraklet täcker tätt, rang2 och fullrang16, mitt-/slut-/helmasker, UTF-8,
sex makrogrupper, negativa normer, embeddingties och signed zero. Alla Float64-
gradientbyte, normer, kvantiserade vikter, grupper, Core-modeller och validering
matchar. Verkliga OUTPUT/LOSS-skalärer minskar, fasordning/antal bevaras där
faser fortfarande körs och full sista RMS-tape finns kvar. En för liten virtuell
faktorbehållare i den nya pensionerade full-output-testvägen rättades till samma
legitima produktionsutsträckning; ingen tät matris allokerades eller testgräns
sänktes. Testerna visar också att ändrade geometriskt avlästa valda värden
faktiskt ändrar derivatan och att källan förblir oförändrad vid avbrott.

**Slutlig Qt/native-jämförelse.** Tre identiska källkopior kördes 12 s vardera:
97 primärneuroner, context16, 5 184 punkter, 14 arkivsidor, 13 008 aktiva AI-
koefficienter, width16/två block/FFN33/context32/factorRank16, 296 behållna AI-steg.
Källfilen var 332 635 B. Main fortsatte självständigt; inga agenttester kördes
samtidigt. Referensen återställde fulla tränings-/scoringhuvuden, obligatorisk
train-after-omräkning och tidigare Core-/Kernel-timerfairness. Nuvarande Paged-
grund, dess geometrioptimering och clone-hjälpare användes i båda. Detta är en
kontrollerad före-väg, inte hela gamla 116-builden. Två riktiga referensworkers
nådde READY och levererade 26 resultat utan boot-/protokollfel; ingen inline-
reservväg får räknas som referensbevis.

| Slutmått | Full referens, två kanaler | Ny väg, två kanaler | Ny väg, adaptivt upp till nio |
| --- | ---: | ---: | ---: |
| Kompletta pass | 20 | 24 | 22 |
| Hela pass, median | 597.2 ms | 492.0 ms | 537.6 ms |
| Hela pass, p95 | 989.1 ms | 668.0 ms | 711.1 ms |
| Kontrollens workerElapsed, median | 471.2 ms | 432.9 ms | 475.6 ms |
| Behållna förbättringar | 0 | 0 | 0 |
| Ritningar/s | 36.09 | 34.86 | 33.80 |
| Färska tillstånd ritade/s | 32.60 | 29.55 | 28.98 |

Den jämförbara tvåkanalsmedianen var cirka 17.6% kortare, med 24 i stället för
20 kompletta pass. En 12 s-ordning på delad dator är ingen allmän fartgaranti.
Den adaptiva körningen slutade på direct med 13 direkta och tre parallella
tidssamplingar; fem reducerade kontrollförsök och 30 gradientkvitton observerades
inklusive fönsterkanter. Fler kanaler var fortfarande inte snabbast på detta
lilla huvud. Alla tre körningar hade noll tappade instrumentprover, fungerande
paus och exakt native-återläsning av ord, arkiv, tensor och språkmetadata.
Slutlig checkpoint var 332 716 B, modelBytes 330 060. Pass som avvisade kandidaten
skrev ingen checkpoint; noll in-window-sparkostnad är inget lagringsbenchmark.
Separat material/sparning efter fönstret bevisade verklig native-ACK/återläsning.

Varken 6–15 ms hela pass eller 60 Hz ritning är uppnått. Bildtakten förbättrades
inte i slutprovet; snabbare försök är inte lika med ny behållen kunskap, och
330 funktionella PASS är inte ett benchmark för bred AI-förmåga. WorkerElapsed
är förfluten workertid, inte fysisk CPU-tid. Den observerade kvarvarande
kostnaden ligger mest i arbetstrådens hela väg och kräver fortsatt mätning;
Node-komponentvinster får inte multipliceras eller säljas som Qt-totalvinst.

**Försökens begränsningar och korrigeringar.** Första Qt-referensen använde
Blob-moduler men fick noll READY/resultat och föll före dispatch tillbaka på
aktuell inline-Core. Root-assertionen avvisade den mätningen; inga tider från
den accepteras som äldre referens. Lösningen var tre små filorigin-moduler i
en ägd TemporaryDirectory, med import-/källstorleksgrindar och verifierad
finally-städning. Inga produktionskällor ersattes för jämförelsen.

En mellanliggande före-träningshuvudjämförelse gav 589.1 → 522.8 ms median med
enbart valda scoringrader; en efterföljande kompakt-träningshuvudjämförelse gav
582.5 → 489.8 ms. De är separata kodstadier, inte extra bekräftelser av den
slutliga 17.6%-kvoten. Tidiga Node- och Qt-resultat kvarstår som rapportbaserade
fynd; råprofiler/modeller sparas inte.

En sexsekunders renderer-CPU-diagnostik hade 4 009 prover/174 000 B men ogiltig
klockmappning (för bred startbracket). Därför gjordes ingen attribution av
enskilda bildluckor från den. Topparna omfattade bland annat validate,
readSnapshot och deltakontroll, med stora idle/native/okända delar; det bevisar
inte vilken tråd som förbrukade den återstående tiden. Dess importfria Blob-
kapabilitetsprobe misslyckades också och gav inget runtimebevis.

En separat filorigin-probe på 1 009 B lyckades: verklig DedicatedWorkerGlobalScope,
rätt instanceof/name, inget document, MessageChannel samt scheduler.yield och
postTask finns, secure context=true. Kapabilitetsvillkoren för den nya vägen
finns alltså i testets Qt-runtime. Det är ett egenskapsprov, ingen ny fartkvot.
Det sexsekundersfönstrets 434.9 ms median ersätter inte de jämförbara 12 s-
sluttalen ovan. Båda diagnostikerna och den ägda proben städades.

Återskapa med samma ägda frysta källkopia enligt 116-sektionens Qt-flöde:
GG_GEOMETRIC_FRAME_SOURCE_FILE pekar på kopian, HIDDEN=97,
POINTS_PER_CLOUD=576, SECONDS=12 och CAUSAL_LANES=2. Sätt hela prefixen
GG_GEOMETRIC_FRAME_ på dessa fyra kortnamn. Kör först med
GG_GEOMETRIC_FRAME_FULL_SCORE_REFERENCE=1, sedan0 och slutligen CAUSAL_LANES=9,
via RelationCloudUiTests().run_qt_check('geometric-frame-rate'). Referensens
instrumentation.scoreReferenceFixture måste visa READY/resultat och inga
boot-/protokollfel. Kapabilitetsproben körs före START; gamla sluttal föregick
den senaste egenskapsproben. GG_GEOMETRIC_CPU_PROFILE=1 aktiverar den separata
begränsade renderer-diagnostiken, inte en worker-CPU-profil. Ny källa och annan
belastning ger andra tal. Main startades inte om eller fick sin checkpoint
ändrad av dessa försök.

**Kvarvarande lagring.** Befintlig kod, den lilla frysta derivatreferensen i
tester och denna kanoniska rapport behålls. Slutjämförelsens tre native-filer,
gemensamma källkopia och tillfälliga referenskod omfattade 1 596 404 B
identifierade logiska testfiler; de städades tillsammans med sina ägda miljöer.
Även mellanprov/diagnostiker städades, utan att denna delsumma påstås täcka
samtliga temporära filer. Ingen råmodell, bild, video, stdout-dump, profiler,
fullständigt källträd eller SDK-kopia från experimenten behålls.

**Slutleverans 117.** Efter färdig kod, berörda funktionsprov, slutlig Qt-
jämförelse och runtime-diagnostik höjdes app_patch.py och README till 117.
Tre titel-/metadatafall PASS i 0.891 s med
`.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v tests.test_app_patch`.
Färsk separat import läste 117. Urvalsräkningen bekräftade 330 unika aktuella
funktionella fall; tillsammans med metadatafallen 333 unika PASS. Omkörningar,
Qt-fönster och kapabilitetsprober räknas inte som extra enhetsfall. Main har
inte startats om och ingen ny laddad markör påstås observerad där. Laddad 117
återstår att verifiera efter vanlig omstart. Filkatalogen skrivs efter denna
sista notering och verifieras därefter.

## Parallella derivator och uppmätt vägval — patch 116

**Ursprunglig avsikt.** Användaren vill fylla maskinen med överlappande arbete:
när ett första pass tar omkring 400 ms ska kloten starta med 5–10 ms förskjutning
och lämna resultat löpande. Hastigheten ska också förbättras, med samma modell,
faktorvikter, sex kunskapsområden, geometri och gemensam START/PAUSA/sparning.

**Fynd och genomförande.** Nio oberoende jobb på 400 ms kan uthålligt ge högst
omkring ett helt resultat per 44 ms. En startförskjutning ger inte ett nytt
helt resultat var 7 ms för obegränsad tid. Vi delar därför verkliga oberoende
exempelgradienter och samlar dem i ursprunglig ordning: samma domänviktning,
en global normklippning och exakt en kvantiserad uppdatering. Inga färdiga
resultat fördröjs för att tillverka en jämn kurva. Derivatans loss och
svarskontrollens answerLoss har olika avrundningsordning och transporteras
båda, så tät och faktoriserad körning blir exakt lika tidigare serialkörning.

Poolen skapar upp till nio workers vid behov, begränsat av rapporterade logiska
trådar minus två för gränssnittet. De första deljobben har 7 ms startförskjutning;
en ledig kanal fylls därefter direkt. Det är en schemaläggning av faktiska
beräkningar, inte nio nya fysiska processorer eller en koppling mellan ett
synligt klot och en fysisk kärna. Baslinje och tillväxt har separata kanaler;
reduceringen väntar på alla nödvändiga derivator och samma exakta källmodell.

Worker/Client kräver ett privat engångsvittne för hela källan och det verkliga
gradientresultatet. Varje rad, grupp, ordning, ändligt värde och ägd buffer
kontrolleras. Före fan-out kontrolleras 4 MiB per gradient, 16 MiB sammanlagda
gradienter och hela transportpaketets 16 MiB inklusive modell och metadata.
En för stor maskin använder tidigare körväg direkt. Paus avbryter jobb och
väntande starter; sena svar kan inte starta reducering eller byta modell.
Generationsägda timers, bytebokföring och förberedelser hindrar gammal städning
från att störa en senare körning. Arbetsbuffertarna frigörs efter reducering.
Samma oberoende parent-admission, områdesskydd och kanoniska native-sparkvittens
krävs fortfarande för att ersätta det enda behållna huvudet.

En exakt cache för privat modellhuvud, materialrevision, kontext och samtliga
kontrollrader återanvänder ett oförändrat källresultat. En träff rapporterar noll
nya scoringövergångar. Kandidatens score blir baslinje först efter godkänd
sparning och adoption. Högst ett nästa dataset förbereds medan workers arbetar;
rätt runda, session och kontext krävs när det används. Material, kommando, paus
och nytt huvud invaliderar eller avbryter arbetet genom befintlig livscykel.

**Ett verkligt fartbakslag fångades.** Första Qt-jämförelsen använde två identiska
kopior av samma tränade källa, 12 s per körning. Två kanaler gav 20 kompletta
pass, median 526.9 ms och p95 862.3 ms. Ovillkorlig nio-kanals fan-out gav 18
pass, median 657.3 ms och p95 1023.6 ms: omkring 25% längre median. De 114
verkliga gradientkvittornas ankomstmellanrum var 19.5 ms i median men 585.2 ms
vid p95; det var inte kontinuerliga hela pass med 7 ms mellanrum. Reducering
och efterkontroller tog 339.3 ms workerElapsed i median. Den varianten lämnas
därför inte som ett ovillkorligt påstående om snabbare arbete.

Styrenheten jämför nu kontrollens verkliga roundtrip normaliserad med
sekvensernas bytearbete. Vanliga träningsförsök ger två mätningar per väg;
ingen extra provuppdatering läggs till. Konkurrerande tillväxtförsök ingår inte
i fartinlärningen. Den snabbare vägen väljs, formändring återställer vägvalet
och var tolfte behöriga vanliga försök provar alternativet igen. Heuristiken
är ett lokalt uppmätt vägval, ingen garanti om globalt optimal schemaläggning.

Registervägen jämför exakta hela ord och återstående byte, skriver färre
räknarvärden och använder Paged-kvittensens faktiskt allokerade sidor för
toppräknaren. Alla nuvarande celler, sididentiteter, koordinatläsningar,
marginaler och avbrottsgränser kvarstår. Där inget gäst-/arkivsteg kan vänta
undviks en bevisat redundant första tensor-kopia; nästa observer äger fortfarande
alla sidor före nästa callback. Arkiv/gäst behåller nödvändig tidig kopia.

En separat 4 s RAM-jämförelse med riktig Core, width16/layers2/FFN33/context32,
factorRank16 och sex domäner använde två uppvärmningsrundor och sex växelvis
ordnade par. Median 199.451 → 185.561 ms, cirka 1.075×, med överlappande brusiga
intervall 151–224 respektive 168–203 ms. Modeller, mått och övergångar var exakta.
Det är en modest Node-mätning av registerändringen, inte bevis för högre
Qt-/Main-genomströmning. Dominerande arbete återstår i efterkontrollerna.

**Sammanhängande verifiering.** 284 avgränsade funktionella fall PASS på
172.077 s, inga hoppades över. Exakt kommando, från projektroten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -q tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_workers tests.test_game_engine_cloud_causal_binding tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_causal_state_kernel tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_geometric_computer
```

Nya tester visar nio skilda riktiga trådar, sju exempelgradienter och exakt en
serialekvivalent reducering, privata engångsvittnen, gammal generation,
falska/utbytta rader, icke-ändliga värden och verklig full-envelope-gräns med
en koordinatsidas precision. Apply-geometrin accepterar exakt N+1 och vägrar
N+2. Åtta vanliga försök prövar båda fartvägarna, ger exakt åtta huvudförsök
och två legitima extra tillväxtuppdateringar, lika inline. Cache, förberedelse,
materialinvalidering, dålig sparkvittens, sena äkta svar och städning täcks.
Det första nya integreringstestets enda fixturfel var att dess hook läste h
under förberedelsens geometryPhase(null); null-guard rättades före grön körning.
Transportfixturens första context8 var för kort för Omni-rader; context32
rättades i testet. Inga produktkriterier sänktes för dessa fixturfel.

**Slutlig Qt/native-jämförelse.** Efter registerändring, vägval och fulla
funktionskontrollen användes åter två identiska källkopior, 18 s vardera.
Källan hade 97 primärneuroner, context16, 5 184 punkter, 14 arkivsidor och
13 008 aktiva faktorvärden/övriga parametrar: width16, två block, FFN33,
AI-context32, factorRank16 och 296 tidigare behållna AI-steg. Källfilen var
332 635 B. Main fortsatte självständigt; inga andra agentprov kördes samtidigt.
Detta är en isolerad Qt-instans på samma dator, inte exklusiv hårdvara.

| Slutmått | Två kanaler | Upp till nio, adaptivt |
| --- | ---: | ---: |
| Kompletta tidsmätta pass | 31 | 28 |
| Hela pass, median | 585.6 ms | 625.5 ms |
| Hela pass, p95 | 767.4 ms | 803.8 ms |
| Nya behållna förbättringar | 0 | 0 |
| Ritningar/s | 36.50 | 34.12 |
| Färska tillstånd ritade/s | 31.90 | 29.57 |
| Källscore återanvänt i fönstret | 31 | 28 |
| Nästa dataset återanvänt | 31 | 28 |

Adaptiv körning valde direct efter 18 vanliga direkta och tre parallella
mätningar. Fem reducerade kontrollförsök och 30 verkliga gradientkvitton
observerades inklusive fönsterkanter; resten använde whole-train. Som mest
överlappade åtta kanaler med sex gradientkanaler i just denna sexradiga källa.
Nio trådar testas separat med en sjunde legitim replayrad.
Apply-workerElapsed var 294.9 ms i median. Måttet är förfluten workertid,
inte fysisk CPU-beläggning. Alla fyra provens logg- och bildbuffergränser
redovisade noll tappade prover. Ingen total fartvinst eller 60 Hz visas av
dessa slutprov. 6–15 ms per helt pass och en uthållig 5–10 ms resultatström
är fortfarande inte uppnådda. Noll checkpointtid inne i avvisade pass är inte
ett påstående om gratis lagring; separat material/sparning efter mätfönstret
verifierade riktig native-sparning och exakt återläsning av ord, arkiv, tensor
och språkmetadata. Slutlig fil var 332 716 B, modelBytes 330 060. Paus fungerade.

Återskapa via befintliga RelationCloudUiTests().run_qt_check('geometric-frame-rate'):
inom en ägd ArtifactBudget kopieras den lästa kanoniska checkpointen en gång;
samma kopia anges som GG_GEOMETRIC_FRAME_SOURCE_FILE för båda körningarna.
Sätt GG_GEOMETRIC_FRAME_HIDDEN=97, GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD=576,
GG_GEOMETRIC_FRAME_SECONDS=18 och GG_GEOMETRIC_FRAME_CAUSAL_LANES=2 respektive9.
Det sista värdet ändrar endast testinstansens rapporterade trådantal och
återställs efter provet. Det skapar inga fysiska kärnor. Ny källa och belastning
kan ge andra tal. Instrumenteringen skiljer delkvittens från helt pass och
redovisar censurerade kanter, verkliga tidstämplar och eventuellt tappade prover.

**Lagring och kvarvarande arbete.** Endast befintlig kod, små regressioner och
denna kanoniska rapport behålls. De fyra provcheckpointerna och två källkopiorna,
sammanlagt 1 996 134 B identifierade logiska modellfiler, städades tillsammans
med respektive ägda testmiljö. Inga råmodeller, profiler, loggdumpar, bilder,
videor eller SDK-kopior från försöken sparas. Main startades inte om och dess
checkpoint ändrades inte av uppgiften. Större verklig fart kräver fortsatt
minskning av efterkontrollernas koordinat-/registerkostnad; att starta fler
kopior av samma arbete var inte tillräckligt.

**Slutleverans 116.** Efter färdig kod, funktionsprov och slutlig Qt-jämförelse
höjdes app_patch.py och README till 116. Tre titel-/metadatafall PASS i 1.134 s:
`\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v tests.test_app_patch`
(med inledande `.` från projektroten). Färsk separat import läste 116. Totalt
287 unika PASS i de utvalda funktionella och metadatafallen; fokuserade
omkörningar och de fyra Qt-kopieproven räknas inte som extra enhetsfall.
Ingen laddad Main-markör har påståtts ändrad genom diskskrivning. Laddad 116
återstår att observera efter vanlig omstart. Filkatalogen skrivs efter denna
sista notering och verifieras därefter.

## Faktorvikterna deltar och tränas i samma AI — patch 115

**Ursprunglig avsikt.** Användaren har laddat den visuella glöden och ber oss
fortsätta med vikterna så att de verkligen blir aktiva. Uppgiften är verklig
faktoriserad AI-beräkning och inlärning i samma modell, med bevarad kunskap,
gemensam sparning, nio klot och ärliga mått. Den reserverade 17,6-biljoners-
utsträckningen får inte beskrivas som lika många aktiva inlärda parametrar.

**Genomfört.** RelationCloudCausalLanguage använder valfri factorRank. Alla
attentionprojektioner q/k/v/o och FFN gate/up/down utför L(Rᵀ x) direkt. Båda
faktorerna får analytiska gradienter; ingen tät W allokeras. Inbäddning och
normalisering ligger kvar i samma koefficientflöde. Varje instruktions operand
observeras fortfarande ur koordinatminnet genom befintliga verkliga register.
De två fysiska worker-lanerna och parentens oberoende admission används vidare.

Global factorRank är 1..width; en projektion använder min(factorRank,rows,cols).
Saknat fält behåller exakt äldre konfiguration och beräkningsväg. Lagringstak
144M och exekveringstak 2M avser lagrade träningsbara koefficienter. Effektivt
tätt parameterantal redovisas separat och kan vara större; övriga dimensions-,
cache-, minnes- och arbetsgränser kvarstår. Den globala tensorbehållarens rang 2
är inte AI-projektionernas faktorrang 16. Hela 4M-kvadraten blir inte aktiv av
att små faktorvyer används. Ingen GPT-lik kunskap eller snabbhetsmultiplikator
har uppstått enbart av det nya formatet.

**Bevarad modell.** activateCausalFactorsAsync använder fullrangiga
identitetsfaktorer på rätt sida för att överföra godtyckliga befintliga
koefficienter exakt. Default är width, inte min(width,ffn), eftersom attention
alltid är width-kvadratisk även när FFN är smal. För 16 dimensioner, två block,
FFN33 är resultatet 13 008 lagrade träningsbara värden mot tidigare 9 424:
8 800 projektionsfaktorer och 4 208 inbäddnings-/normaliseringsvärden. Den
initiala funktionen och svaren är exakta. Det är en omparametrisering, inte
ny kunskap eller 13 008 oberoende täta kopplingar i varje lager. Ofullständig
rangkonvertering vägras i stället för att approximera bort tidigare lärande.

Överföringen tar ägd snapshot, förkontrollerar adress-/exekveringsutrymme,
läser färskt varje utökad svanscell och publicerar först efter samma kanoniska
native-sparkvittens. Steg, seed/RNG, ankare, primärgeometri, gäst/arkiv och eget
material bevaras. Startens engångsöverföring ger inga AI-steg. Redan aktiverade
faktorer initieras inte igen. Upptaget område eller otillräcklig legitim
koefficientkapacitet behåller den täta läraren i drift; avbrott, numeriska fel,
okända fel och felaktigt ack döljs inte av den reservvägen. Inget nytt UI-läge,
modellager eller beständig CPU-viktkopia införs.

Codec och native-validator räknar faktorvärden oberoende av kärnan och behåller
det valfria fältet i samma checkpoint. Workertransportens exakta metadatanycklar,
tillväxtkvittot och registersidornas förbjudna viktområde följer den verkliga
faktorlängden. Tester ändrar faktiska faktorcellvärden och visar ändrat svar,
inte bara uppblåsta räknare. Både L och R får kvantiserade uppdateringar;
sparad modell och exakt nästa träningssteg återupptas identiskt.

**Ett verkligt kvalitetsfel fångades.** Den första breda kontrollen valde
613 fall och tog 471.942 s: 607 PASS, fyra FAIL och två SKIP. Tre fel var äldre
täta antal/engångssparkvittens i testfixturer. Det fjärde var ett riktigt
algoritmiskt problem: det oförändrade 32-försöksprovet förbättrade genomsnittet
men språkfelet steg 5.3471209786 → 5.5815355848. Inget acceptanskriterium
sänktes. En separat halvering av lärhastigheten hjälpte inte: språk 5.5977236465
efter 32 försök, trots fem andra förbättrade områden. Den varianten infördes inte.

Orsaken är att faktor-SGD inte är tät SGD vid en annan skalär lärhastighet:
för W=L Rᵀ innehåller första ordningens effekt både G R Rᵀ och L Lᵀ G. Vi
har inte dolt detta genom att frysa en faktor, ändra gradienter eller hitta på
nya träningsdata. I stället kräver faktoriserade kandidater nu att varje
NUVARANDE områdesfel inte ökar (numerisk tolerans 1e-10). Befintlig makro-/
träningsförbättring krävs också, och fasta historiska ankare behåller sin
5%-/0.05-gräns. En legitim aktuell förlust 1.04 får alltså förbättras till 1.03
med historiskt ankare 1.0; modellen tvingas inte nå alla tidigare minima på
en gång. Kontroll, tillväxtbeslut och visat retention-kvitto använder samma regel.

Det oförändrade 32-försöksprovet klarar då samtliga sex områden: makro
5.7938748609 → 5.7105069019; språk 5.3471209786 → 5.3096022084, aritmetik
5.9895813187 → 5.9804483632, logik 5.7154863311 → 5.6374270663, geometri
5.3016435561 → 5.2604839839, vetenskap 6.0359410932 → 5.8054231847 och
tillstånd 6.3734758873 → 6.2696566049. En uppdatering behölls under 32 försök;
den behållna lilla modellen hade 8 624 värden efter verkligt kvalificerad FFN-
tillväxt. Det är validering som redan används för urval, inte ett nytt orört
slutprov eller bevis för bred språk-/naturvetenskaplig förmåga.

**Fixturrättelser.** Tester för träningsack förbereder nu en faktiskt aktiverad
modell innan de håller träningssparningen; en separat regression håller just
engångsöverföringens ack och provar både giltigt och felaktigt svar. Täta antal
6736/6784 ersattes där av faktiska 8528/8576. Tillväxtfixturer använder explicit
seed 20261204, vars verkliga kontroll och större kandidat klarar alla starkare
områdeskrav; seed 20261206:s språkregression kan inte användas som ett
"kvalificerat" positivt ack-prov. Minsta register-ack-fixturen använder seed1
som också kvalificerar verkligt. Dataset, storlek, antal försök och kvalitets-
trösklar är oförändrade. Ett första kapacitetsprov saknade utrymme även för
äldre arbetsregister; det rättades till en liten vänsterfaktorvy med gott om
äkta registerutrymme i samma bank, utan ändrat krav på fungerande reservväg.

**Slutlig berörd kontroll.** Efter rättelser kördes hela det berörda
Workbench-urvalet sammanhängande: **101 PASS i 144.800 s**, inga SKIP eller fel.
Den nya regressionen som visar verklig makrovinst men försämrat språk ingår;
den kandidaten ska avvisas, behålla exakta vikter och inte öka AI-steg. Totalt
är 612 unika funktionella fall PASS och två SKIP över den breda och de slutliga
berörda körningarna. Upprepade körningar och diagnostiska försök räknas inte
som nya fall. SKIP gäller frivilligt pinned original-C-renderar-SDK/header och
plattformens oförmåga att skapa testets ägda symlänk. Ingen kontroll utelämnades
för att dölja ett känt fel. Sex ändrade JS-moduler och native Python-syntax PASS.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_causal_parallel_workbench tests.test_game_engine_cloud_geometric_workbench
```

Den breda körningen använde samma modulurval/filter som 113-sektionen nedan,
plus de två befintliga UI-fallen test_held_verified_trial_does_not_count_as_a_fresh_geometry_frame
och test_checkpoint_bridge_keeps_one_effect_and_fences_unknown_or_late_replies.
En ny faktisk regressionskontroll tillkom därefter, varför ett nytt komplett
urval nu skulle välja 614 i stället för första rundans 613 fall. Fristående
kernelprov med tät numerisk expansion och finita differenser verifierar båda
faktorgradienterna, även smal FFN och rangkorsande tillväxt. Riktiga workerfall
provar träning, scoring, tillväxt, generering, felaktig metadata och förfalskade
arbetsadresser; utökad viktsvans och orelaterade celler skyddas fortfarande.
JS/native-codec-fall tränar båda faktorer och verifierar exakt nästa steg efter
återladdning. Två oberoende läsgranskningar fann inga kvarvarande blockerare,
även efter den starkare områdeskontrollen.

**Verkligt Qt-kopieprov, 115-kod.** En separat normal QtWebEngine-/ANGLE-körning
läste det då aktuella checkpointet skrivskyddat och ägde egen native store.
Ingen egen testprocess konkurrerade under mätfönstret; användarens Main körde
vidare och kan ha påverkat resursläget. Källan hade 97 äldre primärneuroner,
kontext 16, 5 184 punkter, 14 filsidor, 289 språksteg och den äldre decoderns
9 424 koefficienter (16 dimensioner, två block, FFN33/AI-kontext32). Det är ett
nyare checkpoint än 113-provet; tiderna är inte en matchad före-/efterjämförelse.

Efter automatisk aktivering: factorRank16, 13 008 verkliga träningsbara värden,
8 800 projektionsfaktorer och 9 424 täta motsvarighetsparametrar. AI-stegen
förblev 289 i just detta fönster: 20 verkliga försöksuppdateringar utfördes,
men inget försök kvalificerade för att ersätta det sparade bästa. Därmed
påstås ingen kunskapsvinst på användarkopian. De 16 avslutade passen hade
exakt motsvarande grafprov; inga jobb missades.

| Observerad omfattning, 12.0498 s | Median ms | p95 ms | max ms |
|---|---:|---:|---:|
| Helt pass/JOBBTID, 16 prov | 709.9 | 980.6 | 980.6 |
| Intervall mellan avslutade pass, 15 prov | 716.6 | 966.7 | 966.7 |
| Förberedelse | 0.4 | 11.0 | 11.0 |
| Beräkning och val | 709.4 | 968.4 | 968.4 |
| Kontrollens parent-roundtrip | 708.2 | 861.0 | 861.0 |
| Kontrollens workerElapsed | 593.8 | 809.0 | 809.0 |
| Tillväxtkandidatens parent-roundtrip, 4 prov | 637.2 | 758.3 | 758.3 |
| Tillväxtkandidatens workerElapsed, 4 prov | 513.4 | 688.3 | 688.3 |

Source-scoringens parent/worker-median var 194.0/171.5 ms. Överlappningsmedian
208.5 ms ingår i branchintervallen och får inte adderas som extra arbete.
Samtliga mätta pass behöll källmodellen och sparade inte: checkpointmedian 0
och inga start→COMPLETE-ack-par i fönstret är ingen mätning av snabb lagring.
Aktiveringens checkpoint före fönstret och provets slutliga paus/sparning
användes för exakt återläsning. Tensorlagringen var åtta sidor / 32 768 B
och slutlig checkpoint 332 715 B (modelBytes 330 060). Alla primärord, filer,
tensorceller och språkmetadata återlästes exakt. Egen scratch 332 715 B städad.
Ritning var 35.85/s och färska tillstånd 32.20/s på rapporterad AMD Radeon /
ANGLE Direct3D11, canvas 653×357/dpr1; detta är ingen AI-GPU-benchmark.

Återskapa med 113-sektionens Qt-kommandoflöde: samma fyra GG_GEOMETRIC_FRAME_*
miljöval (källa, hidden97, points576, seconds12), sedan
RelationCloudUiTests().run_qt_check('geometric-frame-rate'). Resultatets
causalPasses.language visar nu både factorRank och aktiva/effektiva antal.
Main startades inte om och dess checkpoint skrevs inte av experimenten.

**Praktisk gräns.** Faktorerna används och tränas nu på riktigt. Fullrangig
omläggning av den lilla befintliga modellen gör den däremot inte snabbare eller
mer kunnig av sig själv; den tillför här både koefficienter och arbete.
Lägre rang i större projektioner kan minska kostnaden, men får inte tyst
ersätta ett tränat huvud med en förlustapproximation. Målet 6–15 ms och mer
generell användbar kunskap återstår, liksom större GPU-/vektorkärnor. Denna
leverans påstår inga 17,6 biljoner aktiva parametrar. Endast korta kanoniska
rapporter, befintlig kod och små regressioner behålls; inga råmodeller, stdout-
dumpfiler, bilder, videor eller profiler från dessa prov sparas.

**Slutleverans 115.** Efter färdig kod, berörda kontroller och Qt-provet höjdes
app_patch.py och README till 115. Tre titel-/metadatafall PASS i 0.889 s med
`.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v tests.test_app_patch`.
Färsk separat import läste 115. Totalt 615 unika PASS och två SKIP över
funktionella och metadatafall; Qt-fixturen och omkörningar räknas inte som
extra enhetsfall. En separat urvalsräkning bekräftade 614 unika nuvarande
funktionella fall utan att köra om dem. Main har inte startats om av uppgiften
och laddad 115 återstår att observera efter vanlig omstart. Filkatalogen skrivs
efter denna sista notering och verifieras därefter.

## Klotfärgad arbetsglöd och faktisk parameterkoppling — patch 114

**Avsikt.** Användaren rapporterar oftast cirka 300 ms, ibland 500–1500 ms,
och frågar hur 17,6 biljoner ska bli aktiva AI-parametrar snabbt och billigt.
Bilderna visar även bruna rörliga registerpunkter bland statiska klotfärgade
punkter. Användaren ber därefter uttryckligen om en estetiskt finare glöd på
de aktiva punkterna, med klotens färgidentitet. Det senare är denna konkreta
programändring; parameterfrågan besvaras genom källgranskning och forskning.

**Verifierad skillnad.** RelationCloud.js ritade klotfärgade primärpunkter i
pointMesh och upp till 256 verkliga, observerade tensorregisterceller i ett
separat guestPointMesh med en gemensam orange färg. Det är två adressmängder,
inte en fysisk CPU-kärna och ett minnesskal. Registeradresserna lånar temporära
tensorsidor; primärpunkter kan bära äldre modell-/arbetsvärden, RNG, räknare och
gästregister. AI-faserna skriver tensorvikter, inte alla primärpunktpositioner.
Cirklarna från boundsLines är bara visuella gränser. Att skriva registerdata
till godtyckliga grundpunkter skulle kunna förstöra beständigt tillstånd.
En gemensam adressmappning är ett separat faktiskt arbete, inte en färgändring.

**Genomfört.** Samma befintliga punktobjekt visar nu sample.clouds-validerad
klotfärg, en mjuk radiell halo och ljus mitt via PointsMaterial.onBeforeCompile.
Inget nytt ritobjekt, efterbehandling, textur, beräkningstillstånd, positions-
animation eller timer tillkommer. Grundpunkter är mindre och mjukt runda med
konstant dämpad opacitet; fasgränser blinkar inte deras opacitet. Hållna prov
dämpas till .18 och nytt verifierat arbete använder .86; rensning döljer dem.
Temaändring respekterar aktuellt hålläge. Den högst 256×3 Float32-färgbufferten
räknas automatiskt av befintligt renderBytes. Datapositioner och ägarskap är
orörda; detta är en visuell ändring utan ny påstådd beräkningskraft.

**Parameterfynd, inte ett genomfört stort AI-lager.** languageRead läser ännu
language.offset..layout.parameterCount till en platt koefficientlista, och
CausalLanguage.linear/linearBack arbetar på den. FactorizedTensor.multiplyAsync
finns redan men ingår inte i causal-träningen. 113-ompackningens högra faktor
har endast en rangstor identitetsbas: nästan alla genererade kolumner är noll.
17 592 186 044 416 beskriver därför matrisutsträckningen, inte aktiva eller
oberoende inlärda parametrar. Nästa meningsfulla integration är faktoriserad
framåt- och bakåträkning i befintliga attention-/FFN-projektioner, med faktisk
faktorträning, dimensionsanpassade vyer, samma sparack och kunskapsprov.

Vid 4 194 304² / rang 2 är W=L Rᵀ och W x=L(Rᵀ x): 16 777 216 faktorplatser,
32 MiB fulla signed16-faktorer. Det är en lagringskostnad för faktorerna,
inte hela modellen eller ett visat kapacitetsutnyttjande. En hel signed16-
indatavektor är 8 MiB, Float64-utdata 32 MiB och en full Float64-faktorgradient
128 MiB. Nuvarande matvec har dessutom kopior och en BigInt-resultatlista.
En godtycklig oberoende signed16-vikt per W-position kräver 32 TiB (cirka
35,2 TB) före arbetsminne. Rank 2 kan inte uttrycka en godtycklig stor matris;
större rang ökar också verkligt minne och arbete. Nominell ranggräns 512 och
512 MiB-faktorbudget innebär högst rang 32 för just den maximala kvadraten.
Inga billiga 17,6 biljoner oberoende parametrar eller 6–15 ms fullbreddsträning
är demonstrerade. Att höja räknaren/exekveringsgränsen löser inte detta.

Originalkälla kontrollerad: [Stabilizing Native Low-Rank LLM Pretraining,
ICML 2026](https://proceedings.mlr.press/v306/janson26a.html) redovisar direkt
träning av faktoriserade icke-embeddingvikter och stabilisering av faktorernas
uppdateringar. Det stöder forskningsspåret, men är inte bevis för GG:s ännu
saknade integration, GPT-lik kunskap eller dess framtida hastighet.

**Kontroll och omfattning.** Slutlig JS-syntax PASS. Sju berörda befintliga
registervy-/hållprov-/bridgefall PASS i 1.453 s:

```powershell
node --check qml/components/engine/RelationCloud.js
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v tests.test_game_engine_cloud_register_view tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_held_verified_trial_does_not_count_as_a_fresh_geometry_frame tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_checkpoint_bridge_keeps_one_effect_and_fences_unknown_or_late_replies
```

Separat befintlig Qt-fixtur kördes med GG_GEOMETRIC_FRAME_SECONDS=6,
GG_GEOMETRIC_FRAME_HIDDEN=97, GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD=576 och
skrivskyddad aktuell STATE_ROOT/relation-clouds-models/geometric-checkpoint.ggmodel
som GG_GEOMETRIC_FRAME_SOURCE_FILE. GG_CLOUD_QA_SCREENSHOT_DIR pekade på ägd
ArtifactBudget-scratch. RelationCloudUiTests().run_qt_check('geometric-frame-rate')
gav PASS och exakt native-återläsning av primärord, filer, tensor och språkdata.
Slutkörningen var 6.0407 s med sex pass, 31.29 ritningar/s och 28.14 färska
tillstånd/s; det är kort QA under samtidig Main, ingen jämförbar hastighetsvinst.
Checkpoint-kopian var 324 498 B. En aktiv canvas fångades inne i rAF före PAUS
och granskades visuellt: klotfärgade halos/ljusa kärnor framträder bland mindre
grundpunkter. Inga shaderfel rapporterades. Första bilden motiverade den sista
storleksjusteringen av grundpunkterna. Ett initialt tresekundersförsök stoppades
av fixturens oförändrade minsta sexsekundersbudget innan Qt-provet startade.

Fixturens native scratch städades och därefter raderades båda ägda bildfilerna
51 755 B + 75 063 B genom normal TemporaryDirectory-städning. Inga råbilder,
stdoutfiler, profiler eller privata modellkopior behålls. Endast denna korta
rapport, befintlig renderkod och uppdaterade befintliga fixturer återstår.
En oberoende läsgranskning fann inga kvarvarande blockerare. Main startades
inte om och användarens checkpoint skrevs inte av provet.

**Slutleverans.** Efter färdig ändring och ovanstående berörda prov höjdes
app_patch.py och README till 114. Tre befintliga patch-/titelfall PASS i
1.207 s via `python -X utf8 -B -m unittest -v tests.test_app_patch` med projektets
venv-Python. Färsk separat import läste 114. Det är tio unika enhetsfall PASS
plus ett separat godkänt Qt-fixturprov; omkörningar räknas inte som nya fall.
Ingen normal Main-omstart utfördes; laddad 114 återstår att observera efter
den. Filkatalogen skrivs efter denna sista notering och verifieras därefter.

## Rätt mätomfattning, verkliga klotkanaler och kompakt större struktur — patch 113

**Ursprunglig avsikt och förtydliganden.** Användaren rapporterade400–600ms i
Main efter112 och invände mot95ms-resultatet.95ms var en verklig mätning av en
mindre Node-kärna, men att framhäva den som svar på Main-passens hastighet gav
en missvisande jämförelse. Den körande modellen har nu9424 aktiva parametrar,
16 dimensioner, två block,FFN33/context32; det tidigare provet hade6736 och ett
block. Vi ska mäta hela motsvarande arbete. Användaren vill samtidigt utnyttja
geometriska relationer och kanaler över nio klot, behålla det avsiktliga
komprimeringsprovet med beständig modell i ett klot och nå större strukturer.
Efter fråga valde användaren en kompakt genererad biljonmatris, med så mycket
oberoende träningsbara parametrar som behövs/går, snarare än ett falskt löfte om
biljoner godtyckliga oberoende vikter i ett litet minne.

**Livefakta.** gg-desk:s semantiska observation bekräftade laddad112. Den första
fulla bildleveransen trunkerades och inspekterades inte. En0.12s begärd25fps-
förhandssekvens gav två bilder, faktiskt50ms täckning/12fps; den är ingen minut-
eller60Hz-observation. En läsbar nativ delbild från området840,300,1420,800
visade535.40ms JOBBTID,9424 parametrar,två block,FFN33,32 byte AI-kontext,
5184 primärpunkter,14 senare verifierade arkivsidor och två aktiva workers.
Main fortsatte köra; ingen intern Main-timer/API kopplades på. gg-desk har ingen
godtycklig JS-evaluering och GameEngine-bron exponerar ingen fasprofilerings-API.
Inget nytt felsökningsgränssnitt eller bakgrundsprogram startades för att kringgå
det. Eyes avslutades med active_count0/buffer_bytes0, ingen egen bildarkivfil.

**Verifierat mätfel och rättelse.** languageTrial skrev tidigare recordOperation
innan ankare, packning, verklig native-sparkvittens, publicering och cleanup.
JOBBTID och texten "slutförda jobb" beskrev alltså inte ett helt sparat pass.
Mätningen sker nu i learnKnowledge efter att hela languageTrial har återvänt.
PASS/RETAINED ger exakt ett prov; fel, avbrott, budget och okänt ack ger inget
slutfört prov. Övergången kan därför öka grafvärdet för sparande pass även utan
ny beräkningskostnad. currentLanguageTimings/lastLanguageTimings är kopierade
platta statusfält: förberedelse, beräkning/val, checkpoint, cleanup, totalt samt
varje rolls start/slut/roundtrip/workerElapsed och observerad överlappning.
Parallella tider ska inte summeras. workerElapsed är förfluten workertid med
yield/callbacks, inte uppmätt CPU-användning. Sammanfattningen visar hela passet.

Den befintliga Qt-fixturen fångar nu både gamla compute- och nya causal-workers,
med nyckel av worker+request eftersom två lanes kan ha samma requestnummer.
Den skiljer grafens verkliga jobbprov, fullständiga passintervall, workerposter,
controlleradmission, rendering och native start→COMPLETE-ack. Begränsade rAF-
statusprov kopierar den riktiga controlleruppdelningen; slutlig återläsning
jämför även tensorceller och språkmetadata utöver primärord och filer.

**Kostnad och optimering på rätt modell.** Ett första12s kopieprov med samma
checkpoint,9424/två block/97 äldre primärneuroner/context16/5184 punkter/14
filsidor, men före de nya Paged-förbättringarna, gav15 source-workerjobb,
14 kontrolljobb och fyra tillväxtjobb. WorkerElapsed-medianerna var167.4,
503.5 och664.4ms. Tre fulla Core-admissioner tog47.3/48.7/48.6ms. Ett komplett
observerat kontrollpass tog814.1ms varav kontrollens roundtrip812.9ms och
workerElapsed542.6ms; checkpoint0 för det avvisade försöket. Baslinjens fulla
passfördelning bevarades inte i den kuraterade leveransen och påstås inte.
Native-ack saknades i det fönstret: inget pass antogs, inte att disk var gratis.

De14 gamla Float32-filsidorna avkodades upprepade gånger i världsgeometri även
när cellerna var exakta11/11/10-gridcentrum. Det befintliga konservativa
allcellbeviset används nu även för sådana värdeavläsningar, privat per ägd pose
och använd klotbärare. Varje läsning verifierar de NUVARANDE exakta q-värdena;
ingen tidigare avkodad data är auktoritet. En WeakMap behåller högst nio
klotbevis per ägd pose och binder brus/marginal. Icke-kanoniska eller osäkra
värden använder den fullständiga orörda observatören. Fulla marginal-/världs-
rapporter fortsätter beräknas där de begärs. Nya tester jämför23040 nio-klotsfall
mot en fristående bokstavlig Float32-avkodare, färska mutationer, osäkra poser,
brus, icke-kanoniska celler, felordning och avbrott. Referensmodulen stänger
uttryckligen av samtliga certifikatgrenar för att inte bli sitt eget orakel.

**Verkliga arbetsregister över nio klot.** En explicit revisionsrunda bekräftade
att primärvolymen redan fördelar data över alla nio klot, men den nya tensorns
vikter OCH arbetsregister låg på fixedCloud. Nu väljer bara tillfälliga,
ursprungligen frånvarande icke-viktsidor klot med pageIndex%9. Alla ursprungliga
sidor och hela vikt-sidbandet, inklusive växande kandidat, behåller fixedCloud.
prepareMemory:s privata scratch-plan äger sin bounds/ursprungssidsuppsättning.
RegisterBridge väljer vägen för causal-arbete; dess vanliga default är oförändrad.
sampleHandle läser och visar verkliga aktuella koordinater genom SAMMA ägda
handle, klotpose, invers och marginalkontroll. Transporten kontrollerar exakt
adress→klot, förbjuder original-/vikt-sidor och förkastar fel klot före visning.
Arbetssidorna försvinner före kandidatadmission och checkpoint. Inget nytt
beständigt minne, modellformat eller dekorativt omlokaliserade punkter införs.
Testet ändrar en faktisk arbetscell i var och en av nio bärare: nästa operand
ändras medan den gamla CPU-kopian är orörd; stängning återställer exakt alla
ursprungliga sidor. Felaktig klotmappning, klotspecifika osäkra marginaler,
posesbyte, sampling och avbrott/atomisk commit provas. Ett initialt testfel
räknade även legitima tomma arbetsbilder som förfalskade; det rättades att
kräva noll accepterade icke-tomma förfalskningar, med positivt tamper-vittne.

Detta är distribuerat faktiskt tillstånd, inte ett bevis för större kapacitet
eller fysisk hastighet. Koherent förflyttning av data och avläsningsram ska
bevara logiska värden; befintlig readTernaryRelations kan mäta ändrade relativa
relationer och rörelse, men användes inte för att hitta på ytterligare AI-steg.
Kubformen är cellkodningen, inte ett mått på ledigt lagringsutrymme.

**Större kompakt struktur i samma modell.** FactorizedGeometry, JS-codec och
native modellvalidering tillåter nu4194304×4194304 =17592186044416 genererade
element. Oförändrade512MiB faktoradressgräns, rang512 och tile-/produktbudgetar
gäller fortfarande. Rang2 ger16777216 oberoende faktorPLATSER/33554432 logiska
faktorbyte; det är inte lika många ifyllda eller tränade parametrar. Tester med
icke-nollfaktorer vid de sista hörnen ger exakta genererade värden och JS/native-
roundtrip med bara två faktiskt allokerade sidor/8192B.

upgradeCausalTensorAsync gör den större strukturen användbar för den redan
tränade täta decodern: ägd full inputadmission, färsk kontroll av ALLA allokerade
halvord utanför decoderintervallet, exakt omprojektion av samma koefficienter
till64*rank och en gles höger identitetsbas. Genererade tiles exponerar därmed
de verkliga koefficienterna×1024, inte en tom ny modell. Primärgeometri, gammal
MLP, livegäst/arkiv, seed/RNG, språkconfig/steg/ankare förblir exakta. Oberoende
score/generering/nästa träningsuppdatering före/efter blir identiska. Rang2-
9424-fixturen ökar tensorcellerna med exakt en4KiB-sida, checkpoint mindre än
8KiB. Åtgärden krediterar inga AI-steg. Befintliga faktoriserade modeller lämnas
orörda; godtyckligt upptagen generalmatris omtolkas aldrig.

Workbench gör ompackningen vid nytt enable eller nästa normala lärstart, och
antar den först efter samma kanoniska sparack. Vid upptagen annan matrisdata
behålls den täta banken och lärandet kan fortsätta. En oberoende granskare hittade
att första enable-vägen saknade just den reservvägen; den rättades och ett
icke-nollvärde långt utanför nya decoderområdet överlever nu både enable och
fortsatt träning. En äldre tillväxtfixturs hårdkodade täta adress ersattes med
samma ockuperade decoder-tailadress i faktorformat; samma avvisnings-/bevarande-
krav gäller. Felaktiga/uteblivna ack och paus får inte publicera halvkonvertering.
De aktiva9424 parametrarna och2M-exekveringsgränsen skalas inte upp till biljoner.
Matrisens genererade form ger inte GPT-lik kunskap eller allmän förmåga i sig.

**Slutligt Qt-prov efter automatisk ompackning.** Ny12.0206s kopiekörning,
ingen konkurrerande egen benchmark:35 hela pass,44 verkliga försöksuppdateringar,
ett antaget pass. Main var fortsatt aktiv och kan ha påverkat resursläget.

|Observerad omfattning|Median ms|p95 ms|max ms|
|---|---:|---:|---:|
|Helt pass/JOBBTID,35 prov|311.2|565.1|702.6|
|Intervall mellan avslutade pass,34 prov|316.7|450.0|716.6|
|Förberedelse|0.2|0.5|5.6|
|Beräkning och val|310.9|437.0|558.8|
|Checkpoint inklusive publicering|0|0|324.6|
|Kontrollens parent roundtrip|306.5|395.8|432.5|
|Kontrollens workerElapsed|276.4|352.6|373.7|
|Source-provets parent roundtrip|82.9|114.9|294.6|
|Source-provets workerElapsed|72.3|106.8|113.2|
|Tillväxtkandidatens parent roundtrip,9 prov|266.8|351.6|351.6|
|Tillväxtkandidatens workerElapsed,9 prov|245.5|332.2|332.2|

Överlappningsmedian89.7ms ingår redan i branchintervallen; tabellens tider ska
inte summeras.34 av35 pass sparade inte, därav0 i checkpointmedian. Native
start→COMPLETE-ack för det sparade passet var268.1871ms inklusive polling/
Qt-väntan, inte ren disk/fsync. Tre kalla Core-admissioner tog6.9/6.1/6.8ms.
Rendering var40.43 riktiga färgrensningar/s och36.27 färska koordinattillstånd/s,
med rapporterad AMD Radeon/ANGLE Direct3D11,653×357canvas,dpr1; ingen fristående
GPU-prestandamätning. Alla35 controllerpass hade motsvarande grafprov, inga
missade jobb. Ett tidigare mellanprov med fortfarande tät bank gav323.6ms
median/p95555.9/max767.1 över34 pass; det visar ingen säker separat vinst av
ompackningen. Ett kort Node-prov är inte underlag för Main-genomströmning.

Den färdiga kopian hade ett fixedCloud0-faktorminne med sex sidor/24576B,
9424 aktiva parametrar,17.592T genererade adresser och324498B checkpoint,
modelBytes321860. Exakta primärord, arkiv, tensorceller och språkmetadata
återlästes. Qt-fixturen städade sin ägda324498B scratch efteråt. Originalets
checkpoint lästes endast. Varje kopiekörning startar sitt eget pass-/dataset-
rundschema och sin renderer; detta är därför inte ett exakt live-Main-pass,
trots samma checkpoint/topologi. Användarens Main observerades bara visuellt.
6–15ms för hela pass är fortfarande inte uppnått och GPT-lik förmåga är inte
visad. Ingen hastighets- eller kunskapsmultiplikator har lagts i räknarna.

Återskapa den faktiska checkpoint-kopians Qt-prov från projektroten, med eget
native store/profil i ArtifactBudget, skrivskyddat källuttag och riktiga rendering/
worker-/ACK-vägar (öppen Main och checkpoint kan ändras mellan körningar):

```powershell
@'
import os,json
from backend.application_paths import STATE_ROOT
from tests.test_game_engine_cloud_ui import RelationCloudUiTests
os.environ['GG_GEOMETRIC_FRAME_SOURCE_FILE']=str(STATE_ROOT/'relation-clouds-models'/'geometric-checkpoint.ggmodel')
os.environ['GG_GEOMETRIC_FRAME_HIDDEN']='97'
os.environ['GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD']='576'
os.environ['GG_GEOMETRIC_FRAME_SECONDS']='12'
s=RelationCloudUiTests().run_qt_check('geometric-frame-rate'); c=s['causalPasses']
print(json.dumps({k:s.get(k) for k in ['status','elapsedMs','passes','acceptedPasses','attemptedUpdates','renderHz','freshRenderedHz','fixture','rendering','checkpoint','outerScratchCleaned','outerScratchBytesReclaimed']}))
print(json.dumps({k:c.get(k) for k in ['tensor','graphJobMs','missedGraphJobs','completedPassIntervalMs','stageMs','roles']}))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Inga egna råmodelldumpar, videor, profiler, stdoutfiler, SDK eller nya rapport-
sidoprojekt behålls. Endast ändrad befintlig kod, små regressioner och kanoniska
dokument. En oberoende slutgranskning fann efter enable-reservfixen inget
kvarvarande blockerande fel.

**Sammanhängande slutkontroll, slutlig 113-källkod.** 594 valda funktionella
fall kördes i 213.740 s: **592 PASS, 2 explicita SKIP**, inga fel. De två
överhoppade fallen är original-C-renderarens frivilliga SDK/header-audit och
plattformens oförmåga att skapa testets ägda symlänk (OSError). En separat
tvåfallsåterkörning bekräftade enbart dessa skäl; den räknas inte som nya fall.
Sju ändrade JS-moduler passerade syntaxkontroll. Det slutliga Qt-kopieprovet
ovan passerade separat med verklig native-återläsning och städning; det räknas
inte som ytterligare 35 unittest-fall. Tre historiska små timingbenchmarks
uteslöts avsiktligt från den funktionella körningen; dess mätresultat används
inte som Main- eller 113-prestanda.

Exakt sammanhängande funktionellt urval från projektroten:

```powershell
@'
import unittest
mods=['causal_language','causal_growth','causal_state_kernel','causal_knowledge',
      'causal_codec','causal_machine','causal_omni_growth','causal_register_integration',
      'causal_throughput','geometric_registers','register_view','dashboard',
      'geometric_computer','geometric_workbench','paged_geometry','paged_bulk',
      'tensor_geometry','factorized_geometry','factor_learning','factor_learning_machine',
      'tensor_codec','model_codec','guest','validation','causal_binding','causal_workers',
      'causal_parallel_workbench','omni','volume_geometry','guest_codec','guest_kernel',
      'processor','riscv']
loader=unittest.TestLoader()
def flat(s):
    return [v for x in s for v in (flat(x) if isinstance(x,unittest.TestSuite) else [x])]
cases=[v for mod in mods for v in flat(loader.loadTestsFromName('tests.test_game_engine_cloud_'+mod))
       if 'benchmark' not in v.id() and 'reports_timing' not in v.id()]
cases+=flat(loader.loadTestsFromName('tests.test_game_engine_model_store'))
print('SELECTED',len(cases),flush=True)
result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(cases))
raise SystemExit(not result.wasSuccessful())
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Detta är en kort rapportbaserad sammanfattning. Råprov och egna temporära
modeller är städade; originalkörningens alla rådata kan inte återverifieras.
Nya körningar läser det då aktuella checkpointet och kan ge andra tider.

**Slutleverans 113.** Efter färdig kod och funktionell kontroll höjdes endast
diskens patchmetadata och README-loggen till 113. Tre titel-/metadatafall
passerade i 0.948 s med kommandot
`.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest -v tests.test_app_patch`.
En färsk separat import läste 113. Totalt 595 unika PASS och två SKIP över
funktionella och metadatafall; diagnostiska omkörningar räknas inte dubbelt.
Användarens Main har inte startats om eller skrivits till av dessa prov och
behåller sin laddade markör tills vanlig omstart; laddad 113 återstår att
observera efter den. Samma checkpoint används, utan återställning av lärandet.
Filkatalogen skrivs efter denna sista notering och verifieras därefter.

## Kortare hela arbetspass, fortsatt mål6–15ms — patch 112

**Avsikt och verifierade kostnader.** Användaren observerade600–1500ms per
pass med111 och efterfrågar6–15ms. Det är40–250 gånger kortare tid beroende
på ändpunkter; fler fas-/områdesräknare skulle inte uppnå det. Ett pass behåller
samma balanserade uppdatering, samtliga sex områden, kontroll-/tillväxtkrav,
held-out-prov och sparack. JOBBTID:s innebörd ändras inte.

Ett litet seed42/6736-parametrars Node/RAM-prov med träning plus separat
held-out-after använde200µs V8 Inspector-sampling i fem sekventiella anrop.
111 gav291.6405/178.3267/168.8192/176.0199/184.4733ms, median178.3267.
Självsamplingens största namn var write32Range201,read32Range137,
observePackedValue106,ownedWeights99 och writeChunk89. Det är attributerade
samplingar, inte exakta funktionskörtider. En separat trevarvs kostnadsuppdelning
gav: dataset10.32/4.24/2.96ms, source-klon/admission2.10/1.71/2.05ms,
resultatadmission2.13/1.30/1.36ms, source-delta5.60/5.72/2.78ms,
description1.07/.83/.87ms, codecpack6.80/7.50/8.19ms och enkel
structuredClone .26/.09/.06ms. Det styrde arbetet mot koordinat-/kärnvägen.

**Beslut och ändring.** Samma Paged-modul går nu sidspann i stället för att
göra Map-uppslag, division/modulo och enskild lagring för varje ord. Det
befintliga konservativa posebeviset väljs en gång per synkront spann. NUVARANDE
celler avkodas fortfarande; en certifierad skrivprojektion återanvänder bara
adressens oföränderliga salter mellan packning och uttrycklig inverskontroll.
Osäkra poser använder den fullständiga Float32-observatören. Oförändrade
4096-ordsgränser, marginaler, pose-/ägarkontroller, callback var128:e globalt
ord, sista callback och slutlig sididentitetskontroll föregår en atomisk
typed-array-commit utan callback/yield. Sidpublicering gör ordnad merge/append
och uppdaterar bara berörda privata identitetsreferenser; ingen hel Set/sort/
Map byggs igen. Orelaterat utbytta sidor blir inte godkända av en senare commit.

Valideringens framåtkörning lagrade tidigare även bakåtpassens n1/att/n2/gate/
up/product/final. De används inte av nästa instruktion vid scoring. Nu lagras
och läses de faktiskt konsumerade h1/next/logits vid samma ATTENTION/FFN/OUTPUT-
gränser. Träningens fullständiga bakåttape och numeriska gradienter bevaras.
Ägda viktoperander kopieras med indexerad typad läsning. Core:s viktläsning
och viktskrivning använder sammanhängande32-bitarsblock, utan per-halvords-
adressarrayer/Map. Udda kantord läser och bevarar färsk granne i ett intervall
utan callback/yield. Ett fel påverkar bara det privata försöksutkastet.

En enda privat fryst uppsättning författade övningsrader återanvänds i samma
Omni-modul. Ny kontext ersätter den färdiga posten; rund-/antalval, användar-
replay, läckageskydd och kopierade returrader görs fortfarande per anrop.
Varken användardata, framtida resultat eller pågående promises sparas i cachen.
Asynkron optionskontroll och avbrottsgräns gäller även varma träffar. Ett
balanserat3×20-anropsprov gav tidigare3.8743/3.6751/3.2265ms per dataset,
nu.0633/.0228/.0469ms inklusive exakt jämförelse. Detta är cirka3ms mindre
förberedelse, inte80× snabbare träning. Metadata för tillväxt använder redan
godkänd konfiguration/beskrivning i stället för en full extra koordinatdecode;
ingen förlust, gradient eller kvalitetsbedömning cachas. Inga nya UI-lägen,
modellformat, viktkopior eller obegränsade cacheytor införs.

**Kontroll och mätning.** Nytt riktigt registerprov återskapar endast den förra
fulltape-observatören i RAM. Tvålagers logits och varje fas blir exakta med
mindre skrivtrafik/reserverade register; träningens uppdateringar och lagring
förblir exakta. Oberoende numeriska referenser finns kvar. Offset1/1023/2047
halvord provas över sidor för exakt träning, tillväxt och orörda grannar.
Paged-terminalprov kontrollerar alla tre format med129/1025/4096 ord: varje
callback ser hela föregående tillståndet, inklusive den sista; avbrott bevarar
tabell-/sididentiteter och byte. Osorterade tillägg/ersättningar/dubbla writes
och orelaterat stale sidbyte provas. Den bokstavliga Float32-referensen stänger
nu av certifikatdispatch, så den oberoende orakeljämförelsen verkligen provar
den nya snabba grenen.12 datasetkombinationer behåller exakt split/rund/kontext/
replay samt ägarskap, återinträde, avbrott och en enda cachepost. Ett initialt
golden-utkast via PowerShell-stdin tappade Unicode; fixturen rättades genom
UTF-8-läsning av literal källtext och oberoende tidigare preparationsväg.
Det krävde ingen produktionsändring eller svagare kriterium.

Slutligt samma lilla Core-prov med200µs Inspector gav
185.0536/96.0461/92.0098/94.2557/94.8717ms: median94.8717ms, cirka1.88×
kortare källversionsjämförelse. Ett mellanprov före slutlig vikt-I/O gav
median107.2970ms. Efteråt dominerar fortfarande Paged read/write och
registerkontroller; numeriska projektioner, kloning och GC finns också kvar.
Det finns ingen uppnådd6–15ms-acceptans.111-källans profil finns bara som
kuraterad historisk mätning, `HISTORICAL_REPORT_ONLY`; inga råprofiler sparas.

En färsk12-pass Workbench med två riktiga workers, RAM-codec/sparack och en
tom faktisk geometryPhase-hook tog1954.8315ms.13 riktiga försöksuppdateringar,
124 i behållen stegräknare och två samtidigt aktiva workers verifierades.
Compute-spannen före sparning var
443.1558/131.6165/130.8300/118.0140/124.2773/94.2092/
110.5724/114.8850/117.3020/113.7703/76.6039/128.0237ms.
Första passet inkluderar kall uppstart. Varje compute-span är inte hela
codec-/disk-/Main-latensen. Fixturens115 i startcounter är en schemainställning,
inte115 tidigare utförda träningssteg. Tidigare mellanpar utan hook gav
2292.9ms inline/2597.9ms två workers; det är inte en slutlig jämförelse av
de sista vikt-I/O-ändringarna och inte ett skäl att kalla parallellitet gratis.

Återskapa aktuell Core-profil och full två-worker-fixtur från projektroten:

```powershell
@'
from tests import test_game_engine_cloud_geometric_computer as f
print(f.RelationCloudGeometricComputerTests().run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),{Session}=await import('node:inspector'),inspector=new Session();
inspector.connect();const post=(name,args={})=>new Promise((resolve,reject)=>inspector.post(name,args,(e,r)=>e?reject(e):resolve(r)));
const model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}))).model,
 samples=O.causalKnowledgeDataset(O.initSession(),{round:1}),source=plain(model),timings=[];
await post('Profiler.enable');await post('Profiler.setSamplingInterval',{interval:200});await post('Profiler.start');
for(let run=0;run<5;run++){const began=performance.now(),trained=await C.trainCausalKnowledgeAsync(model,samples.train,{validationExamples:samples.validation,budgetMs:15000});
 assert.equal(trained.status,'PASS');timings.push(performance.now()-began);assert.equal(plain(model),source);}
await post('Profiler.stop');inspector.disconnect();console.log(JSON.stringify({timingsMs:timings}));
""",timeout=40))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
@'
from tests.test_game_engine_cloud_causal_parallel_workbench import RelationCloudCausalParallelWorkbenchTests as T
print(T().run_js(r"""
const seed=await seedCausal(),pool=causalWorkers(),h=await ready({files:structuredClone(seed),causalWorkerFactory:pool.factory,geometryPhase:()=>{}});
try{const began=performance.now(),result=await h.wb.api.start({maxPasses:12,steps:1}),elapsed=performance.now()-began,s=h.wb.status();
 assert.equal(result.status,'PASS');console.log(JSON.stringify({elapsedMs:elapsed,attempted:s.service.attemptedUpdates,retained:s.language.steps,peakActive:pool.peakActive,
 operationMs:h.operations.filter(op=>/^geometric-knowledge/.test(op.kind)).map(op=>op.cpuMs)}));
}finally{h.wb.cancel('PROBE_DONE');await workersClosed();}
"""))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Oberoende genomläsning fann inget blockerande fel, inklusive den slutliga
udda/gränsöverskridande vikt-I/O-vägen. Alla tider ovan gäller små Node-fixturer,
inte användarens exakta historik, Main/Qt, fysisk disksparning eller GPU. Ingen
Main-omstart, användarcheckpointändring, SDK-hämtning eller GPU-belastning
utfördes. Ägda ArtifactBudget-fixturer städas även vid fel och kontrolleras
under långa prov. Bara produktionskod, befintliga små regressionstest och
kanoniska dokument behålls; inga nya råmodeller, profiler eller skärmdumpar.
Målet6–15ms för hela pass återstår.428 unika funktionella fall passerade på
199.545s utan hoppade fall. Alla sex ändrade JS-moduler passerar syntaxkontroll.
De tre historiska Core-timingbenchmarks som redan undantogs i110 ingick inte;
befintliga funktionella faktorprov skriver diagnostiska tider som inte är
112:s AI-genomströmning. Exakt sammanhängande slutkommando:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import unittest; mods=['causal_language','causal_growth','causal_state_kernel','causal_knowledge','causal_codec','causal_machine','causal_omni_growth','causal_register_integration','causal_throughput','geometric_registers','register_view','dashboard','geometric_computer','geometric_workbench','paged_geometry','paged_bulk','tensor_geometry','factorized_geometry','factor_learning','factor_learning_machine','tensor_codec','model_codec','guest','validation','causal_binding','causal_workers','causal_parallel_workbench','omni']; loader=unittest.TestLoader(); flat=lambda s:[v for x in s for v in (flat(x) if isinstance(x, unittest.TestSuite) else [x])]; cases=[v for mod in mods for v in flat(loader.loadTestsFromName('tests.test_game_engine_cloud_'+mod)) if 'benchmark' not in v.id() and 'reports_timing' not in v.id()]; result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(cases)); raise SystemExit(not result.wasSuccessful())"
```

Slutlig källmarkör112:tre titel-/metadatafall PASS på.861s och separat färsk
import läser112.428 funktionella +tre metadatafall ger431 unika PASS i
slutgrupperna. Main har inte startats om eller observerats med112; diskmarkören
kan inte ändra en redan laddad process. Filkatalogen skrivs och verifieras efter
denna sista källanteckning.

## Samtidiga arbetstrådar för samma geometriska maskin — patch 111

**Avsikt och fynd.** Användaren rapporterar2.5s jobbtid och valda RAM-arrayer
som växlar700KiB–3MiB. Önskemålet är högre verklig genomströmning, jämnare
arbete och samtidiga virtuella kärnor i samma maskin.110:s egna decoder gick
fortfarande i presentationskontexten, medan den äldre lärmotorn använde
befintliga worker-moduler. Detta var ett konkret integrationsglapp. Antal
teoretiska geometriska lägen anger inte fler utförda processorinstruktioner.

**Ändring.** Samma ValidationClient/ValidationWorker har explicita causal-
roller för områdesprov, träning, tillväxt/träning och textgenerering. Workbench
använder högst två faktiska module-worker-trådar, begränsade av rapporterad
hårdvaruparallellism med utrymme för presentation. Inget nytt modellformat,
nytt UI-läge eller extra beständigt modellhuvud införs. Source-holdout och
kontrollträning startas samtidigt från samma frysta källa. Vid planerad
tillväxt kan den frigjorda provtråden träna kandidaten medan kontrollen går.
Main sammanfogar deterministiskt, kräver samma träningsfördel, held-out-prov,
samtliga sex områdesankare och jämförbar kontroll; endast Main skriver och
antar huvudmodellen efter verifierat sparack. Gradienterna inom varje enskilt
försök är fortsatt sekventiella. Områden/faser räknas inte som extra AI-steg.

Samma pool hanterar live-text. Paus/kommandogräns avbryter båda försöken och
gamla generationer får inte spara. Varm worker återanvänds mellan pass, med
15s tomgångsgräns; paus/avslut frigör den. Ett15s jobb och4s uppstart är fortsatt
begränsade. Befintliga16MiB-transportgränser utökas inte. Preflight sker före
kloning; endast frånvaro/transportproblem före dispatch kan använda Core:s
fullständigt validerade inline-väg. Ett redan startat fel återspelas inte.
Det första obligatoriska felet bevaras när syskon avbryts. Parent gör full
oberoende admission samt en exakt deltajämförelse: övriga register, filer,
primärkoordinater, gamla vikter och metadata måste vara oförändrade. Bara
begärd decoder-tillväxt och dess aktiva koefficientspann får skilja.

Varje worker får en postad geometribild och en senaste väntande bild, aldrig
en växande bildkö. Slutresultat väntar inte på bildkredit. Gemensam visningsgräns
begränsar båda strömmarna till vald bildtakt. Proverna är observerade celler,
inte uppdiktad rotation. Cachade beskrivningars områdesankare uppdateras efter
Main:s beslut; tillväxtrapporten binder begäran och verkligt parameterantal.

I faktisk dedikerad causal-worker kan den redan privata slutmodellen lämnas
efter full validering i stället för en extra kloning. Vanlig träning går från
två till en Core-klon; växa+träna från fyra till två. Main/andra realms behåller
kooperativ kloning och parentens oberoende slutkontroll är kvar.8 bindningsfall
provar bland annat korrupt slutmodell, budget, avbrott och callback-ägarskap.

Registercachens högsta storlek är nu1MiB per ram under oförändrad16MiB
arbetsbudget. I24 balanserade RAM-prover med normal sexradsövning gav tidigare
standardcache median179ms,512KiB171ms och1MiB174ms; exakt845086 avkodade
halvord/204 träffar bevarades. Full32-radsövning gav339/381/396ms respektive.
512KiB behövde134720 extra halvordsavläsningar, men1MiB hade exakt samma I/O
som standard. Detta visar mindre register/cachearbetsyta, inte en säker
latensvinst: standardens ca4.76MB blev ca2.37MB med1MiB i full32-radsprovet.
Numeriska operander, Core-kopior och runtime tillkommer fortfarande.

RAM-etiketten inkluderar kända parentbegäranden/kandidater och workers senaste
rapporterade source-/kandidat-/register-/cachebuffertar, utan dubbelräkning av
fjärrregistret. Den visar även faktiskt aktiva worker-leases. Detta är inte
helprocessens heap: dolda Core-kopior, numeriska operander, JS/runtime/GPU och
GC-fördröjning ingår inte. RAM-talets verkliga variation dämpas inte visuellt.

**Mätning och begränsning.** Verkliga Node-trådar på samma Ryzen7 7735HS
(8 fysiska/16 logiska kärnor), RAM-sparning och samma modell/sexområdesdata:

|12-passprov|Inline|Två workers|
|---|---:|---:|
|Slutpar efter klonreduktion, total ms|4390.4017|4071.7277|
|Riktiga försöksuppdateringar/s|2.9610|3.1927|
|Största observerade2ms-timergap, ms|28.2772|19.3812|
|Timerpulser under körningen|405|524|

13 verkliga uppdateringar utfördes i vardera12-passprovet, med exakt samma
modell/session och124 slutligt behållna stegräknare. Fixturens startvärde115
är en vald tillväxtschemaräknare, inte115 utförda historiska träningssteg.
Två olika thread-ID och överlappande dispatch verifierades. Ett tidigare par
före klonreduktionen gav3734.5ms inline och4108.6ms parallellt; ett kort
fyrpassprov var också något långsammare parallellt. Slutparets cirka8% vinst
är därför inget robust löfte om generell acceleration. Respons och faktisk
samtidighet är visade; stor generell hastighetsvinst eller100–1000 AI-steg/s
är inte visat.2ms-timern mäter Node-händelseloopen, inte Main-bildtakt. Ingen
Main/Qt-/disksparnings-/GPU-mätning eller användarcheckpoint ändrades här.

Återskapa aktuell matchad RAM-fixtur (tider varierar, resultat ska vara exakta):

```powershell
@'
from tests.test_game_engine_cloud_causal_parallel_workbench import RelationCloudCausalParallelWorkbenchTests as T
print(T().run_js(r"""
const seed=await seedCausal(),pool=causalWorkers(),results=[],models=[];
try{for(const parallel of [false,true]){
 const h=await ready({files:structuredClone(seed),...(parallel?{causalWorkerFactory:pool.factory}:{})});
 let last=performance.now(),maxGap=0,ticks=0;
 const timer=setInterval(()=>{const now=performance.now();maxGap=Math.max(maxGap,now-last);last=now;ticks++;},2);
 try{const began=performance.now(),r=await h.wb.api.start({maxPasses:12,steps:1}),ms=performance.now()-began,s=h.wb.status();
  assert.equal(r.status,'PASS');models.push(h.wb.api.model());results.push({parallel,ms,ticks,maxGap,
   attempted:s.service.attemptedUpdates,retained:s.language.steps,attemptedPerSecond:s.service.attemptedUpdates*1000/ms});
 }finally{clearInterval(timer);h.wb.cancel('PROBE_DONE');}
}assert.deepEqual(models[0],models[1]);console.log(JSON.stringify({results,peakActive:pool.peakActive}));
}finally{await workersClosed();}
"""))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Nya worker-/delta-/Workbench-fall täcker verkliga trådar, exakt inline-resultat,
ankare, tillväxtmetadata, sparack/adoption, dåligt ack, paus, sena resultat,
startat fel utan replay, live-text→fortsatt lärande och giltig Core-modell
utanför worker-transport före uppstart. Ett initialt testfel använde den lilla
processorvariantens8KiB-gräns med16KiB; fixturen rättades till verklig
RV32IM-gäst, utan produktionsändring eller svagare kriterium. Oberoende slutlig
genomläsning fann inget kvarvarande blockerande fel.

Endast produktionskod, tre små regressionstestfiler, befintlig testfixtur och
kanoniska dokument behålls. ArtifactBudget-fixturer kontrolleras och städas i
finally; inga råmodeller, profiler, stdout-/skärmdumpar eller SDK-träd sparas.
Ingen omstart av Main gjordes;111:s laddade livebeteende återstår efter vanlig
omstart.404 unika funktionella fall passerade på195.912s, inga hoppade fall.
Fem ändrade JS-moduler passerade syntaxkontroll. De tre historiska Core-
timingbenchmarks som redan undantogs i110 ingick inte. Funktionella faktorprov
skriver begränsade diagnostiska tider; de kvoterna är inte111:s AI-prestanda.

Exakt sammanhängande slutkommando från projektroten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import unittest; mods=['causal_language','causal_growth','causal_state_kernel','causal_knowledge','causal_codec','causal_machine','causal_omni_growth','causal_register_integration','causal_throughput','geometric_registers','register_view','dashboard','geometric_computer','geometric_workbench','paged_geometry','paged_bulk','tensor_geometry','factorized_geometry','factor_learning','factor_learning_machine','tensor_codec','model_codec','guest','validation','causal_binding','causal_workers','causal_parallel_workbench']; loader=unittest.TestLoader(); flat=lambda s:[v for x in s for v in (flat(x) if isinstance(x, unittest.TestSuite) else [x])]; cases=[v for mod in mods for v in flat(loader.loadTestsFromName('tests.test_game_engine_cloud_'+mod)) if 'benchmark' not in v.id() and 'reports_timing' not in v.id()]; result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(cases)); raise SystemExit(not result.wasSuccessful())"
```

Slutlig källmarkör111:tre titel-/metadatafall PASS på1.016s och separat färsk
import läser111.404 funktionella +tre metadatafall ger407 unika PASS i
slutgrupperna. Main:s redan laddade markör ändras inte av diskändringarna och
har inte observerats som111. Filkatalogen skrivs och verifieras efter denna
sista källanteckning.

## Genomströmning i den geometriska lärmotorn — patch 110

**Avsikt och mätning före ändring.** Användaren körde109 och rapporterade
cirka0.1 AI-steg/s, med önskemål om hundratals/tusentals. UI-koden räknar
faktiskt utförda försöksuppdateringar delat med passerad jobbtid, inklusive
validering och väntan; det är inte enbart behållna förbättringar. Stegräknaren
eller grafen har inte skalats upp. En balanserad sexområdesuppdatering är
fortfarande ett optimizersteg, inte sex eller antalet registerfaser.

Ett litet oförändrat Node/RAM-källutkast (9 klot,128 primärpunkter/klot,
startmodell6736 parametrar,seed42,sex ursprungliga övningar,round1) kördes tre
gånger genom `trainCausalKnowledgeAsync`, inklusive före/efter-träningsmetrik.
V8 Inspector använde1ms CPU-sampling.109 gav1824.9768/1932.7794/1736.2684ms.
CPU-självprov dominerades av vektoravkodningen i föreslagna koordinatskrivningar
(1479 samplingar), följt av adressarrayer203 och ägarskapskontroller197;
samplingsantal är attribution, inte exakta funktionskörtider. Det fanns42
framåtkörningar +6 bakåtkörningar per vanligt fullständigt pass, fem register-
ramar och fyra fulla modellkopieringar/admissioner före sparning. Vid större
kandidat tillkom30 framåt +6 bakåt och fem fulla admissioner.

**Ändringar.** Samma Paged-modul har nu begränsade sammanhängande32-bitarsblock.
Ingångsord fångas före callbacks, alla skrivförslag kontrolleras, berörda
sididentiteter/pose/handle kontrolleras före en atomisk commit. Misslyckade
förslag skriver inga delar. Befintliga sidbuffertar bevaras. Registret delar
upp osammanhängande sidor, använder direkta exakta IEEE-byte på little-endian
och en testad portabel reservväg. Udda halvordsgränser bevarar grannen med
färsk avläsning och skrivning utan en ändrande callback mellan dessa moment.
Inga nya modellformat, viktkopior eller användarval infördes.

Den oföränderliga ägda posen kan dessutom sammanställas till ett konservativt
bevis för alla kanoniska11/11/10-koordinatceller. Utåtrundade intervall täcker
H*F-I för den faktiskt lagrade inversen, Float64-/Float32-fel, subtraktion,
inversens skalärprodukter samt existerande brus-/marginalformel. Varje axels
undre cellkantsavstånd måste klara den övre begärda marginalkostnaden. Vid
bevisad säkerhet avkodas de NUVARANDE packade koordinatbitarna direkt med
adressens salt. Ingen tidigare avkodad data är auktoritet. Vid osäkerhet körs
hela skalära världsavläsningen. Posens muterbara källa bevakas fortfarande.
Sammanställningen ger samma avkodningsregel för cellerna, inte gratis arbete,
nya oberoende vikter eller hårdvarufri kapacitet. Bildproven använder fortfarande
de verkliga Float32-världskoordinaterna.

Gradientens befintliga framåtkörning ger nu samtidigt före-metriken. En separat
tokenförlustsumma bevarar den tidigare kontrollens exakta grupperings-/reduktions-
ordning och argmax vid lika logiter; gradientens aritmetik ändras inte. Sex
dubblerade framåtkörningar tas bort. Efter-tränings- och efter-valideringsprov
är fortfarande olika datamängder och beräknas båda, inom samma ägda kandidat
före slutlig full admission. Det tar bort en extra kopiering/viktavläsning.
Normalt pass:36 framåt +6 bakåt,fyra registerramar,tre fulla admissioner.
Kontroll/kandidat får samma uppdatering; samtliga sex områdesankare och sparack
är kvar. Renderns verkliga60Hz-provgräns, paus och livekommandon är kvar.

**Oberoende kontroll av beviset.** Separat genomläsning fann inget blockerande
fel i intervallhärledningen. Ett ägt RAM-stressprov gjorde630624 jämförelser
mot en separat bokstavlig Float32-vektoravkodare:153 certifierade och519
reservfall för poser/brus/marginaler;149431 certifierade cellfall kontrollerade
även avvikelse-, fel- och avståndsgränser direkt. Extremcentrum0/±8/subnormaler,
28 vinklar, giltigt perturbade ramar, axelsvep, brus0–.01 och marginal4–1e15
ingick. Största faktisk avvikelse/bunden avvikelse var.90868. Det är ändlig
testevidens tillsammans med genomläst härledning, inte full enumeration.
Inga filer eller råprofilloggar från stressprovet behölls.

Initiala nya blockprover jämförde skalära skrivförslag med oberoende literal
Float32-avkodare i3200 fall och exakta marginalgränser. Det ordinarie nya
bevisprovet jämför14400 fall och kontrollerar även att ändrade celler läses
färskt samt att osäkra marginalsituationer använder reservvägen. Register-
proverna omfattar oförändrad cacheauktoritet, endianreserv och udda gränser.
Tre nya genomströmningsfall jämför exakta före-/efter-metriker för flerdelade
svar, UTF-8, replay och ojämna gruppstorlekar samt räknar verkliga forward-/
batch-/bridge-/admissionsanrop. De använder ingen instabil tidskvot som krav.

**Slutmätning110.** Samma lilla oförändrade källutkast, tre anrop och samma
1ms Inspector-instrumentering gav256.3480/146.0618/138.2996ms. Medianen gick
1824.9768→146.0618ms, cirka12.5×. Det är två sekventiella källversioner på
samma maskin/fixtur, inte en samtidig kontrolleradA/B eller Main-benchmark.
Första mellansteget med block men före posbevis gav cirka.3s. Dessa tal gäller
hela Core-träningsanropet med före-metrik och efter-träningsprov, sex övningar,
6736 parametrar och samma slutvikter; separat held-out-validering tillkommer.
Råa Inspector-profiler/109-källträd behålls inte:109-baslinjens fulla råbevis är
`HISTORICAL_REPORT_ONLY`. Den aktuella fixturen kan återskapas från testerna.

En färsk full Workbench-körning med2304 primärpunkter, fyra pass och samma
kontroll-/codec-/ACK-kedja tog1752.1258ms; redovisad jobbtid1713.9784ms,
fyra riktiga försöksuppdateringar, två behållna. Det ger2.28294 försökssteg/s
räknat över hela körningen. Tidigare mellanprov gav1.695/s; det är inte ett
nytt självständigt kvalitetsfall. Detta är RAM-sparning i Node, utan Main-
rendering, GPU eller verklig disksparning. Användarens rapporterade0.1/s i
Main är därför inte en matchad före-kvot för2.28/s. Hundratals/tusentals steg/s
är ännu inte visat; inga räknare har döpts om eller multiplicerats för målet.

Mätkommandon från projektroten, med ägd/städad ArtifactBudget via fixturerna:

```powershell
@'
from tests import test_game_engine_cloud_geometric_computer as f
case=f.RelationCloudGeometricComputerTests()
print(case.run_js(r"""
const O=await import('./qml/components/engine/RelationCloudOmni.js'),{Session}=await import('node:inspector'),inspector=new Session();
inspector.connect();const post=(name,args={})=>new Promise((resolve,reject)=>inspector.post(name,args,(e,r)=>e?reject(e):resolve(r)));
const model=(await C.enableCausalLanguageAsync(C.createModel(installation(128),vocab,{hidden:5,seed:42}))).model,
samples=O.causalKnowledgeDataset(O.initSession(),{round:1}),source=plain(model),timings=[];
await post('Profiler.enable');await post('Profiler.setSamplingInterval',{interval:1000});await post('Profiler.start');
for(let run=0;run<3;run++){const began=performance.now(),trained=await C.trainCausalKnowledgeAsync(model,samples.train,{budgetMs:15000});
assert.equal(trained.status,'PASS');timings.push(performance.now()-began);assert.equal(plain(model),source);}
await post('Profiler.stop');inspector.disconnect();console.log(JSON.stringify({timingsMs:timings}));
""",timeout=60))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
@'
from tests import test_game_engine_cloud_geometric_workbench as f
case=f.RelationCloudGeometricWorkbenchTests()
print(case.run_js(r"""
const h=await ready();await h.wb.api.enableLanguage();const began=performance.now(),result=await h.wb.api.start({maxPasses:4,steps:1}),elapsed=performance.now()-began,s=h.wb.status();
assert.equal(result.status,'PASS');assert.equal(s.service.passes,4);console.log(JSON.stringify({elapsedMs:elapsed,coreMs:s.service.cpuMs,attempted:s.service.attemptedUpdates,retained:s.language.steps,attemptedPerSecond:s.service.attemptedUpdates*1000/elapsed}));
h.wb.cancel('TEST_DONE');
""",timeout=60))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

**Sammanhängande slutkontroll.**337 unika funktionella fall passerade på
203.158s utan hoppade fall. Urvalet omfattar decoder, numeriska gradienter,
alla sex områden, oförändrat32-passprov, tillväxt, register, avkodningsbevis,
renderadapter/grafer, Core/Workbench, Paged/tensor/faktorer, codec och små
verkliga RV32IM-gästprogram. Tre historiska Core-timingbenchmarks ingick inte.
Funktionstester av faktorlärande skriver även begränsade diagnostiska tider;
de är ingen ny speed-gate och deras mindre kvoter är inte110:s AI-genomströmning.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import unittest; mods=['causal_language','causal_growth','causal_state_kernel','causal_knowledge','causal_codec','causal_machine','causal_omni_growth','causal_register_integration','causal_throughput','geometric_registers','register_view','dashboard','geometric_computer','geometric_workbench','paged_geometry','paged_bulk','tensor_geometry','factorized_geometry','factor_learning','factor_learning_machine','tensor_codec','model_codec','guest']; loader=unittest.TestLoader(); flat=lambda s:[v for x in s for v in (flat(x) if isinstance(x, unittest.TestSuite) else [x])]; cases=[v for mod in mods for v in flat(loader.loadTestsFromName('tests.test_game_engine_cloud_'+mod)) if 'benchmark' not in v.id() and 'reports_timing' not in v.id()]; result=unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(cases)); raise SystemExit(not result.wasSuccessful())"
```

Ingen Main-omstart, användarcheckpoint, GPU-belastning, SDK-hämtning eller
programomkoppling utfördes. Inga profil-/modell-/skärmdumpar behölls. Ägda
RAM-/temporärfixturer städas av befintlig budgethjälp. Endast produktionskod,
små regressioner och denna befintliga rapport behålls; rapporten är under1MiB.
Live-resultatet med110 återstår efter vanlig omstart; äldre process behåller
sin laddade markör och implementation.

Slutlig källmarkör110:tre titel-/metadatafall PASS på1.878s, separat färsk
import läser110, och fem ändrade JS-moduler passerar syntaxkontroll.337
funktionella +tre metadatafall ger340 unika PASS i slutgrupperna. Filkatalogen
skrivs och verifieras efter denna sista anteckning. Ingen laddad110-observation
i Main påstås före vanlig omstart.

## Faktiska geometriska arbetsregister — patch 109

**Avsikt och verifierat glapp.** Användaren påpekade att varken de synliga
kloten eller deras relativa tillstånd ändrades under den nya träningen.
108 lagrade vikterna geometriskt, men gjorde transformerns mellanberäkningar
i vanliga Float64-arrayer och skickade inga geometriska fasbilder till vyn.
Klotrotation var alltså inte den beräkningen. Tidigare beskrivningar som
likställde dem var för långtgående. Enbart animerad rotation hade inte rättat
felet, och någon kostnadsfri beräkningskraft följer inte av många möjliga lägen.

**Ändring och avgränsning.** Samma tensors bank har nu tillfälliga geometriska
arbetsregister. Inmatning, aktiveringar, uppmärksamhet, FFN, utdata, förlust,
bakåtgradienter, områdesmedel och viktuppdatering har explicita tillståndsgränser.
Typade tal kodas exakt i koordinatceller. Nästa instruktion läser de observerade
registren och aktuella vikter; ändrade geometriska celler ska ändra nästa svar,
även om den gamla avkodade processorkopian är oförändrad. BACKWARD är fortfarande
en grov CPU-instruktion. Fysisk CPU utför aritmetik, regler, projektion och
avläsning. Detta verifierar ett geometriskt tillståndsberoende, inte hela idén
om självdriven hyperspaceberäkning eller en hastighetsvinst över vanlig numerik.

Ett ägt operationsutkast lånar bara tidigare tomma sidor utanför vikterna i
samma bank. Registren stängs före viktcommit, helmodellskontroll och sparning,
och städas vid avbrott, budget eller fel. Inga nya modellformat, kontroller,
väljare eller beständiga arbetskopior införs. Sparad modell, primärpunkter,
tidigare vikter, gästprogram, filer och material återanvänds. Cache och
registersidornas typade arrayer delar16MiB arbetsbudget per ram; övriga CPU-
operander/JS/runtime tillkommer.2M parametrar är fortsatt en övre gräns,
inte ett löfte att alla sådana konfigurationer ryms i arbetsbudgeten.

En privat CPU-cache får återanvända tidigare avkodning bara efter en exakt
kontroll av samtliga nuvarande koordinatceller och sididentiteter. Ändringar
tvingar vanlig marginalkontrollerad avläsning. Avkodade arrayer hos anroparen
är aldrig cacheauktoritet. Cachen rensas med ramen och redovisas som fysisk
RAM, inte obegränsat eller gratis virtuellt minne.

Den befintliga punktvyn visar högst256 verifierade arbetsceller med deras
verkliga världskoordinater/adresser. Ingen artificiell rotation, rörelseförstoring
eller påhittad beräkningsklocka används. Alla nio bärare behöver därför inte
rotera; en aktiv viktbanks registrering kan ligga i ett klot. Byte av sample
är inte heller en spårad partikelbana. Provet märks CPU/arbetsprov och rensas
vid paus, avbrott, adoption och avslut. Träning, validering och textgenerering
använder samma väg. Fasräknaren räknar grova tillståndsövergångar, inte
optimizersteg, RISC-instruktioner eller fysisk processorhastighet.

**Visuell begränsning.** Programfångsten via gg-eyes gav Windows-timeout.
Den uttryckliga helskärmsfångsten begärde25fps i2s men fick23 bilder,
11.4fps,1.934s täckning och93ms största gap. Ett annat program täckte GG.
Ingen109-rörelse eller60Hz i Main verifierades där. Ögonens kod ändrades inte.
Fångsten stoppades med noll aktiva fångster och noll bufferbyte. All funktionell
evidens nedan gäller små Node/RAM-fixturer och renderadaptern, inte GPU/Main.

**Verifieringsomfattning109.** Den befintliga numeriska referensen och sex
områdens balanserade uppdatering ger exakt samma vikter genom registervägen.
Ett separat orsakstest ändrar verkliga packade EMBED-celler till giltiga
nollvärden; efterföljande ATTENTION/logiter ändras medan den gamla CPU-kopian
och ursprungsvikterna är oförändrade. Cancellering och undantag i callbacks
stänger verkliga registerramar och lämnar källmodell/sidor exakt oförändrade.
Rendereradaptern använder Paged-observerade lägen utan poseanimation; separat
Workbench-prov skyddar adoption tills sparack och rensar vyn direkt vid paus.
Ett simulerat minnesbudgetfel i den större kandidaten avvisar tillväxten men
behåller en kvalificerad kontrollmodell i samma checkpoint.

Körningarna nedan passerade:58 numerik-/growth-/knowledge-/codec-/kernel-/
vy-/grafkontroller på14.100s;118 berörda gamla Core/Workbench-funktionsfall
på103.579s;56 register-/integrations-/decoder-/growth-/vy-/grafkontroller
på272.161s. Överlapp räknas inte som nya testfall.56-gruppen innehåller det
oförändrade32-passprovet, som fortfarande slutför32 pass och sänker felet i
alla sex fasta kontrollområden. Dess uttryckliga harnessgräns är nu240s i
stället för50s eftersom varje fas också projiceras/observeras geometriskt.
Antal pass och samtliga kvalitetskrav är oförändrade. Långharnessen kontrollerar
ArtifactBudget var femte sekund och dödar sitt eget barn vid fel/tidsgräns.
Detta är inte en hastighetsvinst:272s är hela56-testgruppen, inte ett tränings-
eller processorbenchmark. Ingen ny hastighet eller gratis virtuellt arbete
har visats. Tre historiska Core-timingbenchmarks ingick inte i118-gruppen.

Exakta kommandon från projektroten (installerad Node och projektets Python):

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_state_kernel tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_register_view tests.test_game_engine_cloud_dashboard -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import unittest; from tests import test_game_engine_cloud_geometric_computer as c, test_game_engine_cloud_geometric_workbench as w; load=unittest.TestLoader(); suite=unittest.TestSuite([unittest.TestSuite(c.RelationCloudGeometricComputerTests(n) for n in load.getTestCaseNames(c.RelationCloudGeometricComputerTests) if 'benchmark' not in n and 'reports_timing' not in n), load.loadTestsFromTestCase(w.RelationCloudGeometricWorkbenchTests)]); result=unittest.TextTestRunner(verbosity=1).run(suite); raise SystemExit(not result.wasSuccessful())"
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_register_view tests.test_game_engine_cloud_dashboard -q
```

Under oberoende granskning hittades ett cachekantfall: en accepterad callback
kunde ändra en redan jämförd cell under ett kooperativt avbrott i kontrollen.
Core döljer sin ägda modell från sådana callbacks, men det publika registrets
starka cachekontrakt krävde ändå rättning. Slutfixen jämför alla celler och
kopierar den privata observationen utan callbacks/kooperativa avbrott mellan
dessa moment. En cachepost får vara högst256KiB, större operander avläses
vanligt och uppdelat. Kontrollen före jämförelsen kan därför inte ändra en
redan certifierad cell. Slutprovet av cachefixen redovisas nedan separat;
de historiska gruppkörningarna ovan tillskrivs inte den fixen.
Inledande integrationsprov hade dessutom två felaktiga testantaganden om att
alla verifierade prov måste innehålla punkter. Nollregister kan vara giltigt
glesa utan fysiskt allokerade sidor; testerna kräver därför icke-tom evidens
där sådan finns och accepterar sanningsenligt tomma prov för nolltillstånd.
Inga produktionskrav lättades för att få dessa två fixturer att passera.

Slutgrinden efter cachefixen passerade45 fall på43.692s:17 registerfall,
sex verkliga Paged/Core/Workbench-integrationer, fem renderfall, tolv graf-
fall och fem särskilda sexområdes-/tillväxt-/text-/kapacitetsprov. Den inkluderar
exakt callbackreproduktion1.25→1.2500000000000002, en ändring mellan verkliga
generatorsteg och gränsen för en atomisk cachepost. Totalt218 unika funktionella
fall passerar över de redovisade körningarna; upprepningar räknas inte igen.
Ingen funktionskontroll hoppades över i dessa grupper. Tre historiska
timingbenchmarks var uttryckligen utanför gruppurvalet ovan.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_registers tests.test_game_engine_cloud_causal_register_integration tests.test_game_engine_cloud_register_view tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_causal_omni_growth.RelationCloudCausalOmniGrowthCoreTests.test_six_areas_share_one_exact_mean_gradient_and_one_geometric_update tests.test_game_engine_cloud_causal_omni_growth.RelationCloudCausalOmniGrowthWorkbenchTests.test_growth_from_existing_115_step_checkpoint_uses_all_six_and_persists tests.test_game_engine_cloud_causal_omni_growth.RelationCloudCausalOmniGrowthWorkbenchTests.test_candidate_register_capacity_rejects_growth_and_keeps_qualified_control tests.test_game_engine_cloud_causal_machine.RelationCloudCausalMachineTests.test_geometric_training_matches_kernel_and_preserves_existing_neural_words tests.test_game_engine_cloud_causal_machine.RelationCloudCausalWorkbenchTests.test_live_text_query_and_unicode_material_keep_the_same_machine_running -q
```

Enbart källkod/tester och denna befintliga rapport behålls. RAM-fixturer och
ägda temporärkataloger städas; inga råmodeller, SDK-kopior, skärmbildsarkiv
eller stdout-dumpar sparas. Rapporten är under1MiB. Ingen användarcheckpoint
eller Main-process har skrivits om eller startats om i denna uppgift.

Slutlig källmarkör är109. `tests.test_app_patch` passerade tre titel-/metadata-
fall på1.347s och en separat färsk import läste109. Fem berörda JS-moduler
syntaxkontrolleras; registermodulen kontrollerades igen efter cachefixen.
Fallkatalogen verifierar218 unika funktionella fall, plus tre metadatafall
(221 totalt). Ingen ny laddad109-markör eller rörelse har observerats i Main;
en process behåller sin startmarkör tills vanlig omstart. Filkatalogen skrivs
och verifieras efter denna sista anteckning.

## Automatisk tillväxt och sex områden i samma AI — patch 108

**Ursprunglig avsikt och konstaterad lucka.** Användaren såg115 språksteg men
oförändrat6736 parametrar, och ville att samtliga sex befintliga kunskapsområden
skulle träna samma modell.107 saknade en arkitekturändrande tillväxtfunktion;
dess steg uppdaterade endast befintliga koefficienter. De fyra tidiga
textfönstren gav inte heller sex separata kontrollprov. Detta var en faktisk
funktionslucka, inte bevis för att mer kapacitet aldrig behövdes.

**Genomförd ändring.** Samma transformer är nu den ordinarie lärmotorn när den
är inkopplad. Den gamla MLP-modellens ord bevaras för maskinens kompatibilitet,
men tränas inte i en extra växel mellan transformerpass. En batch återanvänder
de befintliga, separata övningssplitterna för språk, aritmetik, logik, geometri,
naturvetenskap och tillstånd. Alla ser samma ingångsvikter; medelgradienten vägs
lika per område och appliceras en gång. Svarets bytepositioner övervakas, hela
indatan finns kvar för uppmärksamheten. Ett faktiskt optimizersteg räknas som
ett AI-steg. Tillagt material får en bokstavlig replayövning i samma batch.
Ingen genererad text används som facit eller ny kunskap.

FFN kan växa med en enhet: i startarkitekturen tillkommer48 parametrar,
6736→6784. Gamla viktmatrisdelar flyttas exakt till den större layouten;
nya gate/up-koefficienter har signal, nya down-kolumner börjar på noll. Ett
helt nytt block kan börja som identisk residualöverföring. Initiala logiter
och tidigare vikter bevaras före träning, och de nya koefficienterna får
verkliga gradienter. Bara samma tensors adressområde utökas. Upptagna celler
utanför det tidigare området får inte skrivas över.

Efter16 behållna AI-steg eller fyra avvisade försök provas större kapacitet.
115 redan sparade steg gör att första provet efter uppdateringen kan pröva
tillväxt. Stegen1/2/4/8 återanvänds från befintlig policy; vart femte försök
prövar ett residualblock. Kandidat och kontroll får samma batch, lärhastighet
och ursprung. Kandidaten måste klara kunskapskontrollen och slå kontrollens
medelfel med minst1e-8. Kontrollmodellen kan behållas om tillväxten avvisas.
Tillväxt är därför prövbar och användbar, inte en automatisk räknarökning efter
ett visst antal steg. Avvisningar fortsätter med andra urval/lärhastigheter.

**Kvalitetsval baserat på ett verkligt prov.** En första sexområdesuppdatering
sänkte medelfelet men höjde språkfelet5.3471→5.5141. Ett krav på strikt
förbättring i varje område vid varje steg stannade därför den nya gemensamma
träningen. Den nya uttryckliga kontrollen kräver lägre träningsfel och högst
samma medelvalideringsfel, samt skyddar vart och ett av sex områden mot ett
beständigt bästa ankare. Tillåten lokal variation är max(0.05,5% av ankaret),
med1e-10 numerisk jämförelsemarginal. Det innebär små tillfälliga försämringar,
inte att alla sex måste bli bättre vid varje enskilt steg. Ankaret är minsta
tidigare verifierade värde och sparas i `language.knowledgeAnchors`, så varken
upprepade steg eller omstart kan nollställa gränsen och ackumulera försämring.
Fältet är valfritt för gamla checkpoints. JS, Python och worker-jämförelsen
verifierar dess sex domännycklar och ändliga, begränsade tal oberoende.

Kontrollprovet är två fasta, separata övningar per område. Förlust och
teacher-forced bytekorrekthet gäller svaren; inget påstående om allmän
vetenskaplig kunskap, Qwen-likvärdig kvalitet eller universell resonemangsförmåga
följer av dessa små prov. Tidigare testdata används inte som träning. En
beständig transformer, viktpool, checkpoint och START/PAUS används fortfarande.
Gränssnittet visar nu den aktiva modellens parameter-/AI-stegräknare samt
kandidat, kontroll och verkligt behållen tillväxt. Det finns ingen ny väljare.

**Mätomfattning och faktisk evidens.** I en liten RAM-fixtur sattes stegräknaren
till115 för att testa rätt automatisk schemaläggning, inte för att påstå115
historiska träningssteg eller att använda användarens modell. Den behöll
6736→6784 och115→116; kontrollförlust5.616782658, kandidat5.616151725.
Exakt återladdning/nästa delade steg, orelaterade vikter, gamla primärord,
sparack före adoption, paus under sparning och fulla/upptagna områden testas.
Gradienter verifieras mot oberoende numeriska differenser, inklusive maskerade
svar och områdesbalanserat gemensamt medel.

Ett separat verkligt32-provsförlopp i samma lilla startmodell behöll22
gemensamma uppdateringar. Det tog2535ms i Node/RAM inklusive provets RAM-
checkpoint; detta är ingen Main-/GPU-/diskbenchmark. Modellen hade fortfarande
6736 parametrar efter det förloppet: ett tillväxtförsök hade gjorts, men ingen
större kandidat hade ännu vunnit där. Medelförlust5.793874861→4.960071107:

| Kontrollområde | Före | Efter |
|---|---:|---:|
| Språk | 5.347121 | 5.287583 |
| Aritmetik | 5.989581 | 5.557372 |
| Logik | 5.715486 | 4.100017 |
| Geometri | 5.301644 | 5.299209 |
| Naturvetenskap | 6.035941 | 4.128601 |
| Tillstånd | 6.373476 | 5.387646 |

**Återskapa108-funktionen.** Installerad Node, projektets Python och ägda
TemporaryDirectory/ArtifactBudget-fixturer; bara små modeller materialiseras:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_omni_growth -q
```

Inga modell-/korpuskopior, SDK:er, stdout-dumpar eller bilder behålls. Endast
berörd kod, små tester och denna kanoniska rapport sparas. Ägd scratch städas
även vid fel; sammanlagt återvunnet diskutrymme mättes inte. Agenten har inte
skrivit i användarens checkpoint, startat om Main eller observerat en laddad108.
Körgränsen2M och checkpointgränsen64MiB är oförändrade;144M fullstor exekvering,
större träningsdata och verklig Main-prestanda återstår fortfarande.

**Slutverifiering108.** Den sammanhängande berörda körningen omfattade360
funktionella fall på158.548s.359 PASS; ett äldre test byggde en `new Function`
av all källtext mellan den gamla kontrollfunktionen och workbench-exporten.
Den nya exporterade kontrollfunktionen hamnade därför felaktigt inuti testets
funktionssträng. Testfixturen begränsades till den avsedda funktionskroppen;
inga produktkrav eller kvalitetsgränser sänktes. Det gamla fallet och alla tio
nya integrations-/livscykelfall passerade därefter tillsammans:11 PASS7.337s.
Totalt360 unika funktionella PASS över slutkörningarna, inga SKIP eller öppna
fel. Den stora körningen gjordes med:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_growth tests.test_game_engine_cloud_causal_knowledge tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_causal_omni_growth tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_validation tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_tensor_geometry tests.test_game_engine_cloud_factorized_geometry tests.test_game_engine_cloud_tensor_codec tests.test_game_engine_cloud_tensor_machine tests.test_game_engine_cloud_paged_geometry tests.test_game_engine_cloud_factor_learning tests.test_game_engine_cloud_factor_learning_machine tests.test_game_engine_cloud_replay tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_model_codec -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests.test_retention_anchors_reject_cumulative_drift_and_survive_pause_and_new_training_material tests.test_game_engine_cloud_causal_omni_growth -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_app_patch -q
```

Patch-/Qt-titelgruppen gav3 PASS1.220s och separat färsk import visar108:
363 unika kontroller totalt. Upprepade delprov och sonder räknas inte som nya
fall. Sju berörda JS-moduler passerar syntaxkontroll. Äldre inbäddade
benchmarkresultat är inte ny hastighetsvinst från108. Filkatalogen skrivs och
verifieras efter denna sista notering; Main behåller sin laddade markör.

## Egen språkmodell i samma geometriska maskin — patch 107

**Ursprunglig avsikt.** Användaren vill ha AI liknande Qwen i det reserverade
144-miljoners viktutrymmet, helst en egen modell. Återanvänd samma nio klot,
minne och checkpoint. Ingen separat Qwen-runtime eller ny modellväljare.

**Verifierade fynd.** Den befintliga aktiva läraren är ett litet MLP med högst
128 inre neuroner,64 symboler och16 symbolers kontext.144 miljoner reserverade
adresser var inte144 miljoner tränade språkparametrar. NumPy finns lokalt;
Torch/Transformers/Tokenizers/Safetensors saknas. Ingen av dem installerades.
Aktuella primärkällor lästes som arkitektur-/storleksreferenser:
[Qwen3-0.6B:s konfiguration](https://huggingface.co/Qwen/Qwen3-0.6B/blob/main/config.json)
och [SmolLM2-135M](https://huggingface.co/HuggingFaceTB/SmolLM2-135M).
Deras vikter, träningsdata eller kod laddades inte ned och ingen påstådd
likvärdighet i språkförmåga följer av att vår parameterbudget är liknande.

**Beslut och ändring.** Egen kausal byte-transformer med uppmärksamhet, RoPE,
RMSNorm, SwiGLU, delad in-/utembedding och full analytisk bakåtpassage.
Modulens tillfälliga numeriska arrayer är en beräkning på geometriskt lagrade
vikter, inte extra bestående viktminne. Vikterna ligger i samma packade
`tensor.memory`; språkbeskrivningen följer samma modell, atomiska sparning och
återladdning. Ingen tidigare kunskap skrivs över vid start. Faktorbankens
vänstra lediga del skyddar hela det befintliga MLP-nätets framtida område.

START i ordinarie gränssnitt initierar den lilla språkdekodern. Befintligt
material används; efter första och sedan vart fjärde MLP-pass kan en
språkuppdatering prövas. Både träning och fyra fasta valideringsfönster måste
godkänna den före sparning. Ett sämre språkprov får inte köpa successiva
valideringsförsämringar. Nya fönster prövas även när kandidaten avvisas.
Textprovet genererar fortsättning i samma körande maskin. Unicode-material
behålls i samma övningsminne; den gamla64-symbolsläraren får bara material som
den kan representera. Kommandon, paus och positiv driftbudget använder samma
livscykel och kontrollerade sparack som tidigare. Ingen GPU-vinst påstås.

**Faktiskt kunnande och kvarstående gräns.** Standardnätet har6736 oberoende
parametrar,16 breda aktiveringar,ett block och32 byte kontext. I ett separat
litet2728-parametrars prov lärdes en enda sekvens:220 kvantiserade SGD-steg
gav förlust5.460390226→0.003048425 och genererade `hej` följt av EOS. Det är
en kontrollerad memorisering av en träningssekvens, inte ett kunskapsprov.
Numeriska differenser kontrollerar alla parameterdelars analytiska gradienter.
Proven med geometrin verifierar exakt samma SGD som kärnan, gammal kunskap,
återladdning/nästa steg, orelaterade vikter, Unicode, livefråga, paus och budget.

Profilen1024/12block/16huvuden/FFN2496 motsvarar142633984 parametrar, inom
144000000 adresser. Bara layoutens aritmetik verifierades. Den profilen körs
inte: aktiv numerisk gräns är2000000 parametrar. Dess285267968 signed16-byte
ryms inte i nuvarande64MiB-checkpoint; strömmande exekvering/sparning och
mycket mer träningsdata återstår. Modellen är inte en färdigtränad144M-LLM.

**Återskapa den nya funktionen.** Från projektroten, installerad Node och
projektets befintliga Python-miljö:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_machine -q
```

Källversionen är den sammanhängande107-uppdateringen. Testfixturer ligger i
ägd TemporaryDirectory/ArtifactBudget och städas även vid fel. Inga modellvikter,
korpuskopior, SDK:er, stdout-dumpar eller användarcheckpoints sparades av agenten.
Endast kod, små tester och denna kanoniska rapport behålls; summerat återvunnet
diskutrymme mättes inte. Main startades inte om och dess laddade markör eller
fysiska responsivitet har inte verifierats av dessa Node/RAM-prov.

**Slutlig verifiering107.** Sammanhängande körning gav274 unika funktionella
PASS på176.957s:7 nya kärnfall,7 nya codec/native-fall och8 nya maskin-/livefall
ingår, tillsammans med berörda befintliga grupper. Inga SKIP eller kvarstående
fel. Körkommandot var:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_cloud_causal_codec tests.test_game_engine_cloud_causal_machine tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_validation tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_tensor_geometry tests.test_game_engine_cloud_factorized_geometry tests.test_game_engine_cloud_tensor_codec tests.test_game_engine_cloud_tensor_machine tests.test_game_engine_cloud_paged_geometry tests.test_game_engine_cloud_factor_learning tests.test_game_engine_cloud_factor_learning_machine tests.test_game_engine_cloud_replay tests.test_game_engine_cloud_omni -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_app_patch -q
```

Tre patch-/Qt-titelfall PASS på1.053s efter patchhöjningen; separat färsk
import visar107. Totalt277 unika kontroller, inte274+alla tidigare omkörningar.
Samtliga sju ändrade JS-moduler passerar `node --check`. En extra RAM-prob
med samma ordinarie START och ett pass behöll faktiskt ett språksteg:6736
parametrar, träningsförlust efter5.702143290, separat medelvalidering5.761225775.
Proben är ett adoptions-/livscykelbevis, ingen bred kvalitetspoäng eller ett
extra testfall i totalsumman. Tidigare testfixturfel (normaliserad gemen text
och transportens avsiktligt utelämnade statistik) rättades utan att sänka
produktionens kvalitetskrav. Ingen historisk prestandamätning i gamla tester
räknas som ny hastighetsvinst från språkdekodern. Filkatalogen uppdateras efter
denna sista notering; Main behåller sin tidigare laddade markör till omstart.

## Bildgranskning och verkligt lärande i faktorernas geometri — patch 106

**Ursprunglig avsikt.** Användaren bad att granska15 skärmbilder i
Pictures/Screenshots, Skärmbild2026-12-06, tider202028,202034,202038,202042,
202047,202052,202055,202058,202101,202105,202114,202124,202127,202130,202133.
Alla15 öppnades visuellt från originalfilerna; inga kopior skapades. Fortsätt
sedan arbetet med samma modell, gärna med användbar logik från underlaget.

**Fynd från bilderna.** De visar Node7709/@EasternDaylights torus-/spinoridéer,
KoideTorusCentralHypothesis.lean och påståenden om partikelmassor, Lean och
statistisk signifikans. Exakta titel-/filnamnssökningar hittade ingen säker
publik primärkälla till den visade nya koden/artikeln. X/GitHub-försök var
otillgängliga; ingen Lean-kod kompilerades, fysik eller5,57sigma verifierades.
Bild202101 skiljer själv intern matematisk konsistens från fysisk sanning.

En konkret återanvändbar idé är delad fasbas och normalisering. För
psi_k=(1+sqrt(2)cos(theta+2*pi*k/3))/sqrt(6) ger trefassymmetrin
sum(cos)=0 och sum(cos squared)=3/2. Därmed sum(psi squared)=1 och den
signerade kvoten sum(psi squared)/(sum psi) squared=2/3 för varje theta.
Den kvoten är en inbyggd identitet, inte ensam ett empiriskt bevis. Vår
befintliga kvantiserade sin/cos-kodning återanvänds; inget2/9-fysikvärde,
ny torusmotor eller ytterligare fasencoder hårdkodas. Bildernas krav på
oberoende kontroll efter många försök stöder fortsatt hållna kvalitetsprov.

**Beslut och faktisk ändring.** Huvudlärarens W1, W2 och bias migreras exakt
till den befintliga faktormatrisens koordinater. Samma MLP och SGD används.
L[token,hidden] bär W2, R[feature,hidden] bär W1, R:s sista två rader bär bias.
Den linjära genererade matrisen L*R^T är en annan definierad avläsning av
samma faktorer än den icke-linjära MLP:n. Befintliga icke-nollvikter bevaras;
två nollfaktorer introduceras inte som ett nytt stillastående lärsystem.
Gamla primära viktplatser nollas, så ingen dubbel viktauktoritet behålls.
Bindningens layout, inaktiva framtida neuronplatser och primära nollor
kontrolleras också oberoende i native-checkpointen.

Aktiva faktorsidor ändras nu av riktiga SGD-steg, medan omappade matrisvärden
skyddas. Raw primärgeometri och logiska faktoroperander hålls åtskilda under
projektion. Avbrott återställer både primär- och faktortillstånd. Kontextbyte,
neurontillväxt, Doom och nästa SGD efter checkpoint behåller exakt modell.
En tom reserverad faktormatris kopplas in vid START; icke-tom generell data
kräver den explicita inkopplingen som verifierar att neuronregionen är ledig.
Samma live-kommandoplats och save-ACK används utan ny flik eller maskin.
Ett inkommande kommando under inkopplingen får inte stoppa huvudloopen.

**Mätt avläsning, tydlig begränsning.** Ny skalär packed-observatör undviker
positions-/världs-/felvektorer per punkt men behåller exakt additionsordning,
Float32-avrundning, invers, osäkerhet och marginal. Skrivverifiering behåller
den äldre oberoende vektoravkodaren.3200 celler x4 marginalgränser samt
roterad/förflyttad pose och brus matchar dess värden, godkännande och fel.
Ett varmt matchat20H/context16-par,1SGD+64holdouts före/efter, gav
512,06->165,45ms (3,09x) på samma bundna modell. Slutsvitens motsvarande
inbyggda par gav484,16->151,32ms (3,20x), identiska koordinater/kvalitetsmått.
Detta är få CPU-par, inte generell hastighets- eller Main/GPU-verifiering.
En separat obunden/bunden jämförelse gav97,41->190,93ms; slutsviten
121,24->190,69ms. Bindningen är ännu långsammare än det lilla gamla nätet.
Faktorkoordinater24 576->28 672B tillkommer medan primärreserven består;
ingen total fysisk minskning för den lilla modellen hävdas.

**Merlins tillagda länkar och fortsatt avsikt.** Användaren pekade på
[inlägg1](https://x.com/merlin_numa/status/2129629209182302670) och
[inlägg2](https://x.com/merlin_numa/status/2129655089979953437), och förtydligade
att Merlin kör Aquarius samt att vi får lösa motsvarande funktion på vårt sätt.
Båda texterna hämtades samstämmigt via X syndication och FxTwitter:
2026-12-06 kl17:29:04 respektive19:11:55UTC. Författaren beskriver fyra
Qwen3-0.6B-agenter i Doom och därefter mycket lång återspolning utan sparad
videohistorik. Det är författarens demonstrationspåstående, inte vårt prov.
Videometadata anger61,2s; videon analyserades inte som en tidsserie och ett
thumbnail-hämtningsförsök misslyckades. Ingen slutsats om FPS eller0B tas
från den metadata som kunde läsas.

Aquarius main ligger fortfarande på samma granskade källversionbc56ff97,
daterad2026-12-06 kl10:03:59UTC; hela rekursiva trädet var inte trunkerat
(514 filer). Ingen ny reproducerbar agent-/Doom-demo identifierades i den
avgränsade granskningen. Den publika
[memory.ts](https://github.com/aquariuslab/aquarius/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/engine/runtime/src/memory.ts#L546)
sparar tidigare ord i sitt reversible-log-läge och återställer dem vid undo.
Det identifierar en konkret publik väg, inte vilket läge Merlins video kör.
Samma Aquarius-motor antas i jämförelsen; exakt demoversion, indata och
agentkoppling är fortfarande okända. Inga externa modeller eller motorer
installerades, inga kommersiella API:er startades och ingen sidomaskin byggdes.

**Egen konkret återspelningslösning, första kärnan.**
RelationCloudReplay.js återanvänder den residenta geometriska RV32I-processorn.
Ett ägt ankare och nuvarande tillstånd ersätter per-steg-/bildrutehistorik.
Framåtsökning fortsätter från nuvarande position, bakåtsökning räknar om från
ankaret i128-instruktionsblock. Återpublicering sker först när exakt begärt
instruktionsantal nåtts. Budget, avbrott, callbackfel, halt eller trap får inte
ersätta det tidigare publicerade tillståndet. Kö- och release-fall får ingen
sen publicering. Det bundna neuronnätets faktorer följer med oförändrade.

Sju nya prov kontrollerar bland annat1000->513->128->999->samma->0->301 mot
direkt körning. Alla koordinater, register, RAM och räknare är identiska även
över blockgränser. Högst två publicerade snapshots behålls och deras unika
typed-arraybytes ökar inte efter1000 loopinstruktioner; historiska snapshots0.
Detta är inte0B totalt: ankare, nuvarande tillstånd, temporär omräkning och
runtime kostar minne. Omräkning kostar tid. Scope är deterministisk resident
RV32I, inte Doom med väggklocka, externa indata, nätverk, modellens tidigare
träningsbeslut eller fyra Qwen-agenter. Ingen rewind-knapp/Main-integration
påstås för denna första kärna. Vidare spelreplay kräver ett definierat och
bevarat eller återskapningsbart indata-/klock-/agentförlopp.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_factor_learning tests.test_game_engine_cloud_factor_learning_machine tests.test_game_engine_cloud_tensor_geometry tests.test_game_engine_cloud_tensor_codec tests.test_game_engine_cloud_replay -q
```

Före replaytillägget passerade hela de berörda core-, worker-, Workbench-,
tensor- och sidminnesmodulerna:227unika funktionella PASS på132,912s. Ingen
källa ändrades av den provkörningen. Följande lilla Workbench-justering
bevarar även tidigare inlärningsurval vid exakt viktmigrering; samtliga10
berörda maskin-/Workbenchprov passerade efter den ändringen. Replaytillägget
har separat7PASS. Slutlig leveransräknare och metadata verifieras sist.
Alla nya harness återanvänder ArtifactBudget/ägd scratch och städar vid fel.
Inga råmodeller, källkopior, filmer eller stdout-loggar behålls; endast kod,
tester och denna korta kanoniska rapport. Annan användardata rördes inte.

**Slutleverans106.**234unika funktionella fall är godkända: ovanstående
227-grupp,7replayfall samt riktad återkörning av10påverkade maskinfall efter
bevarat inlärningsurval. Sista samlade riktade41-fallskörningen(replay,
faktor-maskin,tensor-codec,tensor-geometri) PASS på11,275s; återkörda fall
adderas inte till unika antalet. Därefter3metadata-/titeltester PASS på0,749s
och färsk separat import läser106: totalt237unika PASS. Ingen SKIP i dessa
körningar. Hela reproduktionsgruppen är följande Python unittest-moduler:
test_game_engine_cloud_geometric_computer,validation,geometric_workbench,
tensor_geometry,factorized_geometry,tensor_codec,tensor_machine,paged_geometry,
factor_learning,factor_learning_machine,replay(samtliga medtests.-prefix och
fulltest_game_engine_cloud_-prefix). Metadata körs medtests.test_app_patch.
Ingen Main-omstart, live-FPS-mätning eller användarcheckpoint ändrades.

## Ett klot, packat matrisminne och faktoriserade miljardmatriser — patch 105

**Ursprunglig avsikt.** Användaren vill fortsätta i samma nio klots modell,
dedikera ett klots adresser till vikter, kunna växa till minst12000 squared och
minska faktisk fysisk lagring genom geometriska relationer. Efter jämförelsen
med stora modellers enskilda matriser valde användaren att börja med en
genererad65536x65536-matris vars rang128-faktorer fullt lagrade tar33,6MB.

**Vad vi upptäckte och skiljer åt.** Dagens huvudlärare har H<=128 och endast
inputW[H,2C]/outputW[V,H], ingen HxH-matris. Stor reservadressrymd ökar inte dess
kunskap. För144M oberoende16-bitarsvärden behövs288000000B payload före eventuell
databeroende komprimering. Det tidigare768MB-estimatet gällde primärgeometrins
36-bitarskodning. Äldre sidkodning krävde864MB Float32XYZ. Ny exakt packning
av kanoniska saltade11/11/10 cellkoordinater ger288002048B med sidavrundning.
Detta är inte komprimering av godtyckliga ursprungliga Float32-subcellvärden.

**Beslutad och implementerad struktur.** Befintliga PagedGeometry återanvänds.
Nytt bakåtkompatibelt single-cloud-minne har ett fast klot, packade Uint32-celler
och gles4096B-tilldelning. Färsk Float32-världsprojektion, invers, osäkerhet och
marginal verifierar varje åtkomst; ingen separat avkodad viktcache behålls.
Gamla gäst-/filsidor,16MiB RAM, arkivgrindar och modellformat förblir giltiga.
En optional tensor hör till samma modell/checkpoint och följer med genom
kloning, kontextbyte, fortsatt SGD, tillväxt och Doom-öppning/stängning.
Publika tiles äger sina kopior; privata handtag använder atomisk sidstaging.
Alias/SAB/offset i originalpose, återinträde i skrivcallback, ändrat ägarskap,
pose, shape eller padding får inte smygas igenom kloning eller publicering.

**Faktoriserad variant.** W=L*R^T ligger i samma enda geometriska minne:
L[row,k] först, sedan R[column,k].65536 squared/rank128 ger4294967296
genererade positioner,16777216 oberoende16-bitarsfaktorer och33554432B
(32MiB) fullt lagrad faktor-geometri. Rangbegränsningen är en verklig
funktionsbegränsning: ingen godtycklig tät4,29B-matris komprimeras förlustfritt
till dessa faktorer. Faktorernas genererade koefficienter är rationella
fixed-point-värden med skala1024 squared, inte oberoende FP16-vikter.

Avläsning och matvec materialiserar aldrig W. R^T*x summeras exakt som
Float64-heltal inom deklarerad gräns; L*inner använder BigInt när täljaren kan
överstiga2^53. exactNumerators bevarar svaret med skala1024 cubed; output är
uttryckligen en rundad Float64-konvertering av dessa täljare. Endast faktiskt
allokerade faktorsidor besöks. Positiv tidsbudget ger inga partiella svar;
budget0 fortsätter avbrytbart. Inga genererade miljarder räknas som utförda
operationer, tränade parametrar eller hårdvaruhastighet.

Kommandot reserveGeometricMatrix() använder den befintliga live-kommandoplatsen
och nästa arbetsgräns, samma save-ACK och START/PAUS. Ingen ny flik, separat
modell eller startsekvens tillkommer. Standard är65536 squared/rank128;
upp till1048576 per logisk sida/rank512 prövas under512MiB faktoradressbudget.
Reservering initierar nollvärden, allokerar inga värdesidor och tränar inga
faktorer. Huvudlärarens SGD har ännu inte ersatts med faktorträning. Sådan
träning behöver dessutom en genomtänkt icke-noll-initiering: två nollfaktorer
ger nollgradienter. Denna matrisgrund får inte beskrivas som en tränad stor LLM.

**Återbruk från deras källor.** Ny läsning av
[Softspace avsnitt4](https://datatracker.ietf.org/doc/html/draft-lmtlssss-softspace-00#section-4)
skiljer uttryckligen algebraisk reduktion från fysisk lagring och dissipation.
[A26 i MycelialResonance](https://github.com/aquariuslab/aquarius/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/paper/lean/Aquarius/MycelialResonance.lean#L293)
är ett konkret exempel på exakt reduktion under begränsade beroenden. Vår
linjära identitet W*x=L*(R^T*x) verifieras separat med oberoende BigInt-orakel;
deras minerbevis används inte som bevis för vår inlärning eller generell
komprimering. Inga externa källträd/binärer installerades eller behölls.

**Verifierad omfattning.** Ny tät adressrymd144M med tre höga skrivningar
använde3sidor=12288B, och faktorvarianten65536 squared/rank128 använder
också glesa höga provadresser. Oberoende tät BigInt-referens, täljare över
Float64-precision, rotation, ägda async-kopior, avbrott, ogiltig padding,
JS/native exakt checkpoint och scalar/vector-avläsning kontrolleras. Riktig
resident Node-worker bevarar matrisen och avvisar förfalskade ändringar.
Workbench-provet reserverar/sparar/återläser under samma körande maskin.
Fulla33,6MB faktorer eller en tät288MB-matris har inte materialiserats,
prestandamätts eller tränats; inget GPU-prov eller Main-observation ingick.

**Kvarvarande gränser.** Checkpoint64MiB och arkiv256MiB består. Fulla
65536/rank128-faktorer ryms beräkningsmässigt i filbudgeten, men en fylld
144M oberoende matris gör det inte. Arbetstrådens16MiB-kö räcker inte för
fulla32MiB faktorer; en verkligt resident överförings-/GPU-väg återstår.
Större modeller kräver streaming, verifierad faktorträning, bättre data och
oberoende generaliserings-/retentionsprov. Ingen kapacitets-, hastighets- eller
kvalitetsseger över Llama/Kimi/DeepSeek/Aquarius hävdas.

Återskapa aktuella matris-/wire-/maskinprov utan användarmodeller:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_tensor_geometry tests.test_game_engine_cloud_factorized_geometry tests.test_game_engine_cloud_tensor_codec tests.test_game_engine_cloud_tensor_machine tests.test_game_engine_cloud_paged_geometry -q
```

Slutlig sammanhängande funktionell körning på färdiga källor:153PASS,
0SKIP,79,554s. Samma kommando ovan utökades med hela
tests.test_game_engine_cloud_geometric_computer och
tests.test_game_engine_cloud_validation samt fem metoder i
tests.test_game_engine_cloud_geometric_workbench.RelationCloudGeometricWorkbenchTests:
test_worker_results_use_the_same_gate_and_preserve_exact_models_replay_and_checkpoint,
test_worker_pause_cancel_and_prework_fallback_keep_the_retained_checkpoint,
test_worker_growth_uses_the_same_matched_comparison_and_never_bypasses_the_gate,
test_prediction_consumes_live_coordinates_and_persists_only_geometric_registers,
test_prepare_publishes_only_coordinates_without_writing_or_loading_legacy_slot.
Detta räknar varje test en gång; tidigare körningar och inbyggda historiska
benchmarkpar adderas inte. Under integrationen hittades en verklig skillnad
i budgetkontraktet (0 avvisades i faktorkärnan); den rättades och slutprovet
omfattar både0, avbrott och utgången positiv budget. Granskningsfunna
callback-/posefel rättades med regressioner innan slutprovet.
Efter patchsteget:3metadata-/titeltester PASS på0,780s och en färsk separat
import läser105; totalt156unika PASS i den sammanhängande slutleveransen.
Ytterligare26äldre codec/native-regressioner passerade under utvecklingen men
adderas inte till denna slutkörnings räknare. Ingen Main-omstart observerades.

Alla nya testharness använder ägd ArtifactBudget-scratch med slutkontroll och
städning.0B råmodeller, stdout-dumpar eller testkällträd behålls. Ingen data från
andra uppgifter raderades; återvunnet scratchutrymme summerades inte över alla
körningar. Denna kanoniska sammanfattning är kvarvarande granskningsunderlag;
de små proverna kan köras igen från källan. Inga användarmodeller skrevs eller
Main startades om av agenten. Titelns laddade markör får endast ändras vid
vanlig omstart; diskpatch105 är ingen observation av den redan körande appen.

## Verklig passtid och ny sjulänksgranskning — patch 104, 2026-12-06

**Ursprunglig avsikt.** När graferna fungerade ville användaren få ned verklig
jobbtid från cirka1.5–5s till millisekunder, genom att använda samma geometriska
maskin bättre. Under arbetet tillkom att följa samtliga länkar i
[inlägget](https://x.com/lmtlssss/status/2129626549255380992) och leta efter
missade användbara kodmekanismer. Samma nio klot, behållna huvudmodell,
fullständiga hållutprov, kvalitetsgrind, spar-ACK och paus gäller. Jobb döps
inte om och arbetsmängden sänks inte för en snyggare tidsmätare.

**Kartläggning och första profil.**103 hade redan resident state, två befintliga
arbetstrådar, förberedd adressmetadata och oberoende slutkontroller. En enda
native läsning frystes i RAM:96 neuroner/context16,5184 punkter,14 filsidor,
64 tränings- och64 valideringsexempel. Tre identiska64-SGD-kärnpass med
sekventiell före/eftervalidering gav981/824/688ms under CPU-sampling/JIT.
Koordinatläsning tog504/439/358ms, skrivning/verifiering228/200/170ms och
neural fasräkning65/51/44ms. Samplingens största selftime var readSnapshot
865ms följt av projectPrepared389ms, readPrepared232ms och
observePreparedPoints170ms. validationMs överlappar fasernas tider och får
inte adderas igen. Detta var ett headless-kärnprov, inte Main eller disksave.

Det första resursbegränsade läsförsöket nådde MemoryError innan något pass
kördes. Provet kördes sedan med endast den egna processens BLAS/OMP-trådar
begränsade till1 och klarade oförändrad512MiB-gräns; exakt allokeringsorsak
fastställdes inte. Ingen användarmodell skrevs eller RAM-budget höjdes.

**Ändring i samma motor.** Befintliga volymskop kompilerar nu punkt-offsets,
klot-ID, ordmasker och direkta Uint16-ordplatser. De ersätter upprepad hashning
och Map-uppslagning. Absolut invers och centrummaxima räknas färskt per ägd
operation; bara rena adresser behålls över pass. Alla tillkommande typed
buffertar ingår i ownedExecutionArrayBytes. Float32-världsavrundning,
ackumuleringsordning, läsmarginaler, skrivtäckning, jämförelse av oförändrade
ord och oberoende kontroll av samtliga36 bitar i ändrade punkter består.
SGD läser samma gamla utvikt en gång per element och skriver dess kvantiserade
uppdatering efter samma gradientbidrag. Signed16-kvantisering använder exakt
bitmask i stället för två modulooperationer. Ingen avkodad viktcache införs.

En privat norm för tre ändliga tal följer den skalade, kompenserade
FastMathHypot-ordningen i [Node24.20/V8](https://github.com/nodejs/node/blob/v24.20.0/deps/v8/src/builtins/math.tq)
och det separat lästa Chromium140-pinnade V8-repot. Chromium140.0.7339.225
DEPS binder V8 b7ed978e41b4bac7802b206404d0e2f3d09f31ac. En liten avgränsad
offrecord Qt-profil, utan sida eller renderprov, verifierade Qt6.11.2 med
Chrome/140.0.0.0-UA medan qWebEngineChromiumVersion gav den fulla pinnade
versionen. Hjälpen gav GLES-contextfel trots disable-gpu-flaggor men avslutades
normalt; det är ingen GPU-stabilitets- eller prestandaacceptans. Den exakta
Node-V8-versionen, fulla Chromium-versionen eller denna exakta Qt/reducerade
UA-kombination väljer snabbvägen; andra versioner använder Math.hypot.
100000 ändliga tripplar inklusive noll, subnormaler, grid/Float32, exponenter
och extrema värden gav noll Object.is-skillnader. Den isolerade aritmetiken
gav11.107->3.561ms för280000 anrop, men den kvoten är inte helmotorns vinst.

**Matchad slutmätning.** Efterföljande native läsningar hade97 neuroner efter
användarens fortsatta körning. Det är inte agentens adoption av en kandidat.
Slutprovet fryste denna källa en gång och körde fem alternerande varma par
mot de RAM-frysta103-källorna. Samma64 SGD,64 före/efter-exempel och641
geometriska övergångar i varje gren; sekventiell scoring och samma scheduling.

| Par | Före ms | Efter ms | Före/efter |
| --- | ---: | ---: | ---: |
| 1 |954.925|743.243|1.285x|
| 2 |857.489|706.088|1.214x|
| 3 |860.166|659.615|1.304x|
| 4 |818.566|602.581|1.358x|
| 5 |930.995|674.077|1.381x|

Medianer860.166->674.078ms,21.6% kortare tid; median av parade kvoter1.304x.
Alla modeller, koordinater, metriker, historik, RNG/räknare och exakt codec-
återladdning var lika. Checkpointprovet var298902B. Ägda kvarhållna arrayer
ökade618536->1218277B,599741B (~0.57MiB) adressmetadata. Detta är inte extra
lagrad kunskap. En tidigare mellanvariant på96-neuronskällan gav807->720ms;
dess1.18x-parkvot råkade först beskrivas som18% kortare tid i chatten och
rättades. Olika källor/JIT-belastning mellan serierna får inte tillskrivas
enskilda ytterligare optimeringar.

**Riktiga workers och native kontroll.** Separat aktuell transportkörning
använde samma97/context16/5184/14-sidor, den riktiga compute-workern, befintlig
parallell score-worker, parent preparation/full admission, resident decisions
och krediterade riktiga geometriobservationer. Fyra identiska jobb gav826.112ms
kallt och449.013/392.542/418.590ms varmt; median418.590ms för de tre varma.
De gav30/25/23/25 geometriobservationer och exakt samma slutmodell/historik
som sekventiell referens. Hela väntan på rendering eller native disksparning
ingick inte. Ingen gammal matchad transportserie finns, så detta är inte en
bevisad3–12x förbättring över användarens skärmsiffror.

En separat64-uppdateringskandidat packades i RAM och verifierades oberoende av
Python validate_model_file: geometric,97/context16,17152 steg,297260 modelBytes,
298984B fil inklusive befintligt övningsmaterial. Noll modellskrivåtgärder.

**Ny extern granskning.** X-webbsidan kunde inte öppnas av webverktyget;
tweetens sju expanderade länkar verifierades via både X:s publika syndication-
JSON och den fulla FxTwitter-texten. Därmed behövdes inga gissningar om målen.

| Länk | Faktisk omfattning |
| --- | --- |
| [Aquarius webb](https://aquariuslab.org/) | Första800001B av stor hemsida, alltså partiellt; hela research.json22024B, äldre register än kodrepot |
| [Minefield webb](https://minefield.cloud/) | Hela13079B-landningssidan, dess repolänkar identifierade |
| [Aquarius kod](https://github.com/aquariuslab/aquarius/commit/bc56ff973c1120af27e7dec31812d28b4ac985a3) | Komplett609-posters träd, utvalda relevanta kärnfiler; inte varje fil exekverad/granskad |
| [Minefield kod](https://github.com/colony-technology/minefield/commit/43e919a370ea7d31c33c6ca7a245f1606e71b042) | Komplett91-posters träd och utvald kod; senaste diff bara gitignore |
| [Particleaccelerator kod](https://github.com/colony-technology/particleaccelerator/commit/60766a0a3a07a20076cadbb9b672a3a4fa168485) | Komplett65-posters träd och relevanta kärn-/räknar-/kvittofiler |
| [Ordinals/BIP](https://ordinals.com/inscription/15baad0290675fc49527480fe0623ea6130197db014feff40bc33cb3a90d623bi0) |403 på både sida och direkt content; alternativ domän gav DNS-fel. Tidigare BIP-underlag i denna rapport ersätter inte en ny läsning |
| [Softspace](https://datatracker.ietf.org/doc/html/draft-lmtlssss-softspace-00) | Hela utkastet inklusive implementation/mätregimer, vidareföljt [TAA-utkast](https://datatracker.ietf.org/doc/html/draft-lmtlssss-exact-state-contraction-01) |

Det nya konkreta spåret är MCT21:s exakta faktoriserade sökning:
[Metal-kärnan](https://github.com/colony-technology/particleaccelerator/blob/60766a0a3a07a20076cadbb9b672a3a4fa168485/src/pa_unified_cavity.mm#L1698)
bygger sju deltabeller och suffixminima och utesluter bara grenar vars exakta
undre gräns överstiger tröskeln. [A26](https://github.com/aquariuslab/aquarius/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/paper/lean/Aquarius/MycelialResonance.lean#L293)
gäller en additiv oberoende sjugrenarskostnad. Räknaren nära2778 i Metal-filen
multiplicerar celler med18^6×12×32:532.31PH/s är täckt kandidatdomän per tid,
inte lika många separata SHA-256d/SGD-instruktioner. Kvittot identifierar en
annan predicate. Detta var källgranskning, inte reproducerad gruvmätning.

Återbrukbar princip är att bevisa vilka beroenden som faktiskt behövs och
eliminera resten före körning. Dagens kvantiserade, olinjära SGD har inte
bevisats ha denna sjugrenarsfaktorisering; dess kontrollprov får inte avbrytas
och ändå kallas fullständigt. Softspace skiljer uttryckligen logisk
kontraktion från fysisk throughput. Befintlig residens/observationsring och
parallell scoring kvarstår. Ingen miner eller främmande exekverbar kod
installerades, kördes eller lades som nytt lager i modellen.

**Sammanhängande verifiering.**42/42 PASS på22.754s efter fryst produktionskod:
hela volymmodulen20, fjorton core-fall, fem validation-fall och tre Workbench-
fall. Den omfattar fryst ord-/diagnostikreferens, ändrade poser/koordinater,
scope/padding/byteaccount/GC, normgrind/fallback, oberoende kvantiserad SGD
vid4/20/96 neuroner, context16, migration/fortsättning, deadlines/cancel,
matchad tillväxt, riktiga workertransport och paus-/spargrindar. Oberoende
read-only slutgranskning fann inga materiella fel. Ägarens överlappande
tester och benchmarkvarv räknas inte som fler testfall.

Alla beräkningsprov hade verifierat Windows Job512MiB per process,
60 process-CPU-sekunder, child cleanup och Node heap128MiB. Det är ingen
familje-RAM-kvot eller CPU-beläggningsgaranti. Egna ArtifactBudget-tempytor
städades; ingen användares data rensades. Profiler/baslinjekod/frozen model
var RAM-only; en kort kanonisk sammanfattning är enda mätunderlag på disk.
HISTORICAL_REPORT_ONLY för de exakta gamla käll-/checkpointbilderna: de har
inte arkiverats och kan inte fullständigt återverifieras från rapporten.

Reproduktion av aktuellt kärnprov: använd befintliga Workbench-HARNESS och
unpackModel på en enda ModelStore model-load, prepareDataset med maxExamples64,
createOwnedExecution, runOwnedExecutionAsync('train') med steps64/rate.025/
yieldEvery4/preserveWindow:true/budgetMs12000/validationExecution:'sequential'.
Ta tiden fram till resultatet före snapshot/settle, verifiera modellen och
discard mellan varven. Efter uppvärmning kör fem alternerande par om en exakt
103-baslinje finns. Aktuell workerserie använder befintliga validation-HARNESS,
createComputeLane med cooperativePreparation/resident, riktig BrowserWorker
name gg-geometric-compute/dedicatedScope:true, samma parametrar men auto-
validation/geometryHz60 och en read-only onGeometryPhase-räknare; await
task.promise, discard, fyra jobb, sedan lane.dispose/closed. Inga native
modellskrivningar får göras. Source103->104 avser de två angivna modulerna;
nytt checkpointinnehåll och arbetsbelastning kan ändra mätningen.

Exakt kommando för den aktuella sammanhängande testgruppen:

```powershell
$env:NODE_OPTIONS='--max-old-space-size=128'
$verification=@'
import sys,unittest
from backend.platform_process import apply_windows_worker_limits
print(apply_windows_worker_limits(memory_bytes=512*1024**2,cpu_seconds=60))
groups={
 'geometric_computer.RelationCloudGeometricComputerTests':[
  'test_each_phase_and_sgd_match_an_independent_quantized_reference',
  'test_prepared_execution_matches_reference_phases_coordinates_and_exact_resume',
  'test_owned_execution_preserves_fourteen_page_model_rollback_growth_and_mutable_callers',
  'test_owned_execution_guard_budget_cancel_and_entry_dataset_snapshot_are_atomic',
  'test_owned_address_templates_reuse_only_two_shapes_with_fresh_pose_and_exact_models',
  'test_phase_deadlines_predict_evaluate_and_training_roll_back_incomplete_transitions',
  'test_growth_has_one_outer_deadline_and_requires_two_complete_matched_scores',
  'test_parallel_growth_reduces_both_orders_without_progress_rollback_or_unmatched_adoption',
  'test_v1_migration_preserves_all_words_rng_counters_and_exact_next_sgd',
  'test_longer_context_migration_preserves_function_cpu_and_exact_checkpoint',
  'test_rolling_window_survives_training_growth_and_checkpoint_continuation',
  'test_pose_invariance_real_world_readout_and_snapshot_ownership',
  'test_same_phase_source_reuse_keeps_fresh_verification_and_rejects_stale_observation',
  'test_sampling_round_is_owned_coordinate_state_and_matches_independent_rng_and_sgd'],
 'validation.RelationCloudValidationTests':[
  'test_long_context_worker_above_64_preserves_window_groups_and_exact_resume',
  'test_resident_worker_reuses_exact_14_page_sources_only_after_bound_decisions',
  'test_parallel_growth_reuses_two_workers_and_preserves_resident_control_adoption',
  'test_control_result_admission_rejects_coordinate_archive_counter_and_processor_drift',
  'test_real_compute_worker_matches_inline_training_growth_and_exact_checkpoint_continuation'],
 'geometric_workbench.RelationCloudGeometricWorkbenchTests':[
  'test_worker_results_use_the_same_gate_and_preserve_exact_models_replay_and_checkpoint',
  'test_worker_pause_cancel_and_prework_fallback_keep_the_retained_checkpoint',
  'test_worker_growth_uses_the_same_matched_comparison_and_never_bypasses_the_gate']}
names=['tests.test_game_engine_cloud_volume_geometry']+[
 'tests.test_game_engine_cloud_'+group+'.'+method for group,methods in groups.items() for method in methods]
r=unittest.TextTestRunner(stream=sys.stdout,verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names))
sys.exit(not r.wasSuccessful())
'@
.\.venv-windows\Scripts\python.exe -X utf8 -B -c $verification
```

**Kvarvarande gräns.** Det här är verklig reducerad omräkning, inte bevis för
några få millisekunder per helt Main-pass. Rendering, användarens samtidiga
arbete och native disksparning återstår att mäta i laddad104. Ingen automatisk
Main-omstart, ändrad användarmodell eller lösning på den tidigare blåskärmens
okända orsak påstås.

**Slutleverans104.** Tre offscreen/software patch-/titeltest PASS på0.831s
under samma verifierade512MiB/60CPU-gräns; färsk separat import visar disk104.
Totalt45 unika aktuella unittest-PASS, plus den separat beskrivna native-
valideringen och mätproven. Ingen full äldre svit eller benchmarkiteration
adderas som nya testfall. Filkatalogen skrivs och verifieras efter denna
slutnotering. Ingen Main-omstart eller observation av laddad104 påstås.

## Begärt tresekundersfönster — patch 103, 2026-12-06

Användaren bad uttryckligen om3s i stället för5s. Bild-/JS-kurvor, etiketter
och tidsmetadata använder nu3s med91 fack, fortfarande33.33ms per fack.
Jobbkurvans10s,1200 råbilder, mätvärden, dämpning och modell/checkpoint består.
Grafbuffertarna minskar1980B till33515B. Hela dashboardmodulen12/12 PASS på
1.327s, inklusive3s x-mappning, återupptagningspunkt293.07, startup-toppens
utträde efter3s och jobbens oberoende10s. Samma reproduktionskommando som102:
Python -X utf8 -B, NODE_OPTIONS=--max-old-space-size=128,
apply_windows_worker_limits(memory_bytes=512*1024**2,cpu_seconds=60), sedan
unittest.loadTestsFromName('tests.test_game_engine_cloud_dashboard').
Ingen ny runtime-/grafikbelastning eller beständig testdata skapades; inga
andra filer rensades. Utseende i laddad103 verifieras efter vanlig appomstart.

Slutgranskningen fann inga materiella fel. Tre offscreen/software patch-/
titeltest PASS på0.852s under samma512MiB/60CPU-gräns; färsk import visar103.
Totalt15 unika aktuella PASS. Filkatalogen skrivs och verifieras efter denna
notering; ingen Main-omstart eller observation av laddad103 påstås.

## Mer mellanrum mellan toppar och dalar — patch 102, 2026-12-06

**Avsikt.** Användaren såg förbättringen efter101 men ville ha mindre tät graf,
genom utjämning eller snabbare rullning i sidled. Vald enkel ändring är den
senare: bild- och JS-tid visar5s i stället för10s. Samma mätpunkter får dubbelt
horisontellt avstånd. Jobbtid behåller10s eftersom slutförandena kommer glesare.
Inga nya väljare, mätvärdesfilter eller extra timers läggs till.

**Implementation.**151 fack över5s behåller exakt samma33.33ms tidsförankrade
reducering som301 fack över10s. Råhistoriken är fortfarande1200 bilder och
32 jobb. Skalornas fjäderdämpning, kubiska ändpunkter, toppar, explicita luckor
och märkta1s-snitt är oförändrade. Jobbens separata10s gäller både insamling,
path, markör och metadata; de får inte råka filtreras av bildkurvans5s.
Typed grafbuffertar minskar4950B till35495B. Ingen modell, sparfil, lärgrind,
TMOG-funktion eller beräkningshastighet ändras.

**Verifiering.** Hela dashboardmodulen12/12 PASS på1.357s, med samma verifierade
Windows Job512MiB per process/60 process-CPU-sekunder, child cleanup och Node
heap128MiB. Befintliga kontroller verifierar nu dubblerat x-avstånd, korrekt
rullning utan ändrade mätvärden, peak-expiry efter5s, bevarade korta pauser,
råantal, disposal och jobb som är äldre än5s men yngre än10s. Read-only
slutgranskning fann inga kvarvarande materiella fel. Ingen hårdvaru-, browser-
eller prestandakörning gjordes; ingen ny bild eller modellkopia behölls.

Exakt reproduktion: sätt NODE_OPTIONS=--max-old-space-size=128 och kör Python
-X utf8 -B med apply_windows_worker_limits(memory_bytes=512*1024**2,
cpu_seconds=60), följt av unittest.loadTestsFromName(
'tests.test_game_engine_cloud_dashboard'), enligt101-avsnittets begränsade
kommando med endast det modulnamnet. Samma befintliga källa/test och denna
korta notering är beständigt underlag; ingen ny scratch eller annan uppgifts
data rensades. Verkligt utseende med102 verifieras efter vanlig appomstart.

**Slutleverans102.** Tre offscreen/software patch-/titeltest PASS på0.915s
under samma verifierade512MiB/60CPU-gräns. Färsk separat import visar disk102.
Totalt15 unika aktuella PASS:12 graffall och3 metadatafall. Filkatalogen skrivs
och verifieras efter denna slutnotering. Ingen Main-omstart eller observation
av laddad102 påstås.

## Läsbara fjäderdämpade grafer och TMOG-omräkning — patch 101, 2026-12-06

**Avsikt och förtydligande.** Efter100 upplevde användaren en förbättring,
men kurvorna syntes knappt och skulle ha mer dämpad rörelse och dynamisk
storleksanpassning som TMOG. Den bifogade grafbilden visar bland annat44.9FPS
mot en skala0–500 och0.63ms mot0–50. Användaren tillade att TMOG:s eget flyt
försämrats efter äldre ändringar, medan utseendet och anpassningen är bra.
Detta är en graf-/presentationsuppgift; modell, nio klot, arbete, spargrind
och checkpoint ändras inte.

**Återbruk och ändring.** TMOG:s befintliga springFollow är en exakt kritiskt
dämpad fjäder med omega12 upp/9 ned. Modellgrafernas skala följer nu samma
princip, med50ms maximal stegstorlek och20% luft över de verkliga synliga
toppvärdena under10s. En aktuell topp ryms omedelbart; resten av anpassningen
är mjuk. Gamla toppar kan släppa när de lämnar tidsfönstret, i stället för att
platta till resten av sessionen. FPS har mål-Hz som lägsta maxskala, JS-tid
kan använda delmillisekundskala. Normaliserad aritmetik håller även extremt
stora tillåtna ändliga jobbtider ändliga. Skalsiffrorna byts högst4Hz liksom
de redan märkta numeriska snitten; samma befintliga bildklocka driver ritningen.

Kurvorna har rundad2px-kontur, diskret12% areafyllning och mjuka kubiska
segment genom varje behållen verklig mätpunkt. Kontrollpunkterna stannar
mellan segmentets ändpunkter: inga nya toppar, dalar, mättider eller extra
arbetsoperationer skapas. Fyllning och linje bryts över explicita mätluckor.
Fyllningen ligger bakom konturen. Grafhöjden anpassas med viewporthöjden,
med befintliga små kortvyer kvar. Rådata och tidsförankrade reduceringsfack
är desamma som100; dess redan dokumenterade korta samma-fack-paus kan byta
representant utan att ändra råhistoriken.

**Konkreta TMOG-fynd.** Varje kärndelegat anropade arr(core_hist), som byggde
alla kärnors historik på nytt. MedC kärnor ochH poster blev delprojektionen
O(C²H). coreHistory(id,index) läser nu bara den kärnans observationer, O(CH)
totalt. Den nya faktiska-källkontrollen med32×120 poster räknar32 uppslag och
3840 projektioner, med oförändrad råhistorik, nollvärden, icke-READY-luckor och
fallback. Qt-provet verifierar samma klickbara observationer efter ändringen.
Det är ingen uppmätt generell hastighetsvinst. TMOG:s riktiga sensormätningar
kommer ofta med cirka100ms mellanrum och dess indexbaserade rullning kvarstår;
all upplevd tröghet är därför inte bevisat löst.

**Verifiering och begränsningar.** Slutlig sammanhängande16/16 PASS på2.906s:
hela dashboardmodulen12 plus fyra fokuserade TMOG-fall nedan. En källbaserad
50ms-starttopp följd av800 verkliga0.6ms-bilder bevisar att synlig topp ryms,
att skalan släpper gradvis när toppen lämnar10s-fönstret, och att0.6ms åter
fyller en användbar grafhöjd. Även extrema ändliga jobbtider, kubiska segment
utan overshoot, verkliga sluttider, paus, synlighet, rätt antal och disposal
kontrolleras. Tidigt gränsfall med för hög fjäderhastighet vid direkt
toppinfångning rättades genom att nollställa hastigheten där; acceptanskraven
sänktes inte. Överlappande omkörningar räknas inte som fler testfall.

Samtliga körningar använde verifierat Windows Job512MiB per process,
60 process-CPU-sekunder och kill-children-on-close; Node heap128MiB.
Qt-konsumenten var offscreen/software, utan WebEngine/GPU. En liten separat
RAM-only QtSvg-bild av de faktiska produktionskurvorna visade synliga mjuka
linjer och separata fyllda områden. Dess textfont saknade glypher i den
fristående preview-miljön; ingen riktig browserlayout eller fysisk bildtakt
verifierades genom den bilden. Ingen preview-, skärmbilds-, videofil eller
modellkopia behölls. Ett begärt GDI-detailframe kunde inte tolkas i leveransen
och används inte som bildbevis. Eyes stoppades. Main startades inte om.

Exakt sammanhängande reproduktion från aktuell källa:

```powershell
$env:NODE_OPTIONS='--max-old-space-size=128'
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_QUICK_BACKEND='software'
$env:QML_DISABLE_DISK_CACHE='1'
$graphVerification=@'
import sys,unittest
from backend.platform_process import apply_windows_worker_limits
print(apply_windows_worker_limits(memory_bytes=512*1024**2,cpu_seconds=60))
names=['tests.test_game_engine_cloud_dashboard',
 'tests.test_tmog_observations.FrozenObservationTests.test_core_graphs_transform_only_their_own_records_and_keep_raw_gaps',
 'tests.test_tmog_observations.FrozenObservationTests.test_core_records_preserve_raw_identity_time_zero_and_gaps',
 'tests.test_tmog_observations.FrozenObservationTests.test_history_deduplicates_held_samples_is_bounded_and_resets_clock',
 'tests.test_tmog_observations.ActualQtTests.test_public_summary_navigation_and_core_consumers_preserve_gaps']
r=unittest.TextTestRunner(stream=sys.stdout,verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names))
sys.exit(not r.wasSuccessful())
'@
.\.venv-windows\Scripts\python.exe -X utf8 -B -c $graphVerification
```

Inga nya bakgrundsloopar, grafik-/stresstest eller sänkta lärkrav införs.
Fysisk60Hz, full TMOG-jämnhet och bättre modellkapacitet påstås inte.
Denna korta rapport och befintliga källor/tester är enda nya beständiga
underlaget. Inga andra uppgifters filer rensades; inga arkivbyte återvanns.

**Slutleverans101.** Fristående read-only granskning fann inga kvarvarande
blockerare för normala mätområden. Dess ändlighetskantfall rättades och täcks
nu av en extremtidskontroll; arean ligger före konturen. Tre patch-/titeltest
PASS på0.964s med offscreen/software Qt under samma512MiB/60CPU-gräns.
Färsk separat import visar disk101. Totalt19 unika aktuella PASS:16 i den
sammanhängande funktionsgruppen och3 metadatafall. Överlappande ägarprov och
omkörningar räknas inte dubbelt. Filkatalogen skrivs och verifieras efter denna
slutnotering. Ingen Main-omstart eller observation av laddad101 påstås.

## Stadiga livegrafer och sammanhängande jobbtid — patch 100, 2026-12-06

**Avsikt och verifierat fynd.** Användaren startade099 och bad om liveobservation
av graferna; därefter förtydligades att allt fladdrade och att jobbtiden bara
var punkter. Laddad099 observerades i Main under körning. De korta begärda25fps
GDI-sekvenserna gav ungefär20–23fps; de bevisar inte fysisk60Hz eller en hel
minuts kontinuerlig tolkning. En senare2s-sekvens täckte1.963s/40bilder med
19.9fps och största capturegap59ms. Bilder levererades från RAM och ingen
bild-/videoarkivfil skapades. Eyes stoppades efter observationen. Main lämnades
körande, utan automatisk omstart eller ändring av användarens checkpoint.

**Orsaker och ändring.** Grafkoden grupperade om historiska bildrutor relativt
den flyttande fönsterkanten vid varje paint. Dessutom ändrades y-skalan när
synliga toppar kom/gick, tomma reduceringsfack bröt kurvan och de senaste
siffervärdena byttes varje bildruta. Jobbserien bad uttryckligen om kryss.
Den befintliga grafkoden använder nu tidsförankrade33.33ms-fack,301 inklusive
partiella kantfack, över samma10s-fönster. Scrollning översätter historiken
utan att deformera dess y-värden. Varje fack behåller verkligt långsam bild
och högsta JS-tid; lägre efterföljande värden kan inte radera en topp.

Skalan hålls under vyns livstid och utökas i grova steg bara vid en ny topp.
Toppens utträde krymper inte hela grafen. Små skaleetiketter visas i breda
headers. Siffrorna visar uttryckligt1s-snitt av nya faktiska intervall/bilder
med högst4Hz textbyte, medan råkurvan inte jämnas ut. Ett långt första
intervall behåller sin verkliga längd även om dess start ligger före1s-fönstret.
Tomma reduceringsfack är inga pauser; explicita synlighetsbyten och ritglapp
över250ms bryter bildkurvorna. Granskningen fann och rättade ett kantfel:
en kort hide/resume inom samma fack får inte låta den äldre toppen vinna
representanten och därmed binda ihop två mätperioder.

Jobbtiden är nu en linje mellan verkliga slutföranden vid deras riktiga
tidsstämplar. Ingen löpande CPU-belastning eller extra jobb uppfinns.
Samma1200 råbilder/32 jobbhistorik och befintliga bildklocka används.
Typed grafbuffertar:40445B,33B mer än099. Inga ändringar i modell, lärgrind,
arbetstrådar, filformat eller sparade användardata.

**Avgränsad verifiering.** Hela dashboardmodulen12/12 PASS på1.243s efter
slutlig funktionsändring. Den täcker fasta historiska y-värden och ren
x-översättning över flera tick utan nya observationer, stabil skala efter
topputträde, glesa kurvor, bevarade toppar i samma fack, verkliga jobbsluttider,
mätantal, märkta snitt, synlighet/paus, korta samma-fack-pauser och disposal.
En första12/12-körning före granskningens kantfix räknas inte som fler testfall.
Körningarna var headless Node/Python med verifierat Windows Job512MiB per
process/60 process-CPU-sekunder, kill-children-on-close och Node heap128MiB.
Ingen ny QtWebEngine-/GPU-belastning eller prestandakörning gjordes.

Exakt reproduktion från aktuell källa:

```powershell
$env:NODE_OPTIONS='--max-old-space-size=128'
$chartVerification=@'
import sys, unittest
from backend.platform_process import apply_windows_worker_limits
print(apply_windows_worker_limits(memory_bytes=512*1024**2, cpu_seconds=60))
result=unittest.TextTestRunner(stream=sys.stdout,verbosity=1).run(
 unittest.defaultTestLoader.loadTestsFromName('tests.test_game_engine_cloud_dashboard'))
sys.exit(not result.wasSuccessful())
'@
.\.venv-windows\Scripts\python.exe -X utf8 -B -c $chartVerification
```

**Begränsning.** Ny100-grafik kräver vanlig appomstart; laddad Main099 har
inte påståtts ändrad genom diskskrivning. Verklig visuell jämnhet efter omstart
återstår. Ingen fysisk60Hz, snabbare modellträning eller åtgärdad blåskärmsorsak
påstås. Bara kanonisk källa/test och denna korta rapport behålls; inget nytt
testdataarkiv eller modellkopia. Ingen annan uppgifts data rensades.

**Slutleverans100.** Oberoende read-only granskning godkände kantfixen.
Tre patch-/titeltest med enbart offscreen/software Qt passerade på0.935s
under samma verifierade512MiB/60CPU-sekunders gräns. Totalt15 unika aktuella
PASS:12 graffall och3 metadatafall; äldre patchars tester eller överlappande
omkörningar räknas inte in. Färsk separat import visar disk100. Ett inledande
shell-citeringsfel i importkommandot rättades utan källändring eller testomkörning.
Filkatalogen skrivs och verifieras efter denna slutnotering. Ingen Main-omstart
har gjorts; nuvarande observerade laddade markör är fortfarande099.

## Jämnare grafer och parallella tillväxtprov — patch 099, 2026-12-06

**Ursprunglig avsikt och förtydligande.** Efter098 ville användaren få ett
jämnare beräkningsflöde, högre verklig arbetstakt och fler samtidiga arbeten
så att modellen kan lära sig snabbare. Senare förtydligades att graferna hackade
fram under körning: invändningen gällde deras uppdateringsflöde, inte nollan
under paus. Samma nio klot, behållna modell och checkpoint gäller. Ingen ny
modellväljare, permanent nätpartition eller sänkt kvalitetsgrind införs.

**Verifierad baslinje098.** Main observerades faktiskt med098,94 neuroner,
context16 och16640 behållna steg. Ett kort begärt25fps-klipp levererade40
bilder över1.887s,20.7fps och största capturegap86ms; det är kort visuell
evidens, inte ett minutlångt25fps- eller app-FPS-bevis. Main pausades med musen
och bekräftades pausad. En separat read-only checkpointkopia kördes i ägd
ArtifactBudget-store. Oprofilerat60032.1ms-fönster PASS inklusive native-
rundtur på64.812s:23pass,1728 slutförda försöksuppdateringar,35.51 färska
tillstånd/s,38.83 GL-rensningar/s; median16.8/P95 50.1/max150ms bildgap.
Statusobserverns anrop kostade median1.1/P95 1.7/max13ms över3241 anrop.
Källan hade5184 punkter och14 filsidor; primärord/filer återlästes exakt och
299111B test-checkpoint-scratch städades. Inga användarfiler skrevs av provet.

**Fynd: rapportering var fortfarande geometrisk beräkning.** RelationClouds
status och syncSceneMetrics kallade sceneBytes/storageBytes för privata redan
antagna scener. Varje sådan storleksfråga startade full geometri-validering.
Minutprovets statuspoll på varje rAF belastade dessutom sin egen mätning med
två fulla kontrollpass. Rapportering summerar nu bara aktuella byteLength för
de sju privata geometribuffertarna. Restore, edits, källa, marginaler, filler,
workerbilder, adoption och publika muterbara indatavägar behåller kontrollerna.
Det finns ingen sparad byte- eller koordinatcache. Ett riktigt regressionstest
bevisar120 statuspoller och alla mätvylägen med exakt samma värden och noll
extra fulla admissions. Därmed får en framtida jämförelse inte tillskriva hela
observerkostnadens minskning själva numeriska läraren.

**Grafernas uppdateringsflöde.** Den befintliga vy-rAF:en driver chart-only tick
före framePacer/dirty-grinden, nominellt upp till60Hz. Ingen ny timer, worker
eller separat rAF-loop har lagts till. Verkligt ritade bilder tillför tids-
stämpel, frameMs och faktiskt mellanbildsintervall till1200 råa typed slots.
Högst300 återanvända bins visas över10s verklig tid. Jobbgrafens markörer
kommer enbart från verkliga sluttider; en axelförflyttning skapar ingen ny
bild, arbetsoperation eller lärsteg.40412B typed scratch/history tillkommer.
Den gamla1Hz-timern sköter långsam status, packcache och verktygsbokföring;
den styr inte livekurvornas ritning eller de senaste faktiska bildvärdena.

Två konkreta kantfel rättades före leverans. En för strikt deadlinejämförelse
kunde missa nominella60Hz-slotar när klockan avrundade till0.1ms. En bunden
0.5ms-tolerans behåller förankrad fas, en paint per erbjuden slot och ingen
ikapp-replay. Tester ger60 paints vid både kvantiserad/jittrad60Hz och60 paints
vid120Hz-anrop. Dessutom låg senaste FPS kvar efter ett tomt mätfönster.
Aktuella räknare rensas nu vid noll faktiska bilder och vid synlighetsbyte;
råa historiska observationer bevaras. Dolda eller pausade intervall räknas
inte som ny ritning, och återupptagning kan inte återuppliva ett gammalt FPS-tal.

**Samtidigt riktigt arbete.** Tillväxtens kontrollmodell och bredare kandidat
startar från samma ägda indata och är oberoende. Tidigare tränades de seriellt.
För små tidsbegränsade v2/v3-prov kan den befintliga score-workern nu leasa ett
train-control-jobb medan den befintliga compute-workern tränar kandidaten.
Båda använder sekventiell validering inuti grenen, så de skapar ingen tredje
eller rekursiv worker. Vanlig träning behåller parallell before/after-scoring.
Endast kandidaten publicerar livebild/framsteg; kontrollen backar inte dem.
En gemensam yttre deadline och cancellation gäller. Båda måste vara kompletta
före den oförändrade kontroll-först-reduceringen och retentionsgrinden.
En kandidat utan antagen kontroll får inte bli behållen modell. Pre-dispatch
unavailability får köra den saknade kontrollen lokalt, utan att spela om
kandidaten. Den nya vägen är inte en allmän parallellisering av beroende SGD.

Remote-kontrollen antas oberoende med full källa/primärgeometri/pose/filer/CPU
och exakt RNG-utveckling. Timingfält, workingBytes, completeness, sampleRound,
logiska/utförda samplingräknare och restore måste ha bundna giltiga värden
innan de används i summeringen. Bara äkta budgetavbrott före någon fas får
saknade mätningar normaliserade till uttryckligt omätt/okänt med false
completeness. Vid rollback kan utförd sampling skilja sig från behållen
sampling; provet kontrollerar båda. Privat archive ownership återbinds först
efter exakt likhet, och exporter/checkpointbuffertar förblir oberoende.

**Faktisk datoromstart under arbetet.** Användaren rapporterade en krasch.
Systemloggen bekräftade en Windows-blåskärm0x50 och boot17:05, med en aktuell
minidump på5805823B. Det bevisar varken RAM-fel, grafikfel eller att GG/testerna
orsakade stoppet. Äldre WER-rapporter publicerades också efter boot; deras
rapporteringstid är inte bevis för flera nya krascher. Läsning av den aktuella
dumpen och dess skyddade WER-rapport nekades av Windows ACL. Inget ACL ändrades,
inga privilegier kringgicks och ingen debugger/SDK installerades. Kraschorsaken
är fortfarande okänd. Ingen dump eller känslig processminneskopia sparades här.

Efter omstarten var Main åter öppet med098 och körde. Titelnumret kan inte
fastställa källversionen hos omstartade workers som läser disk under utveckling.
Modellen pausades med vanlig mus och paus bekräftades i en färsk GDI-statusbild.
Oberoende native validate_model_file verifierade den sparade299030B-filen:
geometric,94/context16,16640 steg och297260B modelBytes, inklusive integritet,
primärkoordinater och filsidor. Skillnaden i filstorlek mot baslinjen är ingen
genomförd bit-för-bit-jämförelse av allt äldre metadata; råkällkopian är städad.
Main lämnades pausad. Ingen automatisk Main-/Windows-omstart utfördes.

**Avgränsad verifiering efter kraschen.** Inga nya QtWebEngine-/GPU-körningar,
minutprestandaprov eller belastningsprov gjordes efter blåskärmen. Endast små
headless-kontroller fortsatte med verifierat Windows Job:512MiB per process,
60 process-CPU-sekunder och kill-children-on-close; Node heap128MiB per isolate.
Det är varken en familje-RAM-kvot eller en CPU-beläggningsgräns. Tester kördes
sekventiellt, med högst de två befintliga workertrådarna. Samtliga registrerade
ArtifactBudget-körningar kontrollerade att deras scratch rensats. Ingen annan
uppgifts eller användares filer rensades, och ingen okänd orphan-mapp antogs ägd.

Ägarens fokuserade kontrollpass gav2/2 PASS på2.633s och3/3 PASS på4.488s;
överlappar i metadatafallet räknas inte som nya testfall. Den slutliga samman-
hängande kontrollen efter fryst kod gav21/21 PASS på10.633s: hela dashboard-
modulen11, tre core-fall, tre validation-fall och fyra Workbench-fall. Den
omfattar verklig två-worker-transport/återbruk och resident adoption, exakt
numerisk jämförelse, båda completionordningar, budget/cancel/fel/fallback,
otillåten källa/filer/CPU/RNG/räknare/resursmetadata och ofullständig adoption,
samt grafernas klockor, riktiga sampleantal och livstid. Tidiga UI-fixturefel
(saknad theme-stub) rättades innan registrerade PASS; inga acceptanskrav sänktes.

**Vad som återstår att visa.** De två trådarna används nu till oberoende
tillväxtgrenar, men faktisk ny throughput, verklig Qt-grafjämnhet och fysisk60Hz
är inte uppmätta efter ändringen. Ingen ny generell hastighetsvinst eller bättre
kunskap påstås. Beroende SGD är fortfarande ordnat. Även ideal2x på den periodiska
tillväxtdelen skulle vid nuvarande fyra-vanliga-plus-en-tillväxt-kadens ge en
begränsad totalvinst; befintlig parallell scoring och transport minskar taket.
GPU-kärnorna för äldre Hopfield/Hebbian/fasprogram implementerar inte dagens
XYZ-SGD och har inte aktiverats som om de gjorde det. Fulla tidigare284 PASS
gällde098; de räknas inte som en aktuell fullsvit för099.

**Återskapa det begränsade provet.** Kör aktuell källa med installerade verktyg,
NODE_OPTIONS=--max-old-space-size=128 och Python -X utf8 -B. Anropa först
backend.platform_process.apply_windows_worker_limits(memory_bytes=512*1024**2,
cpu_seconds=60) i samma unittest-process. LoadTestsFromNames omfattar hela
tests.test_game_engine_cloud_dashboard och följande befintliga fall:

- Core: test_owned_execution_preserves_fourteen_page_model_rollback_growth_and_mutable_callers;
  test_growth_has_one_outer_deadline_and_requires_two_complete_matched_scores;
  test_parallel_growth_reduces_both_orders_without_progress_rollback_or_unmatched_adoption.
- Validation: test_existing_score_worker_runs_one_owned_sequential_control_without_nested_workers;
  test_parallel_growth_reuses_two_workers_and_preserves_resident_control_adoption;
  test_control_result_admission_rejects_coordinate_archive_counter_and_processor_drift.
- Workbench: test_incomplete_growth_discards_even_completed_control_and_pause_clears_actual_preview;
  test_worker_results_use_the_same_gate_and_preserve_exact_models_replay_and_checkpoint;
  test_worker_pause_cancel_and_prework_fallback_keep_the_retained_checkpoint;
  test_worker_growth_uses_the_same_matched_comparison_and_never_bypasses_the_gate.

Klasserna är RelationCloudGeometricComputerTests, RelationCloudValidationTests
och RelationCloudGeometricWorkbenchTests i respektive canonical testmodul.
Exakt reproduktion av den slutliga sammanhängande kontrollen:

```powershell
$env:NODE_OPTIONS='--max-old-space-size=128'
$boundedVerification=@'
import sys, unittest
from backend.platform_process import apply_windows_worker_limits
print(apply_windows_worker_limits(memory_bytes=512*1024**2, cpu_seconds=60))
groups = {
 'geometric_computer.RelationCloudGeometricComputerTests': [
  'test_owned_execution_preserves_fourteen_page_model_rollback_growth_and_mutable_callers',
  'test_growth_has_one_outer_deadline_and_requires_two_complete_matched_scores',
  'test_parallel_growth_reduces_both_orders_without_progress_rollback_or_unmatched_adoption'],
 'validation.RelationCloudValidationTests': [
  'test_existing_score_worker_runs_one_owned_sequential_control_without_nested_workers',
  'test_parallel_growth_reuses_two_workers_and_preserves_resident_control_adoption',
  'test_control_result_admission_rejects_coordinate_archive_counter_and_processor_drift'],
 'geometric_workbench.RelationCloudGeometricWorkbenchTests': [
  'test_incomplete_growth_discards_even_completed_control_and_pause_clears_actual_preview',
  'test_worker_results_use_the_same_gate_and_preserve_exact_models_replay_and_checkpoint',
  'test_worker_pause_cancel_and_prework_fallback_keep_the_retained_checkpoint',
  'test_worker_growth_uses_the_same_matched_comparison_and_never_bypasses_the_gate']}
names = ['tests.test_game_engine_cloud_dashboard'] + [
 f'tests.test_game_engine_cloud_{group}.{method}'
 for group, methods in groups.items() for method in methods]
result = unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(
 unittest.defaultTestLoader.loadTestsFromNames(names))
sys.exit(not result.wasSuccessful())
'@
.\.venv-windows\Scripts\python.exe -X utf8 -B -c $boundedVerification
```

Baslinjens60s-kommando finns i098-avsnittet och får inte förväxlas med ett
nytt099-prestandaprov. Endast denna korta kanoniska rapport, arkitektur och
nödvändiga källor/tester behålls; inga stdout-/bildarkiv, modellkopior eller nya
binärträd. Rapporten är under1MiB. HISTORICAL_REPORT_ONLY för baslinjefönstret:
råkopian är städad och dess exakta äldre källkohort kan inte återverifieras i
sin helhet från rapporten.

**Slutleverans099.** Tre separata patch-/titeltest med offscreen/software Qt
utan appservices/WebEngine/GPU PASS på1.080s, under samma verifierade512MiB/
60CPU-sekunders per-processgräns. Färsk separat import visar disk099. Totalt
24 unika aktuella PASS:21 sammanhängande funktionsfall och3 metadatafall;
ägarnas överlappande omkörningar och098:s284 fall adderas inte. Ingen full
099-svit eller fysisk prestandaacceptans påstås. Filkatalogen skrivs och
verifieras efter denna sista källanteckning. Main har inte startats om av
agenten; den observerade laddade markören är098 och modellen är pausad.
Hela099-kohorten kräver vanlig appomstart; faktisk observation av laddad099
och fortsatt separat kraschdiagnos återstår.

## Faktiska glapp, avläsning och tillfälliga objekt — patch 098, 2026-12-06

**Ursprunglig avsikt.** Användaren vill få bort kvarvarande glapp och få mer
sammanhängande verkligt arbete i den befintliga maskinen. En liten förbättring
räcker inte som bevis för ett jämnt flöde. Samma nio klot, modell, kunskap,
START/PAUS och checkpoint används genom hela ändringen.

**Verifierad utgångspunkt.** Main observerades faktiskt med097 och pausades
med den vanliga musen inför isolerade prov. Checkpointen lästes endast till
ägda tillfälliga stores:94 neuroner, context16,5184 punkter,14 filsidor,
16640 behållna steg och66966 övergångar. Inget användarcheckpoint ändrades.
097:s laddade markör är observerad; en ändring på disk är inte en laddad098.

**Fynd.** Ett216.6ms bildglapp vid fönsteråterställning/tillväxt hade cirka
80ms före nästa workerpost och cirka130ms till första kontrollerade geometri.
En vanlig after-score-gräns hade också lång parent-förberedelse. Den rena
remote-score-svansen var cirka14ms i detta spår och motiverade ingen ny
remote-geometripipeline. Fortsatt mätning visade både förberedelsekostnader och
enstaka långa parent-callbackar under pågående SGD. Tidsintervall ensamma
kan inte avgöra om en topp är JavaScript, GC, native-arbete eller schemaläggning.

**Genomförande i befintliga vägar.**

- Förberedd geometri räknar bara den fixerade posen vid admission, utan en
  bortkastad projektion av samtliga punkter. Alla ursprungliga koordinater
  och nollställda pointSpin kontrolleras fortfarande.
- Volymläsaren använder kompakta axel-/rollbackbuffertar för valda scope.
  Ägaren behåller högst två former av ren adressmetadata; gammal geometri,
  poseinverse och avkodade värden ingår inte. Varje operation gör färsk full
  admission och får egen inverse. WeakRef/GC verifierar den gränsen.
- Tillväxt och varm privat träning slipper klona/kontrollera samma redan
  privatägda startmodell flera gånger. Slutresultatet valideras fullt innan
  privat pending-export får återanvända just den kontrollen. Publika och
  referensvägar behåller ordinarie fulla kontroller.
- Publicering läser de semantiska ord som faktiskt används och verifierar
  varje ändrad36-bitspunkt oberoende. Parentens fulla bildadmission och den
  fulla terminalkontrollen finns kvar; ingen bild räknas från enbart en puls.
- ValidationClient återanvänder skyddade filsidor endast vid exakt lika byte,
  schema, storlek, sidordning och geometrisk pose. Primärgeometri är färsk.
  Ändrad fil/pose får full vanlig kontroll. Ägda arraybyte räknas explicit.
- Workbench fångar oföränderliga kopior av samtliga deterministiska dataset-
  indata före förberedelsen. Efter fullt antagen feedback jämförs verkliga
  session-, vokabulär-, context-, exempelgräns-, träningsrunda- och fokusvärden
  samt tidigare källa/lärsteg/policy/livstidsgrindar. Samma dataset byggs inte
  en extra gång bara för att bevisa lika indata. Ändrat fokus kasserar B.
- Gemensamma4ms-yieldgränser ersätter en ovillkorlig extra pass-timer i
  produktion. Deterministiska klocktester behåller sin uttryckliga timergräns.
  Geometrins nominella bildslot driver verkliga capture-faser utan replay
  eller ikappbilder; nekad capture flyttar inte nästa slot.
- Parentens modellkontroll och avläsning delar nu en färsk kanonisk
  sceneobservation. Alla buffertar och varje punkt, även filler, kontrolleras
  en gång i denna admission. Ingen await, callback, sparad kontrollstämpel
  eller publik skip-flagga finns mellan observationen och den privata läsningen.
  Rapporten använder redan kontrollerade arraylängder och en lokal ordlayout.
- Konturernas fasta cirkelvärden och geometri-validatorns fältbeskrivningar
  återanvänds som oföränderlig runtime-metadata. Renderingen slipper tusentals
  små arrayer/vektorer och upprepad trigonometrik per bild, med exakt samma
  Float32-vertexbyte. En intern adresshash slipper upprepa redan bevisade
  heltalsgränser; det publika anropets gränskontroll är kvar.

**Tidiga jämförelser och osäkerhet.** Samma tränade källa, isolerad
QtWebEngine/offscreenQtQuick och pausad Main. Baslinje097 gav256 slutförda
försöksuppdateringar/4pass på12.009s,34.39 färska tillstånd/s, median33.2ms,
P95 50ms och största färska glapp216.6ms. Ett mellanprov098 efter adress-
och publiceringsändringarna gav448/6 på12.025s,37.14 färska tillstånd/s,
median16.7ms, P95 50ms och största glapp100.1ms. Jobbmixen skiljer sig,
inklusive128-uppdateringars tillväxt, så448/256 är inte ett generellt
accelerationsbevis. Inga nya förbättringar behölls i dessa fönster.

Efter dataset-/yieldändringen, före sista parent-/renderförenklingarna,
kördes ett helt60023.2ms fönster:22pass,1664 slutförda försöksuppdateringar,
0 behållna förbättringar,37.32 färska tillstånd/s och41.20 GL-rensningar/s.
Färska intervall: median16.7ms, P95 50ms, max166.8ms. Synkron parent-ingång
var median4.3/P95 25.1/max137.6ms; dessa är inte total CPU-tid. Den största
toppen inträffade under aktiv SGD. Paus och exakt primärord-/filrundtur PASS.
Det kompletta råuttaget från just detta prov trunkerades av misstag vid
hämtningen; endast de här observerade aggregaten används. Ingen ytterligare
detalj eller orsak rekonstrueras ur det som saknas.

**Avgränsad CPU-profil.** Ett separat profilerat60s-prov före de sista
förenklingarna PASS på66.983s inklusive native-rundtur. Profilen omfattade
56.222s,35993 V8-stackprov och546818B serialiserad RAM-data. Uppskattad
sampled selftid: volymens readSnapshot7168ms, G.validate5302ms, GC4731ms,
C.read2338ms, boundsLines1184ms. Varje samples vikt är begränsad till2ms;
långa osamplade intervall tillskrivs inte en gammal stack. Start-/slut-
klockbindningen avvisades som osäker, så ingen specifik bildtopp tillskrivs
GC, kod eller operativsystemet. En senare diagnostik skiljer breda profiler-
brackets från oeniga offset; den har inte retroaktivt fastställt orsaken.
Profileringen påverkade själv arbetet:33.85 färska tillstånd/s och max200.1ms
används inte som en ren hastighetsjämförelse. Endast barnets egna renderer
fick en loopback-anslutning; råprofilen släpptes efter aggregeringen.

**Sammanhängande funktionsverifiering efter sista kodändringen.** Geometri15,
volym16, scene9 och dashboard9:49 PASS på4.131s. Core59 PASS på38.568s.
Workbench59, codec27, guest clock7, guest Workbench34 och ValidationClient36:
163 PASS på117.511s. De271 unika fallen omfattar verkliga workertrådar,
arkiv/posebindning, oberoende exporter, återtagna ägare, slutlig fokusavvikelse,
minneslivstid, exakta numeriska banor och kontroll av ogiltiga fillerkoordinater.
Den nya core-regressionen jämför fulla rapporter/observationsbyte och felklass/
feltext mot den äldre fulla vägen för legacy,94/context16, CPU, guest och14
filsidor. Den verifierar en full sceneobservation utan en extra storleksadmission.
Renderprovet jämför alla Float32-vertexbyte över48 konfigurationer inklusive
ändrad pose/radie och egna outputbuffertar. Inget SKIP i dessa grupper.

Fyra Qt/native-fall PASS på52.086s efter dessa ändringar. Verklig inlärning
och64→128 steg, aktuell canvasgeometri, paus/fortsätt, exakt native-rundtur,
live material/fråga/öppna/stänga och fullt32-filsarkiv verifieras. Gästprovet
kör RV32IM med kompilerad koordinatkärna och faktisk canvas/tangentbordsväg;
det är inte Doom-spelbarhet eller ett nytt Doom-FPS-prov. QtQuick-kompositorn
är UNVERIFIED_OFFSCREEN_SOFTWARE och nativeGpuJobs0. Under den samtidiga
funktionella kontrollbelastningen var guest heartbeat max123.3ms; det värdet
används inte som isolerad prestanda.275 unika funktionella fall före cadence.

**Minutprovet före reläändringen.** Ett nytt oprofilerat60022.4ms-prov efter
parent-/renderförenklingarna PASS på64.990s:24pass,1792 slutförda försöks-
uppdateringar,35.77 färska tillstånd/s och39.47 GL-rensningar/s. Median16.7ms,
P95 50.1ms och max166.7ms. Synkron geometriingång max60.2ms, men köväntan
P95 46.2/max137.1ms. Paus/material/native-rundtur var exakt. Det längsta
bildglappet var därmed kvar, trots mindre dubbelt arbete; detta godtogs inte
som ett glappfritt slutresultat.

**Det avgörande fyndet efter minutprovet.** scoreAfter kör32 lokala och32
remote-exempel. Den lokala halvan publicerade geometri; den andra skickade
bara skalärer. Efter lokal completion fanns alltså ingen producent av nya
geometribilder medan verklig remote-validering fortsatte. Uppdateringen
39→64 över cirka164ms motsvarade lokal32 plus remote7→32. Detta längre
observerade slutskede motiverar en avgränsad koppling i den befintliga vägen,
till skillnad från det första korta14ms-spåret. En separat onödig yield efter
ett redan fullt antaget workerresultat hittades också;59 WB-fall PASS på56.451s
efter att endast den snabba rapportvägen sluppit den extra gränsen.

**Kopplingen genom samma score-/compute-kanaler.** Den befintliga score-
workern får för v2/v3-volymmodeller en additiv observe-kontroll, med högst en geometri i omlopp och
sekvensbunden ACK. Progress kan bära dess faktiska INPUT/HIDDEN/OUTPUT-
koordinater. Observation aktiveras först när den lokala after-halvan är klar;
before-validering får inte backa den pågående träningsbilden. Numeriskt arbete
väntar aldrig på en bild, och ett redan färdigt remotejobb skapar ingen extra
utvärdering eller syntetisk slutbild. Klientens vanliga skalärförfrågan behåller
sin gamla fältform när observation inte begärs.

Färsk full avläsning av både skyddad källa och kandidat kontrollerar fas,
split-input och verkliga räknare, alla oföränderliga ord, gränsbitar i delade
36-bitspunkter och alla oförändrade fillerpositioner. Ingen avkodad viktcache
behålls. Endast en aktuell, efterfrågad snapshot får föras vidare; den får en
oberoende kopia och rätt after-etikett/branch-offset. Den vanliga gemensamma
bildtakten, fyra compute-krediter och parentens fulla bildkontroll gäller även
den. Metrics och summeringsordningen ändras inte. Reläets extra avläsning har
en fysisk kostnad; bättre återkoppling är inte i sig numerisk acceleration.

Ett direkt prov visade att legacy-fasens encoder legitimt kan skriva om även
oföränderliga punkters Float32-positioner vid inferens. Det nya exakta reläet
begränsas därför till volymmodeller; legacy-scoring behåller sin befintliga väg.
Fillerkravet sänktes inte för att få det provet att passera.

Enkla score/progress-kuvert kan dessutom behandlas i ordning med samma
kooperativa4ms-budget, kontrollerad mellan kuvert. En enskild callback kan
överskrida budgeten. Varje kuvert kontrolleras och kvitteras separat;
geometri och asynkron terminaladmission har egna taskgränser. Detta avlägsnar
separata schemaläggningsväntor för små skalärer utan att ändra meddelandeordning.

Main097 återupptogs kort med musen medan filer fortfarande ändrades. Den gamla
processen startade en worker från en annan källkohort och stannade efter2pass/
128 försöksuppdateringar med ett validerings-requestfel;94 neuroner/16640
behållna steg låg kvar. Den lämnades pausad inför färdig sammanhängande kod.
Detta är inte ett nytt098-färskkohortprov eller bevis för en laddad098-markör.

**Slutlig reläverifiering.** Core61 PASS på37.835s. Därefter fann den färska
oberoende granskningen en smal typgräns: volume omfattar även guest-v4, medan
den nya exakta score-admissionen avser v2/v3. Begärans predikat rättades till
volume&&!guest; det utvidgade fokuserade regressionsfallet PASS på0.288s med
både legacy och guest kvar på skalärvägen. Inga punkt-/marginalkrav sänktes.
ValidationClient38 PASS på30.766s, inklusive alla36 tidigare fall och två nya
sammanhängande protokollregressioner för skalärbatcher samt kontroll/sekvens/
ACK/ägande/avbrott för det frivilliga reläet. Vanliga gamla score-paket har
oförändrad fältform.61/38 är respektive modulantal; återkörningar räknas inte
som nya unika fall. Efter den utvidgade kontrollen har275 unika modulfall
passerat över de tio berörda modulerna.

Fyra nya Qt/native-fall PASS på47.879s efter införandet av reläet, med samma
inlärning/koordinat/återläsnings- och RV32IM/kontinuitetsbevis som ovan. Den
senare rena guest-typgränsen testades därefter separat. Detta ger279 unika
funktionella fall före minutprov; native-kompositorn är fortfarande uttryckligen
UNVERIFIED_OFFSCREEN_SOFTWARE och inga nya Doom-FPS-värden påstås.

**Minutprovet med reläet, före sista projektionsförenklingen.** PASS på64.659s,
60022.5ms mätfönster,24pass och1792 slutförda försöksuppdateringar. Färska
tillstånd ökade från35.77 till38.09/s, GL-rensningar från39.47 till41.63/s;
median16.7ms/P95 50ms. Antal uppdateringar och jobbtid var i praktiken lika,
så reläet gav ingen visad numerisk acceleration. Maxglapp166.8ms var kvar.
De fyra största glappen låg nu vid nästa tillväxts SAMPLE_ROUND, med cirka
50–84ms före post och70–91ms från post till första geometri. Den gamla
ködiagnostiken antog ännu ett kuvert per task och var ogiltig för skalärbatcher;
dess värden från detta prov används inte. Bild-/GL-räknare och tidsstämplade
färska gap är separata och påverkas inte av just den felaktiga kömatchningen.

**Sista tillväxtförberedelsen.** Den publika projectLocal-vägen som widening
använde skapade fortfarande flera små arrayer per ändrad punkt. Den använder
nu samma skalära cube-to-ball-formel som den tidigare verifierade förberedda
projektorn. Frysta äldre oraklet jämför alla Float32-byte över1/9/16 klot,
upp till8192 punkter, partial/padding/default/preserveUnchanged och felbeteende.
Tillväxtens fulla primäravläsning behåller bara sina ägda axelord och nödvändig
projektionslayout; oanvända local/cube/grid/duplicerade axeldiagnostikbuffertar
utelämnas. Vid5184 punkter undviks311040B per sådan admission, med samma
fulla täckning/marginaler och oberoende write-readback.

Volym17 och core61 PASS tillsammans,78 fall på43.115s. Efter en rättning av
layoutens count till det färskt antagna diagnostics.count PASS på1.476s i
det fokuserade fulla tillväxtoraklet, inklusive exakt count/ord/positioner/
control/candidate/metrics för arkiv, CPU, legacy och resize. Alla276 unika
modulfall och de fyra native-fallen har därmed passerat över ändringen.

Minutinstrumentet matchar nu levande ACK mot request-id/sekvens. En skalärbatch
räknas som en synkron task med eget antal kvitterade kuvert. Köväntan mäts
endast för taskar med ett kvitterat kuvert; terminal/async-admission utan ACK
är uttryckligen utanför det måttet. Ingen felaktig FIFO-förskjutning tilldelar
en senare bild en gammal skalärs kötid. Färska bildräknare ändras inte.

**Sista minutprovet, färdig numerisk kod.** PASS på64.774s inklusive paus,
material och native-rundtur. Mätfönster60025.7ms,24pass,1792 slutförda
försöksuppdateringar,0 behållna förbättringar. Faktiska GL-rensningar41.30/s,
färskt renderade tillstånd37.95/s; median16.7ms/P95 50ms/max166.7ms.
Rapporterade träningsframsteg hade P95 75ms/max650.4ms; det är meddelande-
leverans, inte bevis för enskilda SGD-operationers latens.24 jobb använde
parallell validering. Observerad samtidig before-score/SGD verifierades av
ordnade progresshändelser; detta är inte en hårdvarubeläggningsmätning.

De största tillväxtglappen i de åtta största intervallen var nu133.3ms mot
166.8ms i reläprovet före sista allocation-passet. De två globala166.7ms-
topparna låg i vanlig aktiv SGD kring54s och sammanföll med rapporterade
renderer-longtasks119ms/151ms. Det fastställer inte om orsaken var GC,
native-arbete eller schemaläggning. Glapp finns alltså fortfarande och
render60HzReached är false. Oförändrade1792 slutförda uppdateringar och
varierande väggtider ger inget nytt generellt hastighets- eller kunskapsbevis.

ACK-matchad dispatcher:5610 kvitterade kuvert,519 skalärbatch-taskar;
en-kuvertstaskars köväntan median2.1/P95 36.8/max90.4ms. Synkron geometri-
task median3.8/P95 25.9/max150.9ms. Detta sista max sammanfaller med toppen
ovan och är inte ren CPU-tid.5658 skalära event registrerades utan trunkering.
Native checkpoint299111B: exakt samma primärord och alla filsidor efter
återläsning,94/context16; paus stoppade arbetet och efterföljande material
sparades. Samma nio klot och den tidigare kunskapen bevarades.

**Main och leveransgräns.** Efter fryst och verifierad kod återupptogs den
gamla Main-processen med den vanliga musen. Färska bilder visade7.6s/3pass
och senare60.4s/22pass,1664 försöksuppdateringar,94 neuroner/16640 behållna
steg och I DRIFT utan det tidigare requestfelet. Det är två observerade
statusbilder, inte en kontinuerligt analyserad video eller ett Main-FPS-prov.
Den lämnades körande som före mätningarna. Main startades inte om av agenten;
dess097-markör kan inte representera hela098-kohorten. Normal omstart behövs
för hela uppdateringen och därefter återstår faktisk observation av laddad098.

**Lagring.** De tre sista fullständigt hämtade minutproven städade897333B
checkpoint-scratch; de två explicit byte-redovisade sista native-fixturerna
städade228892B. Minst1126225B återvanns därmed i just dessa redovisade stores;
övriga ägda temporärer städades också i finally utan påhittad totalsiffra.
Endast denna kanoniska rapport, arkitektur och nödvändiga källor/tester behålls.
Inga modellkopior, råprofiler, bild-/stdout-arkiv eller extra SDK-träd sparas.
Rapporten är under1MiB. HISTORICAL_REPORT_ONLY för mätfönstren: rådata/modell-
kopior har släppts och tidigare exakt källtillstånd kan inte återverifieras
i sin helhet från rapporten. Inga användarfiler eller andra uppgifters data
rensades.

**Slutleverans098.** Tre patch-/titeltest PASS på1.062s och färsk separat
import visar disk098. Totalt284 unika PASS över276 modulfall, fyra Qt/native-
fall, ett cadence-fall och tre metadatafall; återkörda fönster, brancher och
fokuserade delprov räknas inte dubbelt. Inget SKIP i dessa körningar. Det är
ingen acceptans av glappfri drift eller60Hz. Filkatalogen skrivs och verifieras
efter denna sista källanteckning. Main har inte startats om; laddad098 återstår
att observera efter vanlig omstart.

**Återskapa aktuell källa.** Från källroten med installerade verktyg:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_volume_geometry tests.test_game_engine_cloud_language_scene tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_cloud_validation -q
$env:GG_GEOMETRIC_FRAME_HIDDEN='94'
$env:GG_GEOMETRIC_FRAME_FILES='1'
$env:GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD='576'
$env:GG_GEOMETRIC_FRAME_SECONDS='60'
$env:GG_GEOMETRIC_CPU_PROFILE='0'
$env:GG_GEOMETRIC_FRAME_SOURCE_FILE=(& .\.venv-windows\Scripts\python.exe -X utf8 -B -c "from backend.application_paths import STATE_ROOT; print(STATE_ROOT / 'relation-clouds-models' / 'geometric-checkpoint.ggmodel')").Trim()
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import sys,unittest; result=unittest.TextTestRunner(stream=sys.stdout,verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName('tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence')); sys.exit(not result.wasSuccessful())"
```

De fyra native-testnamnen finns i föregående avsnitts kommando. Slå till
CPU_PROFILE1 endast för en separat mätning av testbarnet, högst55s automatisk
profilering inom60s-hårdgräns,16MiB RAM-protokollbudget och verifierad egen
renderer. Ingen extern tjänst eller råprofilfil används. Minutprovets skalära
arrayer är begränsade till4096 rAF-/bildprov och8192 dispatcherhändelser;
trunkering redovisas. GG_REQUIRE_GEOMETRIC_60HZ1 är ett separat oförändrat
acceptanskrav på minst55 faktiska och55 färska bilder/s; det aktiverades inte
för ett påstående om uppnådd60Hz. En ny källa är inte det historiska checkpointet.

## Nästa försök under resultatkontroll — patch 097, 2026-12-06

**Ursprunglig avsikt.** Användaren bekräftar att096 är mycket bättre men
upplever fortfarande glapp och för låg hastighet. Målet är mer sammanhängande
arbete i samma maskin, med dess verkliga geometri och tidigare kunskap kvar.

**Faktiskt utgångsläge.** Main observerades med096 och pausades med musen
för mätningen. Den sparade modellen hade94 neuroner, context16,5184 punkter,
14 filsidor,16384 behållna steg och65934 övergångar. Varje mätning läste
checkpointen till en egen ArtifactBudget-store; ingen användarfil ändrades.
Main startades inte om av agenten. Diskmarkören097 är inte en observation av
att Main har laddat097; vanlig omstart behövs för hela uppdateringen.

**Fynd och genomförande.** Efter ett färdigt beräkningsresultat blockerade
parentens fulla antagning nästa numeriska begäran. Clientens enda jobblivstid
blandade producent och read-only antagning. Den är nu uppdelad i avgränsade
livstider inom samma existerande lane: en producent, en full antagning och
högst ett parkerat ägt råresultat. Ingen ytterligare worker/modell eller ny
wire-kind har tillkommit. Fyra meddelandekrediter gäller fortfarande; A:s
tidigare observationer har redan kontrollerats/kvitterats när B får börja.

Ett ägt resultat A fryses före asynkron kontroll. Ett tekniskt discard-ACK
återställer den enda numeriska ägaren till behållet S och gör det möjligt att
köra ett enda B från S. Detta ACK är inte A:s slutliga kvalitetsbeslut.
A:s skyddade resultat/rapport finns kvar oberoende av B. B kan leverera
kontrollerade bilder och framsteg under A:s kontroll, och parkera om det blir
klart först. B får inte accepteras eller börja C före A:s slutliga avvisning.

Workbench föreslår detta bara för fullständiga vanliga träningsprov vars
preliminära skalärförlust redan utesluter acceptans. Preliminär feedback får
endast skapa lokalt fokus och nästa plan; globala fokus-, urvals-, räknar-
och retentionsvärden ändras först av det fullt antagna A. Efter det verkliga
beslutet regenereras hela nästa dataset och jämförs exakt, inklusive split,
grupper, vokabulär och statistik, tillsammans med källa, session, träningsrunda,
urval och lärsteg. Avvikelse, nytt material/kommando, paus, tillväxt, slutligt
pass eller utgången budget kasserar B. Absolut service-deadline kontrolleras
även om tekniskt ACK dröjer; den relativa jobbbudgeten får inte förlänga den.
A:s completion får inte hålla eller nollställa B:s aktuella provbild/framsteg.
Förförsökens levererade framsteg och konsumerade uppdateringar redovisas separat.

Score-workern återantog tidigare alla14 arkivsidor för varje ny snapshot,
medan lokal scoring redan kunde återanvända privat ägande. Den befintliga
namngivna DedicatedWorker-vägen har nu en opak score-ägare i samma ägartabell,
med separat roll från train/grow. Färsk primärgeometri/ord och ägt split
kontrolleras varje gång. Återbruk kräver exakt schema/storlek/sidordning,
index, Float32-bitmönster (även signed zero) och observerad pose. Ändrat
arkiv eller pose får full vanlig antagning. Ingen publik skip-flagga eller
avkodad viktcache finns. Inga exempel eller geometriska övergångar har tagits
bort; den vanliga retentions- och spargrinden är oförändrad.

Granskningen hittade två konkreta livstidsproblem i införandet: en promoterad
child kunde behålla alla gamla fulla resultat via parent-kedjan, och en
timerdriven handoff kunde lämna en oanvänd postTask köad. Slutligt beslut
kapar nu båda länkar och gamla planfångster. Timerursprung avbryter sin
oanvända scheduler-uppgift; schedulerursprung behåller den aktiva signal som
asynkron antagning ärver. WeakRef/forcerad GC och separata fallback/native-
signaltester verifierar dessa gränser.

**Jämförda12s-fönster.** Samma tränade källa,653×383 canvas, ANGLE AMD Radeon/
D3D11, isolerad QtWebEngine/offscreenQtQuick och pausad Main. Mellanprovet var
före sista ändringen av fallback-städning; slutprovet använder färdig097-kod.

| Mått |096 före ändring|097 mellanprov|097 slutprov|
|---|---:|---:|---:|
| Slutförda försöksuppdateringar/pass |256/4|256/4|256/4|
| Nya behållna förbättringar |0|0|0|
| Medel vanlig jobbtid, väggtid |2167.9ms|1945.2ms|2329.2ms|
| Största rapporterade träningsglapp |925.5ms|776.8ms|910.6ms|
| Färskt renderade tillstånd/s |30.40|33.29|34.32|
| Största färska renderglapp |266.7ms|233.3ms|233.4ms|
| P95 färska renderglapp |66.6ms|50.1ms|50.0ms|
| Faktiska GL-färgrensningar/s |35.29|37.36|37.90|
| Raw rAF/s |56.16|58.11|58.39|
| Nästa prov startade/konsumerade uppdateringar |0/0|3/192|3/192|
| SGD-framsteg levererade under kort A-grind |0|0|0|

Bildflödet var jämnare i båda kandidatfönstren, men träningstiden varierade.
Detta visar ingen säker total träningsacceleration, förbättrad kunskap eller
stabilt60Hz. Före-scoring för B hann börja under A:s korta grind; själva
SGD-framstegen kom senare. Ett separat verkligt workerprov håller A:s fulla
14-sidorsantagning och visar två faktiskt kontrollerade B-uppdateringar samt
parkering under tiden. Mekanismbeviset får inte förväxlas med uppmätt
SGD-överlapp i det vanliga korta fönstret. Längsta glappen ligger fortfarande
kring after-validering och vissa förberedelsegränser. Ordinarie SGD-faser
har verkliga ordningsberoenden. Dispatcher-tiderna i instrumentet mäter bara
synkron ingång till första await; de är inte total CPU-tid för antagningen.
Aktuellt passfält kan nollställas mellan kontroll/kandidat i tillväxt och
används därför inte för ett påstående om totalt genomfört SGD-arbete.

**Sammanhängande verifiering.** Slutliga berörda moduler: core51 PASS på
30.450s, Workbench56 + dashboard8 + guest clock7 + guest Workbench34 +
codec27 =132 PASS på70.069s; därefter nytt absolut-deadlinefall1 PASS på
1.679s. Slutlig Client/Worker-modul34 PASS på25.400s, inklusive reala
workertrådar,14-sidors arkiv, A/B-ordning, parkering, ogiltiga resultat,
acceptans/avbrott/gammal generation, exakta numeriska resultat, städning,
WeakRef och båda schedulerursprungen. Inget SKIP i dessa körningar.

Fyra Qt/native-fall PASS på49.938s: faktisk inlärning/koordinatbild,
exakt checkpoint/återladdning, programmets lärvärden samt äkta RV32IM-
tangentbord/pixelväg, live öppna/stänga/material/fråga och fullt spararkiv.
Det är ett kompilerat gästgränssnittstest, inte ett nytt Doom-FPS-prov;
QtQuick-kompositorn är UNVERIFIED_OFFSCREEN_SOFTWARE. Slutlig94-neurons
cadence PASS på16.652s omfattade även paus och exakt native-rundtur av
primärord och alla filsidor. Totalt223 unika funktionella PASS före de tre
patch-/titeltesterna; upprepade prov/parametergrenar räknas inte som nya fall.
Vanlig Main-omstart/observation av097 återstår hos användaren.

De tre slutliga patch-/titeltesterna PASS på0.856s; en färsk separat import
visar disk097. Totalt226 unika PASS i uppdateringens berörda grupper, inga
SKIP. Filkatalogen skrivs och verifieras efter denna slutnotering. Ingen
ny097-markör i redan körande Main påstås.

Under införandet kördes tre tester mot en pågående, ofärdig Client-refaktorering
och gav ReferenceError för ett borttaget fältnamn; färdig källa och berörda
tester passerar. Det nya WB-testets första splitjämförelse inkluderade ett
redundant vocab-fält som transporten korrekt utelämnar; förväntansprojektionen
rättades utan ändrat numeriskt acceptanskriterium. De två livstidsproblemen
ovan rättades med riktiga regressioner. Inget av dessa delprov räknas som
levererad PASS-evidens före sin rättning.

**Återskapa.** Kör från källroten med installerade verktyg:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_cloud_validation -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_held_verified_trial_does_not_count_as_a_fresh_geometry_frame tests.test_app_patch -q
$env:GG_GEOMETRIC_FRAME_HIDDEN='94'
$env:GG_GEOMETRIC_FRAME_FILES='1'
$env:GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD='576'
$env:GG_GEOMETRIC_FRAME_SECONDS='12'
$env:GG_GEOMETRIC_FRAME_SOURCE_FILE=(& .\.venv-windows\Scripts\python.exe -X utf8 -B -c "from backend.application_paths import STATE_ROOT; print(STATE_ROOT / 'relation-clouds-models' / 'geometric-checkpoint.ggmodel')").Trim()
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -q
```

Om checkpointen har vuxit måste fixturestorleken följa den; ett nytt aktuellt
checkpoint är inte det historiska ovan. Ta bort SOURCE_FILE för en regenererad
seed-fixture. De fyra native-fallens exakta namn finns i testmodulen och
tidigare reproduktionsavsnitt här. Oförändrade seedbenchmarker i core-sviten
är regressionskontroller; deras gamla referenskvoter är ingen ny097-vinst.

**Lagring.** Endast denna korta kanoniska rapport, arkitektur och nödvändiga
källor/tester behålls. Tre cadence-körningar och två explicit byte-redovisade
native-fixtures städade minst1126225B i ägd scratch; övrig test-scratch städas
också i finally men summeras inte till en påhittad siffra. Inga modellkopior,
bildarkiv, stdout-dumpar eller SDK-träd sparas. Rapporten är under1MiB.
HISTORICAL_REPORT_ONLY för mätfönstren: rådata/modellkopior är rensade, och
tidigare exakt källtillstånd kan inte återverifieras i sin helhet från denna
rapport ensam. Användarcheckpoint, nödvändig aktiv runtime och äldre rapporter
har inte rensats.

## Kvarvarande hack och faktiska arbetsgränser — patch 096, 2026-12-06

**Ursprunglig avsikt.** Användaren visar att095 fortfarande hackar och arbetar
i sekvenser. Uppgiften är fortsatt sammanhängande arbete i samma geometriska
maskin. Fler kosmetiska rotationer eller ett nytt lager/modell är inte lösningen.

**Observation och mätning.** Titel095 och drift observerades i verklig Main.
En sexsekunders GG-fönstersekvens täckte5.95s med117 levererade bilder,
19.6fps faktiskt och84ms största fångstglapp; begärda25fps uppnåddes alltså
inte. Bilderna sparades inte som ett videoarkiv. Därefter pausades Main med
musen för jämförelsen; den behållna modellen hade84 neuroner, context16,
5184 punkter,14528 steg,58453 övergångar och14 filsidor. Dess checkpoint lästes
enbart till en ägd teststore. Ingen historisk kopia av användarmodellen behålls.

**Verifierade kodfynd.** Krediterna stoppar inte numeriken: producer.event är
synkron, högst fyra paket är i omlopp, och slutresultatet har en egen plats.
Kostnaden låg bland annat före/efter leveransen: geometri avlästes och kopierades
innan en väntande provbild ersattes, fångsten begärdes i dubbla visningstakten,
slutresultatets arkiv avkodades synkront i parent och en ny modellidentitet
utlöste samma arkivavkodning igen i status. Även exakt resident återbruk tog
flera förberedande task-varv. Den namnlösa score-workern använde den tätare
allmänna schemaläggningen. Ingen konkret bugg i frame-hold eller framepacer
kunde beläggas som ensam orsak till250ms-glappen.

**Genomfört i befintliga vägar.** `admitModelAsync` äger primärmetadata,
koordinater och sidor före första väntan, gör full sidkontroll kooperativt och
tar fram rapporten från samma primära observation. Publika muterbara API:er
behåller full kontroll; ingen publik admitted-flagga eller avkodad viktcache
har tillkommit. Att en gäst inte får ha ett separat files-fält kontrolleras
före väntan; giltiga gästfiler ligger i dess egna memory-sidor.

Clienten äger hela resultatets metadata och modell före väntan, håller en
enda dispatcher genom den asynkrona antagningen och behåller alla käll-,
filbyte-, pose-, processor-, räknar- och poängkontroller. Gammal generation,
avbrott och utgången budget kan inte anta eller stoppa ett ersättningsjobb.
Rapportåterbruk jämför exakta byte mot en privat skyddad kandidat; mutation
avvisas, den får inte bli en fallback med gamla poäng. Workbench cachar endast
rapportdata för exakt privat modellidentitet efter full antagning.

Producenten frågar om bildbehov före den dyra publikationsavläsningen. Vid
fyra fulla krediter får en osänd geometri vänta, men upprepade kopior av den
byggs inte. Hoppad observation flyttar varken publiceringsklocka, modell,
SGD-räknare eller fresh-frame-räknare. Begärd Hz gäller utan tidigare2×påslag.
En verklig DedicatedWorkerGlobalScope med namnet gg-geometric-score får
8ms-taskpolicyn bara för privat antagen prepared-modell/split med1–64 exempel
och positiv budget högst15000ms. Window, reference, stora/obegränsade jobb och
förfalskat namn i fel realm ändras inte. Märkningen är operationslokal och
släpps i finally. Inga nya neurala funktioner eller större kunskapsanspråk följer.

Exakt varm resident fortsättning skickas direkt med kopierat dataset/options
och oberoende growthScene. Ändrad källa/pose/arkiv och kallstart behåller
kooperativ full antagning. Workbench ger korta metadatasteg samma4ms-slice;
tiden nollställs endast efter en riktig task-växling och aktivitet kontrolleras
på båda sidor. Detta tar bort flera rena vänteturner utan en spekulativ kedja.

**Jämförelse, samma tränade källa och12s-fönster.** Tabellen avser isolerad
QtWebEngine/offscreenQtQuick,653×383 canvas, ANGLE AMD Radeon/D3D11. Main var
pausad, inte omstartad. Alla synliga faser kommer från verifierade koordinater.

| Mått | Laddad095-kod före ändring | Slutlig096-kandidat |
|---|---:|---:|
| Slutförda försöksuppdateringar |256|448|
| Slutförda pass |4|6|
| Uppdateringar/s, inklusive förkastade prov |21.22|37.23|
| Behållna förbättringar i fönstret |0|0|
| Faktiska ritningar/s |39.45|41.97|
| Färska renderade tillstånd/s |35.47|37.23|
| Största färska bildglapp ms |250|200|
| Största faktiska ritglapp ms |120|109.4|
| P95 väntan på observer-dispatch ms |99.5|12|
| Längsta levererade progressglapp ms |895.7|594.8|

En föregående körning av samma slutliga runtime gav också448 uppdateringar,
med149.9ms största färska glapp,40.66 ritningar/s och36.42 färska tillstånd/s.
Dess skalära eventspår nådde1024-paketstaket; bara okensurerade totalsiffror
och bildmått används därifrån. Testets skalärbudget höjdes uttryckligen till
2048 inför slutkörningen:1345 händelser, ingen trunkering,720 rAF-samples.
Fönsterkanter ingår nu också i ett separat bildglappsmått så att ett avstannat
arbete inte kan döljas av fina intervall mellan de få tidiga bilderna.

Detta är cirka75% fler genomförda försöksuppdateringar i just dessa fönster,
inte75% bättre inlärning eller ett bevisat generellt fartmått. Den snabbare
körningen hann också med ett matchat tillväxtprov; jobbsammansättningen skiljer
sig och medeljobbtider jämförs därför inte som lika arbetsmängd. Båda behöll
samma bästa modell. Färsk bildtakt ökade bara måttligt, glapp finns kvar och
60Hz nåddes inte. Träningssteg som ändrar samma vikter och adoptionens beroenden
har fortfarande ordning; oberoende score-grenar överlappar faktiskt. Full
primäravläsning är fortfarande synkron. Main/Doom-FPS, total RSS, fysisk GPU-
beläggning, obegränsat minne eller helt kontinuerligt parallellt arbete påstås
inte. Dispatcher-måtten avser synkron inträdesdel; de mäter inte alla asynkrona
kontrollfortsättningars CPU/väggtid.

Reproduktion av aktuellt beteende från ett uttryckligen valt, befintligt
checkpoint, med alla testskrivningar kvar i ArtifactBudget-scratch:

```powershell
$env:GG_GEOMETRIC_FRAME_HIDDEN='84'
$env:GG_GEOMETRIC_FRAME_FILES='1'
$env:GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD='576'
$env:GG_GEOMETRIC_FRAME_SECONDS='12'
$env:GG_GEOMETRIC_FRAME_SOURCE_FILE='<befintligt geometriskt checkpoint>'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -q
```

Utan SOURCE_FILE byggs den tidigare deterministiska, nya fixturen. Den tränade
modellen måste inte förbättras under ett ändligt fönster: profilvägen behåller
valideringsgaten och gör i stället en separat, full native-roundtrip med ett
köat testmaterial efter mätning och paus. Historiska exaktvärden är
HISTORICAL_REPORT_ONLY när scratch och den då oförändrade källversionen inte
längre finns; den aktiva användarmodellen kan senare utvecklas vidare.

**Fångade fel och kontroller.** Första tränade fixturen föll på det gamla
antagandet att varje tidsfönster måste innehålla en förbättring/sparning. Det
ersattes i den uttryckliga profilvägen med separat efterkontroll, utan lägre
inlärningskrav. Två kandidatkörningar stoppade därefter i verklig Chromium med
`signal is aborted without reason`: dispatcher startade en async-kontroll
efter att ha avbrutit dess ärvda scheduler-signal. Signalen lever nu genom
kontrollen; ny browser-/Node-regression täcker detta och scenariot kräver
fortsatt serviceRunning och tom stopReason före paus. De underkända körningarna
räknas inte som hastighetsvinst eller lyckad leverans. Det första report-cache-
provet använde en injicerad testklocka som avsiktligt väljer den synkrona vägen;
det kör nu verklig async-väg. Ett worker-test hade en ren String.raw-fixturtypo,
rättad utan ändrad acceptans.

**Slutlig verifiering.** Huvudgruppen gav177 PASS på103.312s:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_guest_workbench -q
```

Efter de sista schemaläggningsändringarna återkördes berörda grupper:
GeometricComputer47 befintliga fall PASS på27.568s, plus dess två nya
score-worker-fall PASS; sammanlagt49 distinkta kärnfall. Den utökade
main-realm-fairnesskontrollen PASS räknas inte extra. Workbench54 PASS på
46.157s. Slutlig Client/Worker-modul30 PASS på26.910s, inklusive varm direkt
fortsättning, mutation/ägande, native-scheduler-signal, cancel/epoch/deadline,
fil/processorbindning och faktisk parallell score. Reproducerande delkommandon:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_validation -q
```

Qt/native-gruppen gav4 PASS på46.934s med samma kommando som i095-sektionen
nedan. Verkligt geometriskt lärande64→128 efter återläsning, queued material,
PROVA, tangentord/canvas, gäst öppna/stänga och fortsatt lärande, fullt32-filsarkiv
och oförändrade övriga sparmodeller verifierades. Gästpaus2038ms, max browser-
heartbeatglapp84ms; kompilerad koordinatkärna körd. Compositor är fortsatt
uttryckligen UNVERIFIED_OFFSCREEN_SOFTWARE; detta är en liten riktig RV32IM-
gränssnittsfixture, inte nytt Doom-FPS-bevis.

Ett separat färskt84/14-sidors6s-prov gav PASS och192 genomförda uppdateringar,
en accepterad/exakt native-checkpoint299013B, resident återbruk och ett nästa
prov under sparning (två progressuppdateringar levererades under commit).
Siffrorna används som integration, inte som en extra jämförbar prestandavinst.
Alla godkända profilkörningar pausade korrekt och verifierade exakta primärord
och samtliga filsidor. Totalt214 unika funktionella fall före de tre sista
patchmetadatafallen; upprepade tidsfönster/omkörningar räknas inte extra.

Den faktiska Main-processen återupptogs med musen och observerades I DRIFT med
84 neuroner och14528 behållna steg. Ingen Main-omstart gjordes; ny096-markör
måste fortfarande observeras efter vanlig omstart. Slutlig metadata gav3 PASS
på0.989s och en färsk separat import läste dispatch096: totalt217 unika PASS
i redovisade grupper, inga kvarvarande fel eller överhoppade fall. Filkatalogen
skrivs och verifieras efter denna slutnotering. Testernas rapporterade städning omfattar minst
2023460B scratch i de fem lyckade tränade profilerna, det färska profilprovet
och de två redovisade native-proven; övrig rensad scratch räknas inte som ett
uppmätt totalvärde.

Endast denna befintliga kunskapsrapport behålls. Ägda temporärkataloger städas
även vid fel; inga extra modelldumpar, repos, videor eller SDK:er behålls.

## Genomförd helhetsändring i samma maskin — patch 095, 2026-12-06

**Avsikt.** Användarens godkända fortsättning på helhetsgranskningen: återanvänd
hela den befintliga geometriska maskinen, håll arbete resident, låt oberoende
kontroll arbeta parallellt och minska luckorna kring sparning. Samma nio klot,
modelltillstånd, styrning, kunskapskontroll och checkpoint ska fortsätta gälla.

**Genomfört.** Den befintliga compute-lanen har en privat exekveringsägare
med explicita accept/discard-besked. Källans koordinater och oförändrade
arkivsidor behöver inte återkopieras och återantas mellan varje förkastat
försök. Ett kompakt nästa anrop är tillåtet endast efter exakt jämförelse av
metadata och koordinatbyte mot den privat ägda källan; ändrad källa/pose/arkiv
eller generation ger full ny antagning. Ägaren exporterar en oberoende
modellkopia och lämnar aldrig ut sina privata arkivbuffertar eller markörer.
Varje beräkningsfas läser fortfarande den aktuella geometrin. Inga avkodade
vikter eller alternativ permanent modell har lagts till.

Den faktiska parallella avläsningen är inkopplad i produktionsarbetet:
förevalidering och träning kan överlappa, och eftervalideringens oberoende
grenar sammanfogas exakt. Högst en score-worker hör till compute-ägaren;
ingen rekursiv workerskapning. Full antagning av resultat och alla filsidor,
retention, matchade tillväxtprov och native-kvittens består.

När ett vanligt försök A är fullständigt godkänt får ett enda nästa försök B
beräknas under A:s oföränderliga packning/sparning. B parkeras om det blir
klart tidigt. Den behållna huvudmodellen ändras först efter exakt ACK för A;
B kan därefter prövas genom samma gate. Ingen spekulativ kedja tillåts.
Tillväxt, inkommet material, kommandon, ändrad policy, paus och slutbudget
hindrar eller återkallar framförhållningen. Paus avbryter B men dränerar A:s
sparning och köat material. FULL utan skrivning behåller föregående huvud;
förlorad/felaktig kvittens stoppar och kräver verifierad återläsning. Ett
spekulativt försök får inte starta en dold inline-fallback. Alla ägare och
väntande beslut släpps innan funktionen visar inaktiv/PAUSAD.

Delad scen observeras fullt vid ägarens anslutning och efter verkliga
kommandobyten; dess rena visningsspegel används inte för att återinitiera
hela modellen varje pass. Filbärande huvudpublicering sker kooperativt.
Sparningsetiketten läser primära räknare; codecens fulla filantagning består.
En redan verifierad B-provvy kan överleva A:s ACK endast med rätt faktiskt
prov-ID och oförändrad pose/topologi. Hållen vy räknas aldrig som nytt arbete.
RAM-kortet räknar också parent-lanens kvarvarande buffertar mellan försök;
tooltip anger att workerarnas egna arrayer, tillfälliga checkpointkopior och
hela processens RAM inte ingår. Detta är inte virtuell gratis beräkningskraft.

**Jämförbart renderprov.** Main var pausad under mätningen. Den sparade modellen
hade nu84 neuroner, context16 och14 filsidor. Vid4032 punkter utlöser den
befintliga90%-regeln automatiskt större arena; provet anger därför576 punkter
per klot, totalt5184. Sju befintliga primärarrayer och14 materialiserade
filsidor ingår i fixture297204B. Samma seed, dataset,64 uppdateringar/pass,
native-checkpoint och sexsekunders mätfönster användes.

| Mått | 094 före ändring | Första kandidatprovet | Slutligt kandidatprov |
|---|---:|---:|---:|
| Slutförda jobb / uppdateringar i fönstret | 2 /128 | 2 /128 | 2 /128 |
| Genomsnittlig jobbtid, väggklocka ms |2332.75|1691.50|2029.40|
| Worker-rapporterad heljobbstid ms |2328.60|1601.45|1906.05|
| Faktiska3D-ritningar/s |33.72|32.24|37.54|
| Färska renderade tillstånd/s |30.40|27.92|33.73|
| Största samplade färska bildglapp ms |883.3|366.7|333.4|
| Största faktiska ritglapp ms |229.2|145.6|116.3|
| Längsta levererade träningsprogressglapp ms |1916.3|805.5|926.1|
| Observerat före-score/SGD-överlapp |nej|ja|ja|
| Accepterad/exakt native-checkpoint |1|1|1|

Den sista körningen levererade1 verklig nästa-träningsuppdatering och5
score-händelser medan A:s packning/sparning/kvitterade publicering pågick.
Det visar faktiskt överlapp men mäter inte ren disk-, CPU- eller GPU-beläggning.
Jobb blev13–27% kortare i dessa korta prov; fönstrens slutförda128 uppdateringar
är oförändrade. Pågående-pass-delta var176–186 mot128, men fönsterkanter är
censurerade: ingen säker långsiktig träningsmultiplikator påstås. Genomsnittlig
rendering varierade och60Hz nåddes inte. Kvarvarande glapp finns vid full
resultatantagning och avslutning. Detta är isolerad QtWebEngine med offscreen
QtQuick,653×383 canvas och ANGLE AMD Radeon/D3D11; inte laddad Main, Doom-FPS,
separerad fysisk GPU-mätning eller Aquarius-jämförbar benchmark.

Exakt reproduktion för aktuell källa, från projektroten i PowerShell:

```powershell
$env:GG_GEOMETRIC_FRAME_HIDDEN='84'
$env:GG_GEOMETRIC_FRAME_FILES='1'
$env:GG_GEOMETRIC_FRAME_POINTS_PER_CLOUD='576'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -q
```

094-jämförelsen är rapportbaserad; ingen extra kopia av hela äldre källträdet
behölls. Första84/4032-försöket underkändes av fixturets punktassertion efter
korrekt automatisk arenatillväxt. Det rättades med uttrycklig576-punktsfixture,
utan svagare produktacceptans. Tre nya transaktionsprov underkändes först
eftersom harness lade ACK-spärren före initialcheckpoint, innan träning kunde
starta; fixture skapar nu sin initialcheckpoint genom befintlig PROVA-funktion.
De fyra resident-/sparningstesterna passerar efter rättningen.

**Sammanhängande verifiering.** Följande huvudgrupp gav137 PASS på77.010s:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_guest_active_clock -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_validation -q
```

Gästgruppen gav34 PASS på17.663s. Slutlig transportkörning gav25 PASS plus
två återkörda Workbench-transaktionsfall på20.895s; de senare är inte extra
unika testfall. Kärnans nya tester använder faktiskt84/context16/5184 och14
filsidor, lika koordinater/metrik mot direkt kärna, accept/discard/rollback,
posebyte, muterbara anropare, budget, cancellation, stale generation, verkligt
score/SGD-överlapp och avslutning av alla underordnade workers.

Qt/native-gruppen gav4 PASS på47.713s:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_held_verified_trial_does_not_count_as_a_fresh_geometry_frame -q
```

Här verifierades verkligt geometriskt lärande64→128 steg efter återläsning,
nya material, faktiska browserpixlar/tangentord, live PROVA, öppna/stänga gäst
och fortsatt lärande, fullt32-filsarkiv och oförändrade övriga sparmodeller.
Gästpaus2196ms, browserheartbeat maxgap49ms. Den kompilerade koordinatkärnan
kördes. Gästfixturen är RV32IM med verklig canvas/input och native store,
inte ett nytt Doom-spelbarhets- eller FPS-prov. Qt-compositor är uttryckligen
UNVERIFIED_OFFSCREEN_SOFTWARE. Hållen-vy-provet kompletterades med prov-ID/
pose-bindning och gav åter PASS; det räknas inte dubbelt. De tre tidsfönstren
ovan är samma cadence-testfall, inte tre unika acceptansfall. Inga kontroller
hoppades över i dessa grupper. Totalt201 unika funktionella fall före de tre
slutliga patchmetadatafallen. Inget testfel återstår i den redovisade gruppen.

Slutlig patchmetadata: `tests.test_app_patch` gav3 PASS på1.157s; färsk separat
Python-import läste dispatch095. Totalt204 unika PASS i de ovan redovisade
grupperna, inga överhoppade fall; återkörningar räknas inte extra. Den synliga
Main-processen återupptogs med musen och observerades I DRIFT med84 neuroner
och14208 behållna steg. Den startades inte om och dess tidigare laddade094
har inte påståtts bli095. Vanlig omstart behövs för att läsa nya källan; den
nya markören i verklig Main återstår att observera efter den omstarten.

Inga användarmodeller skrevs av testen; varje prov använde
ägd ArtifactBudget-scratch och exakt återläsning. De tre renderkörningarnas
299013B-checkpoints rensades med deras ägda temporärkataloger. Tillsammans med
de två native-provens rapporterade57994B/170898B återvanns minst1125931B
uppmätt scratch i just dessa körningar; övriga städade provdata summeras inte
som ett uppmätt totalvärde. Inga råmodeller,
stdout-dumpar, repos eller SDK-kopior behålls; denna kanoniska rapport består.

## Helhetsgranskning av samma geometriska maskin, 2026-12-06

**Ursprunglig avsikt och styrning.** Användaren vill att de nio klotens
gemensamma geometriska tillstånd ska vara datorn: minne, beräkning, lärande,
program, tillväxt och avläsning ska hänga ihop. Efter kvarvarande hack i laddad094
pekade användaren på Minefield, lmtlssss GitHub och ett nytt X-inlägg. Därefter
förtydligades arbetsordningen: förstå hela koden och modellen före ytterligare
uppdelning eller detaljoptimering. Det påbörjade smala parallellspåret stoppades
och dess produktionsändringar återställdes till katalogens094. Ingen ny
programpatch eller generell hastighetsvinst levereras av denna granskning.

**Omfattning och källäge.** GitHub-API inventerade samtliga42 publika personliga
repositories:37 är forks. Att ett projekt finns i profilen betyder därför inte
att det används av Aquarius. Träd inventerades för Minefield, Particleaccelerator,
Softspace, Jolt, Frac, Speedrunpapi, Aquarius, Math, HTTPC och Pricklypair. Djupare
läsning följde deras arkitekturbeskrivningar, tillstånds-/adressformat, centrala
runtime- och GPU-kärnor, återställning, överföring och relevanta bevis. Det är
en granskning av arkitektur och valda exekveringsvägar, inte ett påstående att
varje fil i alla repos eller varje formellt bevis byggts och verifierats.
Externa källor hämtades enbart till sessions-RAM; inga repos, SDK:er, modeller,
servrar eller miners installerades eller kördes.

Publika revisionsankare vid trädläsningen: Aquarius `bc56ff973c1120af27e7dec31812d28b4ac985a3`,
Minefield `e04e133c814e2ceeace3a94bbe0fd7d1ceb50044`, Particleaccelerator
`60766a0a3a07a20076cadbb9b672a3a4fa168485`, Jolt
`1701f66a5aeb517599c93eaa7fb190e9cb8c8f93`, Frac/quattro
`f0685d466737973d9af83d4b7289021484dffc93` och Softspace
`4ed5c53800f42a19201be8167eeefd85446fe194`. Läsning av råkällor och README
skedde mot respektive då aktuell gren. Innehåll kan utvecklas; revisionsankarna
gör jämförelsens tidpunkt tydlig. De är publika källversioner, inte appbehörigheter.

### Sammanhängande bild av vår befintliga maskin

Den gemensamma nämnaren är tillståndet S, med primär XYZ-geometri, aktuella
register och adresserade geometriska sidor. En operation läser de relationer
och adresser den beror på, ändrar S enligt sin regel och ger avläsbara resultat.
Lärande ändrar också S. Visning, validering och lagring är observationer eller
kontroller av denna maskin. Kloten är fördelningen av adressrymden; de ska
inte göras till nio oberoende modeller eller låsas ett klot per datorroll.

```mermaid
flowchart LR
  I[Text, uppgifter, program och kommandon] --> S[Ett gemensamt geometriskt tillstånd]
  S --> F[Tillståndsövergångar med angivna beroenden]
  F --> S
  S --> O[Avläsning, svar och bild]
  S --> V[Kontroll av lärande och tillväxt]
  V --> S
  S --> K[Verifierad sparning och återladdning]
  K --> S
```

Detta beskriver det gemensamma kontraktet, inte att alla exekveringsvägar redan
är förenade till en enda snabb kärna. Följande lästes mot faktisk källkod:

| Del av helheten | Vad som finns i094 | Förhållande till resten |
|---|---|---|
| Gemensam geometri | `RelationCloud.js`, Geometry, LanguageScene | Samma nio poser, individuella lokala punkter och gemensam scen. Adresser strimlas över kloten; hela klot är inte inaktiva bara för att några adresser är lediga. |
| Kodning och avläsning | VolumeGeometry, RotorGeometry, Geometry | Aktuell primärmodell använder36 kodbitar/punkt och16-bitars logiska ord. Direkt ternär relation mellan tre punkter finns också, men är inte hela lärmotorns instruktionsspråk. |
| Faktisk inlärning | GeometricComputer INPUT/HIDDEN/OUTPUT/SGD | Vikter, aktiveringar, RNG och räknare lagras i koordinater. Varje fas avläser dem, gör numerisk semantik och återprojicerar/kontrollerar ändrade punkter. Regeln är fortfarande ett kvantiserat tanh/softmax-nät med SGD. |
| Kunskap och tillväxt | Omni, TrainingPolicy, GeometricWorkbench | Samma nät tränas på flera domäner; sparad kunskap skyddas. Tillväxt är ett jämfört försök, inte automatisk bevisad extra kunskap. Lärregeln omskriver inte själv maskinens program eller geometri-ABI. |
| Program och Doom | RiscV, GuestKernel, `guest/geometry_cpu.c` | Samma modell får CPU-register, en programräknare och geometriskt adresserade RAM-sidor. Doom har en resident WASM-instans tills en faktisk arbetsgräns; register/RAM behålls mellan block. |
| Minne och sparade filer | PagedGeometry, ModelCodec, native ModelStore | Sidor materialiseras vid behov. Checkpoint innehåller exakta koordinater, eventuell filregion och övningsminne; renderbuffertar ingår inte. |
| GPU | GPUClient och befintliga rotor/matris/neural-kärnor | GPU-funktioner finns, men den nuvarande `geometric`-adaptern annonserar endast CPU. En äldre ternär GPU-uppgift är inte automatiskt en GPU-backend för det aktuella XYZ-lärnätet. |
| Laser och Merkle | compiled_focus, incremental_focus, Merkle/Archive, förberedda adressplaner | Kan binda och återanvända stabila beroenden, adresser och oförändrat innehåll. Färska muterbara operander måste fortfarande hämtas korrekt. Hash/adress ersätter inte innehållet. |
| Körning och kommandon | Computer, GeometricWorkbench, ValidationClient/Worker | En synlig START/PAUSA och en maskinlivstid finns. Internt är lärarens pass ännu separata jobb med egna kopior, antagning, resultat och sparbarriär. |
| Visning och mätning | RelationCloud, Dashboard, Clock | Verifierade arbetsbilder visas; att hålla en bild producerar inget nytt arbete. Jobbtid, faktisk bildtakt, SGD, instruktioner och geometriskt/host-minne mäter olika delar. |

**Den centrala luckan.** Gemensam representation och gemensam knapp är inte
hela exekveringsarkitekturen. Lärande, RV32/WASM och äldre GPU-operationer har
olika exekveringsvägar. Lärandet går återkommande igenom full käll-/resultat-
kontroll, kloning, packning, native-ACK och ny passförberedelse. Den globala
maskinens tillståndsförsörjning och observationsgränser behöver därför förstås
tillsammans. Att bara aktivera en extra worker löser inte det kontraktet.

**En verifierad felmatchning i tidigare mätning.** Metadata i användarens
aktuella sparade checkpoint lästes utan att ändra filen: v2,76 neuroner,
kontext16,271375B fil och14 sparade geometriska filsidor. Sidformatet lagrar
3072 Float32 per4KiB logisk sida: dessa14 sidor motsvarar172032B koordinater,
utöver primärscenen. Den tidigare korta76-neuronsfixturen hade noll filsidor.
Den matchade topologin men inte hela användarmaskinens arbetsmängd. Oförändrade
filsidor kan fortfarande ingå i full antagning, kopiering och sparning vid
passgränser. Detta är ett konkret underlag för nästa helhetsprov; det är inte
ensamt bevis för orsaken till varje upplevt hack.

### Hur deras kod håller ihop

Softspace definierar tillstånd S, övergång F, en observationsprojektion pi och
en deklarerad gräns. Aquarius StateContraction bevisar villkor för exakt
reducerad dynamik: `pi(F(s)) = Fbar(pi(s))`, och att nödvändiga utdata kan
rekonstrueras därifrån. En användbar snabbare kärna måste både bevara detta
och faktiskt göra Fbar billigare. Beviset konstruerar inte automatiskt en
snabb godtycklig läralgoritm.
[Beviskälla](https://github.com/aquariuslab/aquarius/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/paper/lean/Aquarius/StateContraction.lean).

Aquarius runtimekontrakt redovisar olika backend-/kodningslägen, verkliga
GPU-/host-buffertar och logiska RAM-grindar separat. `createPassHWordCodec`
kodar konkreta ord och har uttrycklig fysisk bytekostnad. Stacked-kärnan har
både literal reversibel körning och sammansatt exekvering; exempelvis
Fibonacci-matrispotenser och modulära skift kan beräknas som sammansättningar.
Det är dessa angivna operationer och deras beroenden som möjliggör hoppet.
[Runtime](https://github.com/aquariuslab/aquarius/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/engine/runtime/src/contract.ts),
[sammansättning](https://github.com/aquariuslab/aquarius/blob/bc56ff973c1120af27e7dec31812d28b4ac985a3/engine/runtime/src/stackedNativeService.ts).

Particleaccelerator håller partikelbuffertar residenta på GPU och använder
gemensamma händelser och en begränsad ring för observationer. GPU-kärnan kan
fortsätta medan scorer-tråden tar emot ett färdigt resultat. Tysta steg behöver
inte exportera hela tillståndet. Den lästa Metal-koden har en konkret åttaplats-
ring, `MTLSharedEvent`, en separat scorer-tråd och återanvända buffertar. Det är
ett direkt relevant mönster för kontinuitet, med deklarerade gränser och
slutkontroller; inte ett skäl att skapa åtta nya modeller.
[Källa](https://github.com/colony-technology/particleaccelerator/blob/60766a0a3a07a20076cadbb9b672a3a4fa168485/src/pa_unified_cavity.mm).

Minefields citerade X-inlägg beskriver två miljoner Bitcoin-noder på M1/8GB.
Inläggets text kunde läsas via offentlig FxTwitter-metadata, inte direkt från
X-verktyget. Den följda Metal-kärnan allokerar2097152 `uint4`-tillstånd,
utför ARX-övergångar/inverser och reducerar observationsräknare på GPU. Det
visar många små tillståndsinstanser i en dispatch. Den koden är inte i sig
ett belägg för två miljoner separata kompletta Bitcoin-databaser eller lika
många allmänna processorer. Därför kan dess enhetsantal inte jämföras direkt
med våra neuroner, SGD eller Doom-FPS.
[Inlägg](https://x.com/lmtlssss/status/2129515141909840115),
[faktisk kärna](https://github.com/colony-technology/minefield/blob/e04e133c814e2ceeace3a94bbe0fd7d1ceb50044/engines/minefield_softspace_nodes.mm).

Frac håller isär stor adresserbar potential och materialiserade sidor.
`write_elastic_bytes` skapar en faktisk sida vid första skrivningen;
`read_elastic_bytes` ger nollor för frånvarande sidor. XOR-differenser kan
återställa arbetsändringar exakt. Den native väg som lästes kör host-binära
program via `fork/execvp`, och dess transformermatmul gör vanliga FP32-loopar.
Adressgeometri, reversibel återställning och native exekvering behöver alltså
utvärderas tillsammans, med fysisk kostnad för materialiserat innehåll.
[Sidminne](https://github.com/colony-technology/frac/blob/f0685d466737973d9af83d4b7289021484dffc93/frac/src/frac_cavity.cpp),
[runtime](https://github.com/colony-technology/frac/blob/f0685d466737973d9af83d4b7289021484dffc93/frac/src/frac_native_runtime.cpp).

Jolt tillför modellberoenden, expert-/viktsidor, Merkle-identitet och beräkning
på faktiskt laddade tensorer. Den lästa viktplaneraren räknar explicita
GGUF-byteområden; native-testet laddar vikter och anropar ggml CPU/CUDA.
Geometrins Metal-livevy har också en egen tillstånds-/telemetrikärna. I samma
repo anger arkitekturtexten att en full40-lagers native autoregressiv väg
fortfarande är öppen. README, senare experiment och den faktiska anropade
backendvägen måste därför följas tillsammans; en lyckad geometrivy eller
en expertkärna räcker inte för en slutsats om hela språkmodellen.
[Arkitektur](https://github.com/colony-technology/jolt/blob/1701f66a5aeb517599c93eaa7fb190e9cb8c8f93/docs/architecture.md),
[viktplan](https://github.com/colony-technology/jolt/blob/1701f66a5aeb517599c93eaa7fb190e9cb8c8f93/storage/active_weight_plan.py),
[native beräkning](https://github.com/colony-technology/jolt/blob/1701f66a5aeb517599c93eaa7fb190e9cb8c8f93/kernels/ggml/native_shared_e2e.cpp).

HTTPC binder och transporterar gränsobservationer; Pricklypair binder
behörigheter; Speedrunpapi bidrar med exakta referenser/bevis och kompilerade
beräkningsbeskrivningar. De är anslutningar till den gemensamma modellen,
inte automatiskt extra neuroner eller generell beräkningskapacitet. Deras
eventuella återbruk måste utgå från GG:s befintliga Laser/Merkle/ägarskap och
undvika en parallell auktoritets- eller lagringsarkitektur.

### Beslut för fortsatt arbete efter helhetsläsningen

Utgångspunkten är ett gemensamt tillstånd och ett gemensamt beroendekontrakt
för läsning, skrivning, observation, lärande och program. Befintliga förberedda
adressplaner, resident Doom-kärna, sidminne, Laser-beroendebindning och skyddad
checkpoint är återbrukbara byggstenar. Frågan är vilka övergångar som kan
komponeras eller överlappa med oförändrat resultat, var den enda muterbara
ägaren ligger och när en full observations-/spargräns verkligen behövs.

Det innebär först att följa en hel arbetscykel med aktuella sparade filsidor,
indata under drift, verklig träning, tillväxtförsök, avläsning, sparning och
återupptagning. Därefter kan oberoende arbetsmängder schemaläggas parallellt
och konstanta beroenden återanvändas utan att samma tillstånd behöver
återskapas mellan varje del. Den direkta ternära relationen och nuvarande
16-bitars neurala semantik behöver också ett uttryckligt gemensamt kontrakt
om de ska bli samma beräkningsspråk. Att rotera filler eller öka räknare ger
inget sådant kontrakt.

Acceptans ska avse hela maskinen: samma korrekta lär-/programresultat, exakt
återläsning inklusive filsidor, fortsatt input/pause, verkliga nya geometriska
tillstånd och redovisad fysisk kostnad. De mycket stora algoritmspecifika
domän-/sammansättningsmåtten i referensprojekten ska aldrig märkas om till
våra generella instruktioner eller SGD.

**Mätunderlag och arbetsläge.** Den befintliga Qt-fixturen fick endast
begränsad skalär instrumentering för arbets-/valideringshändelser och
rAF-samplad aktivitet; inga extra statuspollningar eller modellarkiv. Ett
094-prov,76 neuroner/context16/4032 punkter utan filsidor, gav6051.1ms,
48.09 ritningar/s,45.45 färska ritningar/s och166.7ms längsta färskglapp.
Resultat angav sequential och noll överlapp. Detta är en begränsad diagnos,
inte ett nytt fullmaskinsresultat eller en förbättring över användarens modell.
Kommandot var `GG_GEOMETRIC_FRAME_HIDDEN=76` i miljön och
`.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -q`.
Den ägda99000B-fixturen rensades. Ett redan påbörjat Workbench-/visningsurval
avslutades med50 PASS; dessa räknas inte som verifiering av den tillbakadragna
parallellkandidaten. Den kandidaten hade dessutom ett ofärdigt timeout-fixturfall
och paketerades inte. Samtliga berörda produktionsfiler är återställda byteexakt
till094; aktuell app observerades faktiskt laddad094 och dess körning
återupptogs efter baslinjen. Bara mätinstrumentering och denna helhetsgranskning
behålls. Ingen omstart behövs för en ny runtimefunktion i denna leverans.

## Patch 084 — responsiv paus med stort geometriskt spel-RAM, 2026-12-05

**Ursprunglig avsikt och fel.** Användaren visar laddad083, fungerande Doom
på några spelbilder/s och mycket lagg när den gemensamma motorn pausas.
Uppgiften är att behålla spelposition och lärande samtidigt som sparningen
slutar blockera gränssnittet. Ingen ny60FPS-vinst ingår i denna uppdatering.

**Fynd.** Native-spararen kör redan i bakgrunden, men JavaScript gick igenom
hela det stora geometriska RAM-minnet synkront vid export, codec-validering,
publicering och bildåterställning. Den primära scenhaken gjorde också extra
fulla kloner/valideringar. G.describe läser bara primärtillstånd/sidstorlekar
och var inte denna full-RAM-flaskhals. En återstående synkron klon hittades
även före importen av den kompilerade exekveringsmodulen och rättades.

**Ändring och oförändrade garantier.** Paged.cloneMemoryAsync äger samtliga
sidarrayer och posen före första yield. Den kör samma fullständiga finite/cube-
kontroll före samma inversprojektion, marginal4 och paddingkontroll, uppdelat
i tidsstyrda arbetsbitar runt4ms. Synkron validering finns kvar. Kombinationer
av sena koordinatfel och ogiltig pose har samma felordning som den synkrona
observatören. Paus/input får riktiga task-gränser via den redan använda
MessageChannel/scheduler-logiken med periodiskt fairness-utsläpp. Varje ägd
kanal stängs i finally, även vid fel och avbrott.

C.cloneModelAsync äger primärscen/vokabulär/maskinmetadata före sidkloningens
yield och återger en ny strikt avläst kopia. Ingen återanvändbar flagga gör
externa muterbara arrayer betrodda. Den kompilerade vägens yttre importgräns
tar endast en privat koordinat-/I/O-snapshot; full kooperativ antagning sker
i kärnans inträde före compile/instantiate/exekvering. Exportens fulla kontroll
och workbenchens oberoende publiceringskontroll är också kooperativa.

Codec äger fortfarande källdata före väntan och bevarar exakt GGMDL001-format,
kanonisk metadata/base64, SHA-256, storleksgränser och flyttalsbitar. Stora
sidsektioner och base64-block behandlas kooperativt med avbrottskontroller.
Ordinarie PAUSA avbryter inte en nödvändig checkpoint; hide/cancel stoppar
framtida arbete. Post-pack/intentspärrar och atomisk native-sparning är kvar.
Avbrott efter redan startad skrivning eller efter ack före publicering är
fortfarande oviss sparning som kräver verifierad återläsning, utan automatisk
omkörning. Ett slutligt framstegsbesked säger att spelet har stannat och att
samma modell/spelposition sparas; det räknar inga extra instruktioner eller
bilder medan kontrollen pågår.

Scenhaken fångar den primära scenen; workbenchen äger och antar arbetsgränsen
asynkront. Bildåterställning läser primärtillstånd och de faktiskt adresserade
bild-/palettcellerna med strikt avläsning i stället för att åter skanna orelaterat
RAM. Stängning antar hela sin ägda modell kooperativt före explicit bortkastning
av spel-RAM och fortsatt lärande. Samma nio poser, modell och checkpoint används.
Inget nytt trådsystem, filformat, gästbinär, avkodat RAM-minne eller cachelager
införs. Vissa avancerade inspektions-/textprovsvägar använder fortfarande
synkron fullvalidering; alla stora gästoperationer påstås inte vara omgjorda.

**Stor pausreproduktion.** Det befintliga Qt/native-harneset fick ett avgränsat
stort gästfall. Ett riktigt RV32IM-program allokerar1 229 sidor genom nonzero-
stores, sedan körs samma verkliga pixel-/tangentbordsloop. Detta ger
15 101 952B XYZ-data och en15 164 946B checkpoint, i nivå med det observerade
Doom-minnet, utan att spela upp ett nytt Doom-benchmarkscenario. En5ms-
heartbeat mäter avbrott genom hela PAUSA, medan native-inläsning och exakt
fortsättning kontrolleras separat. Det fasta acceptanskravet är maxgap250ms.

| Mått |083-baslinjens gamla pausväg|Färdig084-källa|
|---|---:|---:|
|Hela paus-/sparförloppet|19 293,794ms|20 516,494ms|
|Längsta browser-heartbeatgap under pausen|6 959,2ms|116,9ms|
|Heartbeat under pausen|797|1 429|
|Allokerade koordinatsidor|1 229|1 229|
|Checkpointstorlek|15 164 946B|15 164 946B|

Gränssnittets längsta uppmätta avbrott minskade cirka60x i detta par. Hela
sparningen blev inte snabbare; den tog cirka20,5s, något längre än baslinjen.
Detta är enskilda isolerade Qt-prover med användarens Main orörd, inte en
upprepad prestandagaranti eller Doom-FPS. Baslinjens diagnostik mätte paus
och native-antagning och gör inget påstående om verifierad fortsättning.
Den färdiga källans stora fall gav PASS på maxgap<250ms, full native-antagning,
exakt codec-ID efter webbläsaråterläsning, identiskt lärande/övningsminne och
återupptagna riktiga bildrutor från checkpointen, följt av stängning till lärande.
En tidigare kandidat gav168,6ms maxgap och21,099s sparning och passerade samma
krav; efter den sista inträdesklonrättningen kördes fallet om på slutkällan.
Återkörningen är inte ett nytt unikt testfall.

Det vanliga Qt/native-fallet hade exakt32 sparposter,137 riktiga små bilder,
1 644 instruktioner, paus2 550,952ms (befintlig gräns3 000ms) och största
heartbeatgap134,3ms. Alla31 andra filer var byteidentiska genom öppna/stäng/
lär/öppna-cykeln. Båda slutliga Qt-fall PASS på128,110s. Kompositorskärmbild
är fortsatt oprövad och ingen fysisk GPU-prestanda hävdas.

**Kontroller och återskapande.** Berörd kernel/paged/gästcodec/gäst/bildartefakt-
grupp gav63 PASS och en uttrycklig SKIP för original-C-provet som kräver ett
tillfälligt SDK. Kärnans C/WASM/bild är oförändrade; inget nytt SDK hämtades.
Ett felstavat testmodulnamn gav dessutom ett loader-fel i kommandot. Den rätta
modellcodec-gruppen kördes därefter och gav27 PASS. Workbench-grupperna gav
62 PASS på53,728s. Den extra oberoende granskningen hittade ingen försvagad
antagning eller sen modelladoption. Ägarskap, sena korrupta sidor, felordning,
padding, avbrott mitt i kontroll/packning, byteexakt wire samt ordinarie paus,
oviss sparning, köat material och programkontinuitet ingår i regressionerna.

Kör från projektroten på den färdiga084-gruppen:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_kernel tests.test_game_engine_cloud_paged_geometry tests.test_game_engine_cloud_guest_codec tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_guest tests.test_game_engine_cloud_doom
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_guest_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_large_guest_pause_keeps_browser_responsive_and_reloads_exact_checkpoint
```

Baslinjen kördes med samma stora ägda fixtur och den då laddade gamla JS-vägen
i en separat Qt-realm; dess råsnapshot finns inte kvar och siffran är därför
rapportbaserad. Funktionella Node-fall kördes delvis parallellt med varandra,
men inte med de stora Qt-mätningarna. Den sista Qt-paret kördes sekventiellt
utan andra tunga agentprov. Användarens Main kördes inte om eller klickades.

Alla testmiljöer använder ägd ArtifactBudget/TemporaryDirectory och finally-
städning. Baslinjen återvann15 245 158B, första stora kandidaten137 811B,
slutliga stora fallet137 811B och det slutliga vanliga Qt-fallet150 752B.
De stora checkpointfilerna ersattes inom provet av den lilla lärcheckpointen
när spelet uttryckligen stängdes; endast slutlig kvarvarande scratch räknas
i de senare städsiffrorna. Inga råmodeller, bilder, stdoutfiler, SDK eller nya
modellkopior behålls. Endast befintliga källor/tester och denna rapport ändras.
Användarens filer och laddade083 är orörda. Markör/katalog färdigställs efter
funktionsproven; den nya laddade markören ska observeras efter vanlig omstart.

Tre slutliga metadatafall PASS på0,859s; färsk separat import visar disk084.
Sammanlagt157 unika PASS och en uttrycklig optional-SDK-SKIP i denna berörda
grupp. Inget loader-fel lämnas oprövat: det felstavade modulnamnet ersattes
av den riktiga27-fallsgruppen som passerade. Dubbletter och mätomkörningar
räknas inte som nya testfall. Ingen ändring av användarens laddade083 eller
privata checkpoint görs av leveransen. Filkatalogen skrivs och verifieras
efter denna sista notering.

## Patch 083 — Doom öppnas även när arkivets32 poster är fyllda, 2026-12-05

**Ursprunglig avsikt och verifierat fel.** Användaren visar laddad082 och
MODEL_STORE_FULL vid KÖR DOOM; lärandet fungerar men öppningen stoppar maskinen.
En läsning av den verkliga CloudStore-modellkatalogens filantal/storlekar gav
32 modellfiler:30 arkiv och2 checkpoints, totalt1 954 151B. Inga temporärfiler;
gott om ledigt diskutrymme. Detta var arkivets postgräns, inte geometrimätarens
44% eller filbytegränsen256MiB. Ingen användarmodell skrevs eller raderades.

**Orsak och beslut.** Varje v2/v3→v4-gästinstallation behandlades som en
formatmigration och arkiverade den gamla lärcheckpointen. Stängning gav v2;
efter fortsatt lärande gav nästa öppning en ny unik arkivfil. Efter30 sådana
arkiv behövde installationen en33:e post. Samma v2-checkpoint kunde fortfarande
ersättas vid träning, vilket förklarar skillnaden användaren såg.

En uttrycklig gästinstallation är nu byte av arbetsprogram i samma befintliga
XYZ-checkpoint. V2/v3→v4 skapar ingen extra automatisk arkivpost; hela läraren
finns i gästens checkpoint och behålls när spelet stängs. Gammalt CPU-program
ersätts av det uttryckligen öppnade programmet, som vid annan programladdning.
Genuina äldre representationsmigrationer har kvar sina ursprungliga backuper.
Alla tidigare arkiv behålls. Kvoter, filformat, minnesmodell och kärnbinärer
ändras inte. Ingen automatisk rensning eller höjd kvot används för att dölja felet.

Frontend skilde inte heller ett uttryckligt FULL/MODEL_STORE_FULL-svar från
oviss sparning. Just detta native-par uppstår före checkpoint-ersättning och
är nu en verifierad avvisning: kandidaten publiceras inte, befintlig fil och
modell ligger kvar och ett pågående arbete kan fortsätta. ERROR med samma
feltext, FULL med annat fel, saknat svar, okänd kvittens och fel efter ersättning
förblir ovissa och stoppar utan automatisk omkörning. Framgångsrik öppning
rensar den gamla notisen; en avvisad liveöppning förklarar att modellen fortsätter.

**Verifiering.** Native ModelStore och gästcodec:65 unika PASS och en befintlig
Windows-symlink-SKIP. Full postkvot prövas med flera öppna→stäng→ändrat lärande→
öppna-cykler, exakt återläsning, orörda arkiv och verklig bytekvot-FULL utan
ersättning. Äldre fasmigrering behåller exakt backup och dess kvotkontroll.
En första testuppsättning försökte skapa ett separat v3-program vid redan full
kvot och stoppades korrekt av den kvarvarande migrationsregeln. Den fixturen
initialiseras nu före fyllning i en egen ägd katalog; endast detta berörda fall
kördes om och passerade. Acceptanskraven sänktes inte.

Workbench och native-bryggans svarskontroll:63 PASS på61,335s. Den utökade
liveöppningsregressionen täcker fem svarssätt, fortsatt samma ägare och
checkpoint vid känt FULL, åtkomlig öppningsknapp, samt stopp vid okända eller
ovissa svar. Sista text-/knappkontrollen kördes om och PASS på0,667s; det är
samma fall och räknas inte dubbelt.

Det befintliga Qt/native-gästfallet fylldes med exakt32 riktiga sparposter.
Öppning, canvas/tangentbord, material/textprov under drift, paus, exakt native-
och webbläsaråterläsning, stängning, minst64 nya träningsförsök och ny öppning
passerade under samma maskinägare. Antalet förblev32. Alla31 andra filer var
byteidentiska vid gränserna:11 570B arkiv och1 303B annan checkpoint. Det är
små ägda fixturer; användarens filer lästes inte som testdata. Körningen tog
49,509s, gav138 små bilder/1 656 instruktioner, paus2 968ms (befintlig gräns
3 000ms),1 260 heartbeat och största gap165ms. Ingen pausgräns höjdes.
Detta är funktionsbevis med kompilerad koordinatkärna, inte Doom-prestanda
eller verifierad kompositorskärmbild. Ingen ny FPS-vinst hävdas i083.

Återskapa från projektroten på den färdiga083-källan:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_model_store tests.test_game_engine_cloud_guest_codec
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_checkpoint_bridge_keeps_one_effect_and_fences_unknown_or_late_replies
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint
```

Alla testmiljöer använder ägd ArtifactBudget/TemporaryDirectory och städas i
finally. Qt återvann150 752B. Inga råmodeller, stdoutfiler, SDK eller nya
modellkopior behålls; bevisen är rapportbaserade efter städning. Användarens
32 modeller och Main lämnades orörda. Vanlig omstart behövs för att den laddade
Python-backenden ska använda den ändrade arkivpolicyn. Patchmarkör och katalog
färdigställs efter funktionskontrollerna; laddad083 ska observeras efter omstart.

Slutlig separat import visar disk083; tre metadatafall PASS på1,187s.
Sammanlagt132 unika PASS och en uttrycklig befintlig Windows-symlink-SKIP.
Rerun av rättad fixtur och extra textkontroll är inte nya fall. Oberoende
slutgranskning hittade ingen FULL-väg efter checkpoint-ersättning och inga
kvarvarande blockerare. Användarens Main är fortfarande dess laddade082;
ingen083-observation i Main påstås före vanlig omstart. Filkatalogen skrivs
och verifieras efter denna sista notering.

## Patch 082 — rasterarbete i samma geometri och minne efter behov, 2026-12-05

**Ursprunglig avsikt.** Få den redan arbetande geometriska datorn att anpassa
kapacitet efter arbetet och köra det verkliga Doom-spelet snabbare. Samma nio
klot, lärande, STARTA/PAUSA och checkpoint ska bestå. Målet60Hz är kvar och
har inte uppnåtts. Denna uppdatering visar en begränsad faktisk vinst; den
visar inte att det kombinatoriska tillståndsantalet är beräkningshastighet.

**Fynd och genomförande.** De normala texturkolumnerna/bildremsorna gjorde
skalära RV32IM-pixelsteg med många geometriska PC/registeravläsningar. De två
exakta slingorna i SHA-verifierade PureDOOM byts vid byggnad mot ECALL9/10.
Den befintliga koordinatkärnan gör ett avgränsat rasterarbete per anrop.
Textur, färgtabell och destination läses/skrivs fortfarande ur XYZ-minnet;
ingen beständig avkodad RAM- eller registerspegling införs. Full ursprunglig
C-kod finns kvar i byggnadens alternativa scalargren. Ingen fysisk GPU-kärna
eller separat modell införs, och Doom-logiken körs fortsatt av gästprocessorn.

Kolumnbeskrivaren har6 u32-ord och högst200 pixlar; span har8 ord och högst320.
Beskrivaren läses före första skrivning. Källa/färgtabell/destination får
överlappa och följer då färsk sekventiell läsordning. Gränser, räknaröverflöde,
nollarbete och uint32-varvning prövas. Ett anrop räknas som exakt en pensionerad
ECALL-instruktion. Separata48-bitars geometriska räknare i device82..87 anger
verkliga pixlar och rasteranrop. De visas även på JS-referensvägen och summeras
exakt en gång när nytt material ger en intern spar-/fortsättningsgräns.

En regulator skattar kostnaden från slutförda instruktioner/pixlar och faktisk
kärntid, inte begärd blockstorlek. CPU-block128..131072 och pixelblock256..65536
anpassas högst2x per observation mot8ms, med paus/input efter ett helt steg.
Pixelgränsen kan överskridas av högst ett avgränsat320-pixelsanrop. Det är
automatisk schemaläggning, inte neural upptäckt av en ny processor eller en
garanti för en viss Hz. Tidigare workbench-livstid och verifierad sparning består.

WASM startar nu med4MiB i stället för en statisk64MiB-arena. Varje faktiskt
berörd logisk4KiB-sida får12KiB XYZ-backing; WASM växer i64KiB-steg, max128MiB.
Logiskt RAM är fortsatt16MiB. Återkonfigurering återanvänder sidplatser och
nytagna arrayvyer följer minnesväxten. Filformat och native64MiB-filgräns ändras
inte. Mer möjligt adressutrymme eller fler tillstånd räknas inte som lagrad data.

**Matchat verkligt spelprov.** En sekventiell baslinje/ny-körning användes,
båda med28 inre neuroner, samma installerade WAD, samma nya schemaläggare,
60 bildleveranser och10 skriptade tangentbordshändelser. Användarens Main
med gammalt Doom var fortsatt igång, men inga andra agentkompileringar eller
tunga funktionsprov kördes samtidigt med paret. Det är ett par på en belastad
dator, inte upprepade isolerade medianer. Alla tider nedan är väggtid.

| Mått | Baslinjens gamla bild/kärna | Ny bild/kärna |
|---|---:|---:|
| Totalt, inklusive uppstart och slutlig export/admission |71,915208s|59,852112s|
|59-bilders fortsättningsoperation, inklusive export/admission|36,633558s|24,946528s|
|Kärntid i fortsättningen|22,628417s|14,271214s|
|Första till sista bildcallback, inklusive intern export/återinläsningslucka|44,449260s|32,819045s|
|Callbacktakt59 intervall / tiden ovan|1,32736Hz|1,79774Hz|
|Verkliga pensionerade RV32IM-instruktioner totalt|41 367 064|31 343 280|
|Verkligt rasterarbete|0|586 529 pixlar /13 036 anrop|
|WASM-arena, slut|67 108 864B|17 367 040B|

Fortsättningen ger cirka1,47x högre genomströmning, hela provet cirka1,20x.
Kärntiden ensam är cirka1,59x bättre; det är en snävare mätomfattning.
WASM-arenan minskar cirka74,1%; detta är inte total process-RSS eller sparfil.
Båda har1229 sidor,5 033 984B logisk payload och15 101 952B XYZ-data.
Första bilden, sista bilden och bilden före/efter rörelse matchar de tidigare
strikta referenserna exakt, med noll traps och oförändrade lärda parametrar.
Den vanliga RAM-diagnostiken med exakt samma nya bild gav samma60-bilders
slutresultat och31 343 280 instruktioner (3,366s). Den delar ISA-avkodare och
är en diagnostisk bildreferens, inte en oberoende ISA-validering eller maskinväg.

Många av dessa60 bilder är meny/melt-övergångar som den nya texturenheten inte
accelererar. Stadig E1M1-takt efter övergångarna har inte isolerats. Callback-
tiden inkluderar en intern export/återinläsning efter första bilden; den ska
inte presenteras som användarens stadiga spel-FPS.3D-renderingens Hz räknas
fortsatt separat. Ingen60Hz- eller Aquarius-seger hävdas.

**Oberoende kontroll och gränssnitt.** De två fullständiga, exakt pinnade
ursprungliga C-funktionerna extraherades ur det verifierade källhuvudet.
Ett scalar- och ett bulk-RV32IM-program fick samma12 kolumn- och12 spanfall,
inklusive negativa/varvande fraktioner. Båda kördes genom koordinatkärnan;
hela320x200RGBA-bilden var byteidentisk och bulk pensionerade färre verkliga
instruktioner. Separata byte-RAM-orakel och JS/native-XYZ-paritet täcker
alias, caps, sidgränser, räknaroverflow, hela slice-gränser, aktuell minnesvy,
tillväxt och återkonfigurering.18 unika native/artifact/original-C-fall PASS.
Original-C-fallet är opt-in och kördes med det tillfälliga verifierade SDK:t;
vanlig körning visar dess uttryckliga SDK-SKIP, som inte räknas som en extra PASS.

Den berörda gäst/workbench/bildartefakt/Qt-gruppen gav41 PASS. Efter sista
metrikkompletteringen kördes15 berörda JS-gästfall om:15 PASS. Ett utökat
befintligt workbenchfall visar att riktiga rasterräknare summeras exakt över
materialcheckpoint och fortsatt program: PASS. Återkörningar räknas inte dubbelt.
Qt/native-fixturen verifierade canvas/tangentbord, compiled-kärna, en-klick-start,
nytt material och textprov under drift, exakt sparning/återladdning och
stängning till fortsatt lärande. Paus727ms,332 heartbeat, största gap113ms.
Detta är ett litet gränssnittsprogram, inte Doom-prestanda. Kompositorskärmbild
är fortsatt oprövad. Oberoende kodgranskning hittade inga kvarvarande blockerare.

Ett första byggförsök fick stdin-EOF och städades före omtag. Original-C-harnes-
sets första kompilatorflagga avvisades och byttes mot den befintliga verifierade
flaggan; ett dubblerat JS-importnamn i det utökade testet rättades före PASS.
Ingen av dessa felkörningar gav en prestandasiffra eller sänkt acceptanskrav.

**Återskapa aktuell082-källa från projektroten.**

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_kernel tests.test_game_engine_cloud_guest tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_cloud_doom
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --reference-doom-probe --seconds 120 --reference-frames 60
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 150 --exercise-level --hidden 28
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_flat_dashboard_tabs_real_telemetry_and_theme
```

Vanlig artefaktkontroll binder nuvarande C/WASM/bild till byggmanifesten.
Original-C-provet använder `GG_RASTER_C_COMPILER` och `GG_RASTER_C_HEADER` som
pekar in i en ägd tillfällig verifierad byggmiljö under körningen. De extra
bevisen är därefter rapportbaserade. Baslinjens tidigare binär/källögonblick
är också rapportbaserad efter städning; aktuell källbyggnad är inte dess kopia.

**Lagring och leverans.** Byggscratch358 943 420B och det tidigare EOF-försökets
309 094 084B städades i finally: sammanlagt668 037 504B återvunnet. Qt städade
253 138B. Spelproberna behöll inga råmodeller, bilder, stdoutfiler eller egna
checkpoints. Ingen extra kompilator, cache eller upstream-källkopia behålls.
De fem nödvändiga runtimeartefakterna inklusive licens är tillsammans617 265B.
Endast befintliga källor, testhjälp och denna kanoniska rapport uppdateras.
Användarens Main, aktiva WAD och checkpoint har inte skrivits av denna uppgift.

Efter vanlig omstart måste redan laddat gammalt Doom uttryckligen stängas och
öppnas igen för att använda den nya bilden. Ett sparat gammalt program fortsätter
kompatibelt; spelkod och position skrivs inte om i hemlighet. Lärt tillstånd är
kvar när spelet stängs. Slutlig patchmarkör och filkatalog färdigställs efter
de berörda funktionskontrollerna; laddad Main-markör verifieras efter omstart.

Tre slutliga metadatafall PASS på0,821s; färsk separat import visar disk082.
Sammanlagt62 unika berörda fall har passerat, inklusive det separat körda
opt-in-C-fallet; återkörningar och benchmarkloopar räknas inte som nya fall.
Användarens redan laddade081-process har inte startats om och påstås inte
ha laddat082. Filkatalogen skrivs och verifieras efter denna slutnotering.

## Patch 081 — kontinuerlig maskin och arbete under drift, 2026-12-05

**Ursprunglig avsikt.** Maskinen ska vara igång som en dator. Ett klick eller
en text ger den arbete; användaren ska inte manuellt stoppa och starta hela
modellen för varje funktion. Samma nio klot och inlärda tillstånd ska bestå.

**Fynd och ändring.** Tidigare `loadDoom()` krävde idle, huvudkontrollern
behandlade varje start som en separat ägare, och material under obegränsat
gästprogram låg köat fram till manuell paus. En yttre workbench-körning äger
nu livstiden medan de befintliga operationerna utför arbete inuti den.
Ingen ny modell, filtyp, flik, virtuell minneskopia eller neurallärregel införs.
Öppna/stäng är en sammanslagen önskad gäststatus; material använder befintlig
begränsad kö; en textfråga äger endast fyra token-ID:n (8B). Återgång till
lärande och återupptaget gästprogram kräver ingen ny STARTA-gest.

Paus, dold vy, deadline och sena callbacks granskas separat från ett internt
arbetsbyte. Avsikten kontrolleras efter asynkron packning och direkt före
native-anropet. Startad skrivning inväntas vid normal paus; tvingat avbrott
bevarar tidigare osäkerhetsregel och ger ingen automatisk omkörning.
Redan mottaget material sparas även vid paus mitt under en avbruten läsning
eller fråga. Ett avslutat/trappat ändligt program gör ingen tom omkörningsloop.

**Verifiering och omfattning.**20 controllerfall och10 befintliga vyfall PASS.
Workbenchen gav61 unika PASS (40 vanliga,21 gäst-/kommandofall) på50,095s.
Granskningen hittade och rättade både post-pack-racet och ett faktiskt
durabilitetsfel: PAUSA under en väntande assetläsning kunde lämna accepterat
material endast i RAM. Oberoende reproduktion på slutkällan gav pending0,
revision1 efter återöppning, exakt en skrivning och ingen sen gästinstallation.
Detta är granskningsbevis, inte ytterligare ett permanent testfall i totalsumman.

Två slutliga Qt/native-fall PASS på22,585s. Det utökade gästprovet klickade
faktiska knappar, läste riktiga canvaspixlar och skickade tangenttryck genom
den kompilerade koordinatkärnan. Det visade en-klick-start, öppning under
lärande, native-sparad materialrevision före manuell paus, PROVA under spelet,
oförändrade lärda parametrar vid stängningsgränsen, exakt CPU/checkpoint-reload,
stängning till fortsatt lärande och ny öppning under samma ägare. En5ms-
observation upptäckte ingen ägarförlust mellan operationerna. Global paus tog
891ms; heartbeat hade338 slag och största gap103ms. Det andra provet bevarade
exakt återladdning och fortsatt lärande (64→128 behållna steg).

Det är ett isolerat Qt/native-gränssnittsprov med ett litet riktigt exekverat
RV32IM-fixturprogram, inte nytt Doom-spelprov, FPS-resultat eller språkmodell
på GPT-nivå. Separat kompositorskärmbild är fortfarande oprövad. Inga nya
påståenden om spelhastighet görs. Användarens Main och checkpoint ändrades inte.

Återskapa den berörda gruppen från projektroten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_guest_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -v
```

Källversion är den färdiga081-gruppen. Råprov är rapportbaserade efter
städning. Node-fixturerna använder RAM och ägd ArtifactBudget-scratch utan
bevarade modeller/stdoutfiler. Slutliga Qt-fall städade245 570B respektive
57 998B (sammanlagt303 568B). Inget extra SDK eller testkällträd behålls.

Tre metadatafall PASS och färsk separat import visar disk081. Totalt96 unika
PASS i denna berörda grupp; återkörningar/granskningsprober räknas inte som
nya testfall. Den redan körande Main-processens markör ändrades inte och081
har inte påståtts observerad där före vanlig omstart. Filkatalogen skrivs och
verifieras efter denna notering.

## Patch 080 — responsiv körning, mätning och sparning, 2026-12-05

**Avsikt.** Samma nio klot och samma inlärda modell ska kunna arbeta medan
visningen går mot60Hz. Ingen ny modellväljare eller uppdelad användarprocess.
Fler möjliga positioner räknas inte som utförda instruktioner eller extra RAM.

**Levererad mekanism.** Träning/tillväxt använder samma geometriska kärna i en
ägd modulworker: högst64 uppdateringar per gren, positiv15s-jobbgräns,
synkron paus/terminering och separat antagning av koordinater/resultat i
föräldern. Befintlig retention och en enda checkpoint avgör vad som behålls.
En avgränsad bakgrundskö behandlar en transportpost i taget; föräldern tar
inte emot en färdigavläst observation som auktoritet från workern. Den skapar
observationen själv under full koordinatkontroll och lånar sedan dess ägda
arrayer till visningskopian. Kända transport-/observationsarrayer ingår i
RAM-proxyn; JS/runtime och övrigt arbetsminne är fortfarande extra kostnader.

Bildschemat respekterar30/60/120Hz-målet. En överhoppad12/30Hz-aktivitetspuls
får inte skjuta upp nästa färska tillstånd; försenade callbacks ger ingen
syntetisk upphämtningsserie. Själva gränssnittstexten uppdateras högst10Hz
medan numeriska räknare är fullständiga. Renderade bilder och nya avlästa
geometritillstånd är separata räknare. Ingen dekorativ rörelse räknas som SGD.

Native sparning kör en enda redan begärd ModelStore-operation i en ägd tråd.
START/POLL använder en kort separat låsning; full filkontroll, kvoter,
processlåsning och atomisk ersättning är oförändrade. Ett accepterat skrivjobb
återförsöks aldrig. Felaktiga/gamla/förbrukade svar kan inte adopteras.
30s-gränsen omfattar även utebliven callback; sen kvittens återstartar inte
pollning. Timeout/avbrott efter anropad skrivning förblir osäker sparning,
inte ett påstående att en atomisk skrivning har avbrutits. Avstängning stänger
jobbantagningen. Ägda testtrådar förenas före scratchstädning.

**Fysiska delkostnader.** Full native primärantagning av en2304-punktsfil
(20 neuroner) mättes i fem alternerande varma par: median30,20ms skalärt mot
5,39ms vektoriserat (~5,6×). Separat hjälpfunktionsgranskning gav~9,5×;
det är olika mätomfattningar. NumPy följer ordnad Float64-aritmetik och den
ursprungliga Float32-observationen. Ursprunglig4×-marginal kvarstår. Små fall,
saknat NumPy, osäkra gränser och fel går via den bokstavliga skalära läsaren.
Oberoende kontroll omfattade16 ordmappningar,12 semantikfall och258 närliggande
Float32-gränsfall utan avvikelse eller svagare antagning.

**Bildmätning.** Ett korrekt GIL-frisläppande Qt-eventloopprov under normal
träning mätte302 verkliga GL-bildritningar/6,0237s (~50,14Hz),260 nya tillstånd
faktiskt ritade (~43,16Hz),450 antagna publikationer (~74,70/s),512 SGD-steg,
sju pass och fyra verifierade checkpoints. Högsta native GUI-slot1,57ms;
arbetet i bakgrundstråden är fortfarande fysisk beräkning och fil-I/O.
GL-enhet: ANGLE/AMD Radeon/D3D11, canvas653×383,DPR1. QtQuick-föräldern är
offscreen/software. Detta är inte användarens laddade Main, en isolerad fysisk
GPU-mätning eller Doom-FPS. Den strikta gränsen minst55 faktiska och55 färska
ritningar/s klarades **inte**.60Hz är ännu ett öppet mål.

Slutlig normal återkörning gav278 ritningar/6,0297s (~46,11Hz),227 färska
ritningar (~37,65Hz),421 publikationer (~69,82/s),704 SGD-steg, tio pass och
sex checkpoints. Högsta native GUI-slot6,31ms. Utfallet46–50Hz är därför ett
uppmätt intervall från dessa två körningar, inte stabil60Hz. Funktionellt PASS
för ritningsräknare, inlärning, korrekt antagning, paus och städning ska inte
förväxlas med den separata strikta60Hz-acceptansen som förblir underkänd.

Ett första asynkront prov använde QTest.qWait, som behöll Python-GIL och
orsakade sekunder av artificiell skrivar-/publikationssvält. Det ersattes
med samma GIL-frisläppande QEventLoop.exec-princip som normal appkörning.
Acceptansgränsen ändrades inte. En separat RAM-instrumenterad diagnossidas
publiceringslucka gav inte jämförbar FPS och används inte som prestandabevis.

**Förkastat gästförsök.** Instruktionslokal återanvändning av avlästa primära
punkter gav14–19% bättre småprov med byteidentiska koordinater. Det större
spelet styrde beslutet:60 E1M1-bilder,41 367 064 instruktioner, tio
tangentbordshändelser, noll traps och exakt sparning/64-instruktionsfortsättning
passerade, men59-bilders fortsättningen tog27,39s (~2,15 spelbilder/s), mot
historiskt24,21s i079. Totalt88,77s inkluderade35,40s checkpoint-QA.
Detta var ingen matchad före/efter-prestandajämförelse och gav ingen säker
spelvinst. Försöket drogs därför tillbaka; leveransen behåller den exakt
källbundna079-kärnan och samma gästformat. Ingen60Hz-spelvinst hävdas.

**Återskapa.** Kör från projektroten med installerade Node/Python/NumPy:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_clock tests.test_game_engine_cloud_validation tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_model_store tests.test_game_engine_cloud_guest_codec tests.test_game_engine_cloud_store tests.test_chat_shutdown tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_checkpoint_bridge_keeps_one_effect_and_fences_unknown_or_late_replies -q
$env:GG_REQUIRE_GEOMETRIC_60HZ='1'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -v
Remove-Item Env:GG_REQUIRE_GEOMETRIC_60HZ
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 180 --exercise-level --checkpoint-qa
```

Den sista kommandoraden kör levererad079-kärna efter återställning; det
förkastade C-försöket behålls inte som en extra motor. Ovanstående spelprov
är rapportbaserat efter städning, inte ett bevarat återspelbart råbevis.
Spel-QA städade43 638 509B, första byggförsöket410 519 583B inklusive SDK.
Endast denna korta kanoniska rapport och berörda funktions-/regressionstester
behålls. Användarens checkpoint, aktiva WAD och Main-process är orörda.

Återställningen verifierade exakt079-C-källa och byggde71 253B WASM med samma
pinnade kompilator och strikta flyttalsflaggor. Råfilens digest skiljer sig
(DWARF-sökvägssektioner); manifestet binder ärligt till den återbyggda filen,
inte den historiska binären.14 arkitektur-/gränsfall passerade efter bygget.
Det slutliga ägda SDK-trädet410 407 846B städades också. Ett misslyckat försök
att kräva historiskt byteidentisk byggfil städades, men dess storlek noterades
inte; det räknas inte som ett godkänt prov eller en extra prestandamätning.

Slutkontroll:195 upptäckta kärn-/worker-/workbench-/native-/transport-/shutdown-
fall gav194 unika PASS och en befintlig Windows-symlink-SKIP efter rättning av
en föråldrad shutdown-fixtur som saknade redan befintliga hostattribut. Bara
dess fyra berörda fall återkördes. Därutöver14 gästkärnfall och fyra verkliga
Qt/native-fall PASS. Inga återkörningar räknas dubbelt. De separata strikta
bildtaktsförsöken och det förkastade gästbygget är fortfarande redovisade som
underkända/ej levererade, inte dolda i totalsumman.

Tre patchmetadatafall PASS och färsk separat import visar disk080: totalt215
unika funktionella PASS och en uttrycklig SKIP i den berörda gruppen. Detta
innebär inte godkänd60Hz-acceptans. Ingen omstart av användarens Main gjordes;
dess redan laddade079-markör har inte påståtts ändrad. Filkatalogen skrivs och
verifieras efter denna slutnotering. Rapporten är under1MiB; inga råmodeller,
stdout-dumpar eller extra SDK behålls.

## Ursprunglig Aquarius-granskning

Granskad 2026-12-04. Fryst källversion:
[ef8d250, Paper 1.9.0](https://github.com/aquariuslab/aquarius/commit/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1).
Detta är en genomgång av projektets centrala exekveringskedjor och påståenden,
inte en fullständig säkerhetsgranskning av varje fil eller en oberoende
replikation av hela motorn. Inga Aquarius-installationsskript kördes.

## Ursprunglig avsikt och vad vi fann

Användarens avsikt är en virtuell dator där samma nio klots positioner,
orienteringar, rörelse och inbördes kopplingar bär både information och
beräkning. Fysisk GPU och RAM ska användas så effektivt som möjligt för denna
grund. Bilden av snurrande discobollar beskriver tillståndets form; det
kvarvarande konstruktionsproblemet är vilken övergångsregel som gör ett
bestämt program av rörelsen.

Aquarius innehåller konkret kod för en sådan virtuell maskin: geometriskt
kodade register och minnesord samt definierade övergångsregler. Därutöver
finns en annan exekveringsväg som räknar direkt på ett reducerat tillstånd.
Vissa operationer kan då sammansättas exakt och slippa många mellanlägen.
Det är ett användbart arkitekturspår för GG. Det redovisade materialet visar
inte att valfri virtuell rörelse ger godtycklig kostnadsfri beräkning.

## Granskningens omfattning

| Del | Faktiskt granskat | Kvarvarande gräns |
|---|---|---|
| Källversion | GitHubs kompletta rekursiva träd, 605 poster, ej trunkerat; utvalda källfiler vid den frysta revisionen | Alla 605 poster har inte fått semantisk rad-för-rad-granskning |
| CPU och minne | RV32-manifest, WGSL-grindar, latchar, kodning, RAM, drivrutin och runtimeadapter | Hela Linux-/Doom-körningen har inte reproducerats |
| Optimering | Kompilator, kontraktionsvillkor, descriptorbyggare, CUDA literal/fused och jämförelsekvitton | T4-/M1-prestanda är projektets publicerade mätningar |
| Formella resultat | Centrala satser och antaganden; alla 19 Lean-filers innehåll kontrollerat mot publicerat kvitto; 159 deklarationsposter | Lean-kärnan har inte körts om lokalt |
| Fysisk prototyp | Prototyprapport, CAD-status, simuleringsantaganden | Ingen fysisk safir-/vattenmaskin verifierad av oss |
| Modellminne | Softspace-utkast och relaterade publicerade modellartefakter | Ingen komplett stor språkmodell körd från enbart ett litet geometripaket |
| Verktygsprov | Separat redovisning nedan | Ett eget avgränsat prov är inte hela Aquarius |

Webbverktyget kunde inte konsekvent öppna alla live-sidor. Källgranskningen
kompletterades med begränsade direkta läsningar av offentliga original och
versionsbundna GitHub-filer. Ingen inloggning, publicering eller kontoändring
ingick. Äldre videogranskning finns i GAME_ENGINE_ARCHITECTURE.md; videorna
spelades inte om i denna omgång och deras ljud analyserades inte här.

Researchsidans register innehåller följande 13 poster. Dess statusord är
projektets egna; de ersätter inte granskning av respektive underlag.
[Register](https://aquariuslab.org/research.json).

| Register-ID | Publicerad status | Fördjupning i denna genomgång |
|---|---|---|
| paper | proved | PDF, Lean-kvitto, antaganden och versionsjämförelse |
| matched-width-speed | measured | LUT-/kretskontraktion, råkvitton och kontrollimplementation |
| frequency-channels | measured | Pass C–H, avläsningsmarginal, alfabet och minnesjämförelse |
| aq-array | measured | Headless dator, runtime och kapacitetsgränser |
| visualizer | measured | Bildmotor jämfört med faktisk exekveringsväg |
| riscv-boot | measured | Bootkvitto, kontrollimplementation och versionsursprung |
| engine | measured | Literal/fused, kompilator, ABI och kopplingsregler |
| particle-compute | measured | Historiska Pass C/D och registerbaserad beräkning |
| aquarius-mark | measured | Webbbenchmark, CLI och länkade reproduktionsunderlag |
| energy-bench | measured | Uppgift, nämnare, residens och energiredovisning |
| prototype | simulated | Historisk rapport, CAD, simulering och DOI-version |
| epfl-round-two | submitted | PR 101 och dess verifierings-/granskningsstatus |
| epfl-round-one | submitted | PR 97 och dess verifierings-/granskningsstatus |

Den separata [länktäckningen](aquarius-research-link-coverage-2026-12-04.json)
skiljer full hämtning från semantisk läsning och följer relevanta barnkällor.
Kataloggranskning betyder inte att varje fil i katalogen lästs, och kontroll
av kvitton är inte samma sak som en omkörd mätning. Alla 45 PDF-sidor
textskannades, med riktad argumentgranskning av utvalda sidor.
Slutläget för de 38 direkta adresserna är 25 READ, åtta PARTIAL och fem ALIAS,
utan väntande eller blockerade adresser. Därutöver redovisas 37 barnkällor
och sju PDF-bilagor. Bibliografiernas alla transitiva länkar och varje stor
nätlista ingår inte i en fullständig semantisk granskning.

## Hur datorns delar faktiskt finns i koden

### Tillstånd, grindar och instruktioner

RV32-IR beskriver 28 699 kombinatoriska NAND-grindar och 1 621 latchar.
Register, programräknare, ALU, minneskontroll och avbrott är specificerade
delar av nätverket. Det är ett konkret programformat och en processorstruktur.
[IR-manifest](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/fixtures/rv32-ir/manifest.json).

I A0-WGSL-vägen utför `run_a0_fused_step_h` en cykel med avkodning,
fetch/pre/post-LUT:ar, RAM/MMIO, latchuppdatering och återkodning. LUT-koden
bildar ett ingångsindex och väljer en bit ur en sanningstabell. Latcharna
uppdateras genom explicit bitvis logik. Resultatet lagras som koordinater.
Samma väg räknar raderade latchbitar; den är inte automatiskt helt reversibel.
[CPU-kärna](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/kernels/wgsl/rv32_particle_a0_pass_h.wgsl).

A10:s carry-trit har tre nivåer i grindmodellen. Det innebär inte att hela
RV32-processorn eller dess program har blivit ternära: den maskinen använder
booleska grindvärden och 32-bitars register.
[Trit och grindmodell](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/src/junction.ts).

Detta innebär att rörelsen kan representera och bära utförda logikövergångar.
Den lästa implementationen gör inte fri rotation till en NAND-grind utan den
angivna GPU-regeln. En snurrande punkt som aldrig påverkar ett läsbart
beräkningsresultat tillför inte i sig användbart utfört arbete.

### RAM och cache

I den granskade Pass H CPU-vägen ligger minnet i GPU-storagebuffertar.
`ParticleWordH` innehåller fem Float32-koordinater och ett Uint32-steg: 24 byte
för ett 32-bitars gästramord i just denna implementation. Ord avkodas när de
läses; en adresserad muxstig väljer efterfrågat innehåll. Minnet allokeras i
sidor. Det är verkligt fysisk buffertlagring, trots det geometriska formatet.
[Drivrutin och buffertar](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/src/browser/webgpuRv32Driver.ts).

De mycket stora logiska RAM-grindnäten behöver därmed inte materialiseras i
sin helhet vid varje läsning. Detta påminner om implicit representation,
adressering och selektiv beräkning. Ett logiskt nätverks storlek är inte dess
antal oberoende lagrade bitar. Cache och återbruk måste fortfarande ha
identifierade värden, livslängder och faktisk minneskostnad.

### Beräkning och bild skiljs uttryckligen åt

Runtimeadaptern skiljer `webgpu-wgsl`, `cpu-fp32-particle` och
`cpu-ir-reference` från renderingsvalen WebGPU/WebGL/ingen rendering.
En snygg bild visar därför inte ensam vilken backend som räknade.
[Runtimekontrakt](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/src/browser/browserRuntimeAdapter.ts).

Det exakta exekveringsursprunget för det länkade Dense-Aquarius/Doom-klippet
är fortfarande okänt. CPU-källkod, Linux-demonstration och ett Doom-klipp får
inte automatiskt behandlas som samma verifierade körning.

## Den mest användbara matematiska mekanismen

Låt S vara geometriskt tillstånd, F dess övergång, och D avläsningen. En
reducerad representation Q är användbar när en projektion π bevarar de
beroenden som nästa steg och avläsningen behöver:

```text
π(F(s)) = F̄(π(s))       D(s) = D̄(π(s))
```

```mermaid
flowchart LR
  I[Indata] --> E[Koda] --> S[Geometriskt tillstånd S]
  S --> F[Geometrisk övergång F] --> S2[Nytt tillstånd]
  S2 --> D[Avläsning] --> O[Utdata]
  S --> P[Projektion π] --> Q[Kompakt tillstånd Q]
  Q --> B[Verifierad reducerad övergång] --> Q2[Nytt kompakt tillstånd]
  Q2 --> D2[Samma avläsningsresultat] --> O
```

A0 anger villkor för denna ekvivalens. Beviset ger inte automatiskt en snabb
algoritm för varje reducerad funktion. Filen innehåller också
`A0_irreducible_incompressibility`: vissa övergångsfamiljer tillåter ingen
icke-trivial exakt linjär komprimering enligt dess antaganden. Detta är ett
viktigt konstruktionsvillkor för vår motor.
[StateContraction.lean](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/StateContraction.lean).

### Vad ett mycket stort antal steg betyder

För ett konstant modulärt skift går slutläget att skriva

```text
x(k) = (x(0) + ((k mod m) · (d mod m)) mod m) mod m
```

Aquarius descriptorbyggare räknar sådana effektiva skift före GPU-dispatch.
Fibonacci använder dessutom en sammansättningsregel med matrispotenser.
Detta kan representera slutresultatet efter 10^15 steg utan 10^15 separata
instruktioner. Stor logisk tidsrymd och faktiskt exekverad instruktionstakt är
olika mått.
[Descriptor och ABI](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/src/browser/stackedCapacityAbi.ts).

Kompilatorn samlar kompatibla operationer och bryter kedjan vid observationer,
oförenliga parametrar eller operationer som behöver vanlig värdexekvering.
Den har en explicit värdväg för sådant som inte kan sänkas till specialkärnan.
[Kompilator](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/src/aquariusCompiler.ts).

Registret avvisar bland annat godtyckliga sekventiella RV32-strömmar och
databeroende gränser för just denna sammansättning. Dess formulering om jämna
skift behöver precision: addition med jämnt skift är fortfarande reversibel;
det är den särskilda multiplikativa konjugationen till deras fasta swirl som
kräver udda stride. Icke-coprima kanaler kan också ha reversibla skift, även
om projektets valda CRT-isomorfi kräver parvis coprima moduli.
[Villkorsregister](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/src/browser/commutationRegistry.ts).

## Vad mätningarna stödjer

Följande är projektets kvitton, inte våra omkörda hårdvarumätningar.

| Avgränsat prov | Redovisat utfall | Betydelse för GG |
|---|---|---|
| T4 LUT3-Fibonacci | 1,11–1,14 gånger matchad bitvis native | Färre instruktioner och bättre registerutnyttjande kan ge en verklig vinst |
| T4 stacked, 1 048 576 element | Varma residenta GPU-kärntider: 0,4902 ms; algebraisk native 0,2641 ms; bit-sliced native 2,0445 ms | Cirka 4,17 gånger den ena kontrollen men långsammare än den algebraiska; allokering och överföringar tillkommer |
| M1 RV32, en motor | Metal-GPU: 16 022,9 instr/s i ett 200-instruktionsprefix; CPU C-bitnetlist: 126 417 instr/s från hela bootkörningen | Redovisat negativt resultat med olika mätfönster; inte en likadan fullständig bootmätning |

T4-stacked-raden anger själv att en RV32-gäst inte kördes på GPU i just det
provet. Kernel-, överförings- och heljobbstider måste särskiljas.
[T4-kvitto](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/receipts/STACKED-CUDA-V2-023.json).

Projektets native-register redovisar både vinster och negativa resultat och
anger att generella magnitudvinster mot lika stark native ännu inte är
etablerade. Jämförelse med packat heltalsminne kan också vända en påstådd
minnes-/energifördel mot en bytebaserad kontroll.
[Jämförelseregister](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/engine/runtime/fixtures/native-evidence/native_reference_registry.json).

Råkvittot för lika stora DRAM-strömmar vid K12 ger fused/native-uint8 omkring
0,14048 gånger net bits/J på en T4. De mer gynnsamma G/H-kvoterna mot uint8
jämför upprepade on-chip-loopar med DRAM. Båda resultaten behöver visas när
minnesrepresentationen bedöms.
[DRAM-kvitto](https://github.com/aquariuslab/aquarius/blob/689d62f/bench/engine-opt/results/bench_dram_537m_results.json).

Pass H ger ett särskilt användbart återbruk för användarens upplösningsidé:
den högsta behållna densiteten är cirka 57,585 bit/partikel med säker
avkodningsmarginal. Högre provade upplösningar fick noll observerade fel men
för låg marginal och valdes bort. Antalet möjliga kodtillstånd är ett
alfabet, inte lika många oberoende minnesplatser. För våra klot bör därför
upplösningen väljas genom avläsningsmarginal och brusprov, med kostnaden för
kodning, tabeller och fysisk lagring redovisad.
[Pass H-rådata](https://bench.aquariuslab.org/repro/bench_pass_h_results.json).

### Nya fynd när benchmarkens underlänkar följdes

Den publicerade `aquarius-mark.py` kör CPU-loopar i de granskade stegen.
Filen läser en möjlig NVML-startenergiräknare men tar inte motsvarande
slutenergi och utför ingen CUDA/PyTorch-dispatch. Dess RV32-fält är konstanter,
inte en Linux-boot eller en hämtad/verifierad körning i den funktionen.
Detta begränsar vad ett lyckat anrop till just den filen visar; det upphäver
inte separata mätningar med andra kärnor.
[Publicerad CLI-källa](https://bench.aquariuslab.org/aquarius-mark.py).

Webbbenchmarkens granskade bundle blandar lokala prov, uppskattad energi och
frysta referenskvitton. Dess lokala energiberäkning använder antagna 25 W
för WebGPU eller 15 W för CPU. Ett färdigt scorecard bevisar därför inte att
varje redovisad del kördes på besökarens hårdvara.
[Granskad webb-bundle](https://bench.aquariuslab.org/assets/index-80aX-vIL.js).

Den länkade kapacitets-PDF:n skiljer uttryckligen representerade övergångar
från mätt arbete och utesluter vissa in-/utkodningskostnader i sin projektion.
Den medger att vanlig aritmetik också kan hoppa direkt till slutläget. Dess
separata reversibla nätverksprov är inte samma körning som en Pass H GPU-kärna.
[Kapacitets-PDF](https://bench.aquariuslab.org/repro/Pass-H-Reversible-Capacity.pdf).

De båda EPFL-bidragen är öppna och osammanslagna i den avlästa GitHub-statusen;
inga reviews eller kommentarer fanns där. De ska behandlas som inlämningar.
De stora strukturella reduktionerna härrör från rekonstruerade matematiska
funktioner. Gate-ekvivalenter i ursprungskretsen är inte antalet utförda
GPU-instruktioner efter omskrivning.
[PR 97](https://github.com/lsils/benchmarks/pull/97),
[PR 101](https://github.com/lsils/benchmarks/pull/101).

## Vad bevisen ger och förutsätter

Nuvarande deklarationslista innehåller 159 poster i 19 Lean-filer, varav elva
är A20. Den äldre siffran 148 gäller A0–A19 och stödresultat och står ännu på
vissa presentationsytor. Filinnehållens överensstämmelse med kvittot
kontrollerades; vi byggde inte om Lean.
[Beviskvitto](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/evidence/lean_receipt.json).

| Resultat | Användbar kärna | Antagande/gräns |
|---|---|---|
| A13 | Programmerbart booleskt multiplexernät | Förbereder funktionens sanningsvärdestabell med 2^n löv; bevisar inte effektiv inlärning |
| A14 | Beräkna, kopiera och återställ arbetsdata reversibelt | Kräver specificerad reversibel modell och arbetsutrymme |
| A16 | Kanalavläsning genom DFT | M kanaler återvinns från M randprov; avläsningen har kostnad |
| A18 | Samma observerbara funktion över flera representationer | Korrekt kodning, övergång och avkodning är villkor |

Källor: [A13](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/Program.lean),
[A14](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/Reversible.lean),
[A16](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/Channels.lean),
[A18](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/SapphireFormFactors.lean).

A19:s noll switcharbete gäller exakta modellvillkor, bland annat byte vid
noll förskjutning. Det betyder inte att hastigheten är noll. Satsen tar
randenergin som parameter och härleder inte uppmätt vägguttagseffekt eller
GPU-energi. [A19](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/SwitchAtRest.lean).

Den publicerade PDF:n betecknar på s. 34 verklig vätskas kollektiva
fasavläsning/skrivning enligt A12 som en hypotes som behöver experiment.
S. 30–31 skiljer informationsradering från faktisk ingenjörsmässig
dissipation. Detta är viktiga kvalifikationer i originalet, inte nya
antaganden från vår granskning.
[Paper 1.9.0](https://aquariuslab.org/aquarius.pdf?v=190).

A20:s inverser och flytt mellan medier är också villkorade ekvivalenser.
Overlay-identiteten är bevisad över reella tal. I Float32 blir till exempel
`(1 + 16777216) - 16777216` lika med 0 efter avrundning, inte 1. Vi kontrollerade
detta med Python `struct` utan tredjepartskod. En praktisk implementation kan
behålla en oförändrad bas och separata ändringar. Merkle-resultatet antar en
injektiv rotfunktion; det är inte ett bevis att en ändlig SHA-256-digest är
injektiv över alla möjliga datalistor eller kan återskapa deras innehåll.
Benämningar om inre tanke i kommentarerna specificerar inga tränade
språkförmågor. [A20](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/paper/lean/Aquarius/MonadInTheCup.lean).

## Fysisk prototyp och språkmodellminne

PMMA-prototypen beskrivs som CAD redo för tillverkning. Safirraderna är
300 K-simuleringar med antagen kvalitet, drivning och statisk effekt;
23 400 TOPS/W INT8 är således en prognos, inte en uppmätt safirprocessor.
D12-ringens spektrum kan inte utan ny härledning överföras till nio klot.
[Prototypstatus](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/prototype/README.md),
[modell och resultat](https://github.com/aquariuslab/aquarius/blob/ef8d250d4f5a101c4c975ec099a1dc852d1c06b1/prototype/REPORT.md).

Softspace-utkastet beskriver geometrisk adressering av faktiska viktbytes,
oförändrad GGUF-bas och separata ändringar. Det säger uttryckligen att ett
248,8 GB kvantiserat checkpoint fortfarande behöver 248,8 GB fysisk lagring.
Ett redovisat lager-0-prov är dekvantisering/transform/overlay/skanning, inte
en komplett språkmodells framåtkörning eller träning. Det är ett
författarinlämnat Internet-Draft, inte en fastställd IETF-standard.
[Softspace §§4–5](https://datatracker.ietf.org/doc/html/draft-lmtlssss-softspace-00).

En separat, äldre Holo-gren har källkod som läser originalets GGUF-block och
skriver blockstatistik och digester. I den granskade filen saknas en komplett
självbärande decoder från enbart manifestet. Modellvikter får därför inte
räknas bort för att ett index är litet. Den grenen är inte samma artefakt som
decembers Jolt-kvitto.
[Holo-kontrollkod](https://huggingface.co/lmtlssss/lmtlssss-holo-ocpi/blob/main/_HOLO001_Q8_CONTROL_BUNDLE/src/ocpi_holo001.py).

## Verktygsprov: vad som kördes

Ghidra 12.1.4 och REA rapporterade installerat READY; QIP/WASM-labbet finns.
Det kompletta publicerade trädet innehöll ingen `.wasm`, `.wat`, ELF- eller
PE-releasebinär för dessa verktyg. WGSL/TypeScript är inte WASM. Vi skapade
därför en egen liten port av den ovan granskade modulära skiftregeln.

| Utfört prov | Verkligt resultat |
|---|---|
| Egen Rust-port, kompilerad utan startpunkt | 2 048 byte PE-DLL; aldrig exekverad som nativekod |
| Ghidra 12.1.4, statisk dekompilering i befintlig AppContainer utan capabilities | Exit 0; samma modulära uttryck återfunnet; 20,911 s |
| Egen importfri WASM-modul genom GG:s befintliga QIP | 168 byte modul; 57 fall, noll avvikelser mot oberoende Python-heltal |
| Små steg mot bokstavlig iteration | 16 fall med samma slutresultat |
| Stora steg | K=10^15 och största Uint64 ingår; tre kanalexempel vid 10^15 ger 728235, 531874, 490741 |
| Resurser | 512 MiB diskbudget, minst 10 GiB ledigt; begränsad worker; 394 429 byte ägd scratch borttagen i slutkontrollen |

Första försöket fick ett fel i rapporteringen av scratchstorlek efter
verktygsanropen. Scratch städades ändå. En full omkörning efter rättningen gav
resultaten ovan; ingen fortsatt försöksloop kördes. Ghidras gissade returtyp
var bredare än Rust-signaturen; detta är ingen full kompilatorkorrekthetsbevisning.
QIP-tiden inkluderar runtimegränsens arbete och används inte som en
hastighetsjämförelse. Provet testar slutlägesalgebra, inte geometrisk codec,
neuronträning, hela Aquarius CPU eller dess energi-/prestandapåståenden.

Reproduktion från projektroten, med redan installerade Windowsverktyg:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B knowledge/research/aquarius-crt-endpoint-probe.py
```

Den egna källan är cirka 8 KiB. Kort kvitto finns i
[aquarius-crt-endpoint-probe.result.json](aquarius-crt-endpoint-probe.result.json).
En omkörning skapar ett nytt lokalt kvitto och städar sina testbinärer och
Ghidraprojekt. Inga upstream-program, installationer eller modellvikter
kördes eller hämtades som del av provet.

## Rekommenderad fortsättning i samma nio klot

Detta är en konkret fortsättningsdesign, ännu inte implementerad av denna
researchomgång. Patch 061:s gemensamma tillstånd är befintlig grund.
Main 061 observerades visuellt i denna omgång. Ingen ny träningsrunda
startades och tidigare sparade modeller lämnades orörda.

Hyperspace kan här ges en konkret betydelse: tillståndet är en tuple av
faser, register, adresser och kopplingsparametrar, med en 3D-projektion för
avläsning. Alla koordinater behöver inte synas samtidigt. Merkle/DAG kan
adressera och dela faktiska innehållsblock och cacheposter; innehållet eller
en tillräcklig generativ beskrivning måste fortfarande finnas.

1. **Exakt tillståndskärna.** Faser, register, adresser och versionsräknare
   får ett definierat heltals-/fixpunktsformat. Geometrin är en avläsbar
   kodning med mätt felmarginal. Positioners antal förväxlas inte med antal
   oberoende tränade vikter. Inför lokal referensram och mätt avläsningsmarginal
   innan fler bitar packas i en punkt.
2. **Programmerbara kopplingar.** Ange hur en grannes aktuella tillstånd
   påverkar nästa steg. Definiera läs/skriv, latch, CSWAP och en relevant
   neuronal uppdatering med testbara in-/utregler. Samma GPU-tillstånd driver
   visningen. Fri bärarrotation och nyttig uppdatering får separata räknare.
3. **Kompilator för bevisade genvägar.** Börja med konstanta fasförskjutningar,
   kända rotationer och återbruk av gemensamma klottransformationer. Slå bara
   ihop delar vars ordning och avläsningsresultat bevaras. Materialisera vid
   nödvändiga observationer, synkroniseringsgränser eller när en giltig
   sammansättningsregel saknas. Träning och icke-linjäritet är inte generellt
   förbjudna; varje sådan genväg behöver sitt eget korrekthetsvillkor.
4. **GPU-buffertar som stannar kvar.** Kör många uppdateringar mellan
   värdöverföringar, återanvänd buffertar och versionera cachevärden. Läs ut
   små relevanta observationer. Visa en begränsad del i 60 Hz medan
   beräkningsbudgeten och inlärningsstegen mäts separat.
5. **Koppla inlärningen till geometrin.** Låt fel på text påverka definierade
   kopplingsparametrar och eventuellt positioner/hastigheter med en härledd
   uppdateringsregel. Behåll förändringar när separata texter blir bättre.
   Fortsatt rörelse utan lärsignal räknas inte som fortsatt träning.

Första acceptansprovet bör jämföra samma körning via bokstavliga geometriska
steg och en reducerad fas-/rotorkärna, med samma nyttiga slutdata och en lika
optimerad vanlig kontroll. Ta med en uttrycklig mellanobservation eller ett
korsstegs-/tvärelementsberoende som kontraktet kräver materialisering för,
inversprov, brus, faktisk buffertstorlek och
hela tidskostnaden. Därefter kan samma mätmetod användas på en lärande
geometrisk koppling. Målet är förbättrad nytta per verkligt använd resurs;
10–15 procent GPU-belastning är en möjlig resursbudget, ingen bevisad
kapacitetsmultiplikator.

Endast denna korta sammanställning och relevanta reproduktionsuppgifter ska
behållas. Ingen komplett upstream-kopia, modellvikt, video eller testbinär
ska läggas i projektets beständiga forskningsarkiv.

## GG:s genomförda fyrdelade rörelsekärna — 2026-12-04

Det föreslagna första försöket ovan är nu implementerat i samma installation,
under **DYNAMIK → Programmerbar rörelsekärna**. Fyra delar levereras tillsammans:
brusanpassad exakt faskodning, programmerbara kopplingar/avläsningar, giltig
sammansättning samt återanvänt GPU-tillstånd. Arkitekturkontrakt och gränser
finns överst i `GAME_ENGINE_ARCHITECTURE.md`. Detta är vår egen avgränsade
implementation, inte en port eller oberoende replikation av hela Aquarius.

### Verkliga utfall och mätningarnas räckvidd

- **478 kontroller utanför UI: PASS.** Där ingår 160 slumpade program mot ett
  separat bokstavligt BigInt-facit, inverser, OBSERVE-gränser, strikt budget,
  oberoende Python-/WGSL-granskning och livscykelprov. Geometriproven läser
  alla 87 376 fasord över de sju kodböckerna genom Float32-världskoordinater.
  De provar även högsta 8 192 punkter, faktiska koordinatändringar och att
  större deklarerat brus väljer en lägre säker upplösning.
- **19 skilda Qt/UI-prov: slutligt PASS.** Första samlade körningen gav
  15 PASS och fyra fel med samma orsak: huvudvyn anropade en avbrottsfunktion
  som inte exporterats av nya workbenchen. Exporten rättades. De fyra fallen
  och fyra ytterligare berörda vy-/klock-/layoutprov passerade i en samlad
  omkörning (8 prov, 53,508 s). Alla sju nya workbench-prov kördes om efter
  minnes-/livscykelrättningen och passerade på 2,472 s. Äldre neurala och
  matrisägda klockor stoppar nu fri uppspelning när de tar över.
- **10 verkliga GPU-jobb: PASS**, 1,499 s totalt i en ägd Chromium-session,
  AMD RDNA2, ej mjukvarufallback. Alla slutord och samtliga ordnade
  mellanobservationer jämfördes med oberoende Python-resultat. Fem
  fortsättningar gav noll nya tillståndsuppladdningar. Största provet hade
  8 192 16-bitars fasord; största explicita GPU-buffertmängd var 229 536 B,
  varav kvarhållet tillstånd 32 768 B. Tidsstämplarna var 0/0,065536 ms eller
  saknades och redovisas som olösta, inte som en hastighetsvinst. Slutförd
  GPU-sekvens inklusive kö/väntan tog 2,9–17,7 ms i detta lilla prov.
  Första shaderförsöket avvisade ett reserverat WGSL-namn; namnet rättades
  före den godkända körningen.
- **Hela vägen Qt → native GPU → samma geometri: PASS**, två ytterligare
  jobb med full avläsning av alla 288 punkter. Andra jobbet återanvände
  1 152 B register utan tillståndsuppladdning, adapterbegäran eller
  pipelinekompilering. Programuppladdning och slutavläsning kvarstod.
  Registerbyten, avbrott mellan block, dold vy och frigöring kontrollerades;
  inga sena skrivningar eller kvarlämnade GPU-bufferter godtogs.
- **Stor representerad klocka:** ett rent SHIFT-prov med
  999 999 999 999 999 varv gav ett faktiskt svep, två typade instruktioner,
  16 punktuppdateringar och en GPU-dispatch. Ett 10^15-varvs modulärt
  nollresultat gav noll uppdateringar/dispatcher. Det är exakta
  slutpunktsgenvägar, inte motsvarande mängd utfört fysiskt arbete.

Dashboarden inspekterades från en ägd browser på 1 000×660 pixlar med samma
9×256 punkter och en enda canvas. Fångsten valde 16 bitar med marginal cirka
8,3× vid σ=0. Fasregistrens storlek var 9 216 B och den behållna r/Z/ID-layouten
46 080 B. Uppmätta explicita modell-/geometri-/layoutarrayer var 146 628 B;
renderarrayer 148 092 B. Arbetskopior, JS-objekt, GPU-kopior och processminne
tillkommer; detta är ingen mätning av hela appens RAM eller en sparad modellfil.
En sekunds begränsad CPU-drift gav 14 slutförda block och 59 klockdrivna
bildrutor vid mål 60 Hz. Bildrutor och programblock räknas separat.

Ett litet 2-varvs prov med SHIFT/ADD/CSWAP och två kompletta avläsningar gav
identiska resultat i geometrisk stegväg, packad stegväg och packad
sammansättning. Utförda punktuppdateringar minskade 2 560→2 048 och svep
8→6; de två avläsningarna bevarades. Engångstider för aktivt CPU-arbete var
37,7 ms geometriskt, 0,8 ms packat stegvis och 0,7 ms packat sammansatt;
hela jämförelsen tog 57 ms. Detta är ett funktions-/kostnadsspår utan
upprepade benchmarkmedianer. Det visar ingen exklusiv geometrisk
hastighetsfördel. Den optimerade vanliga representationen kan använda samma
algebra. Språknätets inlärning kopplas inte automatiskt till nya instruktioner
av denna uppdatering; det behöver en separat lärsignal och validering.

### Återskapa och källversion

Kör från projektroten med installerade verktyg. För samtliga 478 kontroller
utanför UI användes:

```powershell
@'
import pathlib,unittest
paths=sorted(pathlib.Path('tests').glob('test_game_engine_cloud_*.py'))
mods=['tests.'+p.stem for p in paths if p.stem!='test_game_engine_cloud_ui']
suite=unittest.defaultTestLoader.loadTestsFromNames(mods)
r=unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(not r.wasSuccessful())
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Den samlade UI-körningen var
`.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui`.
Efter rättningen kördes de åtta berörda metoderna `test_bounded_work_motion_changes_markers_without_changing_computer_state`,
`test_language_training_growth_and_compact_models_survive_browser_reload`,
`test_realtime_geometry_moves_during_one_pending_matrix_job`,
`test_swedish_service_checkpoints_pause_reload_and_hidden_cancellation`,
`test_programmable_rotor_reads_and_updates_one_geometry_with_bounded_service`,
`test_scalable_learned_neural_geometry_queue_and_retained_data`,
`test_matrix_job_completions_preserve_selected_display_limit` och
`test_explicit_dynamics_steps_observed_scene_and_isolated_legacy_data` i samma
`RelationCloudUiTests`-klass. Inga acceptanskriterier lättades.

Separata faktiska GPU-prov kan köras med:

```powershell
.\.venv-windows\Scripts\python.exe -B -c "from tests.test_game_engine_cloud_rotor_gpu import run_hardware_check; import json; print(json.dumps(run_hardware_check(),ensure_ascii=True))"
.\.venv-windows\Scripts\python.exe -B -c "from tests.test_game_engine_cloud_ui import RelationCloudUiTests; import json; print(json.dumps(RelationCloudUiTests().run_qt_check('rotor-real'),ensure_ascii=True))"
```

SHA-256 för körda implementeringskällor före leveransmarkören:

| Källa | SHA-256 |
|---|---|
| RelationCloudRotor.js | 7259b52d97b9b63440c879928f41c4d676277868c7dae04dc37943e02efdb48e |
| RelationCloudRotorGeometry.js | 27a712ce974d171c6a3d8faffb911e35e5b15f55d84523601ba91b0da84b490d |
| RelationCloudRotorWorkbench.js | 884181a91353891872be2b3c08a5117a0166e31ac6d4bc747c728e6b13485409 |
| RelationCloudRotorGPUKernel.js | b47a70b30f018a0959c70d68b489e3150dc9a8a44d280f0671528d295174304e |
| RelationCloud.js | 938c218e45a285246652d42fa105603b85b63812b6d371a16ec36f9819a12c20 |
| backend/game_engine_cloud_rotor.py | 958eae5412839579d5718af9f3fda35152d5f8a2a9f109c958348800522c3898 |
| backend/game_engine_cloud_gpu.py | a17ef5df637a16d692931c38e34d566e218a6bc98f2f078d564c9368e3968f11 |

Endast denna korta rapport och reproducerbara tester/källor behålls. GPU-profilen
på 9 231 511 B och native/UI-profilen på 9 227 731 B städades efter verifierad
browserstängning; även de tre visuella kontrollernas profiler städades (cirka
10,3 MB vardera). Andra användar- eller uppgiftsfiler rensades inte. Bilder och
råresultat användes i RAM; inga upstream-videor, testdatabaser eller binärkopior
arkiverades. Main har inte startats om av agenten; laddad markör för den nya
sammanhängande uppdateringen ska verifieras efter användarens vanliga omstart.

## Verifiering i användarens omstartade Main — 2026-12-04

Laddad markör **062** observerades i det verkliga Main-fönstret. På användarens
begäran användes `gg-eyes` (Windows Graphics Capture i RAM) och `gg-desk`
(synlig pekare och verkliga musknappar), inte browser-API-anrop, för att öppna
GAME ENGINE → LOGIKLABB → DYNAMIK, fånga punkterna och prova motorn.
Första klickförsöket hittade ingen semantisk etikett och flyttade inte pekaren;
efter korrigerad användning av koordinatklick genomfördes synliga klick.

Fångsten av de 2 304 punkterna valde 16 bitar och marginal 8,34× vid σ=0.
Två enskilda GPU-körningar gav PASS. Därefter kördes tio sekunders drift med
**41 slutförda block**, automatisk paus vid budgeten och geometriklocka 10,000 s.
Rörelsen inspekterades i 15 kronologiska bilder över 1,75 s (begäran två
sekunder vid 8 fps, uppmätt 8 fps, största mellanrum 153 ms). Bildernas
samplingstakt är inte programmets bild- eller beräkningstakt.

Sista GPU-resultatet visade PASS, tre övergångssvep, fyra instruktioner,
1 280 logiska respektive 1 024 utförda punktuppdateringar, en GPU-dispatch och
en bevarad avläsningspunkt. Tillståndet återanvändes med noll nya
tillståndsuppladdningar. Fasregister var 9,0 KiB, explicit GPU-buffertmängd
45,2 KiB, r/Z/ID-layout 45,0 KiB och CPU-checkpoint 9,0 KiB. Hela sista
åtgärden tog 139,2 ms, varav geometrisk avläsning/kodning 15,2 ms och
slutförd GPU-sekvens med kö/väntan 2,7 ms. GPU-tidsstämplarna var under
mätupplösningen. Dessa är avlästa exempelvärden, inte benchmarkmedianer.

Den därefter musklickade trevägsjämförelsen gav samma slutdata och samtliga
mellanavläsningar i alla tre CPU-vägar (PASS). Visade engångstider var
23,9 ms geometriskt stegvis, 1,5 ms packat stegvis och 1,2 ms sammansatt;
hela jämförelsen tog 48,4 ms. Ingen geometriexklusiv hastighetsvinst följer.
GPU frigjordes med knappen och den explicita modell-/geometrisiffran föll
152,2→143,2 KiB när CPU-checkpointen släpptes. Main lämnades pausat med
resultatet kvar. Ögonverktyget stoppades; kvarhållen bildbuffert var 0 B.
Inga bildfiler eller videor sparades och Main startades inte om av agenten.

Den verkliga musvägen avslöjade ett gränssnittsfel som tidigare API-prov
inte fångade: synkrona fångst-/läs-/pausresultat behandlades som Promise och
gav ett falskt `catch is not a function` efter den lyckade åtgärden. Den
begränsade rättningen låter synkrona resultat passera och behåller felhantering
för verkliga asynkrona åtgärder. Regressionen klickar knapparnas registrerade
handlers och de faktiska DOM-knapparna i Qt. Användaren påpekade också att
BYGG blinkade när korta jobb växlade busy inom driftpasset. Knappens lås följer
nu hela driftpasset och släpps vid paus, budgetslut eller avbrott.

De två begränsade gränssnittsrättningarna paketeras tillsammans i **063**.
Åtta workbench-prov med riktiga registrerade klickhandlers och tre relevanta
Qt-scenarier passerar. Det utökade rotorprovet klickar även de faktiska
DOM-knapparna för fångst, läsning, enskild CPU-körning och paus. Enskilt jobb
låser BYGG under arbetet och släpper den efteråt. En sekunds CPU-drift gav
16 block, 34 attributmutationer och 196 avläsningar, varav 178 mellan block.
**Noll avläsningar och noll attributövergångar** aktiverade BYGG under driften.
Paus, budgetslut, avbrott och dold vy släppte låset. Matris-/neuralregressionerna
passerade också (två Qt-prov, 9,508 s). Inga acceptanskriterier lättades.
Källtabellen ovan beskriver 062-kärnan; knappkorrigeringarnas exakta aktuella
källversion binds av filkatalogen för 063.

Berörda reproduktionskommandon:

```powershell
.\.venv-windows\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_rotor_workbench
.\.venv-windows\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_programmable_rotor_reads_and_updates_one_geometry_with_bounded_service
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_matrix_job_completions_preserve_selected_display_limit tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_scalable_learned_neural_geometry_queue_and_retained_data
```

Agenten utförde ingen ny Main-omstart. Den pausade, visuellt verifierade
processen är fortfarande 062; knappkorrigeringarna laddas vid nästa vanliga
omstart. Samtliga regressioners ägda temporära kataloger städades. Endast
denna korta komplettering och tester/källändringar behålls.

## En gemensam körstyrning och tre huvudvyer — 2026-12-04

Användarens godkända ändring är en START/PAUS, ett gemensamt Auto/CPU/GPU-val
och driftstatus. De gamla provpanelerna blir Avancerat. Arbete visar den valda
uppgiftens inställningar/resultat; Data samlar ursprungliga innehålls-, arkiv-
och punktpaneler utan kopierade noder eller förlorade lyssnare. Samma nio klot,
punktadresser, kamera och mätkurvor används. Den nya styrningen kopplar ihop
befintliga operatörer och är ingen ny språkmodell eller lärregel.

Körkontraktet och nya filernas ansvar finns överst i
`GAME_ENGINE_ARCHITECTURE.md`. Körstyrningen skiljer omedelbart startbesked
från långlivat service-Promise, håller exakt en ägare, dränerar paus och
avbrott samt behåller spärren vid osäker städning. Inspektörsbyte stoppar inte
en gemensamt ägd körning; dold/inaktiv arbetsyta gör det. Textoperationer
stöder CPU och explicit GPU-val avvisas innan arbete. Auto använder en
redovisad storleksheuristik; det är ingen hårdvarudetektion, hastighetsgaranti
eller automatisk återkörning efter GPU-fel.

**Slutligt resultat:** 149 skilda berörda funktionskontroller och 20 Qt-prov
passerar. Den samlade funktionskörningen omfattade först 148 prov; en ny
regression för flyttade datafälts lås lades till och samtliga fem vyprov plus
14 körstyrningsprov kördes om efter rättning. Första samlade Qt-körningen gav
19 PASS och ett fel: volymprovet försökte klicka den geometriinställning som
nu ligger i Avancerat. Provet öppnar nu det verktyget före samma verkliga
klick; dess ursprungliga XYZ-/relationskontroller passerar. Det och dashboard-
provet kördes om tillsammans med vyproven. Därefter passerade nya gemensamma
Qt-scenariot på 10,123 s. Ett omkörningskommando innehöll även ett felaktigt
testmetodnamn; det korrekta provet kördes separat och passerade. Inga
acceptanskriterier lättades.

Fristående granskning hittade två faktiska vyfel som rättades: felaktig
markering av diagnostikflik och datafält som kunde förbli låsta efter
Data→Arbete→paus→Avancerat. Regressionen bevarar ursprungliga inbyggda
disabled-tillstånd och kontrollerar att vyernas egna inert-spärrar släpps.
Avancerade mutatorer hålls också spärrade vid osäker GPU-städning medan
explicit frigöring är tillgänglig för ett säkert återförsök.

Det ytterligare **computer-real**-provet passerade genom verklig Qt-vy och
CloudGpuSession: AMD RDNA2 utan mjukvarufallback, 288 punkter och 32 kanaler,
alla resultat verifierade av backend med noll avvikelser. Paus dränerade
arbetet och både enhet och buffertar frigjordes. Detta är ingen GPU-hastighets-
eller energijämförelse. Samma scenario verifierade CPU-mönsterminnets
TRÄNA/START, exakt en textträning om två uppdateringar och exakt en generation
om fyra tecken via den gemensamma primärvägen. CPU-texttjänsten fortsatte
genom Data-inspektion, behöll en validerad förbättring och sparade en exakt
checkpoint på **18 021 B** i provets ägda temporära datalager. Den sparningen
är testdata; den ersätter ingen tidigare användarmodell.

Viewportkontroller: 320×370, 320×600, 800×632 och 1000×632, exakt en primär
START-knapp, tre huvudflikar och inga äldre startknappar i primärvyerna. Arbete,
Data och Avancerat inspekterades även visuellt i separata ägda browserprocesser
vid 1000×660. De cirka 10,3 MB stora profilerna städades efter browserstängning;
bilder levererades från RAM. Native-provet och dess temporära modellfil
städades också. Inga skärmdumpar, videor eller rådumpar arkiverades.

Exakta återkörningskommandon från projektroten, med filkatalogen för 064 som
källversion:

```powershell
@'
import pathlib,unittest
names=[p.stem for p in pathlib.Path('tests').glob('test_game_engine_cloud_*.py') if any(x in p.stem for x in ('workbench','dashboard','clock','gpu_client','computer')) and p.stem!='test_game_engine_cloud_ui']
suite=unittest.defaultTestLoader.loadTestsFromNames(['tests.'+n for n in sorted(names)])
r=unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(not r.wasSuccessful())
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_nine_volume_clouds_xyz_motion_pair_readout_and_retained_geometry tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_flat_dashboard_tabs_real_telemetry_and_theme
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_one_computer_keeps_running_across_inspectors_and_drains_common_pause
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_ui import RelationCloudUiTests; import json; print(json.dumps(RelationCloudUiTests().run_qt_check('computer-real')))"
```

Inga nya paket installerades. Programmet startades inte om av agenten.
Laddad markör och musväg i användarens Main verifieras efter nästa vanliga
omstart; den isolerade Qt/native-verifieringen är redan genomförd.

## 065 · kör tills paus och träning på strukturerade uppgifter

**Avsikt:** samma nio klots geometri ska kunna fortsätta arbeta och lära inom
en låg, fast resursram. Lärfunktionen ska kunna ta kunskap i fler former än
text. Den här etappen återanvänder den geometriska kategoriska träningskärnan;
den tillför ingen extern modell, provider eller separat AI-dator.

**Genomfört:** budget 0 saknar övergripande tids-/block-/passgräns. Varje jobb
och träningspass är fortfarande avgränsat och lämnar tid för paus och UI.
Positiva budgetar behåller sina gränser. Dold/inaktiv arbetsyta stoppar arbete;
Arbete↔Data behåller ägaren. Låt därför LOGIKLABB vara öppet/synligt under
långkörning. Detta är inte en installerad bakgrundstjänst.

Lärande får separata text-, relations-, logik- och blandade övningsdata.
Blandningen omfattar enkel aritmetik och nio begränsade klassiska F=m·a-fall
med angivna enheter. Egna JSON-rader har fyra indatasymboler och ett målsvar;
de kan koda andra kategoriska ämnen. Ett explicit byggsteg laddar materialet.
Valet i listan ändrar inte i sig det befintliga nätet. Ingen tränings-/provindata
delas mellan splitterna. Slutprovet styr varken gradienter, tillväxt eller
väckning. Modellsvar räknas av L.forward ur de lärda parametrarna; presetens
facitfunktion finns inte i inferensvägen. Ett vanligt matematiskt tecken i
text råkar inte aktivera uppgiftsformatet; dess markör är reserverad.

Efter två pass utan användbar valideringsvinst väntar tjänsten. Nya giltiga
tränings-/valideringsuppgifter väcker den kvarhållna modellen. Kontinuerlig
träning ersätter en verifierad rullande checkpoint; manuella filer är orörda.
Ingen ackumulerande filhistorik skapas av denna tjänst. Modeller begränsas till
1 024 inre neuroner/1 MiB per fil, lagret till 32 poster/32 MiB; en atomisk
ersättning kan tillfälligt behöva ytterligare högst 1 MiB. Vikter, geometri och
RNG sparas; korpus, vy och härledda täta matriser ingår inte. Detta tar verkligt
minne och senare träning kan ändra eller glömma äldre samband.

GPU-sessionen roteras efter verifierade jobb innan dess befintliga tio minuters
livslängd nås. Nästa jobb återuppladdar verifierat tillstånd; ett osäkert jobb
återspelas inte. Legacy AI/Dynamics kontrollerar även faktiskt resident tillstånd
efter lång tomgång. Den gemensamma klockan, observatörerna och båda filavkodarna
accepterar samma monotona tid genom 2^32−1 s utan den tidigare timgränsen eller
en felaktig XYZ-omstart. Neural filinspektion kan också lista/ladda en giltig
ternär modell i samma checkpointformat utan att befintliga manuella filer störs.

### Faktiska lärresultat och deras gräns

Deterministiskt CPU-prov med 16 neuroner, 1 500 uppdateringar och lärhastighet
0,2. Slutproven är separata indata. Majoritet och majoritet per uppgiftstyp
beräknas enbart från träningens svar. Det sista är en starkare enkel kontroll.

| Uppgifter (träning/validering/prov) | Provfel före → efter | Rätt före → efter | Majoritet | Per typ | Modellfil |
|---|---:|---:|---:|---:|---:|
| Relationer (346/115/115) | 2,7768 → 0,9151 | 0 → 52,17 % | 46,96 % | 46,96 % | 4 496 B |
| Logik (30/9/9) | 2,3124 → 0,9521 | 0 → 55,56 % | 33,33 % | 55,56 % | 4 059 B |
| Blandat (131/43/43) | 3,2110 → 1,6561 | 11,63 → 39,53 % | 27,91 % | 41,86 % | 5 142 B |

Alla tre lär från det otränade tillståndet, men logik matchar bara kontrollen
per typ och blandningen understiger den. Detta visar begränsad kategorisk
inlärning, inte generell slutledningsförmåga, ämnesmästerskap eller en geometrisk
fördel över konventionella nät. De små filerna ovan är kärnmodeller utan en
sparad nio-klotsfångst. Qt-integrationen sparade i en separat körning hela
geometriska modellen i **67 223 B** och laddade tillbaka varje parameter exakt.
Det provets nio logikfall gav 33,33 % rätt; dess korta tjänst hade inte samma
träning som det fristående 1 500-stegsprovet. Resultaten ska inte blandas ihop.

### Verifiering, misslyckanden och återkörning

Källversion: sammanhängande patch 065. Kommandona nedan körs från projektroten.
Ingen testkörning använder användarens sparade modellager eller startar om Main.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_math tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_language_scene tests.test_game_engine_cloud_model_codec -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_neural_view tests.test_game_engine_cloud_language_view tests.test_game_engine_cloud_rotor_geometry tests.test_game_engine_cloud_cells tests.test_game_engine_cloud_phase_dynamics tests.test_game_engine_cloud_data tests.test_game_engine_cloud_matrix tests.test_game_engine_cloud_dashboard -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_rotor_workbench tests.test_game_engine_cloud_matrix_workbench tests.test_game_engine_cloud_neural_workbench tests.test_game_engine_cloud_clock tests.test_game_engine_cloud_ai_workbench tests.test_game_engine_cloud_dynamics_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_learning tests.test_game_engine_cloud_language_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_model_store tests.test_game_engine_cloud_gpu_client tests.test_game_engine_cloud_gpu -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "from tests.test_game_engine_cloud_ui import RelationCloudUiTests; RelationCloudUiTests().run_qt_check('computer-real')"
```

68 kontroller passerade i första gruppen, 76 i andra och 40 för nya övningar/
språk-workbench. Kontinuerliga Rotor/Matrix/Neural/Clock gav 63 PASS före den
ytterligare Neural-checkpointregressionen; slutliga Neural-workbench ger
19 PASS och Legacy AI/Dynamics 28 PASS. Native modellager: 25 PASS och en
Windows-symlänkskontroll SKIP eftersom processen inte får skapa fixturen;
hårdlänk, filtyp, kvoter, atomiskt fel/återhämtning och åtta samtidiga skrivare
är provade. Upprepade checkpointbyten behåller en fil och en separat manuell
modell. GPU-klientens kontroller omfattar verifierade sessionsbyten, misslyckad
städning och flertimmars transportdubblar; dessa är inte hårdvarumätningar.

Den samlade Qt-körningen gav först 20 PASS och ett fel: ett äldre Rotor-prov
klassade fortfarande budget 0 som ogiltig och väntade därför på en tjänst som
nu korrekt fortsatte köra. Ogiltighetsprovet använder nu −1 och 61; det nya
nollprovet kontrollerar den positiva funktionen. Rotor och det nya kontinuerliga
scenariot passerade därefter tillsammans. Samtliga 21 berörda Qt-fall är därmed
godkända över den samlade körningen och riktade omkörningen. Ett tidigare nytt
testförsök hade även en lokal Python-importskuggning som rättades utan att
acceptanskrav ändrades.

Nollprovet kör verklig CPU-geometri över 3 600 s från starttid 3 599,8,
Data-inspektion, manuell paus, riktig inlärning och den faktiska native
checkpointvägen. Det förstör därefter webbvyns RAM, laddar exakt samma modell
utan ombyggnad av nätet, återställer presetformatet och tar ett enskilt
kategoriskt svar genom samma primära körägare utan att ändra vikterna.
**computer-real** gav dessutom verifierat hårdvaru-GPU-resultat, 288 punkter/
32 kanaler, noll backendavvikelser och dränerad paus med frigjorda buffertar.
Adapter var AMD RDNA2 utan mjukvarufallback; ingen energivinst mäts här.

Långtidstester använder virtuella klockor: 72 timmar i gemensamma ägaren,
12 timmar i geometriklockan, 69 timmar/70 behållna träningspass med en
rullande fil och flera timmar av GPU-sessionsbyten. De bevisar de provade
livscyklerna, inte att maskinen har körts obevakad så länge i verklig tid.

Visuell kontroll gjordes i en separat ägd Chromium vid 1 000×720 efter 300
verkliga blandade träningssteg: en canvas, nio klot, arbetsreglage, modellmått
och kurvytor. Bilden levererades från RAM. Qt-fönstrets grabWindow fångade
bara värdytan och användes därför inte som belägg för webbinnehållets utseende.
Chromiumprofilens **15 013 227 B** städades efter stängning; Qt-fixturer och
temporära modellfiler städades också. Inga bilder, profiler, korpusdumpar eller
benchmarkrådata bevarades; bara denna korta sammanfattning och testkoden.

## 066 · fortsatt faktisk träning när valideringen planar ut

Användaren rapporterade att visningen stannade efter 8–10 s och preciserade
att önskemålet är fortsatt **träning**, inte enbart animerade klot. Felet
återskapades i användarens vanliga Main 065 med Windows-fönsterögon och verkliga
musknappar. Budgeten var redan 0. Körstatus fortsatte över 51 s medan panelen
visade VÄNTAR och geometritiden 0. Tjänsten tog bort sitt renderingsmedgivande
efter två pass utan vinst, men behöll busy/ägaren. Ingen språkservice startade
heller den gemensamma rörelseklockan. Main pausades genom dess vanliga knapp
efter provet, vid cirka 195 s; programmet startades inte om.

Noll-läget gör nu fortsatta begränsade gradientförsök efter stagnation och
ofullständiga pass. En enda Uint32-cursor varierar minibatcherna även efter ett
förkastat försök. Begränsade lärhastigheter cyklas och direkta träningsförsök
varvas med tillåten tillväxt. Det finns ingen ackumulerande kandidathistorik.
EXPLORING redovisar verkligt utförda träningsuppdateringar, behandlade exempel
och CPU-arbete; kontroll- och tillväxtgrenarna räknas båda. Bara fullständigt
validerade förbättringar ersätter bästa modellen och dess rullande checkpoint.
Positiva budgetar behåller sitt tidigare stoppvillkor. Ogiltiga indata eller
osäker/full lagring kan fortfarande kräva väntan/rättning; en osäker skrivning
försöks inte om automatiskt. Fortsatta försök är ingen garanti för nya vinster
utan tillräckligt material eller en bättre modellregel.

Språktjänsten äger dessutom en rörelseklocka från sin verifierade start till
paus/avbrott/fel/dold vy/finally. Renderingsgrinden tillåter den klockan trots
busy, med befintligt 60 Hz-mål. Bildrutor räknas inte som gradienter. Den frysta
träningsfångsten och sparade bästa modellen ändras inte av bärarrörelsen.
Rättningen omfattar också två upptäckta närliggande fel: slutprov får inte
omkoda checkpointen till den rörliga vyns nya tidsfångst, och strukturerade
förhandsvisningar ska använda fyra avkodade indatasymboler, inte JSON-textens
skiljetecken som språktecken. Båda har separata kontroller.

Verifiering för källversion 066:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_language_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_clock -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_language_scene tests.test_game_engine_cloud_language_view -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_continuous_learning_attempts_and_carrier_motion_survive_stagnation_until_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_swedish_service_checkpoints_pause_reload_and_hidden_cancellation -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_one_computer_keeps_running_across_inspectors_and_drains_common_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_zero_budget_common_pause_structured_learning_and_real_checkpoint_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_one_geometry_drives_language_matrix_data_selection_and_saved_scene -q
```

37 workbench-kontroller, 35 för styrning/vy/klocka, 13 för geometrisk språkvy
och fem berörda Qt-fall passerar. Det nya Qt-provet tvingar utebliven
valideringsvinst och kontrollerar mer än 11 s fortsatt faktisk CPU-träning:
pass, gradientuppdateringar, exempel och CPU-arbete ökar, samtidigt som bästa
modellens bitar/antal steg och sparantal är oförändrade. Bildrutor, geometritid
och faktiska världspositioner fortsätter. Muspaus fryser klocka/bilder, positiv
budget stoppar och dold vy avbryter utan sena modelländringar. En riktad
omkörning verifierar också den tidigare tillåtna fraktionella API-budgeten
0,25 s; en oberoende granskning fann att den nya rörelsehooken först krävde
heltal, vilket rättades till samma ändliga intervall som tränings-API:t.
I den omkörningen gick provet från 5 till 173 pass och 8 till 260 utförda
gradientuppdateringar på 11,225 s, med 447 ytterligare bildrutor och 11,215 s
framåtrörelse i geometritiden. Ingen kandidat accepterades under den medvetet
ouppnåeliga vinsttröskeln. Detta är ett korrekthetsprov, inte en jämförande
prestanda- eller energimätning.

Första befintliga Qt-språktjänstprovet upptäckte den verkliga sidoeffekten i
slutprovets omfångst. Modellens exakta likhetskrav behölls och produktionskoden
rättades. Därefter anpassades endast kravet om oförändrad *världspose* vid
dold vy till den nu pågående bärarrörelsen: modellen, punktadresser, fångsttid
och avkodade aktiveringar måste fortfarande bevaras, och avlästa världspositioner
måste motsvara den gemensamma geometrin exakt. Provet och det nya långprovet
passerade tillsammans på 27,306 s; de tre återstående Qt-fallen på 22,674 s.
Enhetsprov omfattar dessutom åtta virtuella timmar med fortsatta försök och
stabil bästa modell. Ingen körning påstås ge ständig valideringsförbättring.

Alla Qt-modeller, profiler och tillfälliga filer låg i ägd ArtifactBudget och
städades. Main-bilder levererades från RAM och ingen observation lämnades
aktiv. Inga nya paket, bildfiler eller rådumpar sparades; denna korta rapport
och meningsfulla regressionstester är det bevarade granskningsunderlaget.

## 067 · en fortsatt växande modell, utan nätval eller ombyggnad

### Avsikt och faktisk förändring

Användarens krav är en sammanhängande modell i samma nio klot: tillför kunskap,
starta, låt den lära och växa, pausa och fortsätt från det sparade tillståndet.
Uppgifts-/ämnesval och upprepade BYGG NÄT ska inte vara den normala arbetsgången.
Detta genomförs som en gemensam träningskedja och beständig session, inte enbart
genom att gömma de gamla menyerna. De äldre fas-/minnes-/matrisoperatorerna finns
kvar som uttryckliga diagnostikverktyg i Avancerat.

RelationCloudOmni blandar svenska textfönster, geometriska relationer, logik,
aritmetik och små fysikövningar i samma vokabulär och lärda parametrar. Grunddata
har 262 tränings-, 86 validerings- och 86 slutprovsexempel. Indata är åtskilda
mellan delarna; nya träningsrader som sammanfaller med fasta provindata filtreras.
Varken ett provs svar eller en övningsgenerator används som svarskälla vid
modellens inferens. Validering väljer förbättringar och eventuell breddökning.

Normalläget har STARTA/PAUSA, budget 0, ett materialfält och samma canvas, klot,
punktadresser, mått och grafer. Text och kodade fyra-token-rader känns igen utan
ämnesval. Nytt material tas in mellan träningspass utan att gamla parametrar
initialiseras om. Accepterad kö töms också innan manuell paus är färdig; vid
avbrott/dold vy startas inga nya skrivningar och obekräftad inmatning behålls
i den befintliga sidan. QUEUED är ännu obekräftad RAM-data och kan förloras
vid unload före sparning; det bekräftade checkpointinnehållet förblir säkert.
Tillväxt prövas mot lika tränad kontroll och behålls endast efter valideringsvinst.

En optional learningState i befintligt modellformat sparar en avgränsad
replay-session tillsammans med exakta parametrar, geometri, RNG och steg.
Högst 16 material, 4 096 UTF-8-byte per material och totalt 8 KiB session tillåts.
Äldsta replay-material kan då tas bort, vilket redovisas i admission-resultatet;
det raderar inte befintliga koefficienter men fortsatt träning kan glömma äldre
samband. Köat material har separat 16-postersgräns och räknas i RAM-måttet.
Lärda vikter och session sparas atomiskt i samma rullande fil. Manuella modeller
ersätts inte. Native läser och validerar sessionen oberoende av JavaScript.

Återöppning återläser verifierad checkpoint innan START eller nytt material får
ersätta den. Den gör ingen träning enbart genom att öppnas. Fel, avbruten eller
utebliven återläsning får inte passera som tomt lager. Ett ternärt checkpointformat
som inte kan tränas av denna kedja bevaras med ett uttryckligt fel. En användares
verifierade manuella återställning respekteras. Äldre språkmodeller kan adopteras
med bibehållna parameterbitar/RNG/steg; nya symboler läggs efter gamla ID:n.
Versionerad scene.roles behåller gamla neuron-/in-/utpunkter. Äldre arkivs
exakta diagnostiska generation ändras inte före fortsatt primär träning/adoption.

### Resultat och kostnad

Deterministiskt blandat CPU-prov med 16 neuroner sänkte valideringsförlusten
**4,15435 → 2,90343** under 600 uppdateringar. Efter att 79 representerbara
textfönster tillförts fortsatte samma modell till 700 steg. Tidigare seed-replay
och fasta prov förblev kvar; den tillförda sessionen använde 182 byte. Detta är
en liten nästa-symbol-/kategorisk uppgift, inte belägg för generell kunskap.

Den faktiska Qt/native-kedjan provade gränssnittets START och materialknapp med
svensk text plus en kodad fysikrad medan modellen körde. Samma nät växte efter
positiv valideringsjämförelse **16 → 64 neuroner**, sparades vid **600 steg**, och
webbvyn med dess RAM förstördes. En ny vy återställde exakt modell och session
automatiskt utan att träna. Nästa START fortsatte till **800 steg och 80 neuroner**.
En rullande fil upptog **84 875 byte**, inklusive geometri och material. Dessa
integrationssiffror är från en körning och är inte ett prestandalöfte.

64-symbolers vokabulär, fyra token i kontext, högst 1 024 inre neuroner,
geometriadressutrymme och högst 1 MiB modellfil är fortfarande verkliga gränser.
Nytt material utanför möjlig vokabulär/adressbudget avvisas innan mutation.
Process-/webbläsarminne, renderbuffertar och temporärt träningsarbete tillkommer.
Möjliga geometriska positioner är ett tillståndsrum, inte extra oberoende RAM.
En rörlig bärarpose är inte ensam en gradientuppdatering. Ingen ny geometrisk
hastighets-, energi- eller generell språkförmågevinst påstås i denna patch.

### Verifiering, upptäckta fel och återkörning

Källversion: sammanhängande patch 067. Kör från projektroten:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_language_scene tests.test_game_engine_cloud_language_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_model_codec tests.test_game_engine_model_store -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_app_patch -q
```

8 Omni-, 8 språkgeometri-, 48 Workbench- och 9 gränssnittsstyrningskontroller
passerar. Codec/native-lager omfattar 46 kontroller, varav en Windows-symlänks-
fixtur SKIP när processen inte får skapa den; övriga passerar. Befintliga
controller-/klockkontroller är också godkända. Alla 23 Qt-scenarier passerar över
helkörningens 19 och fyra riktade rättningar/omprov. Den nya Omni-kedjan använder
verklig CPU och native modellager, inte GPU eller mockade träningsresultat.

Granskningen ledde till konkreta produktionsrättningar före leverans: material
fick inte kringgå misslyckad återläsning; startup i dold vy behöver återuppta
återläsningen när vyn syns; lagringsläsningar måste kunna avbrytas/tidsbegränsas;
manuell paus ska spara köat material; en ofärdig JSON-prob får inte skilja filen
från den levande sessionen; och primärvyn får inte häva Workbenchs startup-lås.
Äldre manuell filladdning bevarar dessutom den ursprungliga genereringsvägen.
Åtta nya regressioner provar återläsningsfel, avbrott, sena svar, osäkert skrivläge,
stödd filtyp, partiell prob, kö/pause och manuellt återställningsval.

Qt-helkörningens tre fixturfel åtgärdades separat: absolut modulimport,
återställning av 2 304 punkters normalgeometri efter ett litet Rotor-prov samt
synlig skroll till BYGG i det avsiktligt skrollbara avancerade verktygsfältet.
Nät-/dokumentspill, exakta parameterkrav och tillväxtkrav behölls. Ett ursprungligt
för stort JSON-likhetskrav i en ny fixtur normaliserades för nyckelordning och
typade arrayer; bitexakt återladdning har separata codec-kontroller.

Visuell granskning av en separat ägd Chromium vid 1 000×720 efter 200 faktiska
blandade träningssteg visade ett canvas, nio klot, ett materialfält, START/PAUSA,
modellmått och grafer utan dokumentspill. MODELL/DATA/AVANCERAT och fyra
viewportstorlekar är provade. Oberoende slutgranskning hittade inga nya blockerare;
QUEUED-begränsningen ovan kvarstår uttryckligt. Patchmarkörens tre regressioner
passerar: en körande process behåller sin frysta markör och ny process läser 067.
Bilden levererades från RAM. Chromium stängdes och
dess profil på **15 033 372 byte** städades; sista Qt-fixturen frigjorde ytterligare
**98 074 byte**. Samtliga modell-/browserfixturer låg i ägd TemporaryDirectory/
ArtifactBudget och har städats. Inga nya bildfiler, profiler eller korpusdumpar
bevarades. Bara källor, meningsfulla regressioner och denna korta sammanfattning
är kvar. Main startades inte om; laddad markör verifieras efter vanlig omstart.

## 068 · koordinaterna är lärmotorns minne och arbetstillstånd

Användaren preciserade att geometrin är den virtuella datorn: tillstånden är
minnet, rörelsereglerna utför beräkningen och CPU/GPU realiserar grundkärnan.
Att en separat språkmodell ritar sina färdiga svar som punkter uppfyller inte
detta. Målet om mycket kompakt beskrivning och stora härledda strukturer bevaras;
antal möjliga tillstånd, exempelvis 10^973, behandlas inte som motsvarande antal
oberoende lagringsbyte. Den följande kärnan är en första avgränsad implementation,
inte ett belägg för obegränsat minne, en LLM eller en energifri dator.

### Implementerat och kontrollerbart

`RelationCloudGeometricComputer.js` behåller enbart fast topologi/vokabulär/
kodningsmetadata samt de sju befintliga scenarrayerna. De faktiska punktfaserna
lagrar lärda vikter/bias, indata, aktiveringar, logits, sannolikheter, svar,
träningsmål, arbetsfas, seed, RNG samt steg- och övergångsräknare. Det finns ingen
beständig separat vikt-, aktiverings- eller registerarray. Tillfälligt avkodade
arbetsvärden kan kastas. Sparning/återläsning rekonstruerar dem från koordinaterna.

INPUT → HIDDEN → OUTPUT → SGD använder varje gång faktisk Float32-världsgeometri,
invers referensram, fasavläsning, kärnövergång, koordinatskrivning och ny avläsning
med marginal minst fyra till kodcellernas felgräns. Den efterföljande fasen läser
det verifierade tillståndet. Den fasta neurala regeln är ett kvantiserat
tanh/softmax-nät, med fyra tokens, åtta fasta sinus/cosinus-features, 16-bitars
faskod och koefficientskala 1 024. En deterministisk referensfas per cell sprider
nollvärden genom volymen: physical=(logical+((slot*40503+7919)&65535))&65535.
Radie/höjd och klotposer är bärarlayout. Punktspin är noll för dessa minnesceller.

Den gemensamma STARTA/PAUSA-knappen använder denna motor som standard. Nytt
material tillförs vid passgräns, och bara fullt validerade förbättringar behålls.
Tillväxt prövar fyra nya neuroner mot lika tränad kontroll när direkta uppdateringar
inte förbättrar valideringen. Större punktpool är en fristående kandidat tills
den har accepterats och sparats. Det initiala nätet har 16 neuroner; gränserna
är 64 neuroner, 64 symboler, fyra tokens och 8 192 bärarpunkter. Behovet är
h*(v+10)+3*v+17 celler. Detta är riktiga minnes-/arbetsgränser i prototypen.

Codecens nya kind `geometric` lagrar endast scene-sektionerna och avgränsat
övningsmaterial; native kontrollerar fasavläsning, marginal och registervärden
oberoende. En separat rullande `geometric-checkpoint` använder samma atomiska
lager och kvoter. Den tidigare `continuous-checkpoint` och manuella modeller
bevaras. Gamla nätets kunskap konverteras inte i tysthet till den nya regelns
annorlunda arkitektur. Att bara öppna vyn gör ingen träning och skriver ingen fil.

### Faktiskt lärprov och jämförelsens omfång

Ett ägt CPU-prov använde nio klot/2 304 punkter, h=16, 64 symboler och blandad
Omni-data med en tillförd kodad rad. Gränsen var 64 exempel per del: de faktiska
delarna blev 45 träning, 64 validering och 64 separat slutprov. 100 SGD-steg kördes
i två delar, 32+68, med lärhastighet 0,1 och seed 20261204.

| Mått | Resultat |
|---|---:|
| Valideringsförlust | 4,15287694 → 3,58711519 |
| Valideringsträff | 3,125 % → 12,5 % |
| Slutprovsförlust / träff | 3,63048671 / 12,5 % |
| Faktiska scenarrayer | 56 052 B |
| Logiska fasord / använda celler | 2 786 B / 1 393 av 2 304 |
| Modellfil inklusive 145 B övningssession | 57 576 B |
| Konservativ explicit arbetsbuffertuppskattning | 519 102 B |
| 100 SGD inklusive fyra valideringspass | 10 193,97 ms |
| Hela acceptansprovet inklusive facit/fil/slutprov | 13 900,97 ms |

Alla 1 232 parametrar och RNG efter träning matchade den oberoende numeriska
kvantiserade referensen exakt. Över 32 indata matchade också alla 96 observerade
INPUT/HIDDEN/OUTPUT-faser. Samtliga sju scenarrayer och övningssessionen återlästes
exakt; nästa SGD gav samma koordinatbitar. Lägsta avläsningsmarginal var 38,50.
En ändring av enbart en faktisk bias-koordinat ändrade det lärda svaret; ingen
skuggarray kunde ge det tidigare svaret som genväg. Brus- och poseprov bevarade
det avkodade tillståndet inom den deklarerade marginalen.

Den rena numeriska referensens 100 uppdateringar tog 21,92 ms, utan geometrisk
avläsning, valideringspass eller I/O. Det är ingen jämförelse med lika kostnad;
den visar dessutom att detta första bokstavliga geometriska utförande har hög
overhead. Ingen hastighetsvinst påstås. Fasgranskningen tog 1 801 ms och packning/
återläsning 24,49 ms; fasintervallen innehåller diagnostik, INPUT även clone/init,
och är därför inte isolerade kärntider. Arbetsbuffertsiffran är en uttrycklig
konservativ beräkning av typade buffertar, inte mätt heap, RSS eller total RAM.

100-stegskörningens tider ovan mättes inom denna uppdatering före den sista
deadline-/yieldrättningen. Den numeriska regeln, kodboken och dess facit är
oförändrade, men async tidskontroller/yields ändrades. Tiderna utges därför inte
för en ny mätning av slutversionens genomströmning.

### Integration, rättningar och begränsningar

Det riktiga Qt/native-provet använder musknapparna för STARTA, material, PAUSA
och PROVA. Det kontrollerar förbättrad blandad träning, samma nio klots faktiska
canvaspositioner, enbart geometriska modellfält, avläst svar och registrens
övergångar. Sedan förstörs webbvyns RAM, den exakta filen återläser automatiskt
utan träning, och nästa START fortsätter från 32 till 64 behållna SGD-steg.
En sådan körning gav **57 622 B** modellfil, lägsta marginal **36,497** och
valideringsförlust **4,15287694 → 3,92683299**. En gammal ternär rolling-fil
förblev byteexakt oförändrad. Ingen GPU kördes och Main startades inte om.

Granskningen hittade och rättade verkliga fel: ett native ERROR-svar kan komma
efter atomiskt filbyte, så alla sådana skrivningar markeras ovissa före nytt
arbete; osparad kö måste bevaras/rebaseras vid verifierad återhämtning; den
gemensamma scenen måste återställas när man lämnar en annan operatör; tillväxtens
kontroll/kandidat måste dela en ägd datafångst. Ett native fel efter filbyte
återskapades i ägd temporär katalog och visade varför en automatisk omskrivning
vore fel. UI-nummer cacheas separat, eftersom hel koordinatavläsning i varje
60 Hz-statusruta annars skulle lägga onödig kostnad utanför beräkningskärnan.

Qt-återgångsprovet upptäckte dessutom ett verkligt ägarfel: BYGG nollställde
punktbutiken före invalidateData, men lämnade den gamla ägaren kvar under det
tomma intervallet. En liten diagnostisk 128-punktspool misstogs då för den
geometriska datorns RAM. Ägaren markeras nu som data vid varje sådan ombyggnad,
och återgång återställer exakt samma kvarhållna 2 304-punktersmodell. Provet
behöll sitt exakta tillståndskrav och passerade efter produktionsrättningen.

Helkörningen omfattade 24 Qt-fall. Den gav först 19 PASS och fem fel. Fyra var
gamla fixturantaganden: legacy-startup fick en oavsiktlig extra skrivning genom
att fixturen använde prepare i stället för read-only resume, och Advanced-listan
saknade den nya operatören. Den femte var ägarfelet ovan. De fyra legacyfallen
passerade efter fixturrättningen (44,485 s), och det nya geometriska fallet efter
produktionsrättningen (22,102 s). Därmed passerar alla 24 över helkörningen och
berörda omprov. Den första nya fixturen hade också ett felaktigt ModelStore-
attribut; det rättades utan att testkrav ändrades.

Första Qt-tidsmätningen hittade att kärnans gamla budgetkontroll bara omfattade
SGD-loopen och inte före-/eftervalidering: en angiven femsekundersbudget kunde
ge PASS efter cirka åtta sekunder. Detta behandlas som ett verkligt fel, inte
som tillåten hastighetsvinst. Slutversionens deadline omfattar förberedelser,
alla faser och hela valideringen. BUDGET ger metricsComplete=false och after=null,
aldrig en accepterad modell. Tillväxt delar en yttre deadline och jämför endast
fullständiga, matchade försök. Det automatiska passets tak är nu 15 s, eller
den positiva körbudgetens kortare återstående tid. Paus avbryter provkandidaten
vid kooperativ gräns och sparar kvarvarande material innan avslut.

Slutliga 11 kärntester och 17 Workbench-tester passerar, inklusive fake-clock-
utgång mitt i före-/eftervalidering och en riktig 50 ms-gräns som inte skriver
över kvarhållen modell. Två fortsatta nollbudgetförsök med ofullständigt resultat
bevarar modell/fil och fortsätter tills paus. 54 codec/native-fall (ett befintligt
Windows-symlänksprov SKIP) samt 51 controller/vy/geometri/klockfall är godkända.
De åtta berörda geometriska codec/native-fallen passerade igen efter sista
kärnrättningen. Den riktiga geometriska Qt-kedjan passerade också efter den
rättningen på 24,199 s: samma 57 622 B-fil, steg 32 → 64 och exakt återläsning,
med lägsta observerad marginal 37,505. Shared-scene och data/persistens i äldre
operatörer passerade dessutom tillsammans på 12,639 s. Main är fortfarande
inte omstartat; ny laddad markör verifieras efter vanlig omstart.

En färsk avgränsad slutgranskning hittade att Workbench först återanvände
träningspassets ursprungliga budget när tillväxt startade. Efter rättningen
räknas återstående tid på nytt efter kapacitetsförberedelse. Kontroll efter
träning/tillväxt och efter asynkron packning före skrivning hindrar sen admission
av en lärcheckpoint. En redan påbörjad skrivning dräneras konsekvent. Köat
material får sparas med den tidigare validerade geometrin även när beräkningen
nått budgeten. Två riktade tidsregressioner använder verklig kärna och kontrollerad
klocka; samlade 16 Workbench-fall passerade på 54,14 s och det sista nya fallet
plus två berörda omprov på 19,24 s. Slutgranskaren bekräftade därefter att den
konkreta blockeraren är eliminerad. Inga nya funktioner lades till i det omprovet.

QUEUED är fortsatt obekräftat RAM-material tills sparning har kvitterats. Manuell
paus avbryter en provkandidat och sparar kön innan färdig paus; hide/cancel gör
inga nya skrivningar, och unload kan förlora ännu obekräftad inmatning. Kodcellens
brusmarginal är inte ett löfte om oändlig upplösning. Målbilden med alla tänkbara
positioner ger inte motsvarande oberoende vikter eller automatiskt högre IQ.

### Återkörning och bevarat underlag

Källversion: sammanhängande patch 068. Kör från projektroten med appens Python:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_model_codec tests.test_game_engine_model_store -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_clock -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_app_patch -q
```

Den oberoende numeriska referensen och fasgranskningen finns i första testmodulen
(HARNESS, numerical, numericalSGD). För det större 100-stegsprovet användes samma
HARNESS via Node `--input-type=module -e` i ArtifactBudget, med
`O.addMaterial(O.initSession(),'{"input":["q","2","3","_"],"target":"5"}')`,
`O.prepareDataset(...,{maxExamples:64})`,
`C.createModel(installation(256,.5),d.vocab,{hidden:16,seed:20261204})`,
`C.trainAsync(...,{steps:32,learningRate:.1})` följt av 68 steg. Samma RNG väljer
de 100 numericalSGD-exemplen. 32 validation-indata körs därefter genom C.forward
med onPhase-facit. PackModel med learningState skrivs till en enda temporär fil,
återläses och nästa SGD jämför alla sju scenarrayers råbyte. Fullständiga numeriska
testfall, inte råa browserprofiler eller kördumpar, är det bevarade underlaget.

Exakt fristående återkörningskommando för den större konfigurationen (det skriver
bara en ägd temporär modellfil). På en långsammare maskin kan den första tidsgrinden
välja 32 i stället för 100 SGD; resultatets actualSGD redovisar vad som utfördes:

```powershell
@'
import json, os, subprocess, tempfile
from pathlib import Path
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_geometric_computer import HARNESS, NODE, PROJECT
script=HARNESS+r'''
import * as O from './qml/components/engine/RelationCloudOmni.js';
import {packModel,unpackModel} from './qml/components/engine/RelationCloudModelCodec.js';
import {writeFileSync,readFileSync,statSync} from 'node:fs';
const begun=performance.now(),session=O.addMaterial(O.initSession(),'{"input":["q","2","3","_"],"target":"5"}').session,d=O.prepareDataset(session,{maxExamples:64});
const m=C.createModel(installation(256,.5),d.vocab,{hidden:16,seed:20261204}),initial=C.inspect(m),p=numericParameters(m);
const first=await C.trainAsync(m,d,{steps:32,learningRate:.1}),elapsed=performance.now()-begun;
let last=first,second=null;if(elapsed<7000){second=await C.trainAsync(first.model,d,{steps:68,learningRate:.1,budgetMs:20000-elapsed});last=second;}
const updates=first.updates+(second?.updates??0),trainingWallMs=performance.now()-begun;
let ref=structuredClone(p),rng=initial.rng;const referenceBegan=performance.now();
const random=()=>{rng=(rng+0x6d2b79f5)>>>0;let x=Math.imul(rng^(rng>>>15),1|rng);x^=x+Math.imul(x^(x>>>7),61|x);return ((x^(x>>>14))>>>0)/4294967296;};
for(let i=0;i<updates;i++){const j=Math.floor(random()*d.train.count),ids=Array.from(d.train.contexts.subarray(j*4,j*4+4));ref=numericalSGD(ref,numerical(ref,ids,16,64),d.train.targets[j],.1,16,64);}
const referenceCpuMs=performance.now()-referenceBegan,actual=C.inspect(last.model);for(const key of Object.keys(ref))assert.deepEqual(Array.from(actual[key]),ref[key]);assert.equal(actual.rng,rng);
const phaseBegan=performance.now(),phaseBoundaryMs={INPUT:0,HIDDEN:0,OUTPUT:0};let verifiedPhases=0;
for(let i=0;i<32;i++){const ids=Array.from(d.validation.contexts.subarray(i*4,i*4+4)),f=numerical(ref,ids,16,64);let time=performance.now();
 const r=C.forward(last.model,ids,{onPhase:r=>{let end=performance.now();phaseBoundaryMs[r.phase]+=end-time;time=end;verifiedPhases++;
 if(r.phase==='INPUT')assert.deepEqual(Array.from(r.state.input),ids);if(r.phase==='HIDDEN')assert.deepEqual(Array.from(r.state.hidden),f.hidden);
 if(r.phase==='OUTPUT'){assert.deepEqual(Array.from(r.state.logits),f.logits);assert.deepEqual(Array.from(r.state.probabilities),f.probabilities);}}});assert.equal(r.answerIndex,f.answer);}
const phaseAuditWallMs=performance.now()-phaseBegan,packBegan=performance.now(),packed=await packModel(last.model,{label:'Coordinate benchmark 64 mixed',learningState:session});
writeFileSync(process.env.GG_GEOMETRIC_BENCH_FILE,packed.bytes);const fileBytes=statSync(process.env.GG_GEOMETRIC_BENCH_FILE).size,loaded=await unpackModel(new Uint8Array(readFileSync(process.env.GG_GEOMETRIC_BENCH_FILE)));
const packReloadWallMs=performance.now()-packBegan;
function exact(a,b){for(const key of S.GEOMETRY_ARRAY_FIELDS)assert.deepEqual(new Uint8Array(a.scene.geometry[key].buffer),new Uint8Array(b.scene.geometry[key].buffer));}
exact(last.model,loaded.model);assert.deepEqual(loaded.learningState,session);
const n={...d,validation:{...d.validation,count:1,contexts:d.validation.contexts.slice(0,4),targets:d.validation.targets.slice(0,1)}},nextBegan=performance.now();
const a=await C.trainAsync(last.model,n,{steps:1,learningRate:.1}),b=await C.trainAsync(loaded.model,n,{steps:1,learningRate:.1});exact(a.model,b.model);
const nextContinuationWallMs=performance.now()-nextBegan,testBegan=performance.now(),test=C.evaluate(last.model,d.test),testWallMs=performance.now()-testBegan;
const description=C.describe(last.model),benchmarkWallMs=performance.now()-begun;
console.log(JSON.stringify({status:last.after.loss<first.before.loss?'PASS':'LEARNING_DID_NOT_IMPROVE',dataset:{train:d.train.count,validation:d.validation.count,test:d.test.count,materialCount:1},hidden:16,clouds:9,points:2304,actualSGD:updates,before:first.before,after:last.after,test,
 geometryBytes:description.geometryBytes,workingBytesEstimate:last.workingBytes,requiredCells:description.requiredCells,encodedBytes:description.encodedBytes,parameterCount:description.parameterCount,modelFileBytes:fileBytes,learningStateBytes:packed.learningStateBytes,
 trainingWallMs,wallMsPerSGDIncludingValidation:trainingWallMs/updates,trainingCommittedPhases:4*updates,trainingExecutedPhases:4*updates+6*d.validation.count*(second?2:1),
 phaseAuditWallMs,phaseBoundaryMs,phaseBoundaryScope:'INPUT includes clone/validation/preparation; intervals include diagnostic coordinate readback, not isolated kernel times.',verifiedPhases,
 numericalReference:{steps:updates,allParametersExact:true,predictionPhasesExact:true,cpuMs:referenceCpuMs},checkpoint:{allCoordinatesExact:true,sessionExact:true,nextSGDExact:true,packReloadWallMs,nextContinuationWallMs},testWallMs,minReadMargin:actual.minMargin,benchmarkWallMs}));
'''
with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
    env=dict(os.environ,GG_GEOMETRIC_BENCH_FILE=str(scratch.path/'coordinate-benchmark.ggmodel'))
    result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=50)
    scratch.check_budget()
    if result.returncode:
        raise RuntimeError(result.stderr[-7000:])
    report=json.loads(result.stdout)
assert not scratch.path.exists()
report['scratchCleaned']=True
print(json.dumps(report,ensure_ascii=False))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Visuell QA av den faktiska nya primärvyn i ägd Chromium vid 1 000×720 visade
nio klot, ett canvas, STARTA/PAUSA, materialfält, modellmått och grafer utan
dokumentspill. Även 320×430, 320×660 och 800×660 passerade. Den vyn använde
read-only model-list-fixtur för tomt lager, inte native lagring; riktig lagring
provas separat i Qt-kedjan ovan. Visningen hade noll träningssteg och användes
inte som bevis för inlärning. Bilden levererades från RAM. Chromium stängdes,
profilens **15 089 085 B** städades och sista Qt-fixturen frigjorde **57 999 B**.
Även benchmarkens modellfil och alla andra ägda testkataloger städades. Inga nya
modeller, bilder, browserprofiler eller korpusdumpar bevarades i källträdet.

Leveransmarkören är 068. Dess tre fryst-process-/ny-process-/QML-regressioner
passerar efter funktionskontrollerna. Huvudprogrammet är inte omstartat och
dess laddade markör får därför inte påstås ha ändrats av dessa diskändringar.

### Main 068 · faktisk mus-/skärmverifiering efter användarens omstart, 2026-12-05

Användarens bilder och en färsk semantisk/visuell observation visar laddad 068.
Utgångsläget var KLAR/FORTSÄTT efter cirka 4 s, noll pass och noll behållna steg.
Bilderna bevisar inte orsaken till det stoppet. Kodgranskningen visar att manuell
paus under första valideringen kan ge exakt detta läge; normal nollbudget har
ingen automatisk fyrasekundersgräns. Ingen sådan automatisk gräns återskapades.

Root klickade faktiskt FORTSÄTT med gg-desk och observerade samma Main med
gg-live-eyes, utan omstart, konfigurationsändring eller nytt nät. Vid 30,4 s
visades fortsatt drift, tre godkända pass, 96 behållna SGD-steg, 384 geometriska
övergångar och valideringsförlust 4,1529 → 3,7040. Därefter klickades PAUSA.
Slutläget var pausat efter 67,7 s: sex pass, sex förbättringar, 192 steg,
768 övergångar, 16 neuroner och valideringsförlust **4,1529 → 3,5150**.
Ingen tillväxt inträffade i detta korta prov och ingen sådan påstås.

En oberoende läsning genom CloudStore().request('model-load',
'geometric-checkpoint') gav native PASS, kind geometric, 16 neuroner,
**192 steg / 768 övergångar / 57 526 B**, boundGeometry och learningState.
Det verifierar sparningen; användarens faktiska modell lämnades pausad med dessa
framsteg. Inget nytt material lades till och inga äldre modeller skrevs över.
Laddad Main 068 är därmed accepterad för den observerade start-/lär-/pausvägen.

Under drift visade ett faktiskt ensekundersfönster 24,8 bilder/s trots målet
60 Hz. Det är en observerad punkt, ingen genomsnittlig FPS-/CPU-/energimätning.
Första passets hela validering tar flera sekunder; noll behållna steg före första
kvittensen betyder därför inte i sig att beräkningen stått still. Inga
60 Hz-prestanda eller långa obevakade körningar har verifierats av detta prov.

Exakta anrop från denna observerade session: gg-eyes frame --region
810 100 1460 1040, gg-desk click --x 745 --y 171, ny gg-eyes frame --region
810 180 1460 920, därefter gg-desk click --x 814 --y 170 och en färsk slutbild.
Koordinaterna gällde den då observerade 1 707×912-logiska klienten med
bild-till-fönster-skala 2/3; de ska inte återanvändas utan färsk observation.
De få stillbilderna bevisar de rapporterade statuspunkterna, inte varje
mellanliggande rörelsebild. Bilder levererades från RAM och sparades inte.
gg-eyes stop bekräftade off, noll aktiva fångster och noll buffertbyte. Ingen
källa eller programpatch ändrades; endast denna acceptansnotering och katalogen.

### Individuella XYZ-volymceller · sammanhängande uppdatering 069, 2026-12-05

**Avsikt och fynd.** Användaren vill behålla samma nio klot men låta varje punkt
använda hela sin klotvolym individuellt. Spiralerna i 068 kom från den fasta
radien/höjden och den korrelerade fasadresseringen. En dekorativ utspridning hade
inte ändrat minnesbegränsningen. Därför ersätts den primära kodningen med verklig
XYZ-volymkodning; beräkningarnas logiska nät och träningsregel bevaras.

**Genomförande.** `RelationCloudVolumeGeometry.js` har tre oberoende 12-bitars
cellkoordinater. Kubcellcentrum u avbildas till klot med
F(u)=u·||u||∞/||u||₂, omvänt H(p)=p·||p||₂/||p||∞; noll definieras separat.
Det ger 36 kodbitar/punkt. Varje punkt/axel har en fast, icke-linjär referensoffset
så att nollminne sprids genom volymen. Det är ingen jämn sfärisk sampling och
varken exakt centrum eller rand ligger i det ändliga centrumgittret. En begärd
XYZ-position snäpps till närmaste kubcell och återges inom klotvolymen.

16-bitars logiska ord packas över 12-bitars axelgränser utan 36-bitars JS-skift.
Världskoordinaterna observeras som Float32, molnens faktiska avrundade rotation
inverteras och cellmarginal kontrolleras. H:s globala Lipschitzgräns 3√3 täcker
även axelmaximumbyten och lägen nära noll. Deklarerat syntetiskt brus använder
ett 6σ-intervall, inte en absolut garanti för obegränsat Gaussbrus. Minsta
godtagna marginal är fyra. Varken facit eller fristående vikter används vid
avläsningen. Samma-pool-transport bevarar även oanvända punktlägen byteexakt.

V2 har bara tidigare fält plus `axisBits:12` och samma sju scenarraysektioner.
Äldre v1-filer fortsätter att valideras och kan fortfarande återläsas. Workbench
verifierar filen, uppgraderar dess alla logiska ord i RAM och markerar att den
nya geometrin ännu inte är sparad. Ingen tränings-/RNG-/räknarändring sker vid
uppstart. Vid första v2-ersättningen av en v1-rullfil arkiverar native-lagret
exakt original under samma lås. Filkvot, antal, diskreserv och temporär
ersättningskostnad förkontrolleras inklusive arkivkopian. Fel vid arkivering
avbryter ersättningen. Äldre manuella och continuous-filer rörs inte.

**Kapacitet och gränser.** Vid h=16/v=64 behövs 1 393 logiska ord/620 punkter;
h=64/v=64 behöver 4 945 ord/2 198 punkter och ryms nu i befintliga 2 304 punkter.
V1 behövde en punkt per ord. De befintliga Float32-scenerna är fortfarande
56 052 B vid 2 304 punkter; färre aktiva kodpunkter är inte samma sak som en
mindre faktisk scenfil. 36 bitar/cell är ett ändligt kodutrymme, inte oberoende
extra neuroner/vikter eller bevis för obegränsat virtuellt minne. Specialregister
och nätets topologi gör inte alla kodkombinationer till giltiga maskintillstånd.
64-neurongränsen och den lilla fyra-teckens prediktorn ändras inte av denna patch.

**Verklig användarmodell, endast läsning.** Genom befintliga
`CloudStore().request('model-load','geometric-checkpoint')` lästes en sammanhängande
sparad 068-modell med 16 neuroner, **256 SGD-steg och 1 024 övergångar**. I Node
uppgraderades en RAM-kopia: samtliga logiska ord, seed/RNG/räknare, sannolikheter,
svar och nästa riktiga SGD-steg stämde exakt mellan v1 och v2. V2 packades i RAM
och godkändes oberoende av `validate_model_file`. V1 var **57 525 B**, v2 **57 539 B**
(+14 B metadata), aktiv avläsningsmarginal 166,80. Ingen användarfil skrevs och
Main startades inte om. Provets ArtifactBudget hade noll filbyte och städades.
Återkörningsmetoden är samma codec/core-kedja som testerna nedan; modellpayload
överfördes med stdin och loggades inte. Det inlärda användarmaterialet sparades
inte som ny testdata.

**Prestandafel och åtgärd.** Den första v2-integrationen avläste hela reservpoolen
i varje fas. Det riktiga blandade provet (64 train/64 validation/64 test,
h=16/2 304 punkter, 32 SGD) hann utföra SGD men inte slutvalidering inom samma
15-sekundersbudget; resultatet var korrekt BUDGET, ofullständigt och behölls
inte. Workbench- och Qt-proven underkände detta. Efter ändringen avläser interna
faser endast de 620 aktiva punkterna i en fullständigt antagen egen modell.
Offentlig inläsning/validering, punktinspektion, filpackning och native admission
kontrollerar fortfarande alla punkter. Reservpunkter/padding lämnas oförändrade.
Inga dataset, acceptanskrav eller tidsgränser sänktes för att dölja felet.

Samma fristående Node-prov blev sedan PASS/metricsComplete på **4 763,87 ms**
väggtid, **4 763,72 ms** i motorns `cpuMs`-fält inklusive validering. Fältet
är förfluten arbetstid inklusive yields, inte uppmätt process-CPU-tid. Förlust
**4,15287694 → 3,92683299**, träffsäkerhet **3,125 → 9,375 %**, 32 SGD och
128 behållna övergångar; ytterligare 384 övergångar avsåg separat före/efter-
scoring. Konservativ explicit arbetsbuffertuppskattning **814 204 B**, inte
process-RAM/VRAM eller en peakmätning. Provets ägda scratch städades. Detta är
en optimering av v2-motorn, ingen visad fördel mot vanlig numerisk beräkning.

**Verifiering och reproduktion.** De beständiga testfallen använder installerad
Node och riktig isolerad QtWebEngine/native store. Berörda kommandon från rot:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_volume_geometry -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_model_codec tests.test_game_engine_model_store -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_clock tests.test_game_engine_cloud_geometry -q
```

Core/volym: **21 PASS**. Workbench: samtliga **20 fall PASS över berörda körningar**;
efter prestandakorrigeringen återkördes det tidigare underkända blandade provet
och tre berörda migration-/XYZ-/låsningsfall, **4/4 PASS på 13,725 s**. Controller,
ComputerView, klocka och delad geometri: **51 PASS på 3,283 s**. Oberoende smal
källgranskning fann ingen kvarvarande blockerare i aktiv-prefix/full-admission-
separationen; `inspectPoint` kontrollerar även oanvänd punkt 2303.

Codec/native store täcker **66 unika fall: 65 PASS och ett befintligt
Windows-symlänkfall SKIP**. Gruppen före sista nya concurrencyfallet var 65 fall
på 8,265 s; därefter passerade det ändrade backup-durabilityfallet och nya
concurrencyfallet, 2/2 på 0,238 s. Kvotfel, arkivfel, första v1→v2-ersättning,
deduplicerat arkiv och samtidiga skrivningar ingår.

Det nya Qt-fallet
`test_xyz_volume_preserves_legacy_learning_and_moves_one_real_memory_point`
bygger och tränar v1, skriver native checkpoint, återskapar vyn och verifierar
skrivfri v2-uppstart. Ett verkligt knapptryck beräknar/sparar v2 och exakt v1-
arkiv. Ett ytterligare knapptryck flyttar en koefficientpunkt i alla tre axlar:
alla andra punkters Float32-byte, seed/RNG och träningsräknare förblir identiska,
medan inferensens sannolikheter ändras. Återstart av testvyn återladdar samma
geometri exakt. Efter prestandakorrigeringen passerade hela Qt-gruppen:
**25/25 på 227,349 s**. Inlärningskedjan behöll steg 32 och återupptog till 64,
valideringsförlust 4,15287694 → 3,92683299, sparad fil **57 636 B** och
minsta avläsningsmarginal **165,40**. Migration-/XYZ-fallet bevarade alla ord,
skrev ett exakt **57 491 B** originalarkiv och en **57 521 B** v2-checkpoint,
bevarade räknare och övriga punkter samt ändrade inferensen. Båda använde noll
native GPU-jobb. De två ägda testkatalogerna frigjorde **58 013 B** respektive
**115 012 B**; alla 25 fall använder motsvarande ägda/städade scratchkataloger.

**Visuell QA.** Verklig HTML/Three.js i en ägd lokal Chromium, med en tom
read-only model-list-fixtur, visar åter volymmoln i samma nio klot. Ett canvas,
inga horisontella överspill vid 1 000×720, 320×430, 320×660 och 800×660. Det
stängda frivilliga “Punktens XYZ-läge” kan öppnas och dess sparknapp nås i alla
storlekar. Bilden levererades från RAM. Ingen användarmodell eller Main-vy
ändrades av bildprovet. Browsern stängdes och **15 121 267 B** ägd testprofil
städades; ingen bild, korpusdump eller modellkopia behölls i källträdet.

Slutlig källversion är patch **069**. `tests.test_app_patch` gav **3/3 PASS**
på 0,774 s efter funktionskontrollerna och provar fryst laddad markör samt ny
process/QML-visning. Filkatalogen uppdateras efter dessa källändringar. Main
startades inte om; 069 ska verifieras i titelraden vid användarens nästa vanliga
omstart. Denna rapport behåller korta resultat och reproducerbara testfall, inte
ursprungliga kördumpar eller hela temporära profiler.

### Arbete, deterministiska arbetsbanor och inlärningstakt · 070, 2026-12-05

**Användarens avsikt.** Geometrin ska vara den virtuella maskinens läsbara
tillstånd, som en tredimensionell kod. Utfört arbete ska ge verkliga geometriska
övergångar och samma start/indata ska ge samma beräkningsbana. Användaren
påpekade att mycket snurr och få förbättringar såg ut som fusk. Det kräver en
kontrollerbar koppling mellan visning och beräkning, inte mer aktivitetsanimation.

**Faktiskt observerad Main 069.** Färsk skärmbild av titelraden verifierade 069
efter användarens omstart. I drift vid 335,8 s visades 15 pass, fyra förbättringar,
noll tillväxter, 935 försöks-SGD och 384 behållna steg från tidigare 256;
valideringsförlust 3,4919 → 3,3920. Vid 493,0 s visades 21 pass, samma fyra
förbättringar/384 steg och 1 351 försöks-SGD. De följande 157,2 s gav alltså
416 ytterligare försökssteg men ingen behållen förbättring. Det var inte ett
hang. Native läsning verifierade den sparade v2-modellen: 16 neuroner,
384 steg/1 536 övergångar/57 539 B. Main fortsatte orörd; inga muskommandon,
omstarter eller användarfilskrivningar gjordes i undersökningen. Stillbilder
levererades från RAM; gg-eyes stop bekräftade noll aktiva fångster/buffertbyte.

**Bristerna bakom beteendet.** Root och en separat källgranskning bekräftade
att primärstarten startade en obegränsad geometrisk bärarklocka och att varje
publicering återstartade den. Den ändrade visade poser men inte neurala vikter.
Att kalla det mer inlärning vore missvisande. Oberoende RAM-prov på den faktiska
384-stegsmodellen visade också att fyra olika hastigheter alla förkastades
med samma 32 exempelordning: efterförlust .1→3,52990709; .05→3,44401317;
.2→3,78947558; .025→3,40182966, mot före 3,39200621. Femte provet med .1
gav exakt samma samtliga ord och slut-RNG som första .1. Bästa modellen var
korrekt bevarad, men sökloopen upprepade redan misslyckade försök.

**Profilering, omfattning.** Riktig Node-kärna, h=16/2 304 punkter, samma
64 train/64 validation, 32 SGD och 15 s tak. En originalkörning tog 6 014,31 ms,
en instrumenterad exakt ekvivalent 6 023,25 ms. 1 700 geometriska läsningar
innehöll 4 028,56 ms i Volume.read och 342,19 ms world-observation. De
512 projektionerna tog 634,89 ms. Samma 512 faser läste sin identiska källa
igen före skrivningen: 1 300,40 ms; andra 512 nya läsningar var nödvändig
efterkontroll: 1 292,12 ms. Neurala operationer exklusive geometri tog totalt
18,72 ms. Validering före/efter tog 2 278,51/2 237,81 ms. 128 yields tog
952,44 ms. Kategorierna överlappar och ska inte summeras. Tider är förfluten
instrumenterad tid, inte process-CPU eller effekt. Kumulativ typed-buffertrafik
127 505 852 B/1 393 289 allokeringar är inte samtidigt RAM; JS-arrayer tillkommer.
Behållen geometri var fortfarande 56 052 B. Detta visar kostsam kodning och
kontroll, inte en redan effektiv geometrisk processor.

**Ändringar.** En v2-fas återanvänder sin egen nyss observerade källa för
layout/padding i samma synkrona fas. Referenser och tid måste fortfarande
stämma. Efter skrivning sker en ny fysisk avläsning/ordjämförelse, och nästa
fas läser koordinater på nytt. Volymavläsningen använder skalärer i stället
för massor av tillfälliga punktarrayer, med oförändrad räkneordning och
konservativa felgränser. En fryst kopia av föregående läsare finns i det
avgränsade regressionstestet som ett oberoende numeriskt jämförelseunderlag.

Samma datamängd och kodningsregel i en parad före/efter-mätning: **32 SGD
4 895 ms → 1 957 ms (2,50×)** och **128 SGD 8 162 ms → 3 483 ms (2,34×)**.
Samtliga ord, RNG, övergångar och före/efter-resultat stämde exakt. 32-stegs-
förlusten var 4,15287694 → 3,92683299; 128 steg gav 3,47861400. Detta är två
enskilda parade prover med bildcallback avstängd, ingen statistisk
genomsnittshastighet och ingen jämförelsefördel mot vanlig numerisk beräkning.

Primärpasset gör nu 64 användbara SGD mellan samma fullständiga valideringar.
Ett före-prov på färsk modell gav 64 SGD på 6,157 s, förlust 3,70925573 och
15,625 % rätt; 32 steg gav 3,92683299/9,375 %. Längre pass ensamt löste inte
den verkliga 384-stegsplatån: .025×64 och ×128 gav förlust 3,42586673 respektive
3,44034551 och förkastades korrekt. Därför införs `sampleRound` efter fyra
fullständiga förkastade hastighetsprov från samma bästa modell/material.
RNG-offseten `(rng+imul(round,0x9e3779b1)) mod 2^32` skrivs och verifieras i
provgeometrin före SGD. Round 0 är exakt bakåtkompatibel. Kontroll/kandidat
använder samma round. Förkastade prov ändrar inte behållna vikter/RNG; ny bästa
modell eller nytt material återställer sökschemat. Det är begränsad
körstyrning; sökschemat serialiseras inte som fristående lärda parametrar.

**Visningen.** Primärkörningen fryser tidigare bärartid och startar ingen
ersättningsklocka. Efter verkliga verifierade faser kan kärnan vid befintliga
yields skicka en fullständigt avläst egen scenkopia, högst 30 Hz normalt/60 Hz
tillåtet. Kopieringen stryps före allokering. Träning/validering, faktisk fas
och antal färdiga SGD i arbetsgrenen visas. Den kopian är endast ett begränsat
renderunderlag och kan inte bli källa för observeModel, sparning eller nästa
operator. Alla slut-/förkastnings-/budget-/avbrottsvägar rensar den. Inga
simulerade mellanbilder läggs till. Vald punkts spår innehåller högst sju
observerade lägen. En granskning hittade att vald punkt behövde nollställa sitt
spår även när koordinaterna stod stilla; det korrigerades före leverans.

**Riktig Qt-kedja hittills.** Två berörda native/Qt-fall passerade på 18,626 s:
arbetskoordinaternas faktiska XYZ matchar renderbufferten, bästa modellens steg
var fortfarande noll under första valideringen, ingen bärarklocka var aktiv,
och provbufferten var rensad efter paus. Träningen behöll **64 steg**, sparades
och fortsatte till **128** efter återskapad vy; förlust **4,15287694 → 3,70925573**.
Native checkpoint **57 620 B**, minsta marginal **175,52**, noll GPU-jobb.
Separat v1→v2-/XYZ-test bevarade inlärning och exakt originalarkiv. Dessa
testkataloger städades och frigjorde 57 998 respektive 115 012 B.

Återskapas från projektroten med installerade verktyg och ägd ArtifactBudget:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_volume_geometry -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_clock tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_dashboard -q
```

De 59 controller-/vy-/klock-/geometri-/dashboardfallen passerade på 3,773 s.
Fullständiga slutresultat tillkommer nedan. Oförändrade faktagränser: CPU:n
utför fortfarande de fasta numeriska reglerna och geometrins projektion/
avläsning. Oändligt minne, en egen effektiv virtuell CPU/GPU/cache, en fysisk
ljusdator eller ChatGPT-förmåga har inte visats av denna ändring. Ingen
ytterligare användarinlärning påstås utan ett faktiskt förbättrat resultat.

Slutlig funktionskontroll: **26 core-/volymfall PASS på 7,27 s**, inklusive
fryst tidigare avläsare, färsk fysisk write-verify, stale-observation-fel,
round-0-numerik, separat RNG-/SGD-facit för nonzero round, callbackkopior,
strypning samt budget/avbrott. **25 Workbench-fall PASS på 45,665 s**; efter en
liten rättelse av tomt lagers statusetikett och avslutad fasvisning passerade
två berörda etikett-/pausfall på 0,401 s. **Hela 25-falls Qt-gruppen PASS på
209,695 s**, inklusive övriga diagnostiska operatorer, exakt lagring/fortsättning,
arbetskoordinaternas matchning mot vyn och frånvaro av falsk bärarklocka.

Visuell QA av faktisk tränande HTML/Three.js med RAM-lagringsfixtur visade
`verified-working-coordinates`, **56 052 B** provscen, INPUT/VALIDERING,
scenens egen tid noll och bärarklocka av. Paus återgav retained-coordinates
och noll preview-byte. Ett canvas och inget horisontellt spill vid
1 000×720, 320×430, 320×660 och 800×660. Bilden levererades från RAM. Browsern
stängdes och **15 130 431 B** testprofil städades. Det var en visuell fixtur,
inte native-lagringsbevis; native prövades separat i Qt. Inga användarfiler
ändrades av dessa prov och inga browserprofiler/bilder behölls.

Exakt återkörningskommando för eftermätningen (bara RAM och ägd scratch):

```powershell
@'
import json,subprocess,tempfile
from pathlib import Path
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_geometric_computer import HARNESS,NODE,PROJECT
script=HARNESS+r'''
import * as O from './qml/components/engine/RelationCloudOmni.js';
const d=O.prepareDataset(O.initSession(),{maxExamples:64}),m=C.createModel(installation(256,.2),d.vocab,{hidden:16,seed:20261204}),rows=[];
for(const steps of [32,128]){
 const begun=performance.now(),r=await C.trainAsync(m,d,{steps,learningRate:.1,budgetMs:15000,yieldEvery:4}),s=C.inspect(r.model);
 rows.push({steps,status:r.status,metricsComplete:r.metricsComplete,updates:r.updates,wallMs:performance.now()-begun,cpuMs:r.cpuMs,before:r.before,after:r.after,rng:s.rng,transitions:s.transitions});
}
console.log(JSON.stringify({train:d.train.count,validation:d.validation.count,rows}));
'''
with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
    result=subprocess.run([NODE,'--input-type=module','-e',script],cwd=PROJECT,capture_output=True,text=True,encoding='utf-8',timeout=50)
    scratch.check_budget()
    if result.returncode:raise RuntimeError(result.stderr[-4000:])
    report=json.loads(result.stdout)
assert not scratch.path.exists()
report['scratchCleaned']=True
print(json.dumps(report,ensure_ascii=False))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Före-/profiltiderna är rapportbaserade historiska mätningar; deras tillfälliga
instrumenterade moduler och råkörningar behölls inte. De frysta numeriska
avläsarregressionerna och eftermätningen ovan kan återköras från nuvarande
kanoniska källor. Ingen process-RAM-, GPU-, energi- eller genomsnittlig
FPS-fördel härleds från dessa väggtider.

**Faktiskt försök att bryta platån.** Ett enda avgränsat åtta-pass-prov körde
den verkliga Workbench-loopen på en RAM-kopia av användarens 384-stegscheckpoint,
med samma 64 valideringsfall, minDelta 0,0005 och riktiga matchade tillväxtprov.
De första fyra hastigheterna förkastades. Ny round 1 gav en annan verifierat
avläst RNG; dess .05-prov behöll förlust **3,3920062068 → 3,3907679706**.
Efter ny-bäst-reset behöll nästa .05-prov ytterligare förbättring till
**3,3858627391**. Totalt **384 → 512 behållna SGD-steg**, två accepterade pass,
noll accepterade tillväxter och fortsatt 16 neuroner; 1 280 faktiska försöks-SGD
och fyra samplingövergångar utfördes. Två checkpoints skrevs enbart i provets
RAM-lager. Det är en liten verklig förlustminskning **0,00614347**, inte ett
genombrott i generell förmåga. Det bekräftar att ändrad försöksordning kan
komma vidare från just den uppmätta upprepningen. Den enda temporära
57 539 B-kopian städades i ägd ArtifactBudget. Main och användarfiler ändrades
inte; användarens faktiska modell har inte automatiskt fått dessa provsteg.

De 14 loggade kärnanropens `cpuMs` summerade till 49 559 ms, inklusive yields;
provets totala väggtid loggades inte och ska inte härledas ur den summan.
Exakt återkörningsmetod nedan kräver att den befintliga checkpointen fortfarande
är den refererade 384-stegsmodellen. Om användaren har tränat vidare avbryter
grinden; den återställer aldrig en äldre användarmodell. Originalprovet är då
rapportbaserat, eftersom dess privata modellkopia avsiktligt städades.

```powershell
@'
import base64,json,os,shutil,tempfile
from pathlib import Path
from backend.game_engine_cloud_store import CloudStore
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_game_engine_cloud_geometric_workbench import HARNESS
loaded=CloudStore().request('model-load','geometric-checkpoint')
assert loaded.get('status')=='PASS','CHECKPOINT_READ_FAILED'
body=r'''
const saved=await unpackModel(new Uint8Array(await readFile(process.argv[1])));
assert.equal(C.describe(saved.model).steps,384,'Expected unchanged384-step source');
const ds=O.prepareDataset(saved.learningState,{vocab:saved.model.vocab,context:saved.model.context,maxExamples:64});
const before=C.evaluate(saved.model,ds.validation).loss;globalThis.__rounds=[];
const factory=await controlledFactory(`const r=await core.trainAsync(...args);globalThis.__rounds.push([args[2].sampleRound,args[2].learningRate,core.describe(r.model).rng]);return r;`);
const h=await ready({factory,files:new Map([['geometric-checkpoint',saved]])});
const r=await h.wb.api.start({budgetSeconds:0,steps:64,maxPasses:8,minDelta:.0005}),m=h.wb.api.model();
const changed=__rounds.some(a=>__rounds.some(b=>a[0]!==b[0]&&a[1]===b[1]&&a[2]!==b[2]));
console.log(JSON.stringify({passes:r.service.passes,rounds:[...new Set(__rounds.map(v=>v[0]))],newStreamObserved:changed,retainedBefore:384,retainedAfter:C.describe(m).steps,bestLossBefore:before,bestLossAfter:C.evaluate(m,ds.validation).loss,accepted:r.service.acceptedPasses,growths:r.service.growths,validationExamples:ds.validation.count,elapsedMs:r.service.elapsedMs}));
'''
with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as scratch:
    p=scratch.path/'checkpoint.bin';p.write_bytes(base64.b64decode(loaded['file']))
    env=dict(os.environ,TEMP=str(scratch.path),TMP=str(scratch.path))
    code,out,err,trigger=run_bounded([shutil.which('node'),'--input-type=module','-e',HARNESS+body,str(p)],cwd=Path.cwd(),env=env,timeout=220,max_output_bytes=65536)
    assert code==0 and trigger=='NONE','RAM_PROBE_FAILED'
    print(out.decode('utf-8'),end='');size=scratch.check_budget()['artifact_bytes']
print(json.dumps({'scratchCleaned':not scratch.path.exists(),'scratchBytesReclaimed':size}))
'@ | .\.venv-windows\Scripts\python.exe -X utf8 -B -
```

Slutlig sammanhängande diskmarkör är **070**. Efter funktionstesterna passerade
`tests.test_app_patch` **3/3 på 0,769 s**; separat färsk import visar 070. Den
observerade Main-processen behåller 069 tills användarens vanliga omstart, då
den nya laddade markören ska verifieras. Endast kanonisk kod, testfall och denna
korta rapport behölls. Ägda testprofiler, temporära modeller och bilder är
städade; inga kompletta råkörningar eller användarmodellarkiv tillkom i källträdet.

### Verklig ordkapacitet, fysisk kostnad och planerad tillväxt · 071, 2026-12-05

**Avsikt.** Användaren godkände 070:s mer arbetsbundna bild och vill att samma
modell växer till mer användbar beräkning. Under arbetet förtydligades att
etiketterna ska visa både virtuell kapacitet/utnyttjande och datorns fysiska
kostnad, med använt, ledigt och fördelning per funktion. Det ska inte bli ett
nytt nätval eller aktivitetsanimation som ser större ut än utfört arbete.

**Nuvarande fakta.** Färsk skärmobservation verifierade laddad Main **070** efter
användarens omstart. Inga klick, omstarter eller användarfilskrivningar gjordes.
Skärmbilden hölls i RAM och gg-eyes stop bekräftade noll aktiva fångster/buffertbyte.
Användarens siffror 152,9 KiB, 56,2 KiB och 144,6 KiB var fysiskt räknade
arrayer, den faktiska sparade modellfilen respektive CPU-renderbuffertar.
De var inte ett virtuellt minne som modellen genererade, och inte heller hela
processens RAM eller uppmätt VRAM.

**Exakt kapacitetsmätare.** `G.describe().memoryUsage` härleder bara skalärer
från den antagna modellens faktiska layout; inga nya tillstånds-/viktarrayer
blir auktoritet. Vid h=16/v=64 är vikter 1 232 ord/2 464 B, arbetsvärden
148 ord/296 B och kontroll/register 13 ord/26 B. Summan är **1 393 ord,
22 288 bit, 2 786 B**. 2 304 punkter × 36 kodbitar ger **82 944 bit/10 368 B**
ordpool. **60 656 bit/7 582 B** är ledigt; **26,871 %** används. 620 punkter
behövs för de använda orden. Vid h=64 krävs 4 945 ord/2 198 punkter, fortfarande
inom befintliga 2 304 punkter. V1 räknar 16, v2 36 kodbitar per punkt.

Detta är ändligt kodutrymme för ord, inte mängden kunskap, hela process-RAM,
totalt systemminne eller en garanti att alla bitmönster är giltiga neuronvärden.
Antalet teoretiska geometriska kombinationer räknas inte som oberoende RAM-byte.
Mätaren följer den behållna modellen; ett osparat tillväxtprov ökar inte dess
redovisade kapacitet. Fysiska scenarrayer är fortfarande 56 052 B vid samma pool.

**Gränssnittet.** Sex kompakta fält visar virtuellt nät, virtuellt minne och
verkliga SGD/s ovanför RAM-arrayer, filstorlek och CPU-renderbuffertar. Den
segmenterade stapeln visar vikter/arbetsvärden/register/reserv; läsbar fördelning
finns i samma arbetsvy. Sparad modellfil märks DISK med verklig filstorlek;
innan fil finns visas SCENARRAYER · RAM. Räknade RAM-arrayer inkluderar
arbetsbildens scenkopia när den finns, men inte JS/runtime/alla temporära
arbetskopior. Det är uttryckligen en redovisningsomfattning, inte process-RAM.

SGD/s är faktiskt utförda steg i slutförda prov, inklusive verkliga matchade
grenar, delat med deras uppmätta förflutna kärntid inklusive validering/yields.
Det är varken härledda punktpar/s eller fysisk CPU-/GPU-utilisering. Grafen
ARBETE · ms anger förfluten tid och undviker påstådd process-CPU-tid.
Jämförbar hastighetsvinst mot vanlig implementation, effekt och VRAM är ännu
inte uppmätta i denna mätare och får inte visas som uppfunna positiva kvoter.

**Varför inte bara fler neuroner?** Två avgränsade matchade RAM-prov jämförde
befintlig 16→20-initiering med en funktionsbevarande asymmetrisk 3:1-split.
Källmodellen hade tränats 128 SGD och valideringsförlust 3,478614. Med samma
64 valideringsfall/64 SGD/round 1 gav .1 kontroll 3,546433, befintlig kandidat
3,565940 och split 3,557618; .025 gav kontroll 3,487113, befintlig 3,488718
och split 3,495642. Splitten bevarade initiala logits exakt och fyra nya
neuroner lärde skilda funktioner, men ingen validerad fördel visades.

Ett enda längre prov använde befintlig initiering, **256 SGD per matchad gren**,
.025/round 1, samma 64-fallsvalidering och 15 s gemensamt tak. Det slutförde
**512 faktiska SGD på 10,717 s**, med kontroll 16 neuroner **3,428457** och
20-kandidat **3,441914**. Kandidaten slog ursprunget men förlorade mot lika
tränad kontroll och förkastades korrekt. Den föreslagna splitten och en höjning
till 128 neuroner infördes därför inte som en påstådd tillväxtvinst. Tidigare
16→20 var inte stoppat av 64-taket; en teknisk höjning ensam skulle inte lösa det.
Källmodellen var oförändrad och provens ägda scratch städades.

**Mer befintlig information och tydligare tillväxtförsök.** Varje tidigare pass
valde samma 64 exempel. `O.prepareDataset(...,{trainRound})` roterar nu de
befintliga stratifierade valen deterministiskt. Round 0 är byteexakt kompatibel.
Färsk seed väljer 32 text- och 32 strukturerade rader av **1 155 befintliga
träningsrader** (1 024 text/131 strukturerade). Med replay blir fördelningen
22/21/21 vid 64-radsbudget. Alla validerings-/slutprov behåller exakt samma
byte, 64 fall var, och reserverade indata förblir exkluderade. Inga externa
data, svar från slutprov, nya alfabet eller modell-/replayscheman tillkommer.
Kategorisiffrorna avser tillgängliga exempelrader, inte oberoende lagrad kunskap.

Workbench gör nu ett särskilt matchat tillväxtvarv efter fyra sparade normala
förbättringar eller fyra fullständigt förkastade normala prov. Det varvet kör
bara den befintliga kontroll/kandidat-operationen; ingen dubblerad normal
träning behövs först. Ny bredd får behållas när både matchad jämförelse och
minDelta mot tidigare bästa stöder den. En bättre kontroll kan sparas som
vanlig inlärning utan ökad growths-räknare. Nästa tillväxt kräver en ny normal
omgång; kvitton visar bredd, före-/kontroll-/kandidatförlust och varför något
behölls/förkastades. 15 s kärnbudget, fullständiga jämförelser, sparningssäkerhet
och avbrottskraven är oförändrade. Taket är fortfarande 64 neuroner.

`trainRound` och tillväxtschemat är begränsad körstyrning som återställs vid
omladdning/materialbyte; den sparade modellen, dess RNG och inlärning bevaras.
En omstart fortsätter därför med inledande urvalsfönster, inte en serialiserad
curriculum-markör. Deterministisk modellfortsättning gäller givet samma
träningsindata/round, vilket kärntesterna prövar.

**Verifierad faktisk loop.** Första gruppen gav 36 av 37 PASS på 99,668 s.
Ett nytt prov hade felaktigt antagit att de första fyra roterande .1-passen
alla skulle förbättras. Produktionen förkastade korrekt ett prov; inget krav
sänktes. Den avgränsade fixturen korrigerades till den befintliga explicita
hastigheten .025 och prövade fem verkliga iterationer. Det berörda provet
passerade på 14,964 s: fyra normala 64-SGD-pass och ett verkligt 128-SGD
matchat tillväxtpass. Fem förbättringar sparades; modellen behöll
**0 → 320 SGD**, förlust **4,1528769404 → 3,6339749586**, väggtid **14,7078 s**.
Tillväxtkvittot gav före 3,6989132864, kontroll 3,6339749586, kandidat 3,6368238698,
matched true, CONTROL_RETAINED. 20-neuronkandidaten förlorade; **16 neuroner
och 2 304 punkter behölls, growths=0**. Detta bevisar körvägen och nyttig
kontrollinlärning, inte en uppmätt fördel av större bredd.

De **37 unika Omni-/Workbenchfallen** passerar därmed över gruppen och det
berörda korrigerade fallet. **20 kärnfall PASS på 7,23 s**, inklusive exakt
kapacitetsaritmetik, v1/v2, rekonstruktion och att muterade statistik-kopior
inte blir minnesauktoritet. De oförändrade volymkodningsfallen från 070
omtolkas inte som ny fysisk brus- eller hårdvarumätning.

Återskapas från projektroten med installerade verktyg och ägd ArtifactBudget:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_geometric_workbench -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_clock tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_dashboard -q
```

De två berörda native/Qt-fallen passerade på **19,375 s**, inklusive nya
assertioner att meter 22 288/82 944 bit matchar kärnan, att fil-/RAM-etiketter
är korrekta och att uppvisade SGD/s stämmer med faktisk försöksstatistik.
Modellen sparades vid 64 och fortsatte till 128 efter återladdning; faktisk
arbetsgeometri, separat validering, v1-arkiv och individuell XYZ-redigering
fortsätter att fungera. Dessa ägda testkataloger frigjorde 57 998/115 012 B.
**59 controller-/vy-/klock-/geometri-/dashboardfall PASS på 3,855 s** efter
slutliga etikett-/layoutändringar.

**Visuell QA.** Första 320×430-provet fann att en gammal mobilregel satte
height:100% på även den nya mätarstapeln. Ingen horisontell overflow fanns,
men stapeln spillde vertikalt. Det korrigerades med en avgränsad kompaktregel;
inga storlekskrav sänktes. Slutprovet gav sex fält, exakta 26,9 % och
22 288/82 944 bit, inget kort-/dokumentspill vid **1 000×720, 320×430,
320×660 och 800×660**. Canvas behöll 411/117/214,2/351 px höjd i dessa vyer.
Den faktiska HTML/Three.js-vyn använde tom read-only storage-fixtur för bild,
inte native skrivning. En RAM-bild visade den nya fördelningen och kategorierna.
Ägd browser stängdes, **15 141 683 B** testprofil städades. Inga bilder,
browserprofiler, källkopior eller användarmodeller behölls i källträdet.

Oberoende avgränsad läsgranskning fann ingen kvarvarande blockerare i
kapacitetsaritmetik, visade mått, heldout-separation, matchning eller säker
sparning. Granskningen identifierade curriculum-omstarten som en uttrycklig
begränsning ovan. En fysisk ljusprocessor, ett fristående virtuellt datacenter,
gratis virtuellt minne eller större/billigare AI än vanlig implementation har
inte visats av denna ändring.

Slutlig full Qt-grupp körde 25 fall på 204,409 s: 24 PASS och ett första
idle-fönster underkändes (10,86 bilder/s, 11 faktiska start-/layoutbilder).
Den kontrollen hade räknat uppstart som vila. Fixturen kräver nu först en
stationär canvas under 250 ms med en hård fyrasekundersgrind och därefter
ett helt telemetrifönster efter denna tid. Det befintliga idle-kravet
**fps < 10** är oförändrat; kontinuerlig idle-rendering skulle underkännas
redan av stabilitetsgrinden. Det enda berörda dashboardfallet passerade sedan
på **12,025 s**, inklusive lägen, tema, små fönster, telemetri och dold timers
avstängning. Alla **25 unika Qt-fall** är därmed verifierade över gruppen och
den avgränsade rättelsen. Ingen produktionskod ändrades för att dölja utfallet.

Slutlig sammanhängande diskmarkör är **071**. Efter ändringar och berörda
funktionskontroller passerade `tests.test_app_patch` **3/3 på 0,809 s**;
separat färsk import visar 071. Den observerade Main behåller laddad 070 till
nästa vanliga omstart, då markören ska verifieras. Huvudprogrammet har inte
startats om av agenten. Bara kanonisk kod, testfall och denna rapport bevaras;
ägda profiler och provmodeller är städade. Filkatalogen uppdateras efter dessa
sista källändringar.

## Programmerbar kärna i samma koordinatminne — patch 072, 2026-12-05

**Ursprunglig avsikt.** Täpp till den konkreta luckan mot en programmerbar
geometrisk dator och återanvänd det som redan finns. Samma nio klot, lärda
modell och arbetsyta ska bestå. Något belägg för att slå Dense-Aquarius
Doom-demo eller dess rapporterade cykeltakt finns ännu inte.

**Inventering och beslut.** Den angivna sessionssammanfattningen lästes och
befintlig kod kontrollerades. Rotor har redan SHIFT/ADD/CSWAP/OBSERVE,
CPU/GPU-körning och verifiering, men dess faskodning ersätter XYZ-modellen vid
aktivering. Att lägga en RV32-workbench där skulle bli ännu ett växlande
system. I stället utökades befintliga GeometricComputer med adresserad fetch,
PC, register, RAM och kontrollflöde i samma ordström. Samma Computer-action,
scen, avbrott och checkpoint används. Ingen ny controller eller primär
uppgiftsväljare infördes.

V3 lägger 72 kontroll-/registerord och RAM/2 ord efter det oförändrade neurala
prefixet. Alla ord är 16 bit, två ord bildar uint32, och varje fysisk punkt
behåller sin ändliga 36-bitars XYZ-kodning. Standardprovet har 1 024 B RAM.
Vid h16/v64 används 1 393 neurala + 584 CPU-ord = **1 977 ord / 3 954 B**.
Samma 2 304-punktspool har **10 368 B** kodkapacitet; scenens sju fysiska
Float32-arrayer är fortfarande **56 052 B**. Sparningen tillför en liten
versions-/RAM-deskriptor, inte en separat register- eller viktdatabas.
Fysisk process-RAM, VRAM, effekt och cacheoverhead i JS mäts inte av dessa tal.

Varje instruktion hämtas ur ett nytt koordinatuppslag; beräknade register,
PC, RAM och trap skrivs till koordinater och hela den använda ordströmmen
kontrolleras igen. Inga diagnostikarrayer blir auktoritet. Inlärningssteg,
RNG och det neurala prefixets övergångsräknare bevaras; CPU:s egna räknare
visas separat. Tillväxt och omlokalisering kopierar hela CPU-segmentet.
Felsteg påverkar endast lagrad trapstatus, inte instruktionens tilltänkta
register/store/PC-effekter. ECALL/EBREAK och fel räknas inte som slutförda
instruktioner. Detta är ett avgränsat single-hart RV32I-prov utan M/A/CSR,
privilegier, gäst-I/O eller OS. Det kör inte Doom och träningsregeln är ännu
inte kompilerad till RV32-program.

**Matchat program och resultat.** Summa 1–12, lagring/läsning vid byteadress
256 och en villkorlig bakåthoppande loop kör samma tio instruktionsord i
geometrimotorn och en separat liten numerisk referens. Alla **65 steg** gav
exakt samma PC, 32 register, hela RAM, trap och slutförda räknare. Slutvärdet
är **x10=x4=RAMu32[256]=78**, PC **36**, **64 slutförda + ett EBREAK-försök**.
Andra fall täcker heltalsspill, signed/unsigned, skift, byte/halvord,
feladresser, JALR med överlappande register och självändrande programkod
(SW skriver en EBREAK som därefter hämtas ur de nya koordinaterna).

Fem varma Node-körningar på den lokala CPU:n, samma program, median:

| Mått | Geometrisk maskin | Vanlig packad referens |
| --- | ---: | ---: |
| 64 slutförda instruktioner, förfluten tid | 122,5032 ms | 0,0202 ms |
| Slutförda instruktioner/s | 522,44 | cirka 3,17 miljoner |

Geometrimotorn var cirka **6 065 gånger långsammare** i detta lilla prov.
Referensen har vanlig byte-RAM och registerarrayer, utan geometri eller GUI;
geometrimodellen bevarar samtidigt sitt orörda neurala tillstånd. Tiderna
inkluderar körning, koordinatavläsning, projektion, verifiering och kooperativ
väntan; installation av programmet, renderare och disksparning ingår inte.
Detta är en jämförelse av ett litet program, ingen generell processorprofil
eller rättvis direktkvot mot Aquarius klipp.

Ett representativt slutkvitto tog 122,4270 ms: semantik 1,3126 ms,
koordinatläsning 28,8922 ms, projektion 7,6264 ms och verifiering 26,1994 ms.
Skrivning inklusive verifiering var 34,0167 ms och överlappar dess två
delmått; de får inte summeras dubbelt. Resterande väggtid innehåller bland
annat validering, kopior och yields, inte en mätning av kärnans CPU-beläggning.

**Avgränsad optimering.** Före optimeringen var samma femkörningsmedian
257,1644 ms (248,87 instruktioner/s). V.projectLocal projicerade varje aktiv
punkt även när dess tre kodade axelvärden var oförändrade. Kärnan kan nu med
sin färska observation behålla dessa exakta befintliga XYZ-byte, men fortsatt
läsa tillbaka hela ordströmmen. Standard-API:t fortsätter med full projektion.
Ett separat brus-/off-centre-fall verifierar skillnaden och exakt samma
ordavläsning. Den uppmätta förbättringen är cirka **2,10× inom provet**,
inte en vinst mot vanlig beräkning.

**Verifiering och återskapande.** Installerad Node och Pythonmiljö, källversion
patch 072; inga paket, tredjepartsbinärer eller Aquarius-källträd laddades ned.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_processor tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_volume_geometry -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_model_store tests.test_game_engine_cloud_model_codec -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -v
```

- 35 CPU/kärn-/volymfall PASS på 11,144 s efter sista optimeringen.
- Native store 46 fall på 5,811 s: 45 PASS, ett befintligt Windows-symlinkfall
  överhoppat. JS/native codec 27 PASS på 5,053 s.
- WB 30 PASS på 104,725 s, inklusive bevarat neuralt prefix, samma slot,
  återladdning, paus, förkastad träning och oviss sparning.
- Gemensam controller/view 26 PASS. De två berörda riktiga Qt/native-fallen
  passerar: musdrivet program genom samma ägare, korrekt minnesmätare, gammal
  v2-fil bevarad, exakt återladdning och efterföljande neural prediktion; vanlig
  inlärning fortsätter dessutom 64→128 efter återläsning.
- Efter optimeringen passerade båda Qt-fallen och båda nya WB-fallen igen.
  Två codec-fall passerade också på 0,368 s. Ett första kommando använde fel
  klassnamn för dessa två tester; rättade selektorer körde de avsedda fallen.
- Första egna återladdningsfixturen jämförde JSON-nyckelordning och summerade
  bara de gamla minneskategorierna. Den rättades till kanonisk strukturlikhet
  och exakt separat CPU-summa. Första nya Qt-fixturen valde av misstag den
  gamla diagnostikvyn; den undantas nu på samma sätt som ordinarie primärprov.
  Produktens korrekthets- och prestandakrav sänktes inte.

Oberoende avgränsad läsgranskning fann inga kvarvarande blockerare i
instruktionssemantik, atomiska felsteg, koordinatauktoritet, ägarskap,
versionskontroll eller sparning. Den granskade även den sista optimeringen;
dess uppgift omfattade inte egen körning av testerna.

Alla provmodeller/profiler skapades i ägda ArtifactBudget/TemporaryDirectory
och städades, inklusive felvägar. Inga modellkopior, råloggar, bilder eller
nya binärer behölls. Bara kanonisk kod, meningsfulla testfall och denna korta
rapport bevaras. Main/användarens checkpoint är orörd; vanlig omstart behövs
för att ladda uppdateringen och därefter verifiera dess frysta titelmarkör.

**LaserFocus — verifierat fynd och fortsatt hypotes.** Användaren pekade ut
den befintliga lasern: compile/bind en gång, direkt resident lookup, och
ogiltigförklaring bara vid relevanta beroendeförändringar. Källorna
`backend/compiled_focus.py`, `incremental_focus.py`, `merkle_propagation.py`
och `resident_information_state.py` har redan denna mekanism. Hot lookup
återanvänder ett förberett resultat utan att traversera trädet eller räkna om
rötter. Kall upptäckt via gg-laser-CLI är en annan kostnad. Namnet förblir
LaserFocus / lasern; inget nytt delsystem döps eller skapas.

Ett direktuppslag kan vara mycket snabbare än en upprepad full sökning, men
ett belagt tusentals-x-resultat för hela geometrimotorn har inte mätts här.
En användbar återbrukshypotes är stabila adress-/geometriplaner med riktad
invalidering, medan operander fortfarande avläses ur aktuella koordinater.
Enbart cache av instruktionstolkning har begränsat tak när semantiken tar
cirka 1,3 ms av 122 ms. LaserFocus är ännu inte inkopplad i denna CPU-väg;
detta fynd ska inte beskrivas som en redan uppmätt eller levererad vinst.

Slutlig diskmarkör är **072**. Titel-/metadatafallen passerade **3/3 på
0,774 s**, och färsk import visar 072. Tillsammans omfattar etappen **169
unika kontroller: 168 PASS och ett befintligt plattformsberoende skip**,
verifierade över fulla berörda grupper och de ovan redovisade rättelserna.
Ingen Main-omstart eller observation av en ny laddad Main-markör gjordes.
Filkatalogen skrivs och verifieras efter denna sista källanteckning.

## Nyttigt återbruk av LaserFocus-logiken — patch 073, 2026-12-05

**Avsikt och beslut.** Användaren förtydligade att LaserFocus inte måste
kopplas in som ett nytt system: återanvänd den eller dess logik där det finns
nytta. Namnet är oförändrat. Befintliga compiled/incremental-focus-, Merkle-
och resident-moduler lästes. De förbereder beroendebundna resultat och gör
direkt återuppslag; relevanta ändringar ogiltigförklarar berörda resultat.
Detta ersätter förberedelse/sökning, inte en godtycklig ny beräkning.

**Förkastade RAM-prober (rapportbaserade).** En enkel plan för fysisk
punktadress, poseindex och kodoffset behöll 10 byte/punkt: 23 040 B vid
2 304 punkter, högst 81 920 B. Enskilda fulla läsningar förbättrades cirka
3–8 %, men sju parade faktiska programkörningar gav vid h16 bara 0,3 % i
median och fyra snabbare par av sju; vid h64 cirka 2,5 % och fem av sju.
Kalla aktiva läsningar blev sämre. Denna cache infördes inte. 75 exakta
läs-/projektions-/feljämförelser omfattade bland annat pose, brus och
ändrad topologi med samma antal punkter. En förberedd mindre 6N-variant
kördes inte när beslutet att avstå var fattat.

En liten beständig layoutcache prövades också i RAM. Inspektion blev snabbare,
men full programkörning och två SGD-steg ändrades för lite för en meningsfull
slutsats. Den ersattes av en ännu mindre ändring utan beständigt tillstånd.
Dessa alternativa transformationsskript och råmätningar behölls inte; deras
siffror är sammanfattade probresultat, inte återverifierbara råbevis.

**Införd ändring.** `inspect()` hade redan läst/verifierat modellen och
beräknat layouten, men anropade sedan den publika `wordSpan()` för varje
ord. Varje sådant anrop byggde samma segmentlayout på nytt. En privat
`memorySpan()` innehåller nu den oförändrade adressmappningen. Den publika
funktionen behåller indexkontrollen, medan den synkrona inspektionen använder
sin redan verifierade ordgräns. Det återanvänder laserns prepare-once/reuse-
princip inom en operation. Ingen Python-brygga, ny controller eller cache
av ord, koordinater, inlärda svar eller metadata infördes.

Allt diagnostikutdata är fortfarande separat ägt. Den nya regressionen
provar fas-/volym-/processormodeller, maximal nuvarande bredd, samtliga
publika ordspann, felaktiga index, ändrad aktuell pose samt mutation av
returnerad layout, ord, positioner och spann. Efterföljande avläsning
förblir exakt. Modellformat, sparade byte och räknade typade modellarrayer
ändras inte. JS-kodens heapstorlek är inte en uppmätt process-RAM-kvot.

**Återskapbar jämförelse.** Installerad Node v24.20.0, källversion patch 073.
Testet läser den riktiga modulen, skapar den tidigare `wordSpan()`-vägen
genom en kontrollerad RAM-transformation och laddar båda varianterna med
samma absoluta modulberoenden. Åtta uppvärmningar följs av elva alternerande
par; varje prov består av tre fulla inspektioner. Varje fält, modellens
koordinater och alla publika spann jämförs exakt; modellen förblir oförändrad.

| Modell | Ord | Tid före, median | Tid efter, median | Median av parade kvoter |
| --- | ---: | ---: | ---: | ---: |
| h16/v64 | 1 393 | 1,9354 ms | 1,5028 ms | 1,274× |
| h64/v64 | 4 945 | 3,9644 ms | 2,3963 ms | 1,638× |

Inspektionen tog cirka 22–40 % kortare tid i detta prov. Det är ingen uppmätt
tusentals-x-vinst för hela geometrimotorn. Den separata parade RAM-proben av
hela 64-instruktionsprogrammet gav 55,5444→55,6717 ms, utan förbättring.
Det ordinarie femkörningsprovet i funktionsgruppen gav 129,8405 ms och
492,91 instruktioner/s, mot tidigare gruppers cirka 122,5 ms. Dessa skilda
oparade mätfönster ger inte belägg för en ändrad processorhastighet;
kooperativa väntetider och övrig runtime ingår. Bara inspektionsvinsten
tillskrivs ändringen.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer.RelationCloudGeometricComputerTests.test_prepared_inspection_benchmark_matches_the_previous_public_span_path -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_processor tests.test_game_engine_cloud_volume_geometry -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -v
```

**Verifierat:** 36 kärn-/processor-/volymfall PASS på 11,239 s, därefter det
nya återskapbara jämförelsefallet PASS på 0,636 s: 37 unika fall. Båda berörda
Qt/native-fallen PASS på 17,515 s med musstyrd programkörning, exakt sparning
och återladdning, bevarad äldre fil och fortsatt lärande 64→128. Oberoende
avgränsad källgranskning fann ingen blockerare; granskaren körde inte tester.
Alla ägda temporärkataloger städades, och RAM-proberna skapade inga filer.
En Qt-fixtur redovisade 57 998 B städad testdata; detta är inte totalsiffran
för alla körningar. Inga användarmodeller eller Main-processer ändrades.

Slutlig diskmarkör **073**: tre titel-/metadatafall PASS på 0,829 s och färsk
import visar 073. Etappens berörda kontroller omfattar **42 unika PASS** över
de redovisade grupperna; inga fall hoppades över. Main behåller sin laddade
markör till vanlig omstart, då den nya markören återstår att observera.
Filkatalogen skrivs och verifieras efter denna sista anteckning.

## Exakta fasberoenden och tiodubbelt mål — patch 074, 2026-12-05

**Ursprunglig avsikt och beslut.** Användaren bad om 10× mer arbete i samma
virtuella dator. Tillståndet ska fortsatt vara de nio klotens koordinater.
Vi återanvänder fasövergångarna och den gemensamma ägaren; inga nya nät,
fliksystem eller vanliga viktarrayer blir auktoritet. Hypotesen var att
upprepad helscenavläsning, layout-/posebyggen och timerkostnad dominerade de
små neurala operationerna. Målet avser samma slutförda arbete och resultat.

**Infört.** GeometricComputer förbereder pose-/adressmetadata inom en privat
klonad asynkron operation. Geometry/VolumeGeometry gör först full admission;
fasernas kompilerade ordmängder binder sedan bara relevanta adresser till den
levande planen. INPUT, HIDDEN, OUTPUT, SGD, score, RNG och räknare avläses ur
aktuella Float32-världskoordinater. Inga avkodade vikter/operander ligger kvar
som modell mellan faser. Läsningens temporära ord-/axelvärden används till
en projektion, som bara får skriva sina deklarerade ord.

Alla 36 bitar i varje ändrad punkt verifieras genom oberoende koordinatavläsning
före atomiskt byte av positionsbufferten. Även angränsande ord och slutpadding
kontrolleras. Oändrade koordinater behåller sina byte. Interna packade utsnitt
allokerar bara 3×antal observerade punkter för världslägen, och kontrollen av
ändrade punkter slipper oanvänt layoutscratch. Inversens additionsordning,
Float32-gränser, felintervall och marginalkrav är bevarade mot fryst läsorakel.
Full inspektion, publika läsningar, publicerad scen och sparad modell behåller
sina fulla kontroller. Alla operationers planer släpps i finally.

Kontraktet kräver exklusivt ägande mellan läsning och projektion. Bufferidentitet
upptäcker ett utbytt positionsfält men inte en extern samtidig in-place-skrivning.
Detta används därför bara i kärnans egna arbetskloner; ingen allmän samtidig
scencache införs. Statiska referenser/topologi/posevärden binds och kontrolleras.
Kompilerade scopes kopierar anroparens index och kan inte användas med en annan
eller släppt operation. Modellens format, kapacitetstak och sparade innehåll
ändras inte. Temporära planer/scratch är fysisk programkostnad; RSS/VRAM och
elförbrukning mättes inte i denna etapp.

MessageChannel ger kooperativa turer i stället för en OS-timer för varje litet
block. Begärd fasfrekvens eller fyra millisekunders fasslice utlöser yield;
efter 24 ms meddelandearbete används en riktig timer. Avbrott/deadline kontrolleras
fortfarande mellan faser. Detta garanterar inte en viss browserlatens. RV32I
får schemaläggningen men använder fortsatt sin fullständiga instruktionsväg.
Den publika referensoptionen använder den nuvarande fulla ordvägen och gamla
timers; den är inte en bytefryst kopia av föregående release. Synkron forward
och evaluate behåller den fulla läsvägen.

**Återskapbar mätning, installerad Node v24.20.0.** 20 inre neuroner, nio klot
med 256 punkter, verkliga Omni-fönster med 64 tränings- och 64 valideringsfall,
64 SGD samt samtliga 64 holdouts före och efter. Varje körning gör exakt 640
koordinatfaser, varav 384 hör till valideringen. En uppvärmning följs av fem
alternerande par med yieldEvery=4. Modellen, alla koordinater, parametrar,
RNG/räknare samt hela score/history jämförs exakt. Ingen renderare eller
lagring ingår i denna Node-kvot.

| Par | Full ordväg + äldre timers, ms | Förberedd väg, ms | Kvot |
| --- | ---: | ---: | ---: |
| 1 | 2 265,3240 | 142,5140 | 15,895× |
| 2 | 2 237,0904 | 136,8196 | 16,351× |
| 3 | 2 291,1779 | 202,0031 | 11,342× |
| 4 | 2 215,7706 | 213,4533 | 10,381× |
| 5 | 2 114,8382 | 209,4809 | 10,096× |

Medianer: 2 237,09→202,00 ms; median av parade kvoter **11,342×**. Ett tidigare
prov med samma permanenta test gav 10,456×. Första integrerade versionen med
tätare verkliga timers nådde cirka 9,5×; den användes inte för slutpåståendet.
Testet kräver exakt arbete och resultat, men gör inte ett instabilt 10×-krav
till ett generellt CI-villkor. Det skriver i stället den faktiskt uppmätta
kvoten och om 10× nåddes i just mätfönstret.

**Riktig QML/QtWebEngine-fixtur.** Samma kärnjobb körs i den befintliga synliga
sidan med onProgress, onScoreProgress och verifierad onGeometryPhase;
onPhase finns inte i callbackobjektet. Samtliga modell- och mätvärden är exakt
lika. Publicering sker med befintlig tidsstrypning, så snabbare körning ger
färre publiceringar av mellanlägen. Dessa körningar inkluderar callbackkostnad
men ersätter inte ett långvarigt prov av hela Workbenchens träning/rendering.

| Par | Referens, ms | Förberedd, ms | Kvot |
| --- | ---: | ---: | ---: |
| 1 | 2 629,4 | 879,1 | 2,991× |
| 2 | 3 431,6 | 588,1 | 5,835× |
| 3 | 3 360,0 | 1 279,3 | 2,626× |

Parad median **2,991×**; tidigare fullständigt rent Qt-prov gav **1,665×**.
Variationen och skillnaden mot Node visar att någon generell tiodubbling av
gränssnittets genomströmning ännu inte är belagd. Senaste gemensamma
heartbeatmätningen för båda vägarna hade maxgap 105,2 ms, 820 tick och 601
requestAnimationFrame-anrop. Den särskilda avbrytningen begärdes efter 52,7 ms
och returnerade 1 ms därefter; ursprungsmodellen var oförändrad. Fixturen avslutade
utan Qt-krasch och städade sin ägda temporärkatalog.

En tidigare separat QWebEngineView-prob passerade sina sifferkontroller
(cirka 4×) men access-violated under widgetnedstängningen. Den räknas inte som
godkänd verifiering eller som huvudsakligt prestandabevis. QML-fixturen ovan
ersätter den. Ett första nytt exakt återladdningsprov försökte lägga CPU på
9×16 punkter utan tillräcklig kapacitet. Fixturen rättades till 9×32; produktens
kapacitetskontroll behölls. Inga acceptanskrav sänktes.

**Verifierat efter sista beteendeändringen:** 112 kärn-/CPU-/geometri-/volym-/
Workbench-/codec-fall PASS på 48,590 s, utan skip. Därefter tre riktiga Qt-fall
PASS på 26,959 s: benchmark, program/samma checkpoint och koordinatinlärning
med exakt återladdning och fortsatt träning 64→128. Det senare gav valideringsfel
4,152877→3,709256 och en 57 620 B-fixturfil; detta är en testmodell, inte en
skrivning till användarens modell. Den befintliga CPU-mätningen gav i detta
Node-fönster median 82,751 ms för 64 pensionerade instruktioner, cirka 773/s;
den vanliga packade referensen var fortfarande mycket snabbare. Detta ger
ingen instruktion/s-paritet med Aquarius och ingen GPU-vinst.

Oberoende avgränsad slutgranskning av packade utsnitt, adressomfång, avläsning,
padding, atomiska skrivningar och finally fann ingen blockerare inom det
privata ägarkontraktet. Granskaren gjorde ingen egen testkörning.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_processor tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_volume_geometry tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_prepared_kernel_matches_reference_in_visible_qml_browser_and_services_pause tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -v
```

Samtliga modeller/profiler skapades inom ArtifactBudget/TemporaryDirectory och
städades även vid fel. Bara kanonisk kod, tester och denna sammanfattning
bevaras; inga råloggar, provfilmer, modellkopior eller nya binärer behölls.
Senaste Qt/native-fixturen redovisade 57 998 B städad testdata; det är inte en
totalsumma över etappens körningar. Main och användarens checkpoint är orörda.

## Det nya X-påståendet om 7,7 sekunder — kontroll 2026-12-05

**Användarens underlag.** [Inlägget](https://x.com/lmtlssss/status/2128818731216498705)
och dess bifogade meddelandebild anger 1 800 bilder i 4K samt HEVC på 7,7 s med
två L4 och två T4; Unreal anges ta 1 h 43 min. Kvoten 6 180/7,7≈802,6 stämmer
aritmetiskt. 219/0,44 Wh≈497,7. Dessa siffror behandlas som projektets påståenden,
inte våra reproducerade mätningar. SGD/s, instruktion/s och filmrendering är
olika arbetsuppgifter och kan inte jämföras genom dessa kvoter.

**Exakta sublänkar följda.** Tweettextens tre expanderade länkar återfanns via
FxTwitter: [Ordinals](https://ordinals.com/inscription/15baad0290675fc49527480fe0623ea6130197db014feff40bc33cb3a90d623bi0),
[Softspace-utkastet](https://datatracker.ietf.org/doc/draft-lmtlssss-softspace/)
och [Aquarius-repot](https://github.com/aquariuslab/aquarius). Tweettexten gäller
reversibel beräkning/Bitcoin; 7,7 s och 803× finns i bildbilagan. Ordinals
39 969 B-HTML gäller BIP v0.4.1 Shared-State Mining, Payback & Keyless Authority.
Dess offentligt åtkomliga pricklypair/httpc/softspace-träd innehöll inget
identifierat nytt renderkvitto. Minefield och particleaccelerator gav 404
utan autentisering; det visar bara att de inte kunde granskas offentligt här.
IETF-utkast 00 och Aquarius researchregister gav inte heller den nya körningen.

Färsk granskad Aquarius-version är
[274bd2b9, 2026-12-04](https://github.com/aquariuslab/aquarius/commit/274bd2b9a1f4435cca674fa5fd362c18f35e5f34),
605 trädposter utan trunkering. Dess
[publicerade UE5-kvitto](https://github.com/aquariuslab/aquarius/blob/274bd2b9a1f4435cca674fa5fd362c18f35e5f34/paper/evidence/aquarius_loop_ue5_receipt.json)
gäller fortfarande **900 bilder, H.264, två A100 + två L4**. Därför återskapar
det inte den nya bildbilagans 1 800-bilders HEVC-jobb.

Den publicerade UE-koden skapar
[ett MRQ-jobb per bild](https://github.com/aquariuslab/aquarius/blob/274bd2b9a1f4435cca674fa5fd362c18f35e5f34/paper/visual/ue5/ue5_v5_vat_batch.py#L700),
med [warmup och 4×4 AA](https://github.com/aquariuslab/aquarius/blob/274bd2b9a1f4435cca674fa5fd362c18f35e5f34/paper/visual/ue5/ue5_build_and_mrq.py#L922).
[Shardkedjan](https://github.com/aquariuslab/aquarius/blob/274bd2b9a1f4435cca674fa5fd362c18f35e5f34/paper/visual/ue5/run_v5_ue5_shard.py#L150)
startar import-/renderprocesser per batch och räknar förbakning i väggtid.
Detta kan vara en viktig kostnad att optimera i en jämförelse. Sambandet
mellan just dessa skript och det nya 803×-provet är dock inte verifierat.
Backendlikhet mellan två Aquarius-körningar visar inte ensam likvärdigt
renderarbete eller bildkvalitet mot Unreal.

**Öppen evidenslucka.** Ny källrevision, körkommando, scen-/assetmanifest,
jämförbara utbilder, exakta UE-inställningar samt tids-/energikvitton för det
nya provet hittades inte genom dessa offentliga länkar. Användaren har ingen
ytterligare länk. Vi kan därför inte sanningsenligt hävda att 7,7 s/803× är
slaget eller omedelbart återskapa samma jobb. Nästa jämförelse kräver samma
scen, kvalitet och hårdvara, med separat kallstart, resident rendering,
överföring, HEVC och energi över samma mätgräns. Någon hämtad kod kördes inte.
Inget nytt renderingssidoprojekt eller externa GPU-kostnader påbörjades.

**Slutleverans 074.** Tre titel-/metadatafall PASS på 0,886 s; färsk separat
import visar diskpatch 074. Sammanlagt **118 unika PASS**, utan överhoppade fall,
i de slutliga berörda grupperna. Källornas sista beteendeändring omfattas av
dessa prov; efterföljande ändringar är dokumentation, en förtydligad kommentar
och release-metadata. Filkatalogen skrivs och verifieras efter denna anteckning.
Ingen Main-omstart gjordes: laddad 073 ersätts först vid användarens nästa
vanliga omstart, då den frysta 074-markören återstår att observera.

## Doom-mått och riktad processoravläsning — patch 075, 2026-12-05

**Förtydligad avsikt.** Användaren avsåg Doom-bildens processorkapacitet,
inte det separata filmrenderingsprovet. Geometrin och dess förhållanden ska
vara datorns språk och tillstånd; samma maskin ska bli snabbare utan nya
frikopplade lager. Virtuellt tillstånd ersätter inte fysisk exekvering.
Arbetshypotesen är färre nödvändiga avläsningar, kompilerade övergångar och
fler verkliga koordinatövergångar mellan hostanrop, med verifierade resultat.

**Enheterna i bilderna.** 56,4 SGD/s är slutförda träningsuppdateringar inklusive
befintlig validerings-/väntkostnad. Doom-bilden anger 29,2 miljoner RV32IMA-
cykler/s. Dess 5,16 biljoner cellaktiveringar/s ligger nära
29,2 miljoner × 176 429 aktiveringar/cykel; den andra bilden ger samma samband,
20,8 miljoner × 176 429≈3,67 biljoner/s. Det är ingen separat mätning av
biljoner självständiga gästinstruktioner. Gästcykler, pensionerade instruktioner,
SGD och utvidgat grindarbete ska hållas isär.

**Färsk källkontroll.** Versionsbundet offentligt träd är fortfarande 605
poster vid 274bd2b9. Det identifierar inte säkert just Dense-Aquarius/Doom-
backenden eller dess 90 461 celler. Vi tillskriver därför inte hela klippet
en bestämd offentlig kärna. Däremot visar
[den offentliga Pass H-kärnan](https://github.com/aquariuslab/aquarius/blob/274bd2b9a1f4435cca674fa5fd362c18f35e5f34/engine/runtime/kernels/wgsl/rv32_particle_a0_pass_h.wgsl)
konkret resident koordinattillstånd med flera cykler per GPU-dispatch,
adresserat minne och kontrakterad LUT-logik. Dess
[drivrutin](https://github.com/aquariuslab/aquarius/blob/274bd2b9a1f4435cca674fa5fd362c18f35e5f34/engine/runtime/src/browser/webgpuRv32Driver.ts)
har anpassade instruktionsbatcher med separat cykel-/instruktionsräkning och
en övre batchgräns 65 536. Detta är ett användbart mekanismfynd, inte ett
återkört Doom-resultat eller belägg för obegränsad beräkningshastighet.

**Införd CPU-ändring.** GeometricComputer återanvänder nu samma förberedda
pose-/adressoperationer för sin RV32I-processor. Åtta kontrollord läses först.
Giltig PC hämtar aktuellt instruktionspar och 64 registerord plus styrord.
Giltig load/store lägger bara till sina adresserade RAM-ord; hela slutliga
beroendeunionen läses åter innan den oförändrade instruktionssemantiken körs.
Ogiltig PC eller redan stoppad maskin använder kontrollvägen. Upp till 64
fetchscopes cachelagrar bara adresser; instruktionernas värden hämtas alltid
ur aktuella koordinater, även efter självmodifierande store till samma PC.

Den privata arbetsklonen är fortsatt koordinatauktoritet mellan varje
instruktion. Allt ändrat innehåll projiceras och de ändrade punkternas samtliga
36 bitar verifieras före byte. Neurala ord, grannord, slutpadding och orörd
geometri bevaras. Förberedelse släpps genom finally även vid fel och avbrott.
Ingen skugg-RAM, nya modellegenskaper, UI-väljare, controller eller ny filtyp
infördes. Full snapshot/validering och återladdning har kvar full admission.
Förberedd projektion/kontroll redovisas som en kombinerad tid; separata
projectionMs/verificationMs är null och deras omfattning anges uttryckligen.

**Exakthetsprov.** Nytt test jämför båda vägarna fas för fas med hela ord- och
världspositionsmängden, inklusive padding och ett giltigt off-centre-läge i
oanvänd geometri. Det täcker självmodifiering, udda byte-/halvordsadresser,
JALR med överlappande käll-/målregister, load/store/fetchfel, halt, exakt
sparning/återladdning, kontrollerad deadline/avbrytning och 48-bitars
räknaröverflöde före commit. Tre riktade fall passerade på 2,898 s.
Oberoende avgränsad läsgranskning fann ingen blockerare; den körde inga tester.
Det befintliga kontraktet för exklusiv klonägare gäller fortfarande.

**Matchat benchmark.** Installerad Node v24.20.0; h16/v64, nio klot à 256
punkter och 1 KiB gästram. Ett RAM-laddat referensmodulbygge stänger bara av
processor-förberedelsen genom en unik verifierad källersättning. Båda använder
samma nuvarande kooperativa schemaläggare. Programmet summerar heltal och gör
riktig register-, RAM-, load/store- och branchberäkning. Samtliga koordinater,
ord och räknare jämförs exakt; startmodellen förblir oförändrad. Attachment,
rendering och lagring ingår inte; uppmätt full funktionsinvokation ingår.

Första fullständiga parade mätningen passerade på 24,537 s:

| Arbete | Par | Full minnesväg, median | Riktad väg, median | Median av parade kvoter |
| --- | ---: | ---: | ---: | ---: |
| 64 pensionerade instruktioner | 5 | 86,9051 ms | 12,2322 ms | 7,9736× |
| 5 004 pensionerade instruktioner | 3 | 5 296,3526 ms | 601,1321 ms | 8,76995× |

Långa par full/riktad i ms: 5 233,4939/601,1321;
5 296,3526/603,9204; 5 374,0410/583,5705. Slutresultatet är 500 500,
5 004 pensionerade instruktioner och en efterföljande EBREAK utan pensionering.
Den riktade vägens median motsvarar cirka 8 324 verkliga instruktioner/s i
detta fönster. En senare full funktionsgrupp gav 6,758× i korta parade prov;
den separata femkörningsmätaren gav 3 462 instruktioner/s på kortprogrammet.
Små invocationer och runtime varierar. Ingen generell tiodubbling eller
29-miljonersparitet hävdas.

Efter sista produktändringen passerade samtliga **90** kärn-/CPU-/Workbench-/
codec-fall på 73,588 s. Den befintliga neurala parjämförelsen gav denna gång
15,325×; detta är en upprepning av patch 074:s kärnprov och ingen ny optimering
av träningsregeln. Enbart testets utskrift komprimerades därefter för att
undvika tiotusentals byte upprepad timingdata; benchmarkets acceptansvillkor
och kompletta modelljämförelser ändrades inte.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_processor tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_processor.RelationCloudProcessorTests.test_sparse_program_benchmark_matches_current_full_path_and_steady_loop -v
```

**Nästa större mekanism och kvarvarande gränser.** En separat läsgranskning av
befintlig GPU-infrastruktur fann återanvändbar session-/kö-/pipeline-/cancel-
hantering. Rotor- och neural-kärnorna lagrar dock u32-ord/faktorer, vilket inte
är den primära XYZ-maskinens auktoritetskontrakt. De kan inte bytas in under
samma namn och beskrivas som löst. En resident XYZ-väg behöver adresserad
avkodning och verifierad omkodning mellan sina instruktioner, med endast
geometri kvar som tillstånd. CPU ska oberoende medge endpoint före sparning.

WGSL f32 och JS Float64/invers/Math.hypot har skilda numeriska egenskaper.
Ordlikhet kan inte ersättas med ett antagande om identiska XYZ-byte. Först
prövas en begränsad verklig GPU-övergång mot den befintliga CPU-läsaren.
Fler generella gästprogram kräver också adresserbart geometriminne utöver
nuvarande 8 KiB gästram; enbart en 320×200 8-bitars bildbuffer kräver 64 000 B.
Ingen fysisk GPU-instruktionstakt eller Doom-kompatibilitet följer av CPU-provet.

**Slutligt CPU-/Qt-prov.** Efter komprimerad testutskrift passerade samma
benchmark och båda berörda riktiga Qt/native-fallen på 43,366 s. Slutliga
par (full/riktad ms) för 64 instruktioner: 90,8822/22,2261;
81,1812/9,2462; 68,3708/11,5695; 82,3080/8,7670; 68,7698/10,2033.
Medianer 81,1812→10,2033 ms; parad median 6,740×.
För 5 004 instruktioner: 6 902,3580/776,7636; 6 821,1882/718,2253;
6 941,1430/659,2849. Medianer 6 902,3580→718,2253 ms; parad median
**9,497×**, cirka **6 967 instruktioner/s**. Korrekthetskravet var oförändrat
och samtliga slutkoordinater jämfördes. Den tidigare snabbare absoluta
8 324/s-mätningen döljs inte; olika runtimefönster ger olika tider.
Qt verifierar samma program/checkpoint, exakt återladdning och inlärning
64→128, med 57 620 B-fixturfil och valideringsfel 4,152877→3,709256.

### Verklig resident XYZ-primitiv på GPU — opt-in reproducerare

**Syfte.** Pröva om den nuvarande volymgeometrin kan vara det enda kvarvarande
beräkningstillståndet mellan faktiska GPU-operationer, och identifiera
precisionsproblemet före produktintegration. Det är ingen ny frikopplad
modell/controller eller levererad GPU-backend. Shadern ligger bara i det
uttryckligen begärda hårdvaruprovet. Den öppna precisionsegenskapen motiverar
en minimal reproducerare, cirka 22 KiB, inom lagringsregelns 16 MiB-gräns.
Inga modellkopior, råloggar, browserprofiler eller binärer behålls.

Testet återanvänder installerad BrowserGpuRuntime, Geometry och VolumeGeometry.
En GPU-invokation gör seriella adresserade 32-bitars additioner. Varje operation
avkodar aktuella koordinater genom världspose/invers, räknar ett nytt värde,
projicerar ändrade punkter och avläser alla deras 36 bitar igen. Bara Float32
localPositions bär testad mutable payload mellan operationerna; pose/adresser
är metadata och räknare är instrumentation. Temporära skalärer är lokala till
operationen. Den vanliga stegberoende additionsföljden i CPU-oraklet är
oberoende av WGSL-koden. Det finns ingen RV32 fetch, branch, trap, neural
uppdatering, Doom-gäst eller dold vanlig registerarray i detta prov.

Fyra fall använder nio klot à 256 punkter, varierade poser och ordpositioner,
överflöden/ordgränser samt ett giltigt läge närmare cellgränsen. Ursprunglig
padding gjordes dessutom uttryckligen icke-noll för att avslöja oavsiktlig
nollställning. Oberoende slutkontroll med CPU V.read jämför varje ord, axelfält
och paddingbit. Ett första eget posefixture gav centralklotet förbjuden orbit;
fixturen rättades utan att ändra geometrivalideringen.

**Sista uttryckliga körningen PASS: 1 fall på 4,593 s.** Chrome 158.0.8127.108,
verifierad NVIDIA Lovelace, fallback=false. Det vanliga high-performance-
adapterönskemålet valde först riktig AMD RDNA2. Endast den ägda testbrowsern
fick `--force-high-performance-gpu`, varefter NVIDIA verifierades. Inga Main-
flaggor eller systeminställningar ändrades.

| Pose | Faktiska additioner | GPU-tid | GPU-additioner/s | Dispatch + kopiering |
| --- | ---: | ---: | ---: | ---: |
| 0 | 2 048 | 11,993088 ms | 170 765 | 41,2 ms |
| 1 | 4 096 | 24,051712 ms | 170 300 | 25,4 ms |
| 2 | 8 192 | 48,037888 ms | 170 532 | 50,0 ms |
| Närmare cellgräns | 2 048 | 11,993088 ms | 170 765 | 13,4 ms |

Totalt **16 384 verkliga additioner**, 214 390 punktavläsningar och 41 454
skrivningar av ändrade punkter, utan rapporterade shader-roundtripfel. Alla
slutord/axelfält/padding är exakt lika CPU-oraklet. CPU-slutmarginalerna är
70,94–176,49. XYZ skiljer i 22/26/27/22 Float32-komponenter, max en ULP eller
5,9605×10⁻⁸. Ordlika geometriska tillstånd betyder därför inte identiska XYZ-
byte. Skillnader kan komma både från f32-aritmetik och från skillnaden mellan
mellanliggande projektioner och en enda endpoint-/off-centre-kanonisering.

CPU kör även samma primitivas 2 048 additioner på pose 0 med förberedd
koordinatläsning/projektion: 2,8499 ms förberedelse och 181,9753 ms arbete,
cirka 11 254 additioner/s, efter 128 uppvärmningsoperationer på separat scen.
Detta är en feasibility-jämförelse, **inte lika-validerad CPU/GPU-speedup**:
GPU-shadern har gränskontroller och exakt dirty-roundtrip men saknar ännu
CPU-läsarens konservativa felintervall/marginal för varje avläsning.
CPU:s oberoende slutadmission bevisar dessa slutpunkters läsbarhet, inte varje
mellanliggande GPU-marginal. Detta måste lösas före produktintegration.

GPU-tidsstämplarna utesluter kompilering och uppladdning. Dispatch/kopiering
utesluter efterföljande mapping, CPU-kontroll och browserstart. Kall
shaderkompilering tog **634,9 ms** i sista provet; det lilla GPU-jobbet blir
därför långsammare totalt om den kalla kostnaden debiteras en enda kort
körning. 224 880 B är enbart explicita GPU-buffertar i fyra samtidiga fall;
pipeline/driver och process-RAM tillkommer. Detta är inte SGDs/s, RV32-
instruktioner/s, Doom-cykler/s eller ett komplett applikationsbenchmark.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_xyz_gpu --gpu-probe -v
```

Vanlig testupptäckt hoppar avsiktligt över hårdvaruprovet om varken
`--gpu-probe` eller `GG_RUN_XYZ_GPU_PROBE=1` begär det. Den uttryckliga
körningen ovan passerade utan skip. Browsern stoppades och 11 298 993 B
ägd profildata samt 4 755 B temporär script städades i sista provet.
Själva minimala reproduceraren är enda nya beständiga filen i etappen.
Oberoende avgränsad kodläsning fann ingen blockerare för detta opt-in-
primitivprov och bekräftade de ovan redovisade marginal-/tidsbegränsningarna;
granskaren körde inga tester. Main, användarmodeller och checkpoints är orörda.

**Slutleverans 075.** Tre titel-/metadatafall PASS på 0,956 s; färsk separat
import visar diskpatch 075. Etappen omfattar **96 unika PASS**: 90 i de fulla
berörda kärn-/CPU-/Workbench-/codec-grupperna, två riktiga Qt/native-fall,
ett uttryckligen kört GPU-primitivprov och tre metadatafall. De senare
benchmarkomkörningarna räknas inte som nya testfall. Vanlig upptäckts avsiktliga
GPU-skip räknas inte som PASS. Alla ägda temporärdata är städade; cirka 22 KiB
minimal reproducerare behålls för det konkreta öppna GPU-precisionskontraktet.
Ingen Main-omstart eller observation av dess nya laddade markör gjordes.
Filkatalogen skrivs och verifieras efter denna sista anteckning. Någon seger
över Doom-klippets cykeltakt eller obegränsad virtuell kapacitet hävdas inte.

## Hybrid validering och direkt ternär geometri — patch 076, 2026-12-05

**Avsikt och verifierad utgångspunkt.** Användarens bild visar laddad 075 och
fortsatt arbete omkring 56 SGD/s, 20 behållna neuroner, 2 176 behållna steg och
valideringsfel 2,5961. Nu begärs blandad asynkron/parallell körning och en
kärna som läser geometrins ternära förhållanden direkt. Ett mycket stort
tillståndsrum är inte ett uppmätt antal slutförda beräkningar per sekund.
Den faktiska maskinens genomströmning och avläsning är etappens mätobjekt.

Koden hade redan tillväxtprov efter fyra fullständigt förkastade försök.
38 pass och 2 880 uppdateringar är förenligt med 31 vanliga 64-stegsprov och
sju matchade 128-stegs tillväxtjämförelser. Räknaren noll avsåg större nät som
behölls, inte antalet prövade nät. Inget belagt schedulerfel hittades.
Den befintliga sammanfattningen visar nu **X tillväxtprov · Y behållna**,
och det befintliga kvittot ligger före kapacitetsdetaljerna. Ingen ny flik,
modell, accepteringsregel eller scheduler infördes för denna UI-rättning.

**Införd blandad körning.** Förevalidering får en fryst koordinatkopia innan
sampling/SGD ändrar arbetsklonen. Den kör i en riktig lokal module Worker medan
huvudtråden tränar. Slutvalidering startar först efter sista committed SGD,
delas i två oberoende delar och fogas ihop med **ursprunglig ordning för varje
enskild förlustterm**, inte avrundade medelvärden. Båda kompletta poängen
krävs före befintlig checkpoint-/acceptansgrind. Modell, räknare och CPU-RAM
förblir identiska. 64 SGD plus 64 holdouts före/efter är fortsatt 640 utförda
faser, varav 384 validering. Oberoendet gäller den nuvarande feedforward-
regeln; en framtida rekurrent regel måste återpröva shardvillkoret.

Ett ägt workerobjekt återanvänds inom sidan. Det får synkront structuredClone-
kopierade modeller och data innan start() återvänder; inga auktoritativa buffer
transfereras/detacheras. Bara poäng/progress returneras. Epoch/jobbindning
avvisar sena resultat, huvudägaren har kvar sin yttre deadline, och varje
snapshot/start/job/idle har ändlig livslängd. Paus/cancel avbryter ägda jobb;
en idle-only release kan inte stänga en annan anropares aktiva worker.
Workerstödet kräver inga ändringar i befintlig lokal CSP eller QML-behörighet.

Huvudtrådens korta kooperativa slice behålls för UI. Saknad worker och
startotillgänglighet har en kontrollerad sekventiell reservväg. Äkta kärnfel
maskeras inte som otillgänglig transport. Referensväg, fas-audit och normala
anrop med specialklocka behåller sekventiell determinism; ordinarie Workbench
väljer auto med verklig monotontid. Vid avbruten worker redovisas ofullständiga
arbetsräknare som sådana; en delpoäng kan aldrig godkännas. Konservativa
typade arbetsbuffertestimat utökades för snapshotkopior. Process-RSS och
workerheap mättes inte. Modellfil/schema och lärda tillstånd ändras inte.

**Transportbevis.** Isolerad verklig QML/file://-sida med befintlig CSP lät
workern slutföra 64 fall på cirka 92 ms under en 300 ms blockerad huvudtråd.
Resultat och indataägande var exakta. Första testfixturens Window-/None- och
en senare cleanup-typo rättades; inget produktkrav sänktes. Den slutliga
återkörbara Qt-fixturen använder det befintliga testflödet, inte ett nytt
produktruntime-lager.

**Verklig Qt-parjämförelse, normal callbackuppsättning.** 20 inre neuroner,
64 träningsexempel, 64 oförändrade valideringsfall före/efter, 64 SGD.
onProgress, onScoreProgress och verifierade geometriuppdateringar är aktiva;
ingen extra onPhase-audit. Samtliga koordinater, poäng, v3-CPU-state och
exakt checkpointfortsättning jämförs.

Första mätfönstret: sekventiellt 612,3/644,3/664,6 ms och parallellt
297,7/319,0/303,2 ms, parad median **2,0568×**. Sista mätfönstret:

| Par | Sekventiellt | Parallellt | Kvot |
| --- | ---: | ---: | ---: |
| 1 | 277,8 ms | 202,9 ms | 1,369× |
| 2 | 454,0 ms | 156,3 ms | 2,905× |
| 3 | 567,5 ms | 669,5 ms | 0,848× |

Slutlig parad median **1,369×**. Kall sekventiell start tog 263,5 ms medan kall
parallell tog 386,2 ms. Vinsten varierar, och en parallell körning var långsammare.
Detta är inte en garanterad dubblering eller astronomisk hastighetsvinst.
292 förevalideringsprogresshändelser överlappade träningen. Gemensamt största
heartbeatgap var 50,5 ms, med 514 tick och 339 bildcallbacks. Pausbegäran vid
26,1 ms gav retur 1,6 ms senare. Första fönstrets maxgap var 111,5 ms; det
döljs inte. Qt-provet visar verklig parallellitet och responsiva kontrollvägar,
inte en hård realtidsgaranti.

Tre sista Qt/native-fall PASS på 20,490 s: parallellitetsfallet, program i samma
modell och koordinatinlärning med exakt återladdning 64→128. Det senare gav
4,152877→3,709256 och en 57 620 B-fixturfil; ingen användarmodell skrevs.

**Direkt ternär avläsningskärna.** Källinventeringen visade en verklig skillnad
mot avsikten: aktiva GeometricComputer använder ännu 16-bitars numeriska vikter
och token/sin/cos/tanh/softmax/SGD. Äldre Neural har trevärda tillstånd men
behåller vanliga faktor-/statearrayer före projektion. Rotor läser fasord;
Dynamics har användbar kopplad rörelse men dess logikavläsning är binär.
Ingen av dessa beskrivs därför som redan färdig nativ ternär dator.

I befintliga Geometry finns nu en direkt läsare av tre observerade punkter:

```text
d = P − O, a = R − O
s = −dot(d,a) / dot(a,a)
s < −τ: −1; −τ < s < τ: 0; s > τ: +1
```

Hela osäkerhetsintervallet måste ligga i samma region och marginalen vara
minst fyra. Verkligt neutralt noll skiljs från **UNSETTLED / null**; kollapsad
referens avvisas, osäkert referensintervall ger oavgjord avläsning. Värdet
kommer ur de observerade positionerna, inte ur ord, token eller förväntade
symboler. Scalar och interval bevarar information även inom en ternär region.
Joint 3D-förflyttning/rotation ändrar inte den ideala relativa avläsningen.

Utåtrundad Float64-intervallaritmetik omfattar Float32-observation och deklarerat
sex-sigma-brus; en Gaussisk envelop är ingen absolut garanti för alla brusprov.
Rörelseläsning använder två verkliga snapshots, bådas verkliga referenser och
positivt tidsavstånd. Även tidsstämpelsubtraktionen omsluts utåt före division.
Primärmodellens frysta scene.time får inte användas till att hitta på ett
tidsavstånd mellan dess ordövergångar.

`readTernaryRelation(s)` i Geometry och `readGeometricRelation(s)` i samma
kärna, samt Workbench `readRelation(s)`, ger denna läsning utan skrivning eller
ny kontrollvy. Batchvarianten med högst 2 048 queries medger aktuell och varje
unik föregående snapshot en gång, läser varje relation färskt och lämnar ägda
resultat. Ingen beständig värdecache; SharedArrayBuffer avvisas. Den undviker
upprepad helgeometrikontroll per relation. Någon astronomisk batchhastighet
har inte mätts.

Sex fokuserade fall provar alla tre genuina regioner, osäkra gränser,
degenerering, 3D-invarians, relativa lägesändringar, faktisk tids-/referensrörelse,
ägande och batchomfång. Ett oberoende exakt BigInt-dyadiskt orakel omsluter
samtliga 512 hörn i mätboxen. Ett ytterligare exakt dyadiskt prov täcker att
`1 − Float64(.3)` inte är exakt samma tal som det avrundade resultatet.
Ett Workbench-prov redigerar enbart oanvända punkter i samma nio klot, läser
plus/neutralt/osäkert, bevarar samtliga allokerade lärda ord och samma checkpoint.

**Kvarvarande gräns.** Detta är en genuin nativ geometrisk **avläsning**, ännu
inte en ersatt ternär inlärningsregel eller komplett CPU/GPU/cache-rollfördelning.
Att flytta allokerade minnespunkter ändrar nuvarande vikter/register. Nativa
skrivande roller behöver därför verifierad reservation/övergångsregler i samma
pool; befintlig inlärd kunskap ternariseras inte i tysthet. Bara rotation eller
antalet möjliga tillstånd är inte ett mätbevis för mer utförd beräkning.

**Verifiering och granskning.** 126 fulla berörda kärn-/CPU-/geometri-/volym-/
Workbench-/codec-/worker-/ternärfall PASS på 84,593 s. Efter den sista isolerade
tidsintervallrättningen PASS sex ternärfall och Workbench-nativfallet igen på
0,901 s. Befintliga neurala och CPU-benchmarker i fullgruppen är återkörningar,
inte nya vinster för patch 076. Oberoende avgränsad granskning fann två verkliga
worker-livscykelfel (korsägarrelease och tappad idle-timer efter clone-fel);
båda rättades och har regressioner. Native-granskningen föranledde den nämnda
tidsintervallrättningen. Inga ytterligare blockerare kvarstod i läsgranskningen.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_processor tests.test_game_engine_cloud_geometry tests.test_game_engine_cloud_volume_geometry tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_validation tests.test_game_engine_cloud_ternary_geometry -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_parallel_validation_joins_exact_snapshots_and_preserves_ui_cancel_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -v
```

Samtliga egna fixturer/snapshots/profiler städades i ArtifactBudget eller ägd
TemporaryDirectory, även vid fel. En transportprobe städade 4 149 B, nästa
3 736 B; sista parallell-fixturen hade noll kvar före cleanup. Native Qt-fixturen
redovisade 57 998 B städad testdata; dessa är enskilda prov, ingen totalsumma.
Inga råloggar, bilder, modellkopior eller nya binärer behölls. Endast kanonisk
kod, meningsfulla tester och denna sammanfattning är beständiga. Main och
användarens modell/checkpoint har inte ändrats eller startats om.

**Slutleverans 076.** Tre titel-/metadatafall PASS på 0,816 s och färsk separat
import visar diskpatch 076. Sammanlagt **132 unika PASS** över de fulla berörda
grupperna, tre Qt/native-fall och metadata; de sju återkörda tidsintervallfallen
räknas inte dubbelt. Inget fall hoppades över i dessa körningar. Användarens
bifogade bild verifierar redan laddad 075. Main behåller den laddade versionen
till nästa vanliga omstart, då 076 återstår att observera. Filkatalogen skrivs
och verifieras efter denna sista anteckning.

## Fortsatta lärförsök och tillväxt med en neuron — patch 077, 2026-12-05

**Avsikt och beslut.** Sökningen ska fortsätta försöka vid platåer, pröva
finare förbättringar och kunna växa med en enda neuron. Förbättring är inte
garanterad. Samma nio klot, koordinatauktoritet, START/PAUS, checkpoint och
befintliga numeriska lärregel används. Ingen ny produktvy eller modell skapas.
Standardgrinden .0005 och den separata matchade tillväxtkontrollen sänks inte.

**Infört.** Den rena `RelationCloudTrainingPolicy.js` håller enbart begränsade
sökmetadata. Befintliga .1/.05/.2/.025 följs vid avslag av
.0125/.00625/.003125/.0015625/.00078125. Finföljden upprepas och byter
träningsurval i stället för att sluta vid platå. Ett accepterat finsteg behåller
sin takt efter verifierad sparning; publiceringens tidigare metadatareset får
inte tappa den. Nytt material eller extern koordinatändring återställer grov
sökning. Explicita egna takter har fortsatt lägsta gräns .001. Räknare har
kontrollerad ändlig uint32-gräns; inget tyst omslag eller växande historiklager.

Automatisk tillväxt provar nu +1/+2/+4/+8 i följd per körning; en ny Start
börjar åter vid +1. API:t kan även begära valfritt fast heltalssteg 1–8.
Fyra godkända normala förbättringar eller fyra fullständigt förkastade normala
prov schemalägger fortsatt ett matchat försök. Bara en kandidat och dess lika
tränade kontroll körs i den iterationen. Bredden klipps vid befintliga 64
neuroner och punktkapacitet kontrolleras. Kandidaten måste slå kontrollen
med den befintliga strikta 1e-8-regeln; vald gren måste dessutom slå sparat
valideringsfel med mer än .0005 före verifierad checkpoint. Ökad bredd tvingas
inte igenom när den gör resultatet sämre.

**Diagnos före ändringen.** Ett fryst användarcheckpoint lästes en gång till
RAM: 20 neuroner, 2 176 behållna steg, 57 540 B, valideringsfel
2.596071391965137, träffandel .265625. 64 träningsexempel väljs från det
befintliga blandade materialet; 64 valideringsfall och 64 slutprov hålls fasta
och separata. 42 avgränsade takt-/urvalsprov visade fem accepterbara finsteg;
de befintliga grövre takterna förbättrade inte den sparade modellen i detta
prov. Det motiverade finare sökning, inte svagare validering.

**Verklig Workbench-kedja efter ändringen.** Det slutliga införda
Workbench/core/codec-flödet kördes 20 pass per policy mot samma frysta källa.
Den gamla policyn injicerades endast i RAM för jämförelsen. All spartransport
gick till en RAM-Map; ingen native modellskrivning eller Main-styrning gjordes.

| Mått, 20 pass | Tidigare fyra takter, fast +4 | Införd finföljd, modulär tillväxt |
| --- | ---: | ---: |
| Godkända förbättringar | 0 | 3 |
| Utförda SGD-försök | 1 536 | 1 408 |
| Behållna steg | 2 176 | 2 368 |
| Slutligt valideringsfel | 2.596071391965137 | 2.59321265151744 |
| Neuroner | 20 | 20 |

Den nya policyn sparade tre verifierade RAM-checkpoints. Dess tillväxtprov +1
och därefter +2 avvisades. Efter valet på valideringsdata utvärderades slutprovet:
2.820631109714577 → 2.8120943240540743, oförändrad träffandel .1875.
Detta är en liten verklig förlustförbättring, inte visad ny språk-/resonerings-
förmåga eller accepterad breddökning. Ingen rendering, GPU, process-RSS eller
genomströmningsvinst mättes. Återanvändning av 64 valideringsfall för fortsatt
sökning begränsar slutsatser om generalisering.

**Negativa tillväxtresultat bevaras.** Tolv matchade +4/+8-prov med
128/256 SGD per gren och tre takter slog inte sparat bästa. Sex försök med
funktionsbevarande duplicering/uppdelade utvikter gjorde inte heller det.
Ytterligare fyra +1/+2-prov på samma källa gav:

| Nät | Takt | Kontrollfel | Kandidatfel | Större nät behållet |
| --- | ---: | ---: | ---: | --- |
| 21 | .0015625 | 2.596857979 | 2.596839908 | Nej |
| 21 | .00078125 | 2.595565992 | 2.595565992 | Nej, exakt lika |
| 22 | .0015625 | 2.596857979 | 2.596979977 | Nej |
| 22 | .00078125 | 2.595565992 | 2.595675641 | Nej |

Mindre steg är därmed en konkret modularitet som användaren begärt, ännu inte
ett belägg för bättre breddökning. Finare steg kan kalibrera sannolikheter utan
ökad träffandel; mycket små uppdateringar kan kvantiseras till noll i befintliga
16-bitarsord. Ingen ny initieringsregel eller förändrad kernelsemantik infördes.

**Verifiering.** 40 policy-/Workbench-fall PASS på 32,226 s; nio befintliga
Omni-/dataseparationsfall PASS på 3,662 s. Två riktiga isolerade Qt/native-fall
PASS på 13,156 s: koordinatinlärning med exakt sparning/återladdning och
processor i samma modell. De visar fortsatt 64→128 steg och bevarade lärda
parametrar/register. De är kompatibilitetsprov, inte nya hastighetsbenchmarker.
Färsk avgränsad läsgranskning fann ingen kvarvarande blockerare. Tester täcker
bland annat +1, explicit +3/+8, automatisk följd, 63→64-klippning, finstegs-
fortsättning, fasta holdouts och att paus/deadline/avslag inte ersätter bästa.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_training_policy tests.test_game_engine_cloud_geometric_workbench
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_omni -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_training_policy --checkpoint-probe
```

Källversion är den färdiga patch 077; numerisk kärna/checkpointformat är
oförändrade från 076. Den opt-in sista raden läser nuvarande checkpoint en
gång, jämför i RAM och kan därför ge andra tal när användaren tränat vidare.
De historiska användarmätningarna är rapportbaserade: ingen fryst privat
modellkopia har behållits för full återverifiering. Beständigt finns bara
källkod, meningsfulla tester och denna sammanfattning. Ägda scratchmiljöer
städades; sista Qt/native-fixturen frigjorde 57 998 B. Inga råloggar, extra
modellkopior eller binärer sparades. Main och användarens checkpoint skrevs
inte eller startades om av denna uppgift.

**Slutleverans 077.** Tre titel-/metadatafall PASS på 0,879 s; en färsk separat
import visar diskpatch 077. Totalt **54 unika PASS**, inga hoppade fall, över
de fokuserade policy-/Workbench-, Omni-, Qt/native- och metadatagrupperna.
Ingen ny laddad Main-markör har observerats eller hävdats. 077 laddas vid nästa
vanliga omstart. Filkatalogen skrivs och verifieras efter denna anteckning.

### Platåkontroll efter laddad 077 — 2026-12-05

Användarens efterföljande bilder visar laddad 077 och fortsatt behållna
förbättringar: först 2 432 steg / fel 2.5911, sedan 2 688 / 2.5850. Senaste
bildens nya körning hade 44 pass utan förbättring. En efterföljande enda
native läsning fann redan **2 752 steg / 2.582913573266465**, 20 neuroner,
57 540 B och valideringsträffandel .25. Detta visar en platåperiod med glesa
framsteg, inte ett permanent stopp vid bildens modell.

Förhandsbestämt prov: 18 oberoende kandidater från samma frysta RAM-källa,
64/128/256 SGD × tre takter × parade (sampleRound,trainRound)=(0,0)/(3,3).
Samma 64 valideringsfall och separata slutprovsdata kontrollerades oförändrade.
Alla kandidater fick kompletta före-/efterpoäng; inget slutprov utvärderades.

| SGD | Takt | Fel, runda 0 | Fel, runda 3 |
| --- | ---: | ---: | ---: |
| 64 | .00625 | 2.601152206 | 2.602003919 |
| 64 | .0015625 | 2.587403475 | 2.591746150 |
| 64 | .00078125 | 2.588211469 | 2.585953071 |
| 128 | .00625 | 2.623121879 | 2.611362080 |
| 128 | .0015625 | 2.588042071 | 2.592676441 |
| 128 | .00078125 | 2.587420467 | 2.589846408 |
| 256 | .00625 | 2.652539341 | 2.637697267 |
| 256 | .0015625 | 2.603347640 | 2.595890562 |
| 256 | .00078125 | 2.601082853 | 2.589524032 |

Noll kandidater klarade oförändrad .0005-grind; den bästa var .003039497
sämre än sparat bästa. Längre försök har därmed inget stöd i detta prov.
Vikterna var inte orörliga: bästa kandidaten ändrade 10 inputvikter, fyra
inre bias, 212 outputvikter och 18 outputbias. Källgranskning bekräftar
omedelbar avrundning till 1/1024 utan residualackumulator; enskilda små
gradienter kan försvinna men det förklarar inte fullständig inaktivitet.

Samma sparade tillstånd och kandidatbredd återanvänder nya neuronernas
initiala inputvikter, eftersom fröet bara beror på sparad RNG, bredd och
behållna steg. Roterande datamängder och sampleRound ger ändå olika hela
träningsförsök. Ingen exekverings-/acceptansbugg konstaterades. Ett framtida
prov av varierad tillväxtinitialisering behöver egen mätning; det infördes
inte på antagande. Lärpolicy, kärna, kvalitetsgrind och Main lämnades orörda.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_training_policy --plateau-probe
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_training_policy -v
```

Den nya opt-in-diagnostiken ligger i samma befintliga testfil. Den återgav
samtliga 18 resultat exakt på oförändrad snapshot; fyra befintliga rena
policytester PASS på .352 s. Diagnostikens grid är separata experimentfall,
inte 18 nya enhetstester. Ingen genomströmning, rendering eller GPU mättes.
Användarmodellen lästes en gång per körning; all beräkning skedde i RAM utan
native skrivning. Ägd ArtifactBudget-scratch städades, 0 B diskartifacts
behövde frigöras. Endast testhjälp och denna kanoniska rapport behålls;
historiska modellresultat är rapportbaserade, ingen privat modellkopia
sparades. Källversion är runtime 077 plus denna testhjälp; ny körning läser
då aktuellt checkpoint och kan ge andra siffror. Ingen programpatch eller
omstart behövs för denna diagnostik; filkatalogen uppdateras efter noteringen.

## Verklig programdator och Doom — sammanhängande patch 078, 2026-12-05

**Ursprunglig avsikt.** Gör samma geometriska maskin användbar som dator,
med Doom som konkret prov och mer verkligt utfört arbete. Återanvänd vad som
redan finns; inga extra neurala modeller, nya arbetsytor eller dekorativa
rörelser som ersätter beräkning. Användarens Main och lärda checkpoint ska
inte startas om eller skrivas av utvecklingsproven.

**Inventering och beslut.** Processorn kunde redan RV32I men bara 8 KiB RAM;
det gemensamma 8 192-punktstaket gav cirka 36 KiB kodad totaldata. Enbart
höjd instruktionsgräns hade inte kunnat köra Doom. Större monolitiska arrayer
hade dessutom kopierats för varje instruktion. V4 använder därför adresserade
koordinatsidor inom **samma maskin och nio klot**, plus en kompilerad kärna
som läser och skriver samma geometritillstånd. Ingen vanlig RAM-emulator eller
värddatorns Doom används som produktväg.

**Infört.** Samma lärda parametrar/övningsminne och primära STARTA/PAUSA
bevaras. En knapp i MODELL laddar det verifierade gästprogrammet; ett explicit
avslut tömmer spel-RAM och fortsätter från samma lärda nät. Gästbilden skapas
först när ett gästprogram installeras, direkt i befintlig arbetsyta bredvid
de nio kloten. Ingen extra flik eller motorväljare infördes. Start/paus,
tangentbordsfokus, bildsekvens och verkliga instruktioner/s är separata från
AI-träningens SGD/s och 3D-visningens bildfrekvens.

RV32IM inkluderar exakta högprodukter/divisionshörnfall. Den tidigare
RV32I-profilens regler är oförändrade; gästens exekveringsmiljö stöder även
ojusterade dataadresser. Program, stack, heap och framebuffer ligger i
koordinat-RAM, upp till 16 MiB. Varje 4 KiB sida har 1 024 XYZ-punkter med
11/11/10 oberoende cellbitar. Punktens världsläge observeras som Float32 och
inverteras med samma nio klots pose och konservativ marginal minst fyra.
Skrivningar läses tillbaka före commit. Frånvarande sidor betyder logiskt
nollminne. Bara koordinater är beständiga muterbara register-/RAM-värden;
adress-, pose- och allokeringsmetadata innehåller inga förväntade operandvärden.

`RelationCloudRiscV.js` är den gemensamma tolkade instruktionsavkodaren.
`guest/geometry_cpu.c` utför samma övergångar i en ägd WebAssembly-instans,
utan importer eller beständig avkodad register-/RAM-kopia. Varje instruktion
observerar sina operandkoordinater. Bygget stänger av fast-math, FP-kontraktion
och math-errno. Per-skrivning verifieras 36 bitar i primära punkter respektive
32 i RAM-punkter. Radial Float32-projektion kan avrundas annorlunda än JS
Math.hypot; exakt logisk likhet krävs och rå bitlikhet för alla nya positioner
hävdas inte. Oberoende JS/native-admission följer före sparning/återladdning.

CPU-register, PC, trappar, räknare och en begränsad tangentkö finns i det
ursprungliga geometriska ordminnet. ECALL ger bara yield, exit, faktisk RGBA-
framebuffer, virtuell klocka, tangenter, begränsad konsol och läsning av det
registrerade oföränderliga spelarkivet. Gästen får inga värdsökvägar, nätverk
eller godtyckliga filoperationer. Kärnan äger sina koordinater under körning;
visningskopior/I/O-scratch styr inte efterföljande beräkning. Pose/adresser
återanvänds, faktiska operander avläses färskt. Hela instruktionen hålls samman
över paged RAM och primära register även när budgeten löper ut.

**Riktigt spelprogram.** PureDOOM är pinnat till en exakt upstreamversion,
med ursprunglig GPL-licens och byggbar plattforms-/linkerkod. Zig 0.13.0
hämtas verifierat från ursprungsdistributören till ägd byggscratch, aldrig som
global installation. Aktivt levereras en 518 472 B RV32IM-bild och en
59 179 B koordinatkärna. Det verifierade shareware-arkivet 4 196 020 B ligger
i separat aktiv användardata, inte källpaket eller modellcheckpoint. Ingen
hämtning sker vid programstart. Allt muterbart spelarbete sker i gäst-RAM.

**Fel som hittades och rättades.** Första verkliga booten saknade HOME;
gästen har nu en egen konstant '/' utan värdens miljöåtkomst. En riktig LW
över ordgräns i WAD-data gav trap; gästen stöder nu detta med verifierade
atomiska skrivningar över sidgränser. En deterministisk deadlinesvepning
fångade en RAM-skrivning utan pensionerad instruktion; tidskontrollen ligger
nu utanför den sammanhållna instruktionen. Den första stora checkpointen
avslöjade RegExp-stackoverflow i bas64-valideringen; konstant-stack-skanning
behåller alfabet-, padding- och kanoniska bitkrav och har ett 16 MiB-prov.
Det finns även uttryckliga prov för stora räknarvärdens exakta klockaritmetik.

**Bevis, inte en Doom-etikett på ett småprogram.** En separat vanlig RAM-
diagnostik kör samma gäst/ABI för att kontrollera spelporten; den delar den
stateless ISA-avkodaren och är därför inte ett oberoende ISA-orakel. Den är
aldrig produktbackend. Dess första bild jämförs exakt med bildpunkter som
avlästs ur den verkliga geometriska gästkörningens framebuffer. Separata
BigInt-/numeriska orakel och differentialprov kontrollerar själva instruktions-
och koordinatövergångarna, inklusive M, ojusterat RAM, självmodifierande kod,
enhetsanrop, indata, ägande, avbrott och exakt checkpointfortsättning.

Första fulla geometriska provet: 17 600 650 faktiskt pensionerade instruktioner,
två 320×200 icke-uniforma RGBA-bilder, ändrad följande bild och konsumerade
Enter-händelser, noll trappar. Första bilden var exakt lika RAM-diagnostiken.
Körningen tog 135,165 s inklusive två fulla JS-admissioner, cirka 130 216
instr/s. Första bilden kom efter cirka 99 s. Andra arbetssekvensen tog
12,982 s för 1 677 798 instruktioner; enbart kärnan stod för 4,109 s. Detta
är uppstarts-/titel- och inmatningsbevis, inte en påstådd spelbar FPS eller
Aquarius-paritet. Den fortsatta ban-/sparningskontrollen redovisas nedan.

**Verkliga kostnader.** Detta prov använde 1 161 sidor: 4 755 456 B logisk
payload och 14 266 368 B XYZ. Fulla 16 MiB RAM kostar 48 MiB XYZ; den
kompilerade arenan har 64 MiB linjär adressrymd. Dessa är explicita arrayer/
adressutrymmen, inte uppmätt process-RSS, effekt eller VRAM. Rom, framebuffer-
visning och arbetskopior tillkommer. V4-filer tillåts upp till 64 MiB inom
256 MiB förråd; äldre modeller har kvar 1 MiB-gränsen. Stor godtycklig data
har inte förvandlats till några KiB genom antalet teoretiska positioner.

**Sparningsprestanda.** Oberoende native-admission av en ägd 1 161-sidorsfil
tog 12,393 s skalärt och 0,193 s med NumPy. Samma sammanfattning/krav, högst
65 536 punkter per chunk, explicita Float32-världsvärden och ordnad Float64-
invers; inga BLAS-reduktioner eller sänkt marginal. Ursprunglig skalär kod
är kvar som oberoende orakel, småfilsväg och negativa diagnostikfall. Fyra
nya ekvivalensprov täcker roterande poser, ord, säkra avvikande lägen,
Float32-grannar runt marginal fyra, chunkgränser, felaktiga poser/sidor och
isolerad NumPy-felpolicy. Detta är native-admission, inte hela UI-sparningens
hastighet. Redundanta hel-RAM-kontroller under ägd kloning och rena storleks-
rapporter har också tagits bort; operandskrivningar och full exekverings-/
checkpointadmission är fortsatt kontrollerade.

**Qt-bevis och kvarvarande begränsning.** Riktig full HTML/QtWebChannel/
kompilerad kärna/native-store i isolerad testmiljö gav faktisk canvas-RGBA,
Qt-Up-tangent → gästinstruktion → pixel/RAM-värde 173, primär paus och exakt
återladdning med samma lärda nät/övningsdata/nio klot. Sista gruppen gav paus
589,1 ms, 90 heartbeat-tick och maxgap 74,2 ms på den lilla gränssnittsfixturen.
Det är inte ett Doom-hastighetsprov. QQuick-kompositorskärmbild är separat
oavgjord: offscreen-software fångade inte WebEngine; Win32/RHI-initiering var
otillgänglig. Dess opt-in-prov är uttryckligen SKIP, aldrig PASS. Main har
inte startats om eller testats som laddad 078 av detta arbete.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_processor tests.test_game_engine_cloud_paged_geometry tests.test_game_engine_cloud_riscv tests.test_game_engine_cloud_guest tests.test_game_engine_cloud_guest_kernel tests.test_game_engine_cloud_guest_codec tests.test_game_engine_cloud_guest_assets tests.test_game_engine_cloud_doom tests.test_game_engine_cloud_training_policy tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_guest_workbench tests.test_game_engine_cloud_model_codec tests.test_game_engine_model_store tests.test_game_engine_cloud_computer tests.test_game_engine_cloud_computer_view tests.test_game_engine_cloud_dashboard -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_same_geometric_model_program_native_checkpoint_and_reload tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_frame_keyboard_and_primary_pause_resume_use_the_same_native_checkpoint tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_guest_actual_qt_compositor_opt_in -v
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_guest_codec --admission-probe
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 600
.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --install-shareware
```

Återskapning kräver pinnat byggverktyg/källor och installerat aktivt WAD.
Rapportens historiska körningar är rapportbaserade; inga råa modellkopior
eller stdout-dumpar behålls. Endast kanonisk kod, tester, ett aktivt spelprogram/
kärna med metadata/licens och en refererad faktisk bild behålls. Byggscratch
om cirka 355–458 MiB per redovisad byggomgång rensades; inga SDK-kopior eller
kompilatorer sparades. Testmiljöerna var ägda ArtifactBudget/TemporaryDirectory
och städades även vid fel. Den aktiva användar-WAD-filen bevaras för spel,
4 196 020 B. Användarens lärda checkpoint och Main lämnades orörda.

**Slutligt ban- och kontinuitetsprov.** Samma riktiga geometriska gäst fick
fyra Enter-par vid bildgränser, därefter Up ned/upp efter nivåövergången.
60 verkliga bildrutor och **114 328 540 pensionerade instruktioner**, tio
indatahändelser konsumerade och noll trappar. Banan E1M1, vapen, HUD och
korridor syns i `docs/geometric-doom-078.png` (37 278 B, 320×200), som kommer
direkt från den observerade geometriska framebuffer-RAM:en. Slutbilden var
exakt samma som en vanlig RAM-diagnostik med samma styrplan. Bilden ändrades
under den verifierade Up-rörelsen. Detta är inte en QQuick-kompositorskärmbild.

Hela nivåkörningen inklusive första/slutliga paus-/återladdningsprov tog
518,858 s. Den andra sammanhängande exekveringen körde 98 405 688 instruktioner
på 400,364 s, varav 207,541 s enbart i kärnan. Presentationen låg ungefär på
**0,15 spelbilder/s**. Det är en fungerande dator-/spelprototyp, fortfarande
långsam; spelbar FPS, miljontals gästcykler/s eller vinst över Aquarius hävdas
inte. Sound output ingår inte i gäst-ABI:t. Force-update-loopen minskade
första bildens gästbudget från 23 377 077 till 15 922 852 instruktioner utan
ändrad bild, men den onödiga ljudprecache som upstream ändå kör är kvar.

Riktiga pausfiler: **14 255 259 B** efter uppstart och **16 086 767 B** efter
bankörningen. Båda bevarade alla koordinater genom JS pack/unpack, samt gav
exakt samma fortsättning i ytterligare 64 instruktioner. Oberoende native-
admission, atomisk sparning i ägd fixtur och exakt native-återladdning PASS.
Sista filens native-admission/sparning/laddning tog **243/463/306 ms**.
Slutmodellen hade 1 304 sidor: 5 341 184 B payload / 16 023 552 B XYZ. Den
egna testmiljön städade 46 428 793 B modellfixturer; inga användarmodeller
skrevs. Den enda kvarhållna bilden är ovanstående PNG. Inga råa modeller,
RGBA-dumpar eller långa stdout-loggar behölls.

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --with-kernel
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 600 --exercise-level --frame-png docs/geometric-doom-078.png --checkpoint-qa
```

**Sista funktionsgranskning.** Ett avbrutet arbetsprov kunde lämna en ej
behållen gästbild synlig. Cancel rensar nu den bilden direkt; ett nytt
regressionsfall provar både tolkad och kompilerad körning och kontrollerar
att modell/checkpoint/räknare förblir exakta. Metadata-only kapacitetsrapporter
och internt återbruk av redan medgiven ägd klon verifierades separat; de är
inte alternativa operandkällor. Faktiska läsningar och alla exekverings-/
checkpointgränser behåller sina koordinatkontroller. Inga ytterligare
blockerare kvarstod i den avgränsade granskningen.

Den breda gruppen körde först 237 fall på 123,768 s, 236 PASS och ett känt
Windows-symlink-SKIP. Efter konkreta stora-fil-/admissions-/canvas-/cancel-
rättningar kördes bara berörda grupper och nya fall igen. Sista 114-falls-
gruppen gav 113 PASS / ett känt SKIP på 42,297 s; 34 gäst-/kärn-/paged-/
Workbench-fall PASS på 10,007 s, sju slutliga gäst-Workbench-fall PASS på
2,898 s. Qt-gruppen gav tre PASS och det redovisade kompositor-SKIP på
18,904 s. Återkörda äldre neurala/CPU-benchmarker är kompatibilitetsprov,
inte nya vinster för 078. Slutligt antal unika fall och patchmarkör redovisas
i leveransnoteringen efter metadatakontrollen.

**Slutleverans 078.** Tre titel-/metadatafall PASS på 0,808 s och färsk separat
import visar diskpatch 078. Slutlig upptäckt omfattar 244 vanliga berörda
fall, fyra Qt-fall och tre metadatafall: **249 unika PASS och två uttryckliga
SKIP**. Skip gäller den oförändrade Windows-symlinkfixturen och det opt-in-
kompositorprov som saknade stödd testbackend. Tillagda/ändrade grupper har
slutförts; återkörningar räknas inte dubbelt och inga Doom-benchmarkloopar
räknas som nya enhetstester. Normal Main är fortfarande användarens laddade
077; den har inte startats om eller påståtts observerad som 078. Den nya
markören ska observeras efter användarens nästa vanliga omstart. Filkatalogen
skrivs och verifieras efter denna sista notering.


## Patch079 ? faktisk spelhastighet och s?ker st?ngning, 2026-12-05

**Avsikt.** Anv?ndaren vill att det verkliga spelet flyter i60Hz och att Doom
kan st?ngas ?ven efter COMPUTER_DRAIN_TIMEOUT. Samma nio klot, geometriska
minnesauktoritet, l?rande och checkpoint ska beh?llas.60Hz ?r ?nnu inte n?tt.

**?ndring.** Samma v4-maskin f?r bak?tkompatibel indexed8-bildutmatning via
ECALL2/a4=1/a5=RGB-palettadress. Bildindex och768B palett h?mtas ur koordinat-
RAM; den fysiska bildgr?nsen konverterar f?rger f?r canvas. Spellogik och
rasterisering k?rs fortfarande av g?stprocessorn. Denna uppdelning ?r ingen
flytt av Doom till en vanlig v?rdemaskin och inget p?st?ende om gratis arbete.
Device80/81 h?ller palettpekaren; exitparet77/78 l?mnas separat. Befintliga
RGBA-program/filer fungerar. F?rberedda JS-ekall?sningar omfattar nu ocks? a5.
Ett nytt paritetsprov hittade f?rst just den saknade a5-adressen; den ?r r?ttad.
Ett ?ldre negativt test uppdaterades fr?n det nu giltiga format1 till format2,
med tillagda palettgr?nsprov; inga marginaler eller valideringskrav s?nktes.

K?rnan g?r sammanh?ngande16/32/48-bitstransaktioner och undviker upprepade
avl?sningar av delade36-bitspunkter. Posespecifika konservativa intervall
ers?tter full v?rldstransform endast n?r samma cell och strikta marginal ?r
bevisade; annars k?rs den ursprungliga strikta v?gen. Poser ?r ?gda och frysta
under en k?rning. Varje operand l?ses ur aktuell XYZ; ingen avkodad register-
eller RAM-spegel beh?lls. Slutlig JS/native-admission ?r of?r?ndrat fullst?ndig.

**Faktiska resultat.** P? samma60-bilders meny/E1M1/r?relseplan blev det
41,367,064 instruktioner mot114,328,540 i078. Slutbilden och f?rsta bilden
matchar tidigare referens exakt; tio tangentbordsh?ndelser behandlades och
r?relsen ?ndrade bilden. Noll traps. Hela k?rningen inklusive f?rsta/sista
checkpoint-QA tog71.8572665s mot518.858s i078.59-bilders forts?ttning:
24.2090247s mot400.364s, cirka16.5x kortare tid (~2.44 spelbilder/s).
Forts?ttningens26,660,216 instruktioner tog16.7522416s i sj?lva WASM-k?rnan;
hela delk?rningen gav1,101,251 instruktioner/s inklusive v?ntan/admission.
M?tningen k?rdes headless; en del funktionsprov k?rdes samtidigt och tiderna
?r d?rf?r inga isolerade, upprepade prestandagarantier. Ingen60Hz- eller
Aquarius-seger h?vdas.3D-vyns Hz r?knas inte som nya spelbilder.

F?rsta fil13,308,775B/1078 sidor, sista15,164,867B/1229 sidor. Slutlig logisk
payload5,033,984B, XYZ15,101,952B, WASM-arena64MiB (adressutrymme, inte RSS).
B?da checkpoints hade exakt JS-roundtrip och identisk64-instruktionsforts?ttning.
Sista native-admission/save/load:199/382/249ms; exakt native-?terl?sning PASS.
Anv?ndarens Main och checkpoint ber?rdes inte. Provet ?gde och st?dade43,638,509B.

Separat para verifiering av nya k?rnans strikta/intervalldekoder:
200,000 samma instruktioner i tre par:221.792/112.315ms,
219.346/121.860ms,225.850/117.662ms. Det isolerar intervalldekodern
(~1.8?1.98x), inte hela versionsvinsten eller Doom-FPS. Prim?r/page-XYZ,
fullt avl?st RAM och r?knare var identiska.260 transformerade/noisiga/gr?nsfall
k?rdes i kompilerad strikt/ny k?rna,18 alignments-/carry-fixturer mot JS och
strikt k?rna. En oberoende numerisk NumPy-stress med100,000 fall hittade ingen
avvikelse; det ?r ett separat numeriskt experiment, inte100,000 enhetstester.

Normalbyggnad518,728B RV32IM +71,253B WASM. Byggscratch458,333,634B st?dad.
En separat tempor?r `verify_indexed=True`-byggnad j?mf?rde alla64,000pixlar
mot verkliga `doom_get_framebuffer(4)` i samma tillst?nd: explicit PASS-mark?r,
ingen trap/exit. Dess verktygsscratch355,119,769B och diagnostik538,155B st?dades;
inget extra SDK, k?lltr?d, r?modell eller bilddump beh?lls. Ett f?rsta syntetiskt
f?re/efter-harness avvisades korrekt av instruktionsgr?nsen eftersom continuous
saknades; detta gav ingen prestandasiffra och r?knas inte som godk?nt prov.

**?terskapa aktuell k?lla.**

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --with-kernel
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --reference-doom-probe --seconds 60 --reference-frames 60
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 180 --exercise-level --checkpoint-qa
```

Flaggornas v?rden ska separeras med mellanslag (`--seconds 180`,
`--reference-frames 60`). Diagnostisk f?rgkontroll g?rs med
`build(owned_temp_output, verify_indexed=True)` och
`reference_probe(60, frames=1, guest_root=owned_temp_output, verify_indexed=True)`;
hela tempor?rkatalogen ?gs av ArtifactBudget och st?das i finally.

**St?ngning.** ST?NG SPELET ?r tillg?nglig under g?stk?rning och efter os?ker
sparning. Aktiv st?ngning stoppar och sparar bara det l?rda n?tet/?vningsminnet;
spel-RAM kastas uttryckligen. Efter os?ker skrivning kr?vs f?rst verifierad
?terl?sning. Vanlig PAUSA sparar hela spelet med h?gst60s drain, fortfarande
h?gst30s native-svar. ?vriga adaptrar har kvar5s-gr?nsen. Ursprungliga l?sningen
orsakades av5s-drain som avbr?t stor geometrisk sparning. Aktuell uppdatering
kr?ver vanlig omstart; ett redan sparat gammalt Doom-program m?ste st?ngas och
laddas om f?r att f? den nya bildv?gen. Ingen befintlig spelposition skrivs om
till ny kod under k?rning.


**Slutverifiering079.**178 unika vanliga fall uppt?ckta ?ver g?st/core/
processor/codec/native store/workbench/controller/artifact/kernel:177 PASS,
en of?r?ndrad Windows-symlink-SKIP. Ett aktuellt Qt/native-fall PASS och tre
patchmetadatafall PASS: sammanlagt181 unika PASS och en uttrycklig SKIP.
?terk?rningar och benchmarkloopar r?knas inte som nya testfall. Det nya
st?ngningsprovet t?cker ocks? st?ngning under v?ntan p? checkpoint-ack:
ingen konkurrerande sparning, r?tt ?terst?ende modell och ?vningsminne.

Det f?rsta Qt-provet hittade faktisk input/JavaScript-sv?lt med prioriterade
`native scheduler.yield()`-forts?ttningar. Den v?gen fick samma explicita
16,7ms fairness-utsl?pp som MessageChannel, med tidsst?mpel efter faktisk
?terupptagning. D?refter PASS: verkliga canvaspixlar/tangentbord, compiled
XYZ, native admission, exakt ?terladdning och ST?NG SPELET under k?rning.
Qt-fixturen gav456 sm? bilder/5479 instruktioner, paus451ms,65 heartbeat-
slag och st?rsta gap63ms. Det ?r gr?nssnittsbevis, inte Doom-prestanda eller
60Hz-garanti. Den separata kompositorsk?rmbilden ?r fortsatt opr?vad och
har inte r?knats som ett godk?nt fall i denna uppdatering.

F?rsk separat import visar diskpatch079; tre metadatafall PASS p?1,115s.
Anv?ndarens Main har inte startats om eller p?st?tts observerad som079.
Filkatalogen skrivs och verifieras efter denna slutnotering. Ingen privat
modell, r?logg eller extra kompilator beh?lls. Befintlig aktiv WAD och enda
anv?ndarcheckpoint ?r or?rda. Den sista k?nda gr?nsen ?r cirka2,44 verkliga
spelbilder/s i headless-provet, l?ngt fr?n det ?nskade60Hz-m?let.

## Patch 085 — bounded processor composition and proper Doom clock, 2026-12-05

This update optimizes the existing nine-sphere machine, learner, paged XYZ RAM,
START/PAUSE owner and checkpoint. It adds no persistent decoded register/RAM
shadow or new virtual machine. Physical CPU execution remains necessary.

The compiled kernel is91,133B; the proper-clock guest image is527,592B.
The published runtime quartet totals620,445B, excluding unchanged license/WAD.
`geometry_cpu.json` binds the C source and strict-FP WASM; `doom.json` binds the
image/kernel and records35Hz logic and60 presentation steps. Guest source is
pinned PureDOOM355cfbd16fac119718879239336ee2ea408886bd, built with Zig0.13.0.

One private bounded `run()` composes register/PC/retirement endpoints. Points
touched by out-and-back changes are still normalized. Two exact-tag256-entry
tables occupy4KiB invocation-local scratch and disappear at every return.
First reads observe XYZ; stores immediately project/verify XYZ, refresh data
observations and invalidate code observations. No data writeback is deferred.
Raster packing is used only for destinations disjoint from source/colormap;
overlaps keep sequential byte semantics. Negative fatal instances are discarded.

The pinned header's two memory functions now use aligned32-bit copies/fills.
Unaligned/destructive-overlap copies retain the original forward byte loop;
nonpositive counts retain no-op behavior. No ECALL/device was added. A compiled
C fixture passed6,560 comparisons with an independent JS byte oracle, including
all alignments, overlaps, INT_MIN/negative/zero counts,0..17 lengths, fill values
and128-byte canaries. Its17,361B temporary binaries were cleaned; this historical
compiled-C result is report-based, not a retained executable proof.

**Correctness.**23 unique functional kernel cases passed with old084 and all
intermediate compiled kernels as raw primary/page XYZ oracles: alignments,
counter carries/overflow, noisy coordinates, traps, code modification, cache
collisions, both unaligned words, raster/data aliases and host edits between
calls. The initial control-fusion candidate failed retirement-overflow prefix
preservation; it was fixed before acceptance. Harness fixes made modified code
actually execute, compared equal-sized event scratch and retained valid RAM
pointers before fatal latching. Repeated runs are not additional unique cases.
Old/intermediate kernels are temporary historical evidence after cleanup.

**Clock.**180 actual guest-RAM observations passed:179 presentation transitions
gave105 clock ticks,63 game tics and42 wipe tics. Every one of120 overlapping
60-transition windows contained exactly35 ticks. No-tic renders did not advance
logic. Guest clock/base/frame counters are checkpointed RAM. Physical pacing
is separately enforced by an interruptible60Hz ceiling in both execution paths.
Three-frame20Hz tests match the exact unpaced model and retirement; pause/cancel
interrupt a one-second wait and preserve the source. A ceiling is not a minimum
FPS guarantee. Saved old program code retains legacy timing until close/reopen.

**Performance scopes.** Historical matched old-image Node steady windows
(frames61–120,32,142,879 real instructions) measured1.332Hz old084,3.028Hz
control fusion,14.489Hz register fusion,16.833Hz fetch reuse and17.446Hz raster
packing. The first two fusion speedups were2.27x and10.88x against that baseline.
Later tiny-sample governor handling changed, so these are recorded staged trials,
not a new universal end-to-end speedup claim.

The selected proper-clock image passed180 real coordinate frames in installed
Chromium158 with320x200canvas upload:120 warmup +60 measured frames,
**42.686Hz** unpaced, median23.4ms/p9528.6ms; a separately paced run measured
**44.505Hz**, median21.7ms/p9529.8ms. Variation is visible; no speedup is inferred
from adding pacing. Both retired71,839,923 actual instructions, with30,843,983
in the steady window (514,066.38/frame). All first/frame120/frame180 images
matched the ordinary-RAM diagnostic oracle; movement changed the real image.
No Qt/dashboard/compositor parity is claimed.60 actual frames/s is NOT reached.
A scheduling/max-batch experiment measured43.185Hz, showing no dependable gain;
it was reverted. Original fairness and batch bounds remain.

The published image also passed actual Node180-frame movement and full first/
final checkpoint QA in51.576s total. The steady window was28.528Hz in that
different host environment. Final checkpoint:15,127,991B,1,226 pages,
15,065,088B coordinate RAM,5,021,696B logical payload,17,301,504B WASM arena.
Full geometric byte identity and64-instruction continuation after reload PASS.
Native admission/save/load took199/372/256ms; native byte-exact reload PASS.
The probe preserved neural words/source and wrote no user models. All owned
checkpoint scratch was cleaned (43,626,217B reclaimed). Saving the whole game
remains substantial; no faster full-save claim is made.

Reproduce the selected actual coordinate proof from the source root:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 180 --exercise-level --hidden 28 --warmup-frames 120 --steady-frames 60 --expected-first-hash 8414af742ef0a3fda44cea169c8a5f79c2df3815a4bc6dbfcc2c9e5c9a22e9fc --expected-level-hash 6d043b4aa9c8ed3b8384e50bc87af79ec001af69347bf4990ab29589844748f4 --expected-steady-hash 836a9ee5141d670b3261a59fa1d122acc5be9f03dca272e8f1ad5982613fb710 --checkpoint-qa
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_runtime_probe --guest-capacity --guest-root qml/components/engine/guest --expected-first 8414af742ef0a3fda44cea169c8a5f79c2df3815a4bc6dbfcc2c9e5c9a22e9fc --expected-warmup 6d043b4aa9c8ed3b8384e50bc87af79ec001af69347bf4990ab29589844748f4 --expected-final 836a9ee5141d670b3261a59fa1d122acc5be9f03dca272e8f1ad5982613fb710 --paced
```

The installed verified shareware WAD is required; probes do not download it.
Rebuild with `tools/build_geometric_doom.py --with-kernel --present60`.
All browser profiles are owned/finally-cleaned. The finite compiler lease was
cleaned without extension at its final deadline:398,105,816B reclaimed. Only
the required runtime quartet/license is retained in source; proof-only staging
is bounded separately and removed after final verification. Main/user models
were not restarted, modified or claimed to have loaded the new patch.

Final functional verification:160 discovered cases across guest kernel/ISA,
workbench, codec, assets, geometric core and image/harness:159 PASS,1 explicit
optional original-C SDK audit SKIP (the disposable compiler is already cleaned).
The separate6,560 compiled memory comparisons above passed while the SDK existed;
they do not turn the skipped original-C renderer test into a PASS.
Two isolated Qt/native cases PASS: full32-entry open/close/learn/reopen lifecycle,
real canvas/key/compiled execution, retained learner/rehearsal and live close;
small-guest pause2,048ms/max heartbeat103ms. The1,229-page large pause retained
15,164,946 exact checkpoint bytes, resumed correctly and measured16,002ms full
pause with110.3ms longest heartbeat gap (fixed250ms acceptance bound). This is
interface/save evidence, not actual Doom Qt FPS or a captured compositor proof.
No functional failures remain. Final source review found no correctness blocker.
Proof-only staging was finally cleaned:10,537,535B reclaimed; total compiler/
handoff/proof cleanup408,652,622B. No raw model, extra SDK or baseline copy remains.

Three final patch/title metadata cases PASS; a fresh separate import reads085.
Combined final unique count:164 PASS,1 explicit SKIP; historical benchmark loops
and repeated cases are not added. The user's already loaded Main number is
unchanged and unobserved by this update; ordinary restart is still required.
The file catalog is written and verified after this final note.

## Patch 086 — correct controls and real game time, 2026-12-05

The user's085 screenshot confirmed the loaded version and a real gameplay
defect: Down produced fast forward motion, while other actions felt slow despite
about40 reported image callbacks/s. Three concrete causes were identified.

1. The RV32 compiler defaults plain `char` to unsigned. Pinned PureDOOM stores
   forward/side movement in plain char: backward walk-25 became positive231
   (9.24x forward thrust). The guest now compiles with `-fsigned-char`, records
   `signedChar:true` and statically refuses the incorrect ABI. The exact pinned
   compiler confirmed its default unsigned macro and rejected the unsigned
   guarded build. The actual compiled volatile helper begins with RV32 `LB`;
   executing its unchanged bytes returned-50,-25,0,+25,+50 correctly.
2. The085 clock advanced1/60s per image.40 callbacks/s therefore meant about
   23.3 game tics/s, not normal35Hz simulation. ECALL11 now opts into active
   elapsed milliseconds stored in reserved geometric device words88–90, with
   flag91. Both executors sample monotonic active time; execution, I/O, task
   turns and pacing count, while admission/export/save/paused/offline time does
   not. New invocations retain XYZ elapsed time but reset their host anchor.
   Old guests never opting in leave every device word unchanged. No model or
   file schema, persistent shadow RAM or extra application owner was added.
3. Pinned `NetUpdate` built local commands and advanced `maketic` before its
   singletics return. Render calls could therefore offset the ring used by
   `D_DoomLoop` writes versus `G_Ticker` reads. A uniquely guarded pinned header
   hook returns before those side effects in the new synchronous guest path.

The guest catches up at most four due logic/wipe ticks per presentation without
discarding remaining time debt. Intermediate loop displays are deferred and
the final state is drawn once. The first active-clock candidate still rendered
every catch-up tick and failed the unchanged real-time criterion:24.631tics/s,
236tics/9,581ms. Deferring overwritten intermediate images fixed that bottleneck;
the failed variant was not published. Final independent review found no blocker.

The diagnostic image ran the actual pinned command builder for16 movement,
turning, running/fire/release cases, then16 actual `D_DoomLoop -> G_Ticker`
transfers while forcing render-side time polls and checking `maketic==gametic`.
All32 passed through the compiled coordinate VM:HALTED/exit0,8,205,616 retired
instructions,7.672s. Caller XYZ/RAM and learned weights/biases were preserved.
The original scalar-C versus raster-device renderer audit also passed using the
held pinned SDK (1 test,5.634s); it was not counted as a skipped test's success.

Runtime frames expose actual `gametic` via a6 only after clock opt-in. The
existing UI now shows a bounded recent2s callback rate and separate actual game
tick rate, expires stalled rates, resets at pause/restart and reuses canvas
ImageData/context. Rates appear before cumulative counters so they remain
visible in the small card. The tooltip explicitly distinguishes delivered
images, game logic and unmeasured screen/compositor presentation.

**Final real-time result.** Installed Chromium158, actual compiled coordinate
VM,320x200canvas upload,180frames,120warmup +60sampled frames:29.629 image
deliveries/s and35.153 actual game tics/s (70tics/1,991.3ms). Median frame33.9ms,
p9539.0ms. This is normal game logic speed at a lower rendering rate, not60FPS.
The initial image matched its independent oracle. Later real-time images vary
with elapsed time and are not compared to deterministic frame-number hashes.
No Qt/compositor gameplay-rate parity is claimed.

**Exact deterministic proof.** A separate explicit injected-clock run (16.6667ms
per image) matched the ordinary-RAM diagnostic's first/frame120/frame180 images
and actual clock globals.180frames retired72,278,248 real instructions. The
final checkpoint had1,224pages and15,103,407B; exact JS byte roundtrip, native
admission/atomic save/reload and64-instruction continuation passed. Learned
words and the caller remained unchanged. Native admission/save/load took
268/544/336ms; full checkpoint probing took83.97s with other functional tests
running, so its19.82Hz diagnostic cadence is not a clean performance comparison.
All43,577,049B owned checkpoint scratch was finally cleaned. A separate25ms
injected interval audit of the earlier clock candidate passed157actual clock
ticks over4,475ms; subsequent final real-time acceptance supersedes that stage.

Reproduce the published image and both distinct proof scopes:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B tools/build_geometric_doom.py --with-kernel --present60
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --seconds 180 --exercise-level --hidden 28 --warmup-frames 120 --steady-frames 60 --expected-first-hash 8414af742ef0a3fda44cea169c8a5f79c2df3815a4bc6dbfcc2c9e5c9a22e9fc --expected-level-hash 48df1d42c52b16cc9501a9a1555318bbcb25f2897c053131b7d8cecc8eccb647 --expected-steady-hash 321280925a0e43d4f6495c24077d448aeb3f5736eeb17f9c7495ff03de331c17 --checkpoint-qa
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_runtime_probe --guest-capacity --guest-root qml/components/engine/guest --expected-first 8414af742ef0a3fda44cea169c8a5f79c2df3815a4bc6dbfcc2c9e5c9a22e9fc --expected-warmup 48df1d42c52b16cc9501a9a1555318bbcb25f2897c053131b7d8cecc8eccb647 --expected-final 321280925a0e43d4f6495c24077d448aeb3f5736eeb17f9c7495ff03de331c17 --paced --realtime
```

The source-bound final quartet is624,001B:527,800B guest plus94,434B kernel and
two manifests. The finite SDK/header/cache lease cleaned on schedule after
1,124s, reclaiming362,348,531B; there was no second SDK download during builds.
Only a bounded proof-only copy remained for final comparisons and was designated
for finally cleanup. Diagnostic/ELF/baseline comparisons become report-based
after that cleanup. Existing active WAD, Main and user checkpoints were untouched;
the old program must be closed/reopened after restarting to load these fixes.

Final coherent functional suite:169 discovered cases,168 PASS and1 optional
SDK renderer SKIP after the disposable compiler had been cleaned. That exact
optional case actually passed earlier with the held SDK, rather than being
assumed successful. Seven new clock cases cover opt-in/raw-noop/overflow,
both executors, signed low32 values, checkpoint/offline gaps, cancellation,
I/O/task/pacing time and final-callback time versus excluded save time. Two new
UI cases cover recent-rate expiry/restart, actual tic telemetry and canvas reuse.
Two isolated Qt/native cases PASS in117.82s: full32-entry lifecycle and exact
reload/retained learning; large1,229-page checkpoint15,164,946B,19.99s full pause,
111.9ms maximum heartbeat gap (fixed250ms bound). These are interface/save
fixtures, not actual Doom Qt FPS or a captured compositor proof.
The proof-only lease was finally cleaned after374.8s, reclaiming9,588,471B;
combined measured compiler/proof cleanup371,937,002B. All helpers exited. No SDK,
header, cache, ELF, diagnostic or baseline copies remain; source/runtime and the
compact report are retained. The final source review found no remaining blocker.

Three final patch/title metadata cases PASS and a fresh separate import reads086.
Across the distinct cases executed in this update:174 unique PASS, with the
optional SDK renderer case counted once from its actual SDK run; the later
standard169-case command itself reports168PASS/1SKIP. Repeated diagnostics and
benchmark samples are not extra cases. Main was not restarted by the agent;
its085 loaded marker cannot advance from disk writes. The catalog is written
and verified after this final note.

## Patch 087 — remove unintended live instruction-total stop, 2026-12-05

The user's two086 screenshots showed the same exact1,000,000,000-instruction
total, no architectural error, and either completed/paused or saving state.
The controller passed that finite count to a continuous guest call, then saved
and returned when its limit was reached. It was an unintended live-run limit,
not a per-second speed or proof of a Doom engine crash. The second image was
an intermission, but the code tied the stop to instruction count, not that scene.

The Workbench now opts into `untilPause:true` and has no hardcoded billion count.
Both reference and compiled execution keep the current run active beyond the
ordinary finite bound. The compiled path retains one admitted Wasm instance
and all existing coordinate RAM/registers/clock/input state. The governor still
uses finite bounded quanta; no Infinity is passed to the Wasm instruction ABI.
This reuses existing working memory rather than adding a persistent decoded
cache, new VM, extra model or recurring disk checkpoint. Pause, actual deadline,
material commands/live close, cancellation and halt/trap still end a run.
Finite diagnostic calls retain their exact limit; the unchanged48-bit retirement
overflow checks still apply. Live receipts explicitly record a null total quota.

Four new regression methods cover both executors crossing a small bound with
one retained native instance, finite-limit compatibility, halt/trap/zero work,
validation and the real Workbench/core/codec lifecycle. The Workbench regression
shrinks only the real core's numerical bound to3, then requires four distinct
actual frames, one processor invocation and exactly one checkpoint on requested
pause. It uses both actual reference and compiled execution; no fabricated
retirement counter is substituted. Its first fixture counted a repeated frame
restoration callback as an extra game frame; tracking distinct real frame
sequences fixed the fixture while keeping the exact4-frame/counter assertion.
The existing timer/publication test now also crosses the small count in live
mode and verifies real cooperative pause responsiveness.

A separate actual CPU proof executed over1,000,000,000 genuine loop instructions
with `instructions:1, continuous:true, untilPause:true`. It paused only after
progress reached1,000,000,016 or more, verified x1 against ceil(retired/2), asserted
exactly one Wasm instantiation, checked the null quota receipt and preserved the
caller. No batched/fake instruction count or rendered-frame proxy was used.
This is a resident-loop correctness proof, not Doom FPS or a claim of billion
instructions/s. The run was bounded to120s plus harness cleanup and passed.

Reproduce the fast boundary/controller proofs:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_kernel.GuestKernelTests.test_until_pause_keeps_one_live_execution_past_the_finite_limit_and_finite_calls_still_stop tests.test_game_engine_cloud_guest_kernel.GuestKernelTests.test_until_pause_still_terminates_on_architectural_halt_and_trap tests.test_game_engine_cloud_guest_kernel.GuestKernelTests.test_until_pause_requires_a_boolean_and_explicit_continuous_guest_pause_control tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_live_guest_keeps_one_execution_and_memory_past_an_internal_instruction_bound -v
```

No compiler or new runtime artifact was needed: the086 C/Wasm/guest binaries,
signed controls, active clock, file format, nine spheres and existing game/learner
checkpoints remain unchanged. The current saved game can resume after loading
the new controller through a normal restart. Main and user files were not edited.
All tests used owned ArtifactBudget scratch and finally cleanup; no raw models,
logs, image cache, compiler or temporary source trees were retained.

Final focused suite:95 discovered cases,94 PASS/1 optional original-C SDK audit
SKIP (no compiler was downloaded for this JavaScript-only fix). One isolated
Qt/native lifecycle case PASS in38.04s: real frame/key/compiled execution, same
nine spheres, exact reload and saved learner/rehearsal, live open/close/material,
32-entry full-store integrity and all31other files unchanged. Pause2,163ms,
maximum heartbeat119.5ms; this is interface correctness, not Doom FPS or actual
screen compositor verification. Native scratch166,365B was finally cleaned.

Three final patch/title metadata cases PASS, fresh separate import087:98 unique
unit/native/metadata PASS and1 explicit SKIP in this update, plus the separately
described genuine billion-instruction proof. Repeated focused runs are not
additional cases. User-provided images verify loaded086; the agent did not
restart Main or modify any user checkpoint. The catalog is written and verified
after this final note.

## Patch 088 — longer context, mixed learning, useful growth and measured work

**Intent:** implement the four agreed improvements in the existing nine-sphere
machine and checkpoint: more context/working memory, broader continual practice,
useful growth, and optimization of the actual learner. Source version:088;
changes were prepared against087. No Main restart or user-model write is part
of these proofs.

**Implementation:** volume models allow context4–16/hidden4–128; old phase files
remain4/≤64. Context migration is function preserving, including CPU/RAM,
and stays in RAM until the existing checkpoint action. Ordinary observations
append to the input window; explicit structured probes remain independent.
`preserveWindow:true` restores that input through a verified coordinate phase
after a completed training branch, counted in transition receipts. Native
scalar/vector admission, codec capacities, worker bounds and >64 geometry
messages were updated together. The same spheres expand their point count
through the existing resource hook; physical and file limits still apply.

The unified curriculum has six seed domains plus user replay. Examples cover
language, arithmetic, Boolean relations, positions, simple thermal/quantity
relations and an abstract committed-counter transition. Some16-symbol tasks
cannot be distinguished from their last four symbols. Online **training**
losses drive bounded1–4 sampling weights; no test score trains or selects the
model. Fixed disjoint validation inputs also reject conflicting user replay.
Per-domain acceptance checks both current loss and the best accepted domain
anchor with allowance `max(.05,.10*loss)`. Anchors persist across pauses and
guest operation in RAM; restart/reload establishes a new measured baseline.
This guards the six validation domains, not arbitrary absent knowledge.

**Learning and growth evidence:** the real geometric context16 learner solved
an early-symbol task with identical last-four inputs. Held-out distractor
positions: loss1.083398597→0.027219291, accuracy1.0,128 SGD updates. A genuine
one-neuron comparison retained4→5: initial loss1.092285753, equal32-update
control0.787633969, candidate0.774403055. A five-pass Workbench trial accepted
five improvements and retained320 updates, validation4.163080159→2.747473977.
Its width17 candidate did not beat width16, so that trial correctly retained
the improved control. No forced growth or general intelligence claim follows.

**Optimization and scope:** remove unused prepared-read grid/layout copies
and duplicate radius evaluation; extract the private outcome from a fresh
output-scope read instead of two full inspector reads. Immutable token features
use1KiB of shared runtime constants, excluded from saved model state. There is
no persistent decoded learned-state cache. Actual read/project/verification
remain authoritative. Timings report local coordinate-read, write/verification,
neural and phase work; validation overlaps phase totals and does not include
transport/rendering/admission or remote score work.

The final seven-pair benchmark reconstructs the retired allocation/outcome
paths in RAM, with the same current learner,20 neurons,32 SGD and64 validation
examples before and after. All coordinates, histories and feedback are exact.
Context4: median130.191→118.027ms, median paired ratio1.097. Context16:
201.416→184.237ms, paired ratio1.017. Earlier paired runs varied (roughly
1.00–1.11 for the final coordinate-read changes); a slower allocation experiment
was reverted. This supports a modest bounded CPU improvement, not a robust10×
gain, GPU acceleration, whole-app throughput or Doom FPS. The older literal
reference-vs-prepared benchmark is a different comparison and is not credited
as a new088 speedup.

Reproduce the core, worker, lifecycle, persistence and boundary checks:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_validation tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_omni tests.test_game_engine_model_store tests.test_game_engine_cloud_volume_geometry tests.test_game_engine_cloud_guest_codec tests.test_game_engine_cloud_guest_kernel -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_guest_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_xyz_volume_preserves_legacy_learning_and_moves_one_real_memory_point -q
```

The benchmark and individual learning/growth demonstrations are named methods
inside `tests.test_game_engine_cloud_geometric_computer`; no private raw model
or retained executable copy is needed. Earlier file versions v1/v2/v3/v4,
maximal128/16 layouts, native scalar/vector equivalence, actual CPU/guest RAM
and exact save/reload continuation pass. Live query→train→reload→query passes
inline and through a real worker. Two review blockers were corrected and
regressed: >64 live-event rejection and training-overwritten observations.
An anchor-drift regression covers cumulative small domain regressions.

Two isolated Qt scenarios pass (exact checkpoint/learning, migration and
actual rendered capacity meters). Two intermediate attempts timed out while
entering material after changing layout; the final unchanged input expectation
passed with expanded diagnostics. No Main/gameplay observation or guaranteed
UI latency is claimed from those isolated fixtures. All scratch belonged to
ArtifactBudget/TemporaryDirectory and was cleaned. Only code/tests and this
curated report are retained; no SDK, model copy, capture cache or stdout dump.

The final guest-integration check caught one additional old context4 formula
in the compiled guest bridge. `neuralWords` now comes from the same core
dimension function. Three compiled Workbench lifecycle failures then pass.
A new actual Wasm proof with128 neurons and context8/16 compares all learned
and processor words, cross-page RAM, packed key events and exact reload against
the interpreted executor. The proof initially expected a raw key byte; the ABI
actually returns the valid/pressed flags with the byte. The assertion now
checks the exact packed value; no key semantics were changed to satisfy it.
Guest-kernel and Workbench combined:56 cases,55 PASS/1 optional original-SDK
SKIP in27.816s. The C/Wasm/game binaries remain unchanged.

Final unique counts across the completed affected groups:255 cases,
**253 PASS/2 explicit SKIP**. Groups: core37, validation13, Workbench46,
Omni14, native model store56, volume10, guest codec18, guest kernel29,
guest Workbench27, isolated Qt2 and patch metadata3. Skips are the existing
platform symlink fixture and optional original-C SDK audit. Repeated runs,
benchmark pairs and ad-hoc diagnostics are not extra cases. Fresh separate
import reads088; title/process-freezing metadata checks pass. Main retains
its already loaded marker until the user's ordinary restart. Owned scratch
was cleaned; total reclaimed bytes across all subprocesses were not measured.
The catalog is written and verified after this final note.

## Patch 089 — actual named saves and memory reserve in the same machine

User reported a Doom save description123 becoming EMPTY SLOT after reopening.
Source diagnosis was conclusive: guest_open rejected write modes, guest_write
was a stub, and the original G_DoSaveGame ignored the failed M_WriteFile.
The old description was not a durable savefile. A saved whole-machine image
can still represent an active game, but no recovery of the prior named123 file
is claimed. No user checkpoint was edited during diagnosis or testing.

The platform now owns six bounded Doom slots in guest coordinate RAM's final
2MiB. Files use copy-on-write extents and one aligned32-bit descriptor commit;
the heap and stack end below0xE00000. Service12 returns FILE_COMMIT in both
executors after genuine retirement. Workbench checkpoints the current guest
and waits for the native ACK before resuming; failure/uncertain ACK stops.
The serializer and menu routines are the pinned original engine. Save failure
is now checked, and truncated load buffers receive an explicit failure.

Closing retains recognized GFS1/version1 tail pages as an optional `files`
section of the same closed v2/v3 model. Reopening merges them into v4's one
guest-RAM authority. Existing coordinate observers, ownership checks, codecs
and native scalar/vector admission handle the archive. Closed models with
files permit8MiB; ordinary old limits remain. Worker transport allows16MiB
so two owned maximum archive snapshots fit; no unbounded queue or new model
service is introduced. Actual page and array costs are reported separately.

**Original-engine proof:** build the pinned engine and strict-FP Wasm in an
owned ArtifactBudget directory, and compile only a temporary GG_VERIFY_FILES
diagnostic. It runs the real menu responder to enter123, the real serializer,
M_ReadSaveStrings, menu load and G_DoLoadGame. The saved E1M1 player health is87;
it is changed before load and must return to87. Oversized writes, invalid
handles/names and the original failed-save announcement path are checked.

The first Node process stopped at the actual file-commit boundary after
9,998,665 retired instructions and confirmed25718 file bytes beginning123.
Native ModelStore saved/loaded the exact full checkpoint. A new Node process
continued the saved VM and passed real save/load/failure checks after4,746,254
further instructions. The guest was detached, its closed model checkpointed
through native storage, and another new process trained that same learner,
then attached a fresh guest image using only the retained file pages. Original
menu readback and actual game-state load passed after12,748,108 instructions.
File coordinates occupied98304 bytes (eight4KiB logical pages), distinct from
the25718-byte save payload and the2MiB reserved address range.

Reproduce the full bounded build, proof and installation of verified local
application artifacts:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_guest_files --build-and-verify --install-built
```

The successful run passed both the minimal actual-Wasm FILE_COMMIT parity test
and the original-engine process-restart proof in34.454s. Final guest image:
530600 bytes; memory image end1052756; compiled coordinate kernel94447 bytes.
Only production guest/kernel/manifests/license were installed. The original
header, diagnostic image, ELF, WAD, models and SDK were finally cleaned.
The successful SDK scope reported367938627 reclaimed bytes; no minimal
reproducer remains. Two earlier attempts failed before installation: an invalid
test yield setting, corrected to the established bound, then an overlooked
native service<=11 admission guard, corrected to12 with a dedicated retirement
regression. Their owned temporary scopes also cleaned; accept criteria stayed
fixed and neither failed build was installed.

This is genuine game-file correctness in a bounded Node/Wasm/native-store
fixture. It is not measured Doom FPS or visual confirmation in Main. Older
already executing guest images preserve their old stub until the user closes
and reopens Doom after loading the new application patch. That resets the
ongoing game; learned parameters remain. No prior unsupported save is
retroactively recovered by replacing the application binaries.

The user's later61-neuron screenshot showed6199 primary words/2756 active
points within2880 points (95.7%). Primary headroom requests90%→75% reserve in
the same nine clouds; this case requests3675 points and receives3744. Existing
production rounding now permits the final8190-point shape rather than rejecting
requests above8064. Allocation preserves logical state and learning policy,
and is checkpointed even when the next neural trial is rejected. Guest RAM
already allocates sparse pages on writes; its present16MiB bound and the
existing adaptive CPU governor remain. No new GPU learning backend or free
physical compute is claimed by this capacity change.

Final reservation review additionally checked a loaded model against a deliberately
different renderer scene. Saved time, center/frame/orientation and movement arrays,
normalization and phase metadata now come from the source model, not the renderer's
capacity template. The same normalization protects forced context upgrades. The
three new headroom cases cover initial/compact16 and61 neurons, exact file/CPU/word
preservation, no startup disk writes, rejected neural trials, pause/checkpoint/reload,
refusals and the final8190-point shape. The final guest Workbench group passed all
34 cases in25.080s. The affected context-upgrade case and production capacity-hook
rounding regression also passed. Independent final read-only review found no
remaining reservation blocker; it did not repeat tests or change source.

Other affected verification included84 codec/native-store/assets cases (83 PASS,
one existing platform symlink SKIP),65 kernel/guest-Workbench/assets cases (64 PASS,
one optional original-SDK SKIP) and18 interpreted-guest cases PASS. These groups
overlap and are not an additive unique count. The separately executed bounded
original-engine proof above supplies actual SDK evidence for saving. Validation,
clock and geometric Workbench checks passed after updating one stale text assertion
and a capacity-sensitive deadline fixture; the latter now stays below the new90%
trigger so it still isolates its original deadline requirement. No numerical or
deadline acceptance threshold was relaxed. The isolated real-Qt learning/checkpoint
test passed after its test-only material-click helper waited for a stable rectangle:
64→128 retained steps and exact57616-byte reload; owned57994-byte scratch cleaned.
That fixture uses real Qt mouse input, not a DOM-click substitute. Main and user
checkpoints were not restarted or modified by these checks.

Final delivery metadata: three patch/title/process-freezing cases PASS in1.015s;
a fresh separate import reads089. The already running Main keeps its startup
marker and executable image until the user's ordinary restart. The distribution
catalog is regenerated and checked after this final source note.

## Patch 094 — kontinuitet mellan lärpass, 2026-12-06

**Avsikt.** Användaren godkände att börja med den identifierade passgränsen:
behåll senaste verifierade arbetsbilden och dela upp förberedelse/avslutning
utan att bygga en ny modell eller försvaga valideringen. Denna uppdatering
ändrar inte Eyes-koden och gör inget nytt Doom- eller astronomiskt kapacitetsprov.

**Genomförande.** Workbench behåller senaste oberoende antagna provscen vid
ordinarie avslut/förberedelse. MODELL-vyn märker den SENASTE PROV och anger
förbereder nästa/avslutar pass. Hold är separat presentationsmetadata: inga
koordinater ändras och inga nya preview-/färskritningsräknare ökas. Canonical
modell, lärarindata och checkpoint tar aldrig data från den hållna bilden.
PAUSA tömmer preview direkt; fel, generationsavbrott och sceninstallation
tömmer den också. Strukturell tillväxt installeras fortfarande genom den
verifierade publiceringsvägen.

Övningskompileringen delar nu generator mellan omedelbar prepareDataset och
prepareDatasetAsync. Session/vokabulär/fokus kopieras före första väntan.
Kooperativa bitar siktar på4ms med kontrollpunkter i små radbatcher, inte en
hård4ms-garanti eller strikt64rader/task. En enda privat färdig och fryst
seedbas nycklas på kontext och ordnad vokabulär. Eget material, fokus, rundans
urval, statistik och returnerade typade arrayer är färska/oberoende. De
befintliga högst13 kontextspecifika fasta reservmängderna behålls. Ingen
avkodad geometrisk modellcache eller buffertpool införs.

Production opts in till cooperativePreparation i befintliga compute-lanen.
Den äger hela överföringssnapshoten omedelbart, men lägger riktiga task-turns
mellan oberoende källklon, full numerisk antagning och worker-postning.
Synkrona anrop behåller tidigare kontrakt. Jobbidentitet, avbrott och förfluten
deadline kontrolleras även om watchdog-callbacken ännu inte hunnit köras.
Läraren släpper också fram task-kön före sin extra fulla resultatkontroll och
före checkpointförberedelsen. Fyra krediter, terminalplats, retention,
sparverifiering och alla geometriska antagningar är kvar. Datasetavbrott
översätts till befintligt geometriskt avbrott. Normal paus dränerar köat
material; misslyckad dränerings-ACK rapporterar STOPPED och oviss sparning.

**Mätning.** Main pausades med vanlig knapp före isolerade Qt-prover. Compute-
agentens kandidat återställdes till093 i RAM före baslinjen och återlades
efter den; övriga source-lanes höll sina skrivningar tills baslinjen var klar.
Samma befintliga fresh-seed76-neuron/context16/4032-punktsfixtur utan filarkiv
kördes med6s mätfönster, en före och två efter. Färskritningsglapp samplas på
rå rAF och har dess tidsupplösning; mätobservatörens kostnad rapporteras separat.

|Mått|093 före|094 efter1|094 efter2|
|---|---:|---:|---:|
|Mätfönster ms|6024.4|6039.6|6017.9|
|Rå rAF Hz|58.43|58.45|58.66|
|Faktiska GL-ritningar Hz|47.47|46.69|45.20|
|Färska ritade tillstånd Hz|44.32|43.88|41.21|
|Rå rAF maxglapp ms|50.1|33.4|50.0|
|Faktiskt ritningsmaxglapp ms|90.6|97.4|89.5|
|Färskritningsglapp p95 ms|33.4|33.4|49.9|
|Färskritningsmaxglapp ms|300.0|216.6|216.7|
|Geometri-antagning/callback median ms|2.9|3.0|3.2|
|Geometri-antagning/callback p95 ms|6.1|15.4|8.6|
|Dispatch-köväntan p95 ms|16.4|26.9|23.2|
|Statusobservatör median/max ms|0.9/13.6|1.0/4.1|1.1/4.7|

Längsta observerade glapp mellan nya tillstånd blev cirka28% kortare i dessa
prov. Genomsnittlig faktisk/färsk bildtakt ökade inte och vissa p95-värden
försämrades. Det är därför en förbättrad passövergång med kvarvarande hack,
inte belägg för högre generell beräkningskraft, snabbare inlärning eller60Hz.
En baslinje och två korta efterprov är ingen långtidsgaranti. Alla tre hann
128 verkliga försöksuppdateringar, två pass och en godkänd checkpoint. Exakta
primärord/filer och paus verifierades; tre ägda98999B-fixturer rensades.
Originala råmodeller/screenshots/stdout-dumpar behölls inte; tabellen är
rapportbaserad. Reproduktion gör en ny verklig körning av aktuell källa094.

**Kontroller.** Totalt138 unika PASS över berörda urval:49 Workbench-livscykel,
21 compute-/validation-transport,18 Omni,42 codec/dashboard/clock och två
utvalda gäst-Workbench-fall, ett rent visningskontrakt, ett Qt/native geometriskt
lär-/återläsningsfall, ett Qt-kadensfall och tre patchmetadatafall. I siffran44
ingår de två gästfallen; de räknas inte igen. Omkörningar räknas en gång.
Det första Workbench-kommandot gav ett assertionsfel: dess gamla väntvillkor
kallade den nya förberedelsepausen ett avbrutet numeriskt pass. Väntan skärptes
till currentPassUpdates>0 så att samma avsedda pågående träning verkligen
avbryts. Det fallet samt tre nya gräns-/pausfall passerade därefter. Kravet på
bevarad modell, sparat material och exakt återläsning ändrades inte.

Oberoende källgranskning hittade två faktiska kantfall under arbetet: sen
preparation kunde annars postas innan dess försenade deadline-timer, och ett
sparfel i den nya yttre pausdräneringen kunde annars sakna STOPPED/oviss-status.
Båda rättades och täcks av regressionsfall. Slutgranskningen hittade ingen
kvarvarande funktionell blockerare. Inget fall hoppades över i urvalet.
Den riktiga Qt/native-livscykeln behöll64 steg och återupptog till128, med
förbättrat blandat valideringsfel4.16308→3.13928, byteexakt automatisk återläsning,
geometriska arbetskoordinater och köat/sparat material. Dess57994B scratch
rensades. Ingen användarmodell eller spelposition användes som testdata.

Återskapa från projektroten med installerade verktyg:

```powershell
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_omni tests.test_game_engine_cloud_validation tests.test_game_engine_cloud_geometric_workbench tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_held_verified_trial_does_not_count_as_a_fresh_geometry_frame -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_same_start_pauses_and_resumes_guest_with_one_checkpoint_and_unchanged_learned_material tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_explicit_close_releases_guest_ram_and_continues_the_same_learned_model tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -q
$env:GG_GEOMETRIC_FRAME_HIDDEN='76'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -q
Remove-Item Env:GG_GEOMETRIC_FRAME_HIDDEN
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_app_patch -q
```

Main observerades faktiskt laddad093, PAUSAD,76 neuroner/13440 behållna steg,
sparfil265.0KiB. Vanlig FORTSÄTT återupptog samma körning efter mätningarna;
ingen appomstart eller modellåterställning gjordes. En färsk separat metadata-
import läser094 och tre metadata-/frysta titelfall PASS på0.973s. Main kan
inte få094-titel genom diskskrivning; vanlig omstart behövs för den nya koden.
Alla nya testharness använder ägd ArtifactBudget-scratch och rensar den även
vid fel. Minst354991B explicit rapporterade Qt-fixturer rensades, inga råmodeller,
SDK-träd eller bildarkiv behölls. Filkatalogen skrivs och verifieras efter
denna sista anteckning.

## Patch 090 — bounded previews keep compute independent of display backlog

User screenshot showed65 retained neurons,4032 scene points and
GEOMETRIC_COMPUTE_QUEUE_OVERFLOW. Source diagnosis: the compute worker sent
full coordinate scenes at up to120Hz; visible-parent background dispatch
admitted one envelope per task with a64ms fallback. The two point arrays at
4032 points alone cost96768 bytes per snapshot. Roughly160 queued snapshots
could consume the16MiB queue budget. This was presentation backlog, not a
new neuron limit, full model memory or missing GPU activation.

The existing compute worker/lane now negotiate credits. At most four
nonterminal envelopes await ordered parent admission/callback acknowledgement.
Only the latest unsent progress, score and geometry events are retained in
capture order. Wire sequence numbers are assigned only when sent. A reserved
terminal slot sends the complete result/error immediately and discards only
unsent previews; numerical work and final delivery never wait for display
credit. Every received envelope still reaches strict admission. Malformed
coordinates, callback failures, cancellation and unbound results cannot be
hidden by replacing an unsent worker-side view. Main alone retains validated
improvements and writes the same checkpoint.

Negotiated jobs keep their numerical budget, at most15s. Transport has a
separate1000ms delivery/admission allowance starting at the actual post,
with the existing4s cold-boot bound. Legacy non-credit transports retain
their previous queue/count/timeout defences. Same model layout, files, guest
binaries, learning rules and finite resource limits; no FPS or SGD speed
improvement was measured for this correction. No user checkpoint or Main
process was modified or restarted by the work.

Verification commands:

```powershell
.\.venv\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_validation
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_workbench -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_coordinate_memory_learning_readout_and_exact_geometric_checkpoint_resume -q
```

Final results:17 validation/transport cases PASS in24.792s;46 geometric
Workbench cases PASS in63.736s; one isolated real-Qt learning/checkpoint case
PASS in8.830s. Two new transport cases include an actual Node worker with
65 neurons,16-symbol context and4032 points, both train and growth. With
every display ACK withheld, each finishes numerical work and sends exactly
four nonterminal envelopes plus the mandatory terminal, with one parent
dispatch owner. After draining, model coordinates, history, losses, counters,
feedback and restored input window match direct execution exactly. Sent
sequences are contiguous; each ACK follows independent admission/callback;
terminal needs no ACK. Real-worker cancellation releases pending work.
Focused fake transport covers malformed geometry followed by a valid result,
observer failure, late cancelled dispatch, unchanged numeric budgets0/7 and
bounded parent timers16000/1007ms. Existing legacy overflow/security cases
remain unchanged and pass.

The initial full transport group had one stale assertion requiring every
progress/score callback. It now checks bounded delivered counts and each
delivered absolute value, consistent with sampled previews; exact numerical
results, update counts and score example counts remain unchanged. The final
full group above passes. Repeated focused runs are not additional cases.
The Qt fixture retained64 then128 steps with exact57616-byte reload and
validation4.163080159316332→3.1392812491469737. It is an isolated fixture,
not an observation of the user's loaded Main or a65-neuron Qt stress claim.
Owned Qt scratch57994 bytes was finally reclaimed. Node workers and owned
temporary scopes cleaned; no raw models, SDK or stdout dump was retained.
Independent read-only review found no remaining protocol blocker.

Final delivery metadata: three patch/title/frozen-process cases PASS in0.762s;
a fresh separate import reads090. Across the four disjoint groups above this
update has67 unique PASS and no skipped cases; repeated diagnostics are not
added. The running Main retains its startup marker until ordinary restart.
The distribution catalog is regenerated and checked after this final note.

## Patch 091 — inspect actual stutter, service credits during work, reuse admitted files

User requested watching several seconds because090 looked very choppy.
Using gg-live-eyes, the first GG-window capture failed; explicit screen capture
worked. Firefox initially covered GG. A real gg-desk click on GG's observed
title brought it forward without restarting or pausing the learner. A4s
regional screen clip delivered32 samples at8fps,3.888s coverage and143ms
maximum capture gap; Firefox briefly occluded the beginning, followed by
about3.3s of visible model motion. Frames showed repeated stationary poses
and abrupt updates. The app's own drawn-frame meter varied about8.5–12.7fps
at65 neurons/4032 points despite its selected60Hz target. Capture sampling
is not a60Hz measurement. The visible title independently confirmed loaded090.
gg-eyes stop reported off/active_count0/buffer_bytes0. No screenshot or clip
archive was written by this task; temporary in-memory adapter copies cleared.

The existing isolatedQt cadence scenario then separated rawrAF, actualGL
color clears, fresh verified phases, worker ingress, dispatcher wait and
parent admission/callback duration. A matching owned65-neuron/context16/
4032-point fixture ran with and without14 retained archive pages. These are
synthetic admitted pages with a genuine coordinateFSheader,269556B geometry
(263.238KiB), not the user's files or a new original-Doom save proof. Each
measurement uses a6s GIL-releasing event loop. Instrumentation is test-only,
bounded and restored; final native checkpoint words/file coordinates must
match the browser exactly. No user checkpoint or Main executable was changed.

Two concrete causes emerged. The browser's dedicated prepared-worker path
used Promise.resolve throughout a job: incoming preview-credit ACK task
messages could not run until numerical completion. Node's existing wrapper
lacked DedicatedWorkerGlobalScope and had exercised the fair path instead.
A new real-worker regression supplies that scope predicate, demands more
than four nonterminal messages during one job, and compares all final model,
history, counters and metrics to direct execution. It failed on090 with the
explicit starved-credit assertion and passed after the correction. Prepared
workers now reuse existing turn() approximately every8ms, with cheap
microtasks between and the existing compulsory timer fairness boundary.

Separately, every preview decoded the same private retained archive again.
With14 pages, parent geometry admission/callback median was80.2ms rather
than about4ms without pages. Preview packets carry no files: the lane's
private owned archive is fully admitted before posting. Preview admission
requires that identity and unchanged source pose/time, and freshly decodes
the complete primary scene using a transient primary-only model. A different
growth pose retains full archive admission. Final results still compare
every file coordinate and fully admit the archive; no public skip flag or
new persistent cache exists. Display dispatch also uses one user-visible
task and an8ms fallback, preserving four credits, sequence/cancellation rules
and mandatory independent final-result checks.

Short before/after results on the reported AMD D3D11 Qt renderer:

| Fixture |090drawHz|Corrected drawHz|090fresh-phaseHz|Corrected fresh-phaseHz|Corrected fresh-drawHz|
|---|---:|---:|---:|---:|---:|
|65 neurons, no archive|10.96|46.86|1.49|56.67|44.37|
|Same model,14-page archive|9.32|33.02|1.50|37.33|29.53|

Archive geometry admission/callback median fell80.2→5.0ms; p95 fell88.1→28.6ms.
Without archive, corrected median/p95 were3.2/11.7ms. Corrected rawrAF was
59.16Hz without pages and43.14Hz with pages. Long gaps remain: maximum120.5ms
without pages and326.5ms with them. These are one short pair per fixture,
not a repeated speedup estimate, loaded-Main benchmark or stable60Hz evidence.
More views also consume work: counted SGD updates over the windows were
256→128 without pages and192→192 with pages. No neural-throughput gain is
claimed. Both corrected final checkpoints passed exact native words/pages.

Reproduce the existing opt-in cadence probe, sequentially to avoid contention:

```powershell
$env:GG_GEOMETRIC_FRAME_65='1'
$env:GG_GEOMETRIC_FRAME_FILES='1'
.\.venv\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence
Remove-Item Env:GG_GEOMETRIC_FRAME_FILES
.\.venv\Scripts\python.exe -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence
Remove-Item Env:GG_GEOMETRIC_FRAME_65
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_validation -q
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_geometric_computer tests.test_game_engine_cloud_geometric_workbench -q
```

Final functional groups:18 validation/transport cases PASS in12.253s and84
core/Workbench cases PASS in90.481s. Numerical acceptance, storage limits and
phase verification were not weakened. An initial combined invocation misspelled
the core module name; corrected command is above. One stalled-display mock
also confused the inline reference learner's background task with the new
user-visible dispatcher; it now executes reference background turns and holds
only display turns. All original malformed-packet, file-change, overflow and
callback-failure assertions remain. Focused repeats are not extra cases.
Owned Qt/Node test scopes were cleaned; no model, SDK or stdout dump retained.
Independent review checked the source/archive trust boundary and mid-job ACK
service. Actual Main remains on090 until the user's ordinary restart.

Final delivery metadata: three patch/title/frozen-process cases PASS in0.856s;
a fresh separate import reads091. The catalog is regenerated and checked after
this final source note. No new loaded091 observation is claimed before restart.

## Live Doom play and controlled kernel candidates — 2026-12-06

The user requested actual play and optimization of the existing geometric
machine. Loaded091 was observed in Main. Program-only Windows eyes worked
behind an occluding browser; screen capture was unsuitable for that view.
The normal desktop tap command could not represent held gameplay keys.
Bounded ordinary Win32 key holds therefore checked the verified GG foreground
window throughout and released every key in finally. No input guard was
disabled and no permanent helper or alternate runtime was added.

Actual E1M1 forward/backward motion, left/right turns and firing were observed;
ammunition changed50 to47. A2s/8fps program-window sequence showed the held
turn and its end. These visual samples do not certify60Hz. The visible Doom
meter varied about34fps in demo combat and51fps in the simple initial room.
Main's actual fixture was72 neurons/context16/4032 points, not the former
small16/28-neuron diagnostic. Normal PAUSA completed with sparat1, preserving
the exact current game position; the displayed checkpoint was20.18MiB.
Main remained paused during sequential CPU comparisons to avoid contention.

Existing Doom probes now accept the actual primary shape, with a bound of
8192 primary points and the same nine spheres. Eleven fixture shapes were
cross-checked against core guest admission, including128 neurons/context16;
invalid types and insufficient/excess capacity are rejected. Optional actual
geometry publication records producer counts and minimal observer timing.
The browser probe reuses one320x200 ImageData buffer and separately measures
copy/putImageData. It does not include the full Three.js/Qt dashboard, and
the remaining wall time includes setup/export/admission and waits.

Candidate1 reused the existing invocation-local data observation table for
raster descriptors, independent texture/map reads and destination reads.
Literal alias ordering, immediate checked XYZ stores and host boundaries
were preserved. It was rejected for lack of repeatable speed benefit:

| Sequential trial | Old kernel | Candidate1 |
|---|---:|---:|
| Node steady frameHz, first pair |26.58|27.69|
| Node steady frameHz, reverse pair |28.06|24.75|
| Chromium real-time paced frameHz, first pair |36.321|41.401|
| Chromium real-time paced frameHz, reverse pair |43.290|37.042|

All deterministic180-frame Node trials matched the three reference images,
72,290,720 retired instructions,4,419,310 pixels and100,916 raster commands.
The four browser trials passed their exact initial image and30..40 game-ticHz
criteria; measured game rates were34.485..35.158Hz. Later real-time images
depend on elapsed time and are not deterministic image-oracle comparisons.
One old-kernel30Hz-publication trial gave33.737frameHz/34.881game-ticHz,
131 verified publications and17.5ms total canvas copy/upload over180frames.
One such trial does not establish a stable isolated publication penalty.
All five owned browser profiles were cleaned:29,099,471bytes reclaimed.
These are short isolated measurements, not loaded-Main60Hz acceptance or
an equal-hardware Aquarius comparison. Historical trial values are report
based; no raw model, full stdout, old SDK tree or frame archive is retained.

Reproduce the installed artifact's corresponding short probes (the original
old/new comparison used owned temporary guest roots, since cleaned):

```powershell
$probeRoot = 'qml/components/engine/guest'
$probeFirst = '8414af742ef0a3fda44cea169c8a5f79c2df3815a4bc6dbfcc2c9e5c9a22e9fc'
$probeWarmup = 'c1eea8fea8d6fdb8ca1784f518224cdc37d8c400d55257b8178e3f6fefd14908'
$probeFinal = '321280925a0e43d4f6495c24077d448aeb3f5736eeb17f9c7495ff03de331c17'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --reference-doom-probe --guest-root $probeRoot --seconds 120 --reference-frames 180 --warmup-frames 120
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_doom --doom-probe --guest-root $probeRoot --seconds 120 --exercise-level --warmup-frames 120 --steady-frames 60 --expected-first-hash $probeFirst --expected-level-hash $probeWarmup --expected-steady-hash $probeFinal --hidden 72 --context 16 --points-per-cloud 448 --geometry-hz 0
.\.venv-windows\Scripts\python.exe -X utf8 -B -m tests.test_game_engine_cloud_runtime_probe --guest-capacity --guest-root $probeRoot --expected-first $probeFirst --expected-warmup $probeWarmup --expected-final $probeFinal --hidden 72 --context 16 --points-per-cloud 448 --geometry-hz 0 --realtime --paced
```

Use geometry-hz30 for the actual publication producer. The ordinary-RAM
reference supplies deterministic frame oracles, not an FPS comparison with
this compiled coordinate kernel. The baseline image was530600B, SHA-256
8d30ed731d608e6706296bc89b47eb7bb13ac7f92bd83ce03683523d954bb4ad;
baseline kernel94447B,1f68e0ccd426d5049371e55efdc11d735307cc615713ef1ec88cf15a0488c84d.

### Retained candidate2 — invocation-local raster accounting

Candidate1's raster reads were completely reverted. Candidate2 composes only
the existing48-bit pixel/call counters inside a bounded RunControl, just as
existing CPU registers/control already compose within that invocation. Final
values merge freshly observed neighboring fields and commit before all
nonfatal host boundaries. Exact per-transition fragment XOR masks, ORed
across successful commands, preserve precisely the literal touched-point
normalization. A monotonic retirement-style mask would incorrectly normalize
an unchanged four-bit fragment after a16-pixel jump; independent review caught
that before installation, and the final noise fixture distinguishes it from
1+15-pixel updates. Predictable rejection flushes only previous raster-counter
writes; the same error and unrelated uncommitted CPU prefix are preserved.
Run-only clock validation handles its logical flag before fatal is latched;
exported host clock APIs and unexpected-fault/discard policy are unchanged.

Two read-only reviews found no blocker in final C/tests. Final31 kernel cases
passed in28.720s, zero skips, with old and new artifacts explicitly selected
by GG_GEOMETRIC_BASELINE_KERNEL_TEST_FILE and GG_GEOMETRIC_KERNEL_TEST_FILE.
This includes225 alignment/count/carry/noise profiles and14 predictable-error
variants. Independent postfatal coordinate-word assertions check completed
pixels+16/calls+1 and uncommitted PC/register/retirement even without the old
optional artifact. Invalid input coordinates cannot reach an adopted model or
observer. All new variable-counter masks are based on actual transitions,
not an inferred count of hypothetical work.

Final deterministic Node ABBA used the Doom command above with seconds180,
guest-root old,new,new,old,180 frames/120 warmup and the same three oracles.
Every run matched72,290,720 total retired instructions,4,419,310 pixels and
100,916 raster commands; the final60 frames covered30,776,606 instructions.

| Final Node trial | Old | New |
|---|---:|---:|
| First steady frameHz |25.8572|28.1713|
| Reverse steady frameHz |28.0016|28.7133|
| First summed kernel ms |2795.15|2685.70|
| Reverse summed kernel ms |2825.95|2711.48|

Mean kernel time decreased3.98%; reciprocal throughput increased4.15%.
Mean steady injected-time callbacks increased5.62%, but mean full elapsed
time decreased only0.95% (15393.49→15248.22ms). This is a bounded matched
kernel result, not a general CPU/GPU speedup or a60Hz acceptance result.

Actual Chromium ABBA used the corresponding real-time paced command above:

| Order | Kernel | DeliveredFPS | Actual game-ticHz | Median/p95 frame ms |
|---|---|---:|---:|---:|
|1|Old|40.019|35.271|24.1/31.3|
|2|New|40.358|34.886|23.9/32.0|
|3|New|39.589|34.892|24.5/32.5|
|4|Old|38.800|34.855|24.6/32.9|

All four passed the initial image oracle and unchanged30..40 game-ticHz
criterion. Means39.410→39.974FPS overlap and do not establish repeatable
browser FPS improvement. Variable-time gameplay also prevents treating
kernel totals3133.05→3184.30ms as matched instruction-work timing. Canvas
copy/upload used19.2–22.1ms total per180-frame run, excluding compositor.
Four browser profiles were stopped/cleaned:23,269,333bytes reclaimed.

The installed strict-FP kernel is98966B, SHA-256
7f5ec878bc3b9e446516bd63f50ad183e21bfc17ddec6f188b4a465b45cf8b22,
bound to C981888745cab3cdb0b0d58d01ea8d1fa74ba66933dac929593dbd648fceb3492.
It uses the existing pinned Zig0.13 build flags in tools/build_geometric_doom.py:
wasm32-freestanding,O3,fno-fast-math,ffp-contract=off,fno-math-errno,
4MiB initial/128MiB maximum memory. Among guest artifacts, only the Wasm/kernel
manifest and existing Doom manifest kernel binding changed. Models, learned values,
checkpoint schema and UI code were retained. No guest-image rebuild occurred.
The owned SDK scope was finally removed:315,027,764bytes reclaimed; a bounded
16MiB temporary handoff retained only1,342,647bytes for final integration.

Installed-artifact integration:15 source-binding/Doom-shape/active-clock/
Workbench cases PASS in5.000s. The isolated Qt/WebChannel/native-store guest
case PASS in39.926s, including actual frame/key words, exact checkpoint/replay,
unchanged learned parameters, continuous open/close/reopen and a full32-entry
store. Pause2130.6ms; maximum heartbeat gap118.8ms; owned170898B Qt scratch
cleaned. This70423B interface fixture is not actual Doom throughput, the user's
20.18MiB pause latency or verified software-compositor output.

Final metadata: three patch/title/frozen-process cases PASS in0.812s and a
fresh separate import reads092. The selected disjoint groups total50 unique
PASS, zero skipped; repeated diagnostics and benchmark samples are not extra
cases. Main was not restarted: its loaded091 identity remains valid. A final
program-only observation confirmed the same72 neurons, saved game position,
20.18MiB checkpoint and PAUSAD/sparat1. New kernel loading requires ordinary
app restart, after which FORTSÄTT can use that exact checkpoint. Eyes stopped
with active_count0/buffer_bytes0; no task screenshot archive was written.

Cleanup limitation: stopping the small handoff holder by Ctrl-C ended it
before its finally cleanup, unlike the SDK process which exited normally.
Automatic approval review then rejected both verified recursive cleanup and
the fixed ten-file nonrecursive cleanup before either launched; the entire
stated reason was `blocked by policy`. No alternative tool was used to bypass
that rejection. Read-only inspection confirmed ten files/1,342,647B in
C:\Users\johan\AppData\Local\Temp\gg-test-1ah2x6kt: old/new copies of doom.bin,
doom.json,geometry_cpu.c,geometry_cpu.json,geometry_cpu.wasm. Those owned test
artifacts were within the16MiB bound; no SDK or holder process remained.
After the user's explicit cleanup clarification, a combined forced command
was still rejected before launch. Ordinary single-path PowerShell Remove-Item
commands without Force or Recurse succeeded. All ten files and three empty
directories were removed; Test-Path on the approved root returned False.
The remaining1,342,647B is now reclaimed too. SDK and all nine browser profiles
were cleaned as recorded above. No model or user save was deleted. The
distribution catalog is regenerated and checked after final source changes.

## Patch 093 — learner allocation bursts and measured frame gaps

The user reported ARRAYER RAM changes of about half a MiB and3–5second
work-graph peaks. A4s program-only clip supplied32 frames at8fps,3.876s
coverage and155ms largest capture gap. This visually sampled motion; it was
not a60Hz performance measurement. Main's loaded092 title was independently
observed. During the investigation it grew from72 to76 neurons and retained
12928→13056 training steps. Ordinary PAUSA preserved that state for isolated
timing; counted RAM dropped from1.08MiB to434KiB as worker/preview buffers
were released. ARRAYER is selected typed-buffer accounting, not V8 heap/GC.
The work graph records whole-operation elapsed time, including worker yields,
validation and waits. These peaks alone do not establish multi-second UI stalls.

Two actual allocation sources were removed in the existing coordinate reader.
Full admission now has a validated details:false mode which suppresses two
unused Float64 position arrays, the inspection grid and copied layout axes.
All point traversal, shape/pose/alias checks, uncertainty/margin arithmetic,
decoded words and diagnostics metadata remain exact. Validation, async clone,
description and discarded initial prepared admission use it; public inspection
and projection defaults retain their full outputs. At4032 points, the omitted
typed buffers total241920B (236.25KiB) per full read. Readonly prepared phases
also avoid registering an unused rollback/originalWords snapshot. Their words
remain independently owned and fresh; projection rejects them. At76/context16/
vocab64 this avoids30676B per readonly read. At least192 RNG/score reads in an
ordinary64-update pass avoid5889792B of allocation over that pass. These are
source-derived allocation counts, not measured live-heap or GC savings.

No buffer pool, transfer protocol, extra persistent cache, numerical rule or
model format was introduced. Independent read-only review found no blocker.
Two new volume tests compare full/lean exact words, axes, margins and errors
across noise/pose/coverage cases, including unused-point rejection, alias and
unsafe margins; readonly tests preserve freshness and stale/write rejection.
A76-neuron full-inspection/async-clone test preserves all words and rejects
corrupt unused coordinates. The functional volume/core selection passed48
cases in8.723s. Three unrelated historical timing benchmarks were not rerun:
prepared inspection, full-training reference timing and retired-allocation
timing. No correctness assertion was removed; the latter benchmark's wording
was corrected to describe selective retired allocations on the current reader,
rather than a complete historical pre-088 source reconstruction.

The existing Qt cadence scenario now accepts GG_GEOMETRIC_FRAME_HIDDEN while
retaining its fixed4032-point/context16 topology and original65-neuron option.
Out-of-capacity inputs reject. At most1000 rAF/fresh-counter timestamp and
observer-cost samples are collected, using the existing GIL-releasing6s event
loop. Actual gl.clear counts, ordered dispatcher/admission costs and exact
native checkpoint assertions remain. Main was paused and no competing test
or capture ran during these sequential measurements, without archive pages:

| Metric | Before | After1 | After2 |
|---|---:|---:|---:|
|Measured window ms|6015.6|6012.8|6021.4|
|Raw rAF Hz|57.02|59.37|59.12|
|Actual draws Hz|44.72|48.56|47.83|
|Fresh rendered states Hz|40.23|45.90|44.67|
|Maximum raw rAF gap ms|50.0|49.9|33.4|
|Maximum actual draw gap ms|86.2|78.4|76.5|
|Sampled fresh gap p95 ms|50.0|33.4|33.4|
|Sampled fresh maximum gap ms|316.6|233.3|266.6|
|Geometry admission/callback median ms|3.3|2.8|2.8|
|Geometry admission/callback p95 ms|19.6|10.6|13.2|
|Geometry admission/callback maximum ms|30.4|32.6|24.0|
|Dispatcher wait p95 ms|32.1|14.8|17.2|
|Cold full admission ms|3.9/5.2/5.2|2.5/3.7/3.5|2.3/3.5/3.2|

Observer median was0.9/0.8/0.9ms and maximum4.4/3.8/9.1ms; the instrumentation
is not free. Each run completed128 attempted updates, two passes, one accepted
pass/checkpoint and exact saved primary words/files. Each owned98999B Qt
fixture was cleaned. These are short fresh-seed76-neuron fixtures matching
Main's topology, not its exact training history or a claim of stable60Hz.
Improvement repeated, but gaps at work changes remain. No3–5second raw UI gap
was measured. Allocation reduction does not make all training jobs equal length.

Reproduce the existing fixture and selected functional checks:

```powershell
$env:GG_GEOMETRIC_FRAME_HIDDEN='76'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_geometric_learning_reports_actual_draw_and_fresh_phase_cadence -q
Remove-Item Env:GG_GEOMETRIC_FRAME_HIDDEN
.\.venv-windows\Scripts\python.exe -X utf8 -B -c "import unittest; from tests.test_game_engine_cloud_volume_geometry import RelationCloudVolumeGeometryTests as V; from tests.test_game_engine_cloud_geometric_computer import RelationCloudGeometricComputerTests as C; loader=unittest.TestLoader(); suite=unittest.TestSuite([loader.loadTestsFromTestCase(V),unittest.TestSuite(C(name) for name in loader.getTestCaseNames(C) if 'benchmark' not in name and 'reports_timing' not in name)]); result=unittest.TextTestRunner(verbosity=2).run(suite); raise SystemExit(not result.wasSuccessful())"
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_game_engine_cloud_model_codec tests.test_game_engine_cloud_dashboard tests.test_game_engine_cloud_guest_active_clock tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_same_start_pauses_and_resumes_guest_with_one_checkpoint_and_unchanged_learned_material tests.test_game_engine_cloud_guest_workbench.RelationCloudGuestWorkbenchTests.test_explicit_close_releases_guest_ram_and_continues_the_same_learned_model -q
```

The44 codec/dashboard/clock/guest-Workbench cases passed in8.651s. RAM's numeric
total is unchanged and unsmoothed; its subtitle now separates retained arrays
and current working copies. The graph label JOBBTID and tooltip explicitly
describe elapsed job duration, including waits. These clarify measurements
without hiding actual allocation or stretching animation to invent work.

Normal FORTSÄTT resumed Main on its existing loaded092 after timing. A program-
only header confirmed I DRIFT,76 neurons and13056 retained steps; the source
update did not restart or replace that model. Eyes stopped with zero active
captures/buffer bytes. Ordinary app restart is required to load093. Final
metadata's three frozen-title cases passed in0.952s; a separate fresh import
reads093. The selected disjoint cases total96 unique PASS; repeated cadence
runs are counted once, and the three timing benchmarks above are excluded.
No SDK, raw model, stdout dump or screenshot archive was added. The small092
handoff was removed with ordinary commands as recorded above. The distribution
catalog is regenerated and checked after this final source note.
