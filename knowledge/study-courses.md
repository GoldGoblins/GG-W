# Studieguider och lokala kurser

Öppna ett eget original i KNOWLEDGE och välj **Studieguide och kurs**. Lägg till
markerad originaltext eller hela den korta sidan som källpassage. Upp till16
passager kan väljas, med exakt sida och sparad källrevision. OCR behöver först
granskas genom läsarens separata OCR-flöde; studieguiden hämtar inte påhittad text.
Markeringens start och slut följer samma Unicode-positioner som läsaren. Ett
äldre citat utan position används bara om det förekommer en enda gång på sidan.
Ett långt citat på upp till4 000 tecken behålls helt; vid källretur markeras
högst de första2 000 och läsaren visar uttryckligen att markeringen är början.

Ange titel, målgrupp, nivå, ämnesdel och egna instruktioner. Tre lokala mallar
finns: **Översikt** arrangerar bevarade passager; **Frågor och belägg** lägger till
öppna frågor kring ämnesdelen; **Steg för steg** ger numrerade kontrollpunkter
mot originalet. Detta är ett extraktivt mallutkast. Ingen modell skriver nya
faktapåståenden och parametrarna påstås inte ge automatiskt kvalitetssäkrad
pedagogisk anpassning.

Redigera guiden som Markdown, inklusive kodblock och tabeller. Varje moment
har källkopplingar och kan vara guide, förklaring, quiz, övning eller lärkort. Lägg till
moment och ange tidigare moments radnummer som förkrav. Ett quiz har två till
sex egna svarsalternativ, ett sparat facit och en källbunden förklaring. Facit
är författat underlag, inte en automatisk faktakontroll.
Lärkort har framsida, baksida och valfri ledtråd med samma källkoppling. Vänd
kortet och välj **Kom ihåg** eller **Öva igen** för egen aktivitetsregistrering.
Detta är enkla kort; ingen SM-2-repetitionsplan eller automatisk kunskapsmätning
ingår i denna guidefunktion.

**Spara granskad revision** behåller tidigare versioner. Två guider med samma
titel förblir olika arbeten. Ett oförändrat sparande ger ingen extra revision;
en återställd äldre text får en ny revision. Äldre källor byts aldrig tyst mot
aktuella: öppnad källpassage använder den bevarade sidan och revisionen. Ändrad
eller saknad källversion visas i statusen. **Visa Markdown-export** öppnar den
sparade guidens text för kopiering; terminalens motsvarande kommando lämnar
samma text som JSON-data.
Versionsväljaren öppnar en äldre sparad kurs med deltagarens aktivitet för
just den revisionen. Vid deltagarbyte visar det synliga valet samma deltagare
som aktiviteten gäller. Osparad innehållsredigering behöver sparas före bytet.

Deltagare och aktivitet lagras separat från kursens innehåll. Välj deltagare
innan ett genomfört moment eller svar sparas. Ett fel svar bevaras med
återkoppling; ett rätt svar jämförs med just den sparade revisionens facit.
Att markera en läst guide eller genomförd övning är en egen aktivitetsuppgift,
inte bevisad förståelse. Kursen återöppnar deltagarens senast sparade moment
och anteckning. En ny kursrevision ärver inte tidigare genomförandestatus,
medan den äldre revisionens aktivitet finns kvar. Innehåll och lokal
återöppning fungerar utan nät.

Biblioteket rymmer128 guider/kurser och512 innehållsrevisioner tillsammans,
med32 moment per revision,128 deltagare och8 192 aktivitetsrader. Gränser ger
ett tydligt fel och raderar inget automatiskt. Källcitat är högst4 000 tecken
och en innehållsrevision högst256KiB. Kursmaterialets Markdown visas som
text; inbäddade länkar eller bilder körs inte som webbinnehåll.

Samma kedja nås genom `gg-knowledge --root BANK study request.json`. Begäran
innehåller `op` och `payload`. Operationerna är `study-draft`, `study-save`,
`study-library`, `study-open`, `study-learner`, `study-progress`, `study-source`
och `study-markdown`. De använder samma lokala originalbank och versions-
kontroller som GUI. Egna instruktioner och källmaterial ger ingen ny verktygs-
eller effektbehörighet. Kolibri är det ursprungliga inspirationsspåret för
separerad deltagarprogression; detta installerar eller integrerar inte Kolibri.
