# FLOW: beständig arbetskö med Codex

Ursprungsavsikten är att flera modeller ska kunna samarbeta om samma uppgift,
med exempelvis 50 eller 10 000 agentjobb, utan ett godtyckligt tak för det totala
antalet. Första versionen använder enbart Codex, enligt användarens beslut.

FLOW använder nu en egen beständig SQLite-kö och separata Codex-körningar.
De synliga GPT/Grok-terminalerna är inte workertransporter. Båda FLOW-vyerna
använder samma tjänst, inställningar och paginerade jobbvy.

I det vanliga GPT-samtalet används FLOW som ett verktyg bakom assistenten.
GPTUI och FLOW behåller samma terminal och konversation, med en kompakt
statusrad. Detaljmonitorn öppnas i arbetsytan. Se
[FLOW i samma samtal](flow-assistant.md) för verktygsvägen, gemensam
uppgiftsbudget och hur resultat återförs till assistenten.

## Användning

1. Fortsätt i GPT-samtalet och låt assistenten välja FLOW vid behov. För manuell
   hantering öppnar du **Detaljer** och skriver uppgiften där. Ställ vid behov in modell per roll,
   samtidiga arbetare, total anropsbudget, tidsbudget och timeout under
   **Nästa körning**. Tomt modellfält ärver användarens Codex-inställning;
   adapterlagret bevarar även inställd reasoning-nivå.
2. FLOW visar sin konkreta uppgift och budget i programmets vanliga chatt.
   Svara `ja` där. Det svaret binds till just körningen, inte till andra köer.
   FLOW-kompositören kan också ta emot de vanliga godkännandeorden.
3. Planeraren delar upp uppgiften i beroendejobb. Oberoende jobb körs parallellt.
   Större planer fortsätter över flera planeringssvar. Varje arbetsresultat
   får en väg genom ett gransknings-träd med högst sex ingångar per granskare.
   En separat sammanställare tar emot det godkända slutunderlaget.
4. Läs framsteg och jobb sidvis; välj ett jobb för hela dess strukturerade
   resultat. Slutrapporten visas i chatten.

**Paus** stoppar nya starter och låter påbörjade jobb avslutas. **Fortsätt**
återupptar samma uppgift när dess godkännande fortfarande gäller. **Stopp**
avbryter ägda processer och sparar redan färdiga resultat; en stoppad körning
återspelas inte automatiskt. Stängning stoppar arbetarna och sparar kön för
uttrycklig återupptagning. Ett nyligen kraschat försök återhämtas efter att
dess lease har löpt ut; sena svar kan inte avsluta ett nytt försök.

När anrops- eller tidsbudgeten tar slut visas orsaken och kön pausas. Använd
**Budget för pausad körning** för en ny konkret budget. Färdiga resultat finns
kvar, men den ändrade budgeten kräver ett nytt chattgodkännande. Anropsbudgeten
avser det totala antalet starter i körningen, inklusive redan använda anrop,
planering, granskare, sammanställare och omförsök.

## Återhämtning, historik och förgrening

Jobbdetaljen visar sparade resultat, direkta blockerare, tidigare försök och
orsaken till väntan eller återtagning. Historiska körvillkor visar den policy
som observerades inför det faktiska försöket. Äldre jobb utan ett sådant
kvitto visar UNKNOWN; historik återställer inget godkännande. Samma underlag
finns i CLI:ns `detail`, `dependencies` och `events`.

`gg-flow events` har ordnad cursor och ett fast `through`-värde för konsekvent
sidvis läsning. `gg-flow recover` läser den sparade körningen genom den aktuella
chattens verifierade läsväg utan att ta över körningen eller återuppliva dess
behörighet. `gg-flow export-events` skriver en ny JSONL-fil utan att ersätta
en befintlig fil. Ett exportfel redovisas separat och ändrar inte jobbstatus.
Flaggan `--recovered` väljer uttryckligen den återhämtade läsvägen.

**Förgrena sparat läge** och `gg-flow fork` skapar en ny körning från sparad
arbetarplan. Resultat från källan märks som äldre underlag; ny granskning och
den vanliga godkännandevägen gäller för den nya körningen. **Fortsätt** hör
fortfarande till den ursprungliga körningen.

Versionsbunden analyscache är ett uttryckligt tillval genom jobbets
`analysis_inputs` med schema `gg.flow.selected-analysis.v1`. Den gäller högst
16 valda lokala UTF-8-textfiler om sammanlagt 64 KiB och vald färskhet på högst
24 timmar. Filbytes, förkrav, begäran och lokal körkonfiguration ska matcha.
Vanliga breda uppgifter och en förgrenings behållna resultat blir inte cache
automatiskt. En träff återanvänder tidigare godkänd analysdata med noll nya
provideranrop, men kräver ny granskning. Försöket räknas konservativt mot
anropsbudgeten. Modellleverantörens oföränderliga fjärrrevision är inte styrkt.

FLOW använder sitt eget versionerade köprotokoll. MCP Tasks-förhandling är
inte implementerad och inget Tasks-SDK används. Vanliga MCP-verktyg får därför
inte antas ha FLOW:s beständighet eller avbrottsstöd. Stopp hanterar den egna
körningen och ägda processer; avbrott hos en fjärrleverantör är inte styrkt.

## Stora planer

Det finns ingen inställning `max_agents` och ingen gräns på 50 eller 10 000
lagrade jobb. Praktiska gränser är lagring, SQLite:s representation och den
godkända uppgiftens resurser. Det är inte ett löfte om oändlig kapacitet.

Importera ett JSON-objekt med `request` och `jobs`, exempelvis:

```json
{
  "request": "Granska två separata delar och sammanställ fynden",
  "jobs": [
    {"key": "backend", "prompt": "Granska backendens felhantering", "depends_on": []},
    {"key": "qml", "prompt": "Granska QML:s felvisning", "depends_on": []}
  ]
}
```

Importen sorterar en mottagen DAG och skriver den i transaktionella batcher.
Även mer än 10 000 jobb kan importeras på en gång. **Lägg till jobb** accepterar
fler batcher före första **Starta**; därefter är den förberedda manuella planen
låst. Starta bygger dess gransknings-träd och sammanställare innan godkännandet.
Importerade uppgifter är workerjobb i samma godkända uppgift. Beroenden måste
finnas i samma körning; saknade beroenden och cykler avvisas.

Gränserna 1 024 jobb per lagringsbatch, 256 förslag per planeringssvar,
16 MiB per JSON-transport och 50 synliga jobb per standardsida är gränser för
enskilda meddelanden och läsmängder. De är inte tak för hela kön. Ytterligare
planeringssidor och importbatcher kan tillkomma inom uppgiftens budget.

En stor kö behöver också en passande totalbudget. Exempelvis behöver 10 000
workerjobb ungefär 2 003 granskare i ett sexgrenat träd, plus planerare,
sammanställare och eventuella omförsök. Standardbudgeten är avsiktligt liten;
FLOW startar aldrig 10 000 betalda anrop bara för att en testkö har den storleken.

## Resurser, kvalitet och behörighet

Samtidigheten ökar efter lyckade svar och minskar vid rate limits. Nya starter
begränsas också av uppmätt tillgängligt RAM, CPU-belastning, ledigt diskutrymme
och användarens samtidighetsbudget. RAM-beräkningen reserverar uppskattningsvis
1 GiB per ny Codex-process och 2 GiB för övrigt arbete; detta är en konservativ
antagningsregel, inte en uppmätt kostnad per modell eller en total processkvot.
Minst 10 GiB ledigt diskutrymme krävs för nya starter. Ändrade resurser påverkar
nya starter; pågående arbete får dränera. Externa modellkvoter gäller fortfarande.

Varje försök har egen session, timeout och ägd processträdshantering. Modellerna
och deras resultat får ingen rätt att ändra uppgift, budget eller godkännande.
Kön jämför den aktuella uppgiftsbindningen vid start, under körning och innan
resultat accepteras. Andra uppgifters godkännande kan inte återanvändas. Avslutad
behörighet stängs; misslyckad stängning sparas privat för nytt försök.

Codex kör med en namngiven filbehörighetsprofil: läsning nekas som utgångspunkt,
projektet och nödvändiga system-/verktygsfiler får läsas, autentiseringshemmet
nekas för verktyg och skrivning samt verktygens nätverk är avstängda. Codex själv
använder sin befintliga inloggning för modellanslutningen. Hemligheter kopieras
inte till arbetare eller chatt. MCP, egna hooks, appar och extra agentstarter
är avstängda i arbetarna. Ett lokalt prov måste visa både tillåten projektläsning,
nekad läsning utanför filvyn och nekad skrivning innan modellen startas.

Resultaten ska vara rapporter och ändringsförslag. FLOW har ingen väg för
automatisk publicering eller applicering av kodpatchar. Förbudet att köra
projektets program ges i instruktionerna; det är inte ett bevis för att alla
kommandon är tekniskt avstängda. Den installerade CLI:ns unified_exec har inte
visats vara avstängt. Fil- och nätverksgränser provas separat före modellstart. Modellgranskning är inte ett
bevis för att tester passerade. Begränsade och avkortade underlag markeras och
granskare ska avvisa otillräcklig evidens. Ett underkänt beroende blockerar
efterföljare och sammanställning.

## Kod och verifiering

- `backend/flow_store.py`: SQLite, atomiska claims och planövergångar,
  beroenden, leases, gransknings-träd och privat behörighetsstädning.
- `backend/flow_runtime.py`: planeringssidor, workers, resurskontroll,
  backoff, granskning, stopp och återupptagning.
- `backend/flow_providers.py`: verklig, isolerad Codex CLI-adapter.
- `backend/flow_tui.py`: gemensam tjänst och exakt uppgiftsbindning.
- `backend/flow_ui_bridge.py`, FLOW-delarna i `chat_surface_host.py` och
  `main.py`: Qt- och chattintegration.
- `qml/components/FlowTuiHole.qml`: gemensam vy, även i `AgentFlowSurface.qml`.

Kör lokalt från projektroten:

```powershell
$env:GG_TEST_CODEX_ISOLATION = '1'
.\.venv-windows\Scripts\python.exe -X utf8 -B -m unittest tests.test_flow_store tests.test_flow_runtime tests.test_flow_providers tests.test_flow_tui tests.test_flow_ui
```

Testmotorerna gör inga betalda modellkall. Sviten innehåller faktisk lagring
och slutförande av 10 001 jobb, körmotorns 10 001 jobb, import av 10 001 jobb,
flera planeringssidor, gransknings-täckning, återstart, parallella claimers,
avbrott, behörighetsdrift och riktiga QML-vyer. Den valfria isoleringsflaggan
kör även den installerade Codex-binärens sandbox mot ägda syntetiska filer.
Testdata städas; ingen rå databas eller stor körlogg ska behållas.

Windows MXC-isolering är verifierad lokalt. Andra plattformar måste också
klara sin lokala förkontroll. Ett riktigt modellprov är en separat kontroll:
köns testmotorer eller sandboxprovet bevisar inte att kontot kan göra ett
modellanrop. Den aktuella utvecklingsrundan har inte gått runt programmets
saknade aktiva uppgiftsbindning för att göra sådana anrop.

Officiella referenser: [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode),
[CLI commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli)
och [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox).
