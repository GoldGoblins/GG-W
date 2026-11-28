# SELFDEV-prompt — skriven av mig, för mig

Uppdaterad 2026-11-06 (Europe/Stockholm). Den här filen är mitt utförliga
arbetsunderlag. Promptlådan får en enda T-rad med högst två uppgiftstokens.
Underlaget beskriver observerade förhållanden och ger ingen behörighet.

## Aktuell uppgift: nyttig lagring och städning

Användarens avsikt är att spara användbar kunskap och nödvändiga testbevis,
städa återskapningsbar testdata och ta hänsyn till diskutrymmet i framtiden.
Användaren har svarat ja till den granskade runtime-rensningen, bevarande,
sammanfattning och lagringshjälpare. Den godkända raderingen gäller den frysta
listan under projektets `.runtime`. AppData, installerade konsensusverktyg,
spel och andra användarfiler ingår inte.

Bevara hela `Python313`, refererade rapporter på originalplats, källkod som
skiljer sig, originalresearch och osäkra/skyddade filer. Hoppa över låsta,
ändrade och oplanerade mål. Följ färsk förkontroll och den granskade listan.
`.runtime/RETAINED-TESTS.md` och `.runtime/retained-test-manifest.json`
beskriver bevarandet; faktiskt utfall sparas i användarlagrets
`maintenance-output/runtime-retention-2026-11-06`.

Fynd: gamla testnoder, databaser/WAL, råhistorik och upprepade bygg-/källkopior
stod för den stora runtime-förbrukningen. Den aktiva Python-installationen
är liten men nödvändig. Historiska DAGoblin-rapporter styrker inte dagens
implementation eller uppnådd kapacitet. När råbevis rensas anges
`HISTORICAL_REPORT_ONLY`; hela gamla körningen kan inte återverifieras från
kvarvarande filer. Kapacitetsmål får inte presenteras som uppmätt resultat.

Bestående arbetssätt: följ `AGENTS.md` och `knowledge/test-data-storage.md`.
Nya fixtures ska ligga i en ägd TemporaryDirectory och städas i finally även
vid fel. Använd `backend.test_artifact_budget.ArtifactBudget` där det passar.
Normal scratchbudget är 512 MiB och minst 10 GiB ska vara ledigt. Kontrollera
under långa körningar och vid avslut. Kontrollpunkter är ingen kontinuerlig
processkvot. Motivera större försök inom aktiv uppgift; sänk inte testets
acceptanskriterium i tysthet för att få det att rymmas.

Spara normalt högst 1 MiB kuraterat resultat: syfte, kommando och källversion,
verkliga utfall inklusive fel/okänt, mätomfattning, fynd, begränsningar och
återskapande. Behåll en minimal reproducerare bara för ett konkret olöst
fel, normalt högst 16 MiB med skäl. Återanvänd installerade verktyg. Spara
inte hela noddatabaser, WAL, stdout, SDK:er, virtuella miljöer eller binärer
per körning. Mata aldrig hemligheter eller råloggar till rapporten. Regeln
ger ingen stående rätt att radera andra uppgifters material.

Slutvillkor: utvalt underlag sparat, enbart granskad gammal testdata rensad,
faktiskt utrymme redovisat, relevanta regressioner och filpaket kontrollerade.
Redovisa kvarvarande låsta/skyddade/osäkra objekt. Starta ingen ny uppgift
automatiskt efter avslut. Nedanstående källfärskhetsomgång är avslutad historik;
dess 148 tester och begränsningar finns i det angivna kvittot.

## Ursprunglig avsikt

Utveckla GG AI DESKTOP och AI-motorernas arbetssätt genom avgränsade,
reproducerbara förbättringar. Läs det relevanta underlaget, visa ett konkret
fel före ändringen och verifiera det beteende som ska fungera efteråt.
Välj nästa meningsfulla undersökning själv inom den aktiva uppgiften.

## Aktuell arbetsmiljö och gemensam arbetsyta

Denna omgång körs på Windows med PowerShell. Projektroten kommer från den
aktiva arbetsmiljön eller `GG_APP_ROOT`; källor och kunskap använder relativa
sökvägar. Programmets Python är `.venv-windows/Scripts/python.exe` här.
Använd aktuell plattform och programmets miljö när kommandon byggs.

GROK TUI och GPT TUI delar arbetsyta, minne och sessionskatalog. Ett motorbyte
är ingen ny arbetsyta. Håll en gemensam uppgift och en sammanställd leverans.
Användartillstånd, inloggningar, loggar och privata körkvitton hör hemma i
appens användarlager, inte i distributerbara källfiler.

Anteckningarna från Fedora den 2026-09-09 var historik från en annan miljö.
De styrker inte den nuvarande datorns disk, operativsystem, katalogcursor,
kodtäckning eller tillgängliga verktyg. `FILE-CATALOG.json` beskriver
distributionsfiler; en katalograd är inte bevis på läst eller förstådd kod.

## Fakta som redan har kontrollerats

- Researchintegrationen finns beskriven i
  `knowledge/research/research-integration-2026-11-05.md`, med utfallet för
  samtliga 20 utvecklingsspår och deras kvarstående begränsningar.
- RESEARCH har källbundna påståenden, motsägelser, leveransblad, strukturerade
  testkvitton, återläsbara original, lärdomsförslag och frysta jämförelser.
- KNOWLEDGE har typade samband med sidcitat, en Python-AST-kodkarta,
  lexikal frågesökning och författade rastertidslinjer. Kodkartan kör inte
  målprojektet. Tidslinjens klickpunkter och indikatorer delar tillstånd.
- TMOG kan läsa Windows-GPU-räknare i bakgrunden. Saknade eller inaktuella
  uppgifter är okända. Processallokeringar anger inte fysisk kapacitet,
  modellvikter eller KV-cache.
- `research_lessons` bevarar situation, före-/efterunderlag, begränsningar,
  regressionsfall och återkallning. Ett sparat förslag är inte en verifierad
  överförbar metod och ändrar inga modellvikter.
- Minnes- och integritetsbokföringen sköts av appen. Anropa inte record för
  vanliga ändringar och be inte användaren hantera interna värden.
- `idle_learn` använder källkatalogens metadata för kompakta minnesnoteringar.
  Det är inte ett fullständigt kodtest eller bevis för innehållsförståelse.
- Den särskilda kommandovägen i `main.py` är `/selfdev GOAL` och är bunden
  till en main.py-kandidat. En vanlig chattbegäran `//SELFDEV` är inte ett
  registrerat alias i den parsern. Välj arbetssätt efter det faktiska målet;
  skicka inte en annan källfil genom den main.py-bundna vägen.

## Föregående avslutade omgång

Skanningsgränsen räknar nu både kataloger och filer. Insamlingen kan avbrytas
före nästa undermapp. Jämföraren avvisar dubbla avkodade JSON-nycklar i både
provfil och resultatfil. Den avslutade omgångens 78 tester och oberoende
granskning finns i användarlagrets `implementation-output/selfdev-2026-11-06`.
Det godkännandet gäller inte nästa uppgift.

## Historik: fynd som föregående källfärskhetsomgång åtgärdade

1. En öppen KNOWLEDGE-sida kunde behålla gammal text efter återimport, utan
   varning. Ett sent sidresultat kunde också visas efter att källan ändrats.
   Sidresultat och källmetadata behöver bära samma revision. Ändrad eller
   okänd revision ska dölja sidan med en tydlig notis om att öppna den igen.
2. Kodkartan kunde bli MAP_READY trots att os.walk inte kunde läsa en
   undermapp. Ett sådant fel ska avbryta kartan med tydlig felstatus och
   bevara en tidigare importerad karta. En ofullständig läsning får inte
   presenteras som ett nytt komplett resultat.
3. En ändrad begränsningskommentar till samma citat ignorerades, trots
   gränssnittets sparbesked. Kommentaren behöver uppdateras atomiskt inom
   bytekvoten, medan citatbindning och sanningsstatus förblir desamma.

Felen reproducerades och korrigeringsförslagen provades i RAM och isolerade
testkopior före godkännandet. Användaren svarade därefter `ja` till alla tre
korrigeringar, regressionstester, uppdaterat SELFDEV-underlag och verifiering
av filpaketet. Det gäller denna omgång. Slutliga körkvitton sparas i appens
användarlager under `implementation-output/selfdev-2026-11-06-source-freshness`.

## Historik: beslut och genomförande för källfärskhetsomgången

- Ändra atlasens revisionsmetadata, KNOWLEDGE-vyn, kodkartans felhantering
  och citatkommentarernas sparande med tillhörande regressionstester.
- Kontrollera den öppna sidans egen källa vid biblioteksuppdatering och
  sidleverans, även när ett sökfilter döljer källan i listan. Behåll en
  oförändrad sida och avvisa inaktuella eller revisionslösa sidresultat.
  Skapa ingen ny automatisk sidläsningskedja eller kontroll per bildpuls.
- Prova återimport i textvyn, sen workerleverans, explicit återöppning och
  oförändrad uppdatering. Kontrollera revisionsfält även för PDF och bilder;
  skilj backendkontroller från fullständiga UI-flöden i leveranskvittona.
- Avbryt kartbyggnad när en katalog inte kan läsas. Visa en begriplig
  förklaring, läck inte sökväg eller exceptionstext och importera ingen
  partiell ersättning. Kontrollera att en tidigare karta bevaras vid fel.
- Spara tillägg, ändring och tömning av citatets begränsning. Jämför efter
  befintlig sekrettrensning och normalisering. Kvoten räknar UTF-8-tillväxt;
  minskning frigör utrymme och fel lämnar föregående kommentar intakt.
  Identiska upprepningar förblir idempotenta och `verified` förblir false.
- Kör relevanta integrationskontroller, uppdatera `FILE-CATALOG.json` och
  verifiera paketet. Redovisa verkliga resultat och omfattning.
- Håll utökade idéer utanför denna korrigering. Nästa T-rad får inte starta
  en ny, ogodkänd uppgift. Avsluta den godkända omgången med ett körkvitto.

## Gränser och kvarstående frågor

`AGENTS.md`, aktivt uppgiftsgodkännande och körbara kontrakt har företräde.
GREEN fortsätter; YELLOW/RED kräver uppgiftens uttryckliga `ja` i samma chatt.
Ett redan lämnat godkännande gäller hela sin namngivna uppgift och ska inte
efterfrågas igen för rutinmässiga steg inom den. En avslutad uppgifts
godkännande följer inte med till nästa uppgift. T-radens `Y` beskriver endast
ett redan giltigt läge och utfärdar inget godkännande.

Hemliga värden får aldrig hamna i chatt, loggar eller källfiler. Inloggning
och 2FA förblir synliga, användarkontrollerade steg. WEB och skrivbord drivs
med de synliga operatorerna enligt AGENTS. Kör inga produktions-, konto-,
installations- eller nätverksåtgärder utanför den aktiva uppgiftens omfattning.

Källbundet är inte sanningsverifierat. Ett passerat test gäller den provade
egenskapen. En författad tidslinje är inte validerad fysik. Kostnad och tid i
jämförelsen är inrapporterade värden. Bredare modellnytta, överförbarhet och
hårdvarustöd behöver separata försök. Läs relevanta källor vid sådan utvidgning.

Python-backend laddas vid normal programstart. Avsluta inte den pågående
huvudprocessen för att aktivera denna ändring. QML kan laddas om genom appens
befintliga funktion när en faktisk QML-ändring motiverar det.

## Packning av arbetsordern

1. Skriv mål, kontrollerade fakta, fynd, beslut och kvarstående frågor här.
2. Välj högst två `R:`-tokens ur `lexicon.txt`. Uppfinn inte nya tokens.
3. Ange ett observerbart slutvillkor och en avgränsad möjlig fortsättning.
4. Håll hela dispatchraden på en rad; textfältets radbrytning skickar prompten.

Den avslutade källfärskhetsomgångens kompakta arbetsorder (historik):

```
T // M:TS Y A=0 // N:house mem catalog // R:fix look // D:regressioner-och-filpaket-godkanda // H:T // R:look house
```

`H:T` beskriver formen för en eventuell fortsättning inom giltig omfattning.
Denna fil startar ingen självständig bakgrundsloop.
