# Research och kodjämförelse 2026-11-12

## Ursprunglig avsikt

Granska de 45 angivna X-inläggen, deras projekt och kod med GG:s befintliga
RESEARCH-verktyg. Anpassa användbara förbättringar till GG AI DESKTOP, behåll
bättre befintliga lösningar och spara återanvändbar kunskap.

## Vad genomgången visade

Alla 45 inlägg fick ett attribuerat underlag genom en offentlig spegel när
direktläsning från X gav 403. Ett inlägg har bara videometadata, utan posttext.
Inlägg, citerade artiklar, bilder, videopassager och implementationskod har
olika granskningsomfattning. READ i källkön betyder sparat angivet underlag,
inte att varje länkad fil eller videobild är granskad. Ett publikt Claude-
artifact och ett nämnt forskningsrepo kunde inte källgranskas.

Reporegistret finns i användarens `research-output/2026-11-12-x-code-round`.
Det anger exakta revisioner, licensunderlag, faktiskt lästa filer/rader,
hämtat men inte semantiskt granskat material samt utelämningar. Granskningen
är avgränsad; den är inte en säkerhetsrevision av varje rad i alla stora repos.
Externa projekt, paket, modellvikter och konton har inte installerats eller
körts. Tillfälliga källsnapshots städades efter analys.

## Implementerade förbättringar

### Repoöversikt med verklig läsmängd

`gg-research repository PATH` inventerar och läser ett begränsat lokalt snapshot
över flera källspråk utan att importera eller köra projektet. Rapporten anger
lästa filer/rader/byte, språk, separata licensfiler, beroendemanifest, länkar,
privata kataloger och resursgränser. Angiven commit är uttryckligen deklarerad
av anroparen; läsmängdens fingeravtryck verifierar inte hela repots ursprung.

`AUDIT_READY` betyder färdig vald statisk inventering. Semantisk granskning
och beteendeverifiering är alltid separata. `INCOMPLETE` bevarar missade gränser,
läsfel och sent avbrott. Windows får aktuell filidentitet via Path.stat i stället
för DirEntry:s ofullständiga cachefält. Licensindikatorer har enbart filomfattning.

Detta motiveras bland annat av [BlackHAT:s separata dokumentlicens](https://github.com/SagarBiswas-MultiHAT/The-BlackHAT-roadmap/blob/main/LICENSE-DOCS)
och [ArcadeAI:s stora experimentarkiv](https://github.com/PlummersSoftwareLLC/ArcadeAI).
Ingen extern implementation kopierades.

### Upptäckbart beständigt minne vid GPT-start

GPTUI:s startinstruktioner får nu små hänvisningar till befintliga ägda
`SESSION-KNOWLEDGE.md` och `MEMORY.md`. Blocket är högst 1 200 tecken, läser inga
anteckningskroppar och ger ingen effektbehörighet. Relevanta avsnitt kan öppnas
när de behövs; allt gammalt material injiceras inte i varje prompt.

Idén att skilja råkällor från härlett material och först hitta rätt index
återkommer i [Karpathys kunskapswiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
och [Nodecodes minnesprojektion](https://github.com/nodecode-ai/nodecode).
GG:s befintliga minnesmotor behålls. Pågående sessioner startas inte om;
startinstruktionsändringen gäller nästa normala GPTUI-start.

### Rekommendation utan fallregression

`gg-research evaluation-gate SUITE RESULTS --baseline BEFORE --candidate AFTER`
bygger på GG:s befintliga frysta JSON-jämförelse. Båda varianterna måste ha
fullständiga, ej avbrutna svar på alla fall; TRAIN/HOLDOUT måste deklareras i
den frysta sviten. Ingen tidigare korrekt fråga får bli fel, även om totalsumman
ökar. Minst ett tidigare fel måste förbättras för positiv rekommendation.

Detta inspirerades av [Self-Harness acceptanskontroll](https://github.com/qzzqzzb/Self-Harness/blob/main/acceptance/scripts/run_acceptance_gate.py),
men är en oberoende implementation med GG:s striktare fil-, typ- och fallbindning.
Inget antagande om blind isolering görs. Ingen modell, policy eller kandidat
aktiveras automatiskt, och inga modellvikter ändras.

## Behållna lösningar och forskningskandidater

- Behåll REA/Ghidra, Python-AST-kartan, källbundna påståenden, typade handoffs,
  fryst jämförelse, kontextbundna lärdomar och uppmätt WDDM-telemetri.
- Behåll QtQuick3D och Blender med redigerbar geometri, verklig rigg-/viktskontroll
  och exportverifiering. Three.js-klipp är inspiration, ingen ersättningsgrund.
- Worm Rider ger idéer om återanvända buffertar, deterministisk geometri och
  pixelbudget, men dess capture/server-kod är svagare än GG:s befintliga gränser.
- QMD, akustisk överföring, Android-analys och nya modeller kräver egna relevanta
  GG-fall, hårdvaru-/licensbedömning och jämförelse före eventuell integration.
- Låg RAM-förbrukning bevisar inte ett lättdrivet system. Kimi-exemplet kräver
  mycket stor SSD-lagring och dess rubrikvärden skiljer sig från det publicerade
  [prestandaunderlaget](https://github.com/FareedKhan-dev/kimi-k3-in-c/blob/main/docs/PERFORMANCE.md).
- GPU-estimat är inte uppmätt allokering. En framgångsrik kandidat är inte ett
  bevis utan negativa kontroller, osäkerhet och möjlighet att avstå.
- Virala intrångs-/mobilhistorier och katalogernas SAFE-märken blev inte
  verifierade incidenter eller säkerhetsintyg genom att sparas.

## Verifiering och begränsningar

42 nya tester gäller repoöversikt, minneshänvisning och jämförelsekontroll.
Tillsammans med relevanta befintliga moduler omfattade kontrollen 136 unika
unittest-fall: 135 godkända och ett befintligt POSIX-FIFO-fall överhoppat på
Windows. Profilroutingens separata kontrakt passerade. Tre versionbundna
RESEARCH-krav och oberoende granskningar passerade; upprepade körningar summeras
inte som fler testfall. Ingen komplett GUI-/plattformsprestandaacceptans påstås.

RESEARCH användes faktiskt för lokal statisk inspektion, isolerad REA på pinnad
JavaScript, Ghidra-dekompilering av GG:s befintliga native-ABI, PHP-analys av ett
befintligt GG-exempel, Python-AST-karta, skill-preflight, källkö och kravkvitton.
Analys körde inte den granskade källkoden eller binären. KNOWLEDGE tar emot det
kuraterade resultatet. Videopassager avkodades till RAM; ingen ljudanalys eller
fullständig video-/fysikförståelse påstås.

Körningar, exakta reproduktionskommandon, tidigare fel i kontrollförsök,
källversioner och lagringsomfattning redovisas i den privata rundrapporten.
Inga installerare, modellbyten, publiceringar eller driftsättningar ingick.
