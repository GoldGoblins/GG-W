# Logiklabb 169 · Spelprov och underlag

Källversionen är GG AI Desktop 169 på disk, 17 december 2026. [Spela och bygg vidare](../GAME.md) beskriver kontroller, arbetsgång, modell och vilka moduler som äger vilka beslut. Det här är granskningsanteckningar. De gäller den lokala appen och de angivna proverna.

## Vad som faktiskt finns

- Merlin har hatt med böjd topp, runda glasögon, skägg, mantel och egen ridställning med lädersadel, styre och låga fotstöd. Referensen med böjda knän styr posen. Figur och kvast är geometri. Klädmaterial och figurval återanvänder bildblad. Skillnaden i detalj mellan koncept och 3D är fortfarande tydlig.
- Lokala städer delar stadsplan och byggfamiljer. Besökare har olika roller. Karaktärsblad, utrustning och miljöfoton har olika funktioner. Varken en ny outfit eller ett nytt bildkort är en ny kropp. Fältboken omfattar tio blad om tolv motiv. Räven, lodjuret, fenneken och jaguaren har egna kroppar och författade rörelser.
- Den trettonde klangen löper från tryckbladet via kraterkyrkan, två gröna ljus och polen till Agartha och Nara. De frivilliga spåren kan spelas i samma session. M öppnar kartan. J visar journalen. H öppnar sex sällskap. Sällskapen har två uppdrag var. Det går att vara obunden hela vägen. Samarbetet består av möten, gemensamma uppgifter och ett extra val för medlemmar. Någon följeslagare går ännu inte bredvid spelaren.
- Tolv sjöfartstraditioner och en svartseglad konvoj har egna modeller. Den svarta konvojen har en egen befälhavare, Inez. Flottorna ligger för ankar. Varje ledarskepp har två mindre instanser som eskort. Last, strid och sjöfartsrutter över planeten är inte simulerade. Prova `@båt` för en styrbar båt. Skattkammarön är en av ytterskärgårdens befintliga öar.
- De tretton nya sagoplatserna har undersökningspunkter och egna föremål eller byggnader. Bronslinjerna i fyra helgedomar följer riktningen längs storcirkeln till minnesvalvet på spelplaneten. Statyernas minnen berättas i text. Den lilla sjön är en byggd bassäng. Historiska personer i verkstaden förekommer i berättelsen.
- Sällskapen och journalen lever i den öppna Logiklabb-sessionen. Avbrott av en order ger inget anseende. Slutförda val ger avgränsade träningsexempel när träningsläget används. En separat prognos rangordnar möjliga uppdragsgivare på begäran i H. Koden verifierar vilka möten som ägt rum. Varken ett enskilt modellval eller ett godkänt replayprov visar att modellen blivit bättre på sociala beslut.

## Berättelsens gräns mot historien

**Kronans dubbla bokföring.** [Walesiska museets kapare](https://museum.wales/media/59330/Welsh-Pirates-English--.pdf#page=13) och [biografin över Henry Morgan](https://www.encyclopedia.com/people/history/british-and-irish-history-biographies/sir-henry-morgan) stöder dubbelrollen. Han var en walesisk kapare som blev viceguvernör på Jamaica. Hans verkliga våld och plundringar är inte förlagan till våra sjöräddare. [Tempelordens fall](https://www.history.com/articles/knights-templar-downfall-confessions-torture) är en historisk utgångspunkt. Flykten till öarna, frimurartecknen och sigillet är uppdiktade. Se [Royal Museums Greenwich om sjörövare](https://www.rmg.co.uk/whats-on/national-maritime-museum/pirates) och [piratflaggor](https://www.rmg.co.uk/sites/default/files/import/media/pdf/SFTS_Objects10_JollyRoger.pdf). [Hayreddin Barbarossa](https://www.imperialottoman.com/military/barbaros-hayreddin) inspirerar den osmanska anknytningen. Nattskär och Inez är egna skapelser.

**Svärden och spegeln.** [University of Rochester om Arthurs svärd](https://d.lib.rochester.edu/camelot/text/frequently-asked-questions.html) ger stöd för två skilda svärd i den version vi utgår från. [Royal College of Physicians](https://www.rcplondon.ac.uk/news-and-media/news-and-opinion/code-making-and-code-breaking-john-dee-and-the-art-of-cryptography/) och [Cambridge](https://www.cam.ac.uk/news/the-original-007) ger bakgrund till berättelsen om Dee. 007 används som fiktion. Dees och Kelleys verkstad med Bacon, Marlowe och de Vere är uppfunnen. Den verkliga [engelska bibelöversättningen från 1611](https://assets.cambridge.org/97805217/68276/excerpt/9780521768276_excerpt.pdf#page=7) gjordes av flera grupper. Kabbala har en egen judisk tradition, se [National Library of Israel om sefirot](https://www.nli.org.il/en/books/NNL_ALEPH997012090364205171/NLI). [BnF om Flamel och Pernelle](https://fantasy.bnf.fr/fr/grand/fan_336.php) ger bakgrund till den alkemiska sägnen.

**Det försvunna sundet.** Solon och Sais i [Platons Timaios](https://classics.mit.edu/Plato/timaeus.html) gav idén till en kedja av muntliga vittnen. De fem templen, de grå byggarna och samtidiga romerska och feniciska besök på Atlantis hör till spelet. [AERA:s utgrävningar i Giza](https://aeraweb.org/projects/lost-city/) visar verkliga mänskliga byggarsamhällen. [Tryckbladet från Nürnberg](https://www.e-manuscripta.ch/zuzneb/wick/content/titleinfo/2723858), [stenmaterial i Ries](https://www.geopark-ries.de/geologie-und-architektur/) och [astronomiska data](https://www.aanda.org/articles/aa/pdf/2014/03/aa22469-13.pdf#page=5) gav miljödetaljer. Agartha, resvägen och Nara är spelets egna.

**Skog och sägen.** [Woolpit](https://woolpitparishcouncil.gov.uk/information-2/a-short-history/) gav de gröna barnen. Vi lade till lyktskenet och vägen genom passet. Fälthandboken blandar bland annat [fäbodtro](https://www.isof.se/folkminnen/amnesomraden/vardagsliv-nu-och-da/i-fabodarnas-land/folktro-runt-faboden), [skotska sägner](https://blog.historicenvironment.scot/2018/10/supernatural-creatures-scottish-folklore/), [Mothman](https://www.wvencyclopedia.org/entries/1369), [lamassu](https://www.metmuseum.org/art/collection/search/322608) och [litterär skräck](https://www.bl.uk/stories/blogs/posts/spine-tingling-stories-in-the-blood-curdling-british-library). Stupväktare och Skifferfolket är egna tolkningar för spelets värld. Beteendeunderlag omfattar [rödräv](https://www.woodlandtrust.org.uk/trees-woods-and-wildlife/animals/mammals/fox), [lodjur](https://www.largecarnivores.fi/species/lynx/lynx-behaviour-and-reproduction.html), [fennek](https://animals.sandiegozoo.org/animals/fennec-fox) och [jaguar](https://www.wwf.org.uk/learn/fascinating-facts/jaguars).

## Teknikläsning och bildprov

Underlaget består av [artikelns publika återgivning](https://aigamehot.com/items/bh0em4nv1bat09wox483wv2xx/original) och [förlagans GAME.md](https://gist.github.com/theatlas-hub/3b0c9acff4ae13ce65025151faa184ae). [Originalposten](https://x.com/PJaccetturo/status/2133321658165539088) gav ingen läsbar direktvisning. GG:s version använder de egna scenmåtten, provgränserna, verktygen och modellens befintliga träningsflöde. Vi tog fasta på att prova en liten miljö, skilja ett skriptat förlopp från spelarens val och göra om samma läge med annan inmatning. Båtens längd och antalet stödprover från ett främmande exempel skulle ge fel skala här.

[Low Sun](https://github.com/lovisdotio/low-sun) ger en jämförelse för instanser. [Space Hoops](https://github.com/kevintngo/space-hoops/blob/main/PROMPTS.md) visar en arbetsgång med konkreta spelprov. [Shaderstudierna](https://github.com/gokayfem/glsl-studies) och [shaderverktygen](https://github.com/gokayfem/shader-skills) är användbara för att isolera ljusfel. [OpenShanshui](https://github.com/flowith-ai/OpenShanshui) gav en jämförelse för detalj på avstånd. [Epic om rörelseöverföring](https://dev.epicgames.com/documentation/unreal-engine/retargeting-bipeds-with-ik-rig-in-unreal-engine?lang=en-US) förutsätter andra verktyg. Här används våra egna kontaktpunkter för händer, sadel och stöd.

[Chlorophylls miljötest](https://www.youtube.com/watch?v=VC_NUxbeA0E) avkodades genom hela speltiden 7 min 18 s i 360p. Stickprovet omfattade 110 bildrutor med ungefär fyra sekunders mellanrum. Klungor av högt gräs, öppningar, trädkronor i skilda höjder och flodkanter var användbara. [Motorns ljusarbete](https://www.youtube.com/watch?v=uR5EvBWxN14) är en separat teknisk referens. GG har inte fått en kopia av den motorns voxelbelysning. Nio sidor av [ett offentligt medieindex](https://www.teapaw.org/ToniMacaroniy/media) kontrollerades. Alla videoklipp kunde inte granskas. [Ökenpasset i fordonsvideon](https://www.youtube.com/watch?v=Ju9wvY_dIW4&t=88s) bedömdes via tillgängliga förhandsbilder med ungefär fem sekunders mellanrum, utan ljud eller löpande rörelse.

### Länkgranskning

De 150 unika externa målen i förlagan kontrollerades. För 39 mål gick det att läsa sidinnehåll eller utdrag. 105 X-länkar saknade läsbart innehåll och ytterligare sex mål gav otillräckligt underlag. Läsbart betyder här att en text gick att kontrollera. Det innebär varken att ett länkprojekt byggts eller att resultatet är bekräftat i GG.

| Område | Mål | Åtkomst |
|---|---|---|
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2131710174582960467) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2132653719141646577) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2132671626823266595) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2132861702232567848) | Ej läsbar |
| Arbetsprov | [@basakzsy · inlägg](https://x.com/basakzsy/status/2132809882143522865) | Ej läsbar |
| Arbetsprov | [@basakzsy · inlägg](https://x.com/basakzsy/status/2132285742458028227) | Ej läsbar |
| Arbetsprov | [@basakzsy · inlägg](https://x.com/basakzsy/status/2132809887012819433) | Ej läsbar |
| Arbetsprov | [@basakzsy · inlägg](https://x.com/basakzsy/status/2132809891873972561) | Ej läsbar |
| Arbetsprov | [@basakzsy · inlägg](https://x.com/basakzsy/status/2132809894034022704) | Ej läsbar |
| Arbetsprov | [@kevin_t_ngo · inlägg](https://x.com/kevin_t_ngo/status/2132492085748265166) | Ej läsbar |
| Arbetsprov | [@kevin_t_ngo · inlägg](https://x.com/kevin_t_ngo/status/2132139799821820360) | Ej läsbar |
| Arbetsprov | [@burkaygur · inlägg](https://x.com/burkaygur/status/2132144801189642694) | Ej läsbar |
| Arbetsprov | [@kevin_t_ngo · inlägg](https://x.com/kevin_t_ngo/status/2132180717857833377) | Ej läsbar |
| Arbetsprov | [@kevin_t_ngo · inlägg](https://x.com/kevin_t_ngo/status/2132349886591013282) | Ej läsbar |
| Arbetsprov | [@kevin_t_ngo · inlägg](https://x.com/kevin_t_ngo/status/2132951457519513884) | Ej läsbar |
| Arbetsprov | [kevintngo.github.io](https://kevintngo.github.io/space-hoops/) | Otillräcklig |
| Arbetsprov | [kevintngo/space-hoops · PROMPTS.md](https://github.com/kevintngo/space-hoops/blob/main/PROMPTS.md) | Utdrag |
| Arbetsprov | [kevintngo/space-hoops](https://github.com/kevintngo/space-hoops) | Utdrag |
| Arbetsprov | [@OdinLovis · inlägg](https://x.com/OdinLovis/status/2115526967802110284) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2117776297913106657) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2117776295534997818) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2117776300236820925) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2117776303378288897) | Ej läsbar |
| Arbetsprov | [@OdinLovis · inlägg](https://x.com/OdinLovis/status/2132738320530919862) | Ej läsbar |
| Arbetsprov | [low-sun-five.vercel.app](https://low-sun-five.vercel.app/) | Otillräcklig |
| Arbetsprov | [lovisdotio/low-sun](https://github.com/lovisdotio/low-sun) | Utdrag |
| Arbetsprov | [@gokayfem · inlägg](https://x.com/gokayfem/status/2132155118778757339) | Ej läsbar |
| Arbetsprov | [gokayfem/glsl-studies](https://github.com/gokayfem/glsl-studies) | Utdrag |
| Arbetsprov | [gokayfem/shader-skills](https://github.com/gokayfem/shader-skills) | Utdrag |
| Arbetsprov | [@gokayfem · inlägg](https://x.com/gokayfem/status/2132273580880633868) | Ej läsbar |
| Arbetsprov | [gokayfem/first-song](https://github.com/gokayfem/first-song) | Utdrag |
| Arbetsprov | [@gokayfem · inlägg](https://x.com/gokayfem/status/2132417399152668779) | Ej läsbar |
| Arbetsprov | [gokayfem/winter-mail](https://github.com/gokayfem/winter-mail) | Utdrag |
| Arbetsprov | [@gokayfem · inlägg](https://x.com/gokayfem/status/2132966519747600593) | Ej läsbar |
| Arbetsprov | [gokayfem/hanamori](https://github.com/gokayfem/hanamori) | Utdrag |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2127443467651747840) | Ej läsbar |
| Arbetsprov | [@xikhar · inlägg](https://x.com/xikhar/status/2127886539103609325) | Ej läsbar |
| Arbetsprov | [xikhar.github.io](https://xikhar.github.io/emberwick-demo/) | Otillräcklig |
| Arbetsprov | [@apekshik · inlägg](https://x.com/apekshik/status/2118847014071120179) | Ej läsbar |
| Arbetsprov | [@apekshik · inlägg](https://x.com/apekshik/status/2119517930300076261) | Ej läsbar |
| Arbetsprov | [@mattworkman · inlägg](https://x.com/mattworkman/status/2114825275167175105) | Ej läsbar |
| Arbetsprov | [@fal · inlägg](https://x.com/fal/status/2132937115855958126) | Ej läsbar |
| Skala | [@timtsuiai · inlägg](https://x.com/timtsuiai/status/2132023993347797093) | Ej läsbar |
| Skala | [@mulight · inlägg](https://x.com/mulight/status/2131963506815537478) | Ej läsbar |
| Skala | [@Mulight · inlägg](https://x.com/Mulight/status/2131963510628507881) | Ej läsbar |
| Skala | [@teddyaisi · inlägg](https://x.com/teddyaisi/status/2132481408660623437) | Ej läsbar |
| Skala | [@unjeon_auto · inlägg](https://x.com/unjeon_auto/status/2132748828268986778) | Ej läsbar |
| Skala | [arjun988/blender-skills](https://github.com/arjun988/blender-skills) | Utdrag |
| Skala | [@luta_ai · inlägg](https://x.com/luta_ai/status/2132685704690106696) | Ej läsbar |
| Skala | [@KIRI_Engine_App · inlägg](https://x.com/KIRI_Engine_App/status/2132748675768320300) | Ej läsbar |
| Skala | [@KIRI_Engine_App · inlägg](https://x.com/KIRI_Engine_App/status/2132748696932544760) | Ej läsbar |
| Skala | [@KIRI_Engine_App · inlägg](https://x.com/KIRI_Engine_App/status/2132748694021911022) | Ej läsbar |
| Skala | [@jimosax · inlägg](https://x.com/jimosax/status/2132180309798183023) | Ej läsbar |
| Skala | [@xavier_mitjana · inlägg](https://x.com/xavier_mitjana/status/2132230092688412843) | Ej läsbar |
| Skala | [@xavier_mitjana · inlägg](https://x.com/xavier_mitjana/status/2132230098275242238) | Ej läsbar |
| Skala | [@xavier_mitjana · inlägg](https://x.com/xavier_mitjana/status/2132230111097172341) | Ej läsbar |
| Skala | [@xavier_mitjana · inlägg](https://x.com/xavier_mitjana/status/2132230121734168653) | Ej läsbar |
| Skala | [@xavier_mitjana · inlägg](https://x.com/xavier_mitjana/status/2132230125059969051) | Ej läsbar |
| Skala | [youtube.com](https://www.youtube.com/watch?v=XykdAg2-mUg) | Otillräcklig |
| Skala | [@sharifshameem · inlägg](https://x.com/sharifshameem/status/2131472455046930477) | Ej läsbar |
| Skala | [@second_bassoon · inlägg](https://x.com/second_bassoon/status/2132548414831317378) | Ej läsbar |
| Skala | [@startvoyager · inlägg](https://x.com/startvoyager/status/2132567242445668859) | Ej läsbar |
| Skala | [@startvoyager · inlägg](https://x.com/startvoyager/status/2132550155488612355) | Ej läsbar |
| Rörelse | [@dimillian · inlägg](https://x.com/dimillian/status/2132153148768985162) | Ej läsbar |
| Rörelse | [@Dimillian · inlägg](https://x.com/Dimillian/status/2132153159678111885) | Ej läsbar |
| Rörelse | [@tokengremlin · inlägg](https://x.com/tokengremlin/status/2132062028676112460) | Ej läsbar |
| Rörelse | [@gal1an0 · inlägg](https://x.com/gal1an0/status/2132191656073974269) | Ej läsbar |
| Rörelse | [@zhusenze_xyz · inlägg](https://x.com/zhusenze_xyz/status/2131994825532858802) | Ej läsbar |
| Rörelse | [@goan999999 · inlägg](https://x.com/goan999999/status/2132098898168811601) | Ej läsbar |
| Rörelse | [@max7dev · inlägg](https://x.com/max7dev/status/2132184145828732989) | Ej läsbar |
| Rörelse | [@max7dev · inlägg](https://x.com/max7dev/status/2132184340905828509) | Ej läsbar |
| Rörelse | [@Gal1an0 · inlägg](https://x.com/Gal1an0/status/2132934517371650312) | Ej läsbar |
| Rörelse | [@tokengremlin · inlägg](https://x.com/tokengremlin/status/2132350678731215344) | Ej läsbar |
| Rörelse | [@TokenGremlin · inlägg](https://x.com/TokenGremlin/status/2132350951847530984) | Ej läsbar |
| Rörelse | [@TokenGremlin · inlägg](https://x.com/TokenGremlin/status/2132353603671130179) | Ej läsbar |
| Rörelse | [@stefan_3d_ai · inlägg](https://x.com/stefan_3d_ai/status/2132044261692698654) | Ej läsbar |
| Rörelse | [@xingbugengming · inlägg](https://x.com/xingbugengming/status/2132675707956605370) | Ej läsbar |
| Rörelse | [@Mnilax · inlägg](https://x.com/Mnilax/status/2132984237414338969) | Ej läsbar |
| Rörelse | [@Mnilax · inlägg](https://x.com/Mnilax/status/2132909569105899713) | Ej läsbar |
| Rörelse | [aegis.mnimiy.com](https://aegis.mnimiy.com/) | Otillräcklig |
| Rörelse | [@kodavid · inlägg](https://x.com/kodavid/status/2132113323470512330) | Ej läsbar |
| Rörelse | [@i · inlägg](https://x.com/i/article/2131736500492455936) | Ej läsbar |
| Rörelse | [@meta_alchemist · inlägg](https://x.com/meta_alchemist/status/2132535747236561365) | Ej läsbar |
| Arbetsgång | [@0xRicker · inlägg](https://x.com/0xRicker/status/2131775609281949913) | Ej läsbar |
| Arbetsgång | [@nana_ai_diary · inlägg](https://x.com/nana_ai_diary/status/2132830535768560055) | Ej läsbar |
| Arbetsgång | [@0xCodez · inlägg](https://x.com/0xCodez/status/2131667061084446925) | Ej läsbar |
| Arbetsgång | [@i · inlägg](https://x.com/i/article/2131645813109460992) | Ej läsbar |
| Arbetsgång | [@nana_ai_diary · inlägg](https://x.com/nana_ai_diary/status/2131940146027303335) | Ej läsbar |
| Arbetsgång | [@ziwenxu_ · inlägg](https://x.com/ziwenxu_/status/2132028116604178724) | Ej läsbar |
| Arbetsgång | [@gabriel1 · inlägg](https://x.com/gabriel1/status/2130749150522114306) | Ej läsbar |
| Arbetsgång | [@i · inlägg](https://x.com/i/article/2130486839446556672) | Ej läsbar |
| Arbetsgång | [@zodchiii · inlägg](https://x.com/zodchiii/status/2132111926129807414) | Ej läsbar |
| Arbetsgång | [@zodchiii · inlägg](https://x.com/zodchiii/status/2131720490419146785) | Ej läsbar |
| Arbetsgång | [@mojunel · inlägg](https://x.com/mojunel/status/2132185769578291561) | Ej läsbar |
| Arbetsgång | [@mojunel · inlägg](https://x.com/mojunel/status/2131827309904601352) | Ej läsbar |
| Arbetsgång | [@everestchris6 · inlägg](https://x.com/everestchris6/status/2132171177208709458) | Ej läsbar |
| Arbetsgång | [@m4lkxx · inlägg](https://x.com/m4lkxx/status/2132148668354441530) | Ej läsbar |
| Arbetsgång | [@mulight · inlägg](https://x.com/mulight/status/2132310584163262534) | Ej läsbar |
| Arbetsgång | [EL4CTEO/rust-blender-mcp](https://github.com/EL4CTEO/rust-blender-mcp) | Utdrag |
| Arbetsgång | [EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills) | Utdrag |
| Arbetsgång | [shefq/blendrelay-mcp](https://github.com/shefq/blendrelay-mcp) | Utdrag |
| Arbetsgång | [@rewind02 · inlägg](https://x.com/rewind02/status/2107063404691132663) | Ej läsbar |
| Arbetsgång | [agientry.com](https://agientry.com/en/articles/claude-unreal-engine-game-course) | Utdrag |
| Arbetsgång | [@shikamarutsai · inlägg](https://x.com/shikamarutsai/status/2132848305340100988) | Ej läsbar |
| Arbetsgång | [steipete/agent-scripts · AGENTS.MD](https://github.com/steipete/agent-scripts/blob/main/AGENTS.MD) | Utdrag |
| Arbetsgång | [steipete/agent-scripts · SKILL.md](https://github.com/steipete/agent-scripts/blob/main/skills/codex-first/SKILL.md) | Utdrag |
| Arbetsgång | [openclaw/agent-skills · SKILL.md](https://github.com/openclaw/agent-skills/blob/main/skills/autoreview/SKILL.md) | Utdrag |
| Demonstration | [@zhouluobo · inlägg](https://x.com/zhouluobo/status/2132797819434250405) | Ej läsbar |
| Demonstration | [flowith-ai/awesome-gpt-6.3-astra](https://github.com/flowith-ai/awesome-gpt-6.3-astra) | Utdrag |
| Demonstration | [@OpenAI · inlägg](https://x.com/OpenAI/status/2131466959531442389) | Ej läsbar |
| Demonstration | [@mattshumer_ · inlägg](https://x.com/mattshumer_/status/2131474253505573013) | Ej läsbar |
| Demonstration | [@sharifshameem · inlägg](https://x.com/sharifshameem/status/2131470229683548483) | Ej läsbar |
| Demonstration | [@Dimillian · inlägg](https://x.com/Dimillian/status/2131468152685121921) | Ej läsbar |
| Demonstration | [@Dimillian · inlägg](https://x.com/Dimillian/status/2131468155990233595) | Ej läsbar |
| Demonstration | [@TokenGremlin · inlägg](https://x.com/TokenGremlin/status/2131539183445446770) | Ej läsbar |
| Demonstration | [@skirano · inlägg](https://x.com/skirano/status/2131468244158726622) | Ej läsbar |
| Demonstration | [@kimmonismus · inlägg](https://x.com/kimmonismus/status/2131522912675156443) | Ej läsbar |
| Demonstration | [@kodavid · inlägg](https://x.com/kodavid/status/2131500124484653397) | Ej läsbar |
| Demonstration | [@kodavid · inlägg](https://x.com/kodavid/status/2131529890893607402) | Ej läsbar |
| Demonstration | [@notjazii · inlägg](https://x.com/notjazii/status/2131508389771460956) | Ej läsbar |
| Demonstration | [@RezAIT00 · inlägg](https://x.com/RezAIT00/status/2131490871396663501) | Ej läsbar |
| Demonstration | [@dkundel · inlägg](https://x.com/dkundel/status/2131537806073684464) | Ej läsbar |
| Demonstration | [@higgsfield_ai · inlägg](https://x.com/higgsfield_ai/status/2131507598625255747) | Ej läsbar |
| Demonstration | [@DerekNee · inlägg](https://x.com/DerekNee/status/2131346725185175783) | Ej läsbar |
| Demonstration | [flowith-ai.github.io](https://flowith-ai.github.io/OpenShanshui/examples/web/) | Utdrag |
| Demonstration | [flowith-ai/OpenShanshui](https://github.com/flowith-ai/OpenShanshui) | Utdrag |
| Demonstration | [@nayuengin · inlägg](https://x.com/nayuengin/status/2131481616233193778) | Ej läsbar |
| Teknik | [@pter · inlägg](https://x.com/pter/status/2131511624758669562) | Ej läsbar |
| Teknik | [@petergostev · inlägg](https://x.com/petergostev/status/2131482853779349679) | Ej läsbar |
| Teknik | [cpp-3d-styles.petergostev.chatgpt.site](https://cpp-3d-styles.petergostev.chatgpt.site/) | Otillräcklig |
| Teknik | [petergpt/cpp-3d-styles](https://github.com/petergpt/cpp-3d-styles) | Utdrag |
| Teknik | [documentation/serverless](https://fal.ai/docs/documentation/serverless) | Utdrag |
| Teknik | [documentation/setting-up/mcp](https://fal.ai/docs/documentation/setting-up/mcp) | Utdrag |
| Teknik | [documentation/setting-up/mcp/codex-cli](https://fal.ai/docs/documentation/setting-up/mcp/codex-cli) | Utdrag |
| Teknik | [model-apis/model-endpoints/queue](https://fal.ai/docs/model-apis/model-endpoints/queue) | Utdrag |
| Teknik | [](https://fal.ai/gpt-6-astra) | Utdrag |
| Teknik | [bytedance/seedream/v5.5/edit](https://fal.ai/models/bytedance/seedream/v5.5/edit) | Utdrag |
| Teknik | [tripo3d/h3.5/image-to-3d](https://fal.ai/models/tripo3d/h3.5/image-to-3d) | Utdrag |
| Teknik | [elevenlabs/sound-effects/v3](https://fal.ai/models/elevenlabs/sound-effects/v3) | Utdrag |
| Teknik | [tripo3d/h3.5/multiview-to-3d/api](https://fal.ai/models/tripo3d/h3.5/multiview-to-3d/api) | Utdrag |
| Teknik | [bytedance/seedance-2.5/image-to-video/api](https://fal.ai/models/bytedance/seedance-2.5/image-to-video/api) | Utdrag |
| Teknik | [lightricks/ltx-2.5/layout-to-render](https://fal.ai/models/lightricks/ltx-2.5/layout-to-render) | Utdrag |
| Teknik | [bytedance/seedance-2.5/reference-to-video/api](https://fal.ai/models/bytedance/seedance-2.5/reference-to-video/api) | Utdrag |
| Teknik | [bytedance/seedream/v5.5/edit/api](https://fal.ai/models/bytedance/seedream/v5.5/edit/api) | Utdrag |
| Teknik | [tripo3d/h3.5/image-to-3d/api](https://fal.ai/models/tripo3d/h3.5/image-to-3d/api) | Utdrag |
| Teknik | [elevenlabs/sound-effects/v3/api](https://fal.ai/models/elevenlabs/sound-effects/v3/api) | Utdrag |
| Teknik | [google/nano-banana-3/edit/api](https://fal.ai/models/google/nano-banana-3/edit/api) | Utdrag |
| Teknik | [meshy/v7.5/image-to-3d](https://fal.ai/models/meshy/v7.5/image-to-3d) | Utdrag |
| Teknik | [fal-ai/patina/material/extract](https://fal.ai/models/fal-ai/patina/material/extract) | Utdrag |
| Teknik | [dev.epicgames.com](https://dev.epicgames.com/documentation/unreal-engine/retargeting-bipeds-with-ik-rig-in-unreal-engine?lang=en-US) | Utdrag |

## Avgränsad verifiering

På Windows i projektroten, med installerat Python, Node och lokal grafik. Kör serierna i följd för att undvika konkurrens om GPU.

```powershell
$py='.\.venv-windows\Scripts\python.exe'
$env:GG_TEST_AQUARIUS_HD='1'; $env:GG_TEST_AQUARIUS='1'; & $py -B -X utf8 -m unittest tests.test_game_engine_cloud_ui.RelationCloudUiTests.test_aquarius_hd_projection
$env:GG_TEST_AQUARIUS_FLIGHT='1'; $env:GG_TEST_AQUARIUS='1'; $env:GG_TEST_AQUARIUS_HD='1'; & $py -B -X utf8 -m unittest tests.test_game_engine_cloud_causal_language tests.test_game_engine_diffuse_gpu -k planet -k island -k colour_transfer
```

- **31 riktade motor- och grafikprov** gick igenom på 88,27 s. Serien prövar bland annat nätens talvärden, samtliga nya resmål och E-träffar, bronslinjernas riktning, alla tolv uppdragen, den frivilliga anslutningen, dubbla belöningar, medlemsutträde, rangordning med initialiserade testvikter och antagningen av ett slutfört uppdrag i övningsformatet. Den kontrollerar även 120 unika fältboksposter med giltiga kartmål. Första nya logikprovet fick två namnkonflikter i testets gemensamma JS-modul. De är rättade.
- **HD-provet med QML och WebEngine** gick igenom på 142,12 s. Fönstret var 1280 × 720. Provet omfattade bland annat tangentbord, H, medlemskap i Kronans lotsar, uppdrag, E vid Morgan, målbyte till England, E vid Janus, vargens båda vägar, tid, torget, bildöverföring, paus och återgång. Knappar för medlemskap och uppdrag skickades genom QML-signalen. Ett separat lokalt musprov med simulerad uppdragsstatus kontrollerade knappen för samarbete, sidval, resor, kläder, redskap och kartnål. Fulla uppdragskedjor prövades i logiktestet. Två rörelsekategorier registrerades i HD-provet. Effekten av längre tids social träning är okänd.
- **Avvikelser under arbetet.** Tidiga HD-försök såg en timeout, saknad bild vid kall öppning och utebliven uppdatering efter stängning. Testet låter Qt bearbeta händelser och väntar på visningsstatus. Ett senare försök fick inget JavaScript-svar vid sidbyte. Läsningen sker nu efter sidladdning med gemensam gräns på 22 s för första bilden. Grafikkompilatorn varnade bland annat om möjliga oinitierade variabler, derivator i en slinga och en överflödig NaN-kontroll. Bilderna gick att visa på provmaskinen. Andra drivrutiner är oprövade.
- **Flygprov i 720p.** Tolv uppvärmda intervall i rymden vid flygning från strand, sol och Orion låg mellan 0,609 och 2,395 ms i GPU-median med högsta uppmätta p95 på 4,037 ms. Passagen ut gav 1,912 ms i median och 4,078 ms p95. Uppmätt visning var 59–60 bilder/s. GPU-tiden täcker inte hela inmatnings- och visningstiden.
- **Lokal lagring.** Referensbladen och granskningsbilderna ligger i mappen GG Logiklabb 169 på skrivbordet. Där finns 100 lokala bilder i undermappen 169, äldre jämförelser i 168 och separata blad. Sammanlagt 91 372 893 byte. Bilderna är från flera steg under arbetet och visar både spel och koncept. Exempel är `kvast.jpg`, `hud-h.png`, `nattskär.jpg`, `skatt-öppen.jpg` och `isis.jpg`. Kistans öppna tillstånd matades direkt från en genomförd logiksekvens vid bildprovet. HD-provet rapporterade 91 319 byte återvunna i sin yttre tillfälliga katalog. Övriga tillfälliga provmappar städades utan separat byteuppskattning.

| HD-scen | Första bild | Bilder/s efter start | Median GPU | Högsta rapporterade p95 |
|---|---:|---:|---:|---:|
| Landskap | 2,30 s | 60,00 | 4,23 ms | 7,44 ms |
| Strand | 13,69 s | 39,99 | 17,37 ms | 21,85 ms |
| Eld | 0,51 s | 59,93 | 0,75 ms | 2,33 ms |

Målet på 5 ms överallt är inte uppnått. Stranden och kall shaderstart är tydliga kvarvarande kostnader. Proverna omfattar ett urval av scener och ersätter inte en genomgång av hela planeten.
