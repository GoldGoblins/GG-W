# GG Terminal — Windows, Linux och Termux

Samma Python-kod ger en riktig textbaserad terminal för wallet, marketplace och
GG:s lokala nätverk. Ingen Qt, webbläsare, webview, bildmotor eller automatisk
nodstart krävs. Terminalen ritar bara när tillståndet eller terminalstorleken
ändras. En öppen desktop-session används inte som terminalens tillstånd.

En uttryckligen startad CLI-LAN-nod delar däremot sin **offentliga nodstatus**
med GG AI Desktop under samma användare. Desktop visar då CLI-nodens verkliga
graf, producenter, verifierade TX och DAG-testkonton utan att starta en extra
nod. Vyn märks **Visar CLI-noden** och nodens styrning stannar i CLI. Privata
walletfiler och signerare delas inte. Se [LAN-vyn och kontaktstatus](../../knowledge/dagoblin-lan.md).

Detta är ett källpaket med explicita paketinstallationer, inte ett fristående
native-program eller en offline-installation. Windows är den lokala testmiljön.
Den tidigare Linux/amd64-baslinjen har verifierats i en isolerad VM/container
med verkliga noder, krypterad wallet-backup/restore och MP-objektpass. Det nya
BIP39-flödet är verifierat med publicerade testvektorer och native terminalinput
på Windows. En ny Linux/amd64-kontroll verifierar PAPER skapande/återställning,
krypterad mnemonic, fel lösenord och capture-spärr helt utan nätverk under
walletproven, utan Qt/Solders/Pillow. AI-signerpublicering ingick inte i det
Linuxprovet. En fysisk Termux-enhet är ännu inte testad.
Androids native paketbyggen och terminalflöde är därför inte verifierade här.

## Börja här med DAGoblin TESTNET

Den finansiella kedjan använder **`protocol.*`**, signerad TESTNET-genesis,
verifierade SDK-certifikat och beständiga skyddade profiler. Samma CLI kan
köra en validator, en full replika eller en LIGHT-klient. LIGHT har ingen
rösträtt och behöver en uttryckligen betrodd signerad relayadress.
De äldre `lan.*`, `dag.test` och `network.test` som beskrivs längre ned är
separata testlägen. CLI visar den certifierade regelversionen, exempelvis v9,
från samma kedja och redan verifierade genesis.

Vanlig start i en terminal visar en numrerad meny: välj **Light** eller
**Vanlig nod**, status, wallets, resursinställningar och frånkoppling.
Menyn erbjuder även **Skicka tokens**, **Betalningshistorik/kvitton**,
**Skapa wallet** och **Walletregistrering/status**. Betalning granskas och
godkänns i samma flöde. Kvittokontroll sänder aldrig originalet igen.
Ny walletregistrering är avgiftsfri med lokalt engångsarbete efter en
certifierad aktivering av v8 eller senare regler. Registreringen startar ingen fortsatt mining. Den befintliga
genesis och äldre konton bevaras.
Menyval 14 förbereder en ny enhet från betrodda offentliga nätverksfiler.
Värdens menyval 17 exporterar filerna; 15 och 16 parar eller tar bort enheten.
Menyval 18 återansluter samma sparade nätverk utan att sända betalningar igen.
Light har begränsad automatisk återanslutning vid transportavbrott. En vanlig
nod får synka sin historik färdigt. Menyval 19 och 20 startar respektive stoppar
ett uttryckligen bekräftat, tidsbegränsat miningjobb på en egen fullnod.
För Light finns poolarbete i 21 och stopp i 22. Välj egen registrerad wallet,
granska poolens signerade provision och bekräfta körtiden. Pooloperatören
ansvarar för utbetalningarna; räknade andelar är inga betalningskvitton.
Menyval 23 hanterar egen pool, delning, certifierade inkomster och skyddade
utbetalningar med separat engångssändning och kvittokontroll. Menyval 24
registrerar en egen producent efter granskning av engångsarbete och avgift.
Menyval 25 hanterar certifierad nätverksstyrning, medlemsval, offentliga förslag
och egna röster. En vanlig fullnod kan dela en producentcertifierad
anslutningsfil; det tilldelar ingen rösträtt. Desktop visar samma funktioner.
Stöd för efterföljande ändringar av den kända walletpolicyn finns i samma
förslagsflöde. Varje nytt förslag binds till certifierad regelversion och
föregående beslut; ingen adminwallet ersätter röstvikt eller beredskap.
Stödet är verifierat offline och ännu inte aktiverat på testkedjan. Se
[walletpolicyns versionsgräns](../../knowledge/dagoblin-wallet-registration.md).
Proofreläets LOW- och SERVER-lägen delar en ändlig anropskvot per
autentiserad identitet över samtidiga anslutningar och återanslutningar.
En redan uttömd anslutnings- eller identitetskvot får inte förbruka reläets
gemensamma kvot. Detta är lokalt överbelastningsskydd; ingen konsensusregel
eller garanti för rättvis leverans under varje angrepp ändras.

För ett tidsatt prov kan ett relä med `accept_accounts=true` använda
`auto_forward=false`. Reläet sparar signerade original så att kön kan
kontrolleras före arbetsstart. När en lokal kö och reläkön körs på varsin
ägd producentplats kan båda väljas i samma körning.

```text
: protocol.mine_start {"producer_slots":[0,1],"duration_seconds":120,"compute":"CPU_GPU","produce_empty":false}
```

Platserna delar nodens resursbudget och GPU-kö. Varje plats följer sin
egen väntan på certifikat och sina tidigare sändningsförsök.
Reläplatsen arbetar med den aktiva reläsessionen och dess kö vid start.
När reläet stängs fortsätter den lokala producentplatsen.

På en ansluten validator eller replika läser `protocol.proposal_observation {}`
den egna kärnans senaste arbetsprov från ABCI `PrepareProposal` och
`ProcessProposal`. Varje prov har förslagets höjd, storlek i ABCI-byte,
exekveringstid, lagringstid och utfall. Tomma pulser kan visas i egna fält
`empty_prepare` och `empty_process`, så att senaste prov med paket går att läsa
efter en tom puls. `started_unix_ns` anger den lokala starttiden och `lock_wait_ns`
är väntan på läslåset. Varje fält gäller det senast avslutade anropet i den fasen.
Nyare kärnor visar antal först kontrollerade paket och
varför paket avvisades i det steget, inklusive avvikande epok eller arbetsankare.
Under `certified_commit` visas höjd och runda från det
senast verifierade certifikatet i samma nodprocess. Jämför höjderna före
korrelation. ABCI-storleken mäts före SDK-transportens komprimering.

På en redan ansluten Light-klient läser `protocol.traffic_status {}` den
befintliga klientprocessens kumulativa `sent_bytes`, `received_bytes` och
`requests`, som exakta decimalsträngar. Själva statusfrågan är lokal och
sänder inget till nätverket. Äldre native-versioner utan funktionen svarar
att mätningen saknas; klienten provar inte ett okänt nätverksanrop.
Räknarna sitter under SDK-krypteringen och inkluderar dess handskakning och
ramning. De mäter TCP-strömmens data, utan TCP/IP-pakethuvuden eller
återsändningar. Lokala processrör, CLI-utskrifter och andra P2P-anslutningar
ingår inte. Detta är mätdata, inget betalnings- eller konsensusbevis.
För en egen betalning jämförs före/efter på samma process och nodepok,
med den befintliga klientvägen utan global bakgrundsbevakning. Saknas ett
slutprov är mätningen ofullständig. Signerat original, kvittolatens, CPU
och uppmätt processminne måste redovisas separat; en profilgräns är ingen
uppmätt minnestopp.

För publika transaktionspaket finns även en separat lokal ingång som inte
startar walletservice, SDK-verifierare eller anslutning:

```text
python gg-cli.py --carrier discover
python gg-cli.py --carrier pack --kind payment --pin pin.json --input original.json --output paket.txt
python gg-cli.py --carrier unpack --pin pin.json --input paket.txt --output mottaget.json
```

`--kind operation` stöder signerade protokollauktorisationer och `--kind proof`
publika SDK-bevisdokument. Den lokalt betrodda pinnade nätverksfilen väljs
oberoende av mottagna paket. Originalets bytes bevaras. Ett återsammansatt
bevis är fortfarande **UNVERIFIED** tills befintlig SDK-verifiering genomförts;
`REASSEMBLED` betyder ingen betalning, saldoändring eller konsensus.

Verifiera ett sparat betalningskvitto med SDK:t och en i förväg betrodd
nätverkspin. Använd kvittofilen från `protocol.proof` med `kind` satt till
`receipt` och ange transaktions-ID:t från ditt eget original.

```text
python gg-cli.py --json --command protocol.receipt_verify --args '{"pin_path":"pin.json","proof_path":"kvitto.json","transaction_id":"<64 hextecken>"}'
```

Svaret innehåller verifierat utfall, certifikathöjd och regelversion. Kontrollen
sker lokalt med det installerade SDK:t utan att öppna någon nodprofil.

Läs en befintlig lokal testnätsjournal från en separat GG-CLI genom att ge
`testnet_root` den absoluta sökvägen till journalens arbetskatalog. GG-CLI
läser den katalogens signerade topologi och verifierar bevis mot dess nätverkspin.

```text
python gg-cli.py --json --command protocol.scan_search --args '{"query":"526","testnet_root":"C:/sokvag/till/dagoblin-local-testnet"}'
```

`testnet_root` stöds också av `protocol.scan_overview`, `protocol.scan_wallet`,
`protocol.scan_receipt` och `protocol.scan_inclusion`. Ett kvitto som hämtas med
`protocol.scan_receipt` visar `SDK_VERIFIED_RECEIPT` efter verifiering. När
`testnet_root` är angiven begränsas hela läsningen till den katalogen.

Ange också `proof_path` i `protocol.scan_receipt` för att spara hela det
publika kvittobeviset. Använd blockhash, radens `index` och `transaction_id`
från blockets sökresultat. Filen kan sedan kontrolleras med
`protocol.receipt_verify` och en separat betrodd nätverkspin. Välj ett nytt
filnamn för varje export.

```text
python gg-cli.py --json --command protocol.scan_receipt --args '{"block_hash":"<blockhash>","index":0,"transaction_id":"<transaktions-id>","testnet_root":"C:/sokvag/till/dagoblin-local-testnet","proof_path":"kvitto.json"}'
```

Jämför en betalning mellan två noder med ett gemensamt slutcertifikat.
Efter certifieringen exporterar en ansluten nod certifikatet med
`protocol.proof`. Läs sedan avsändarens och mottagarens konton och det
exakta kvittot med samma `certificate_path` på båda noderna.

```text
:protocol.proof {"kind":"certificate","path":"betalningscertifikat.json"}
:protocol.scan_account {"address":"<walletadress>","certificate_path":"betalningscertifikat.json","proof_path":"kontobevis.json"}
:protocol.scan_receipt {"block_hash":"<blockhash>","index":0,"transaction_id":"<transaktions-id>","certificate_path":"betalningscertifikat.json","proof_path":"kvitto.json"}
```

Stäm av `genesis_hash`, `certificate_height`, `certificate_hash` och
`state_root` i svaren. Kontobevisen visar saldo och nonce vid det valda
tillståndet. Kvittot visar transaktions-ID, utfall och avgift. En explicit
certifikatläsning kräver att det valda tillståndet kan verifieras via
noden eller dess sparade historik.

En separat klient kan verifiera det exporterade kontobeviset med en redan
betrodd nätverkspin och den begärda adressen. Kommandot körs fristående.

```text
python gg-cli.py --json --command protocol.account_verify --args '{"pin_path":"pin.json","proof_path":"kontobevis.json","address":"<walletadress>"}'
```

Vid verifierad frånvaro är `account_exists` falskt och saldo och nonce är
`null`. Export från en aktiv nod kan hämta nödvändiga kommittéövergångar ur
nodens verifierade historik. Paketet verifieras fristående före skrivning.
Om en nödvändig övergång saknas avbryts exporten.

För signerade inkluderingstider exporterar du slutcertifikatet från den
anslutna valideraren så snart certifikatet täcker hela mätfönstret. Kör
sedan läsningen i samma GG-CLI-session medan certifikatet fortfarande
ligger bland nodens 256 senaste verifierade applikationstillstånd.
Ange den första DAG-positionen efter starträknaren i `start`.

```text
:protocol.proof {"kind":"certificate","path":"fonsterslut.json"}
:protocol.scan_inclusion {"start":"388","limit":16,"include_sdk_window":true,"certificate_path":"fonsterslut.json","page_path":"inkludering-388.json"}
```

Varje sida täcker högst 16 DAG-block. Det valfria SDK-fönstret omfattar
högst 128 SDK-höjder från första till sista inkluderingshöjden på sidan.
Den aktiva noden kan följa upp till 4 096 headersteg från slutcertifikatet
till sidans äldsta inkluderingshöjd. Äldre sidor kan läsas från en
tillgänglig verifierad sparad historik.

Använd samma slutcertifikat, källa och ordning på `route_wallets` på alla
sidor i en mätning. `page_path` sparar svaret som lästes från den verifierade
historiken. Välj ett nytt filnamn för varje sida. Börja nästa sida vid den
föregåendes sista DAG-position för att täcka SDK-höjderna vid sidgränsen.
Analysen kräver att den överlappande raden stämmer och räknar den bara en
gång. Vid `GG_FINANCIAL_HISTORY_INCLUSION_RANGE`, prova en kortare sida
för att minska SDK-fönstrets bredd. Om två angränsande
DAG-positioner ligger för långt ifrån varandra kan deras inkluderingstider
fortfarande läsas separat. Höjder som ingen sida täcker förblir okända.

Stäm av att alla DAG-positioner efter start och till slutcertifikatets
räknare finns med. Inkluderingstiden kommer från det signerade SDK-blocket.
Nodens lokalt observerade certifieringstid mäts separat. Använd de sparade
sidorna med [kapacitetsanalysen](../dagoblin/README.md).

Vid osäker diskåterställning, håll signeraren stoppad och jämför två
offentliga SDK-bevis med en nätverkspin som valts i förväg.

```text
python gg-cli.py --json --command protocol.recovery_review --args '{"pin_path":"pin.json","reference_path":"separat-checkpoint.json","recovered_path":"atervunnen-checkpoint.json"}'
```

Hämta referensbeviset från en autentiserad källa utanför den återställda
diskbilden. CLI verifierar båda bevisen från genesis med SDK:t utan att
öppna profiler, skriva till kommittécachen eller ansluta en nod. Ett äldre
återställt bevis ligger efter referensen. Om det återställda beviset ligger
före referensen krävs ytterligare historikbevis för att jämföra kedjorna.
Även en matchning i höjd, block och tillståndsrot lämnar signering spärrad i
det här kommandot. Återuppta signering först när senaste signeringsjournal
och betrodd kvorumkontext har fastställts.

GG2 återanvänder den gamla fragmentkodningen med en uttryckligen separat
version och ändliga gränser. Standardpaket på 96 bytes blir 132 ASCII-tecken plus
radslut i filen. MTU 64–512 stöds. Ett maximalt bevis på 256 KiB vid MTU 64 kräver omkring
20 171 paket; det är ett storleksprov, ingen snabb radioöverföring. Transportens
standardlivslängd är sju dagar, inte en ändrad giltighetstid för transaktionen
eller ett tillstånd att hålla en bakgrundssändare igång. Dubblettcachen är
begränsad och ligger i RAM; ekonomisk engångsinlämning ligger fortsatt i
befintliga skyddade journaler och native-nonceregler.

Upptäckt inventerar passivt och håller okänd hårdvara som **PRESENT_UNVERIFIED**.
Registrerade adapterprofiler kan ange paketgräns och kodning; förbindelseplaner
skiljer rå payload-MTU från fysisk kodningskostnad. Denna ingång öppnar inte
serieport, sänder SMS/radio, spelar in ljud eller vidarebefordrar automatiskt
till kedjan. KISS-hjälparna är bara inramning, inte AX.25-adressering eller
verifierad TNC-kompatibilitet. Drivrutinsanslutning, explicit gatewayinlämning
och fysiska telefon-/radioprov återstår. Se
[jämförelsen med Kaspa, Solana, Sui och Bitchat](../../knowledge/research/dagoblin/network-and-offline-comparison-2026-11-15.md).
Det gemensamma interna adaptergränssnittet i `backend.gg_carrier_link` väljer
deterministiskt bland källregistrerade **redan öppna** adapterhandtag. Binär-,
text- och KISS-strömmar kan läsas i delar via `backend.gg_carrier_stream`.
Paketstorleken minskas automatiskt för adapterns verifierade payloadgräns och
kodningens värsta kostnad för längdfält, base64 eller escaping. Ett upptäckt
nätverkskort eller en COM-port blir aldrig ett sådant handtag automatiskt.

Adapterns ägare ansvarar för exakt godkänt mål, färsk behörighetskontroll,
avbrytbar I/O och fysisk stängning. Överföringen lånar handtaget exklusivt för
ett dokument och en ändlig deadline; en obligatorisk callback binder originalet
varaktigt före första skrivning enligt ägarens befintliga journalpolicy.
Detta interna gränssnitt är ännu inte kopplat till fysisk drivrutinsöppning
eller en ny aktiv CLI-funktion. Korta skrivningar, timeout eller fel efter
ett skrivförsök ger **OUTCOME_UNKNOWN**, utan automatisk länkväxling eller
omsändning. `CARRIER_WRITTEN` är enbart lokal skrivning, inte `APPLIED`.

När en betrodd nätverksplan redan sparats finns även direktkommandon:

```text
python gg-cli.py --menu
python gg-cli.py --connect light
python gg-cli.py --connect node
```

Båda lägena dimensionerar CPU, trådar och minnesgräns efter enheten och dina
sparade inställningar vid anslutning. Vanlig nod är en replika utan automatisk
mining eller rösträtt. Varje läge behåller sin egen nodhistorik och använder
samma wallet. En helt ny enhet behöver fortfarande betrodd bootstrap och egen
skyddad identitet enligt operatörsguiden. `--tui` öppnar den tidigare fulla
terminalvyn. Se [gränssnittskontraktet](../../knowledge/dagoblin-interface-contract.md).

Kontrollera installationen och läs aktuell lokal nodstatus:

```text
python gg-cli.py --check --json
python gg-cli.py --json --command protocol.status
```

Kontrollen installerar inget och startar inga noder. Pythonberoenden och en
versions- och källverifierad nativekärna är två olika förutsättningar. En
installerad GG Desktop-kärna hos samma användare kan återanvändas. Terminalens
UI-/wallettillstånd ligger separat från Desktop. Skyddade DAGoblin-profiler
använder enhetens gemensamma profillager med dess ägar- och signerarlås;
samma identitet får inte startas som två nya noder. En ny enhet
bygger nativekärnan uttryckligen, när dess byggförutsättningar finns:

```text
python support/gg-consensus/install_toolchain.py --native-only
```

Bygget kan hämta versionsbundna byggberoenden. Linux/Termux kräver en separat
installerad Go-kompilator med minst versionen i
`support/gg-consensus/toolchain.json`; Windows följer samma fils verifierade
verktygskedja. Android/arm64 är fortfarande experimentellt. Att bygga en ZIP
eller korskompilera kärnan bevisar inte körning på en telefon.

Följ [operatörsceremonin](../../knowledge/dagoblin-protocol-operators.md) för
egna lokala profiler, gemensam granskad genesis, alla väljares acceptanser,
bootstrap, telefonens klientkort och relayns allowlista. När en lokal
`protocol.start_plan` har skapat en validerad plan kan den hållas i foreground
under ett ändligt prov:

```text
python gg-cli.py --foreground --duration-seconds 60 --command "protocol.run path=ceremony/my-run/run.json"
```

För att fortsätta ge kontokommandon medan noden kör används samma interaktiva
session i en riktig terminal:

```text
python gg-cli.py --interactive --view network --command "protocol.run path=ceremony/my-run/run.json"
```

`:` öppnar kommandoraden. Öppna konto, granska och signera där i samma session;
en fristående engångsprocess behåller inte en tidigare granskningsavsikt.
Profiler med olika lösenord kan först öppnas en i taget med
`--interactive --command "protocol.owner_open profile=MyOwner"` och därefter
`:protocol.validator_open profile=MyValidator`, `:protocol.account_open profile=MyAccount`
och `:protocol.run path=ceremony/my-run/run.json`. Dold upplåsning sker lokalt.
En färsk portabel `protocol.run` använder annars samma upplåsningsflöde för
de profiler som planen öppnar. Lösenord lagras inte i CLI-argument eller historik.

För en uttryckligen vald, redan installerad kärna stöds miljövariabeln
`GG_CONSENSUS_TOOLS` med absolut verktygskatalog. Samma käll-, kvitto- och
binärkontroller gäller; detta installerar eller kopierar ingen kärna.

Kör skyddade profilkommandon i en riktig terminal utan `--json` för synlig
bekräftelse och dold lösenordsinmatning när plattformen kräver det. Skriv
aldrig lösenord eller seed i kommandot. Ctrl+C eller tidsgränsen stänger bara
den egna processens runtime; profiler och signerad historik bevaras.
Ett separat engångskommando styr inte en redan körande CLI-process.

En lokal miljö med signerade adresser på `127.0.0.1` kan inte göras till
mobil-/LAN-nät genom att redigera bootstrapfilen. Varje ny enhet behöver sin
egen skyddade identitet och rätt signerade nätverksunderlag. Kvitterad
inlämning räknas inte som utförd betalning: kräv verifierat `APPLIED`-kvitto
och kontobevis mot samma genesis. Gamla fysiska LAN-prov är inte ett
godkännande av dagens v7-runtime på Linux eller Termux.

## Starta från checkout eller käll-ZIP

Python 3.10 eller senare behövs. Packa upp ZIP-filen och öppna dess huvudmapp.

Det fristående GG-CLI-repot och de nya källpaketen har tre tunna
installationsvägar till samma installerare:

```text
Windows: .\install\windows.cmd --launch
Linux:   sh install/linux.sh --launch
Termux:  sh install/termux.sh --launch
```

Läs [den korta installationsguiden](repository-README.md) för plattformens
förutsättningar. `--check` visar bara den publika planen utan installation
eller nätverk. `--launch` startar CLI med exakt den privata miljöns Python
som bootstrap returnerade; ingen nod startas automatiskt.

Från den fullständiga GG-checkouten går samma installerare att köra som
`python support/gg-cli/install.py --platform windows --launch` (byt profil
till `linux` eller `termux` och tolkens namn vid behov). Den manuella
bootstrapvägen finns också kvar:

Windows:

```powershell
python support/gg-cli/bootstrap.py
python gg-cli.py
```

Linux:

```sh
python3 support/gg-cli/bootstrap.py
python3 gg-cli.py
```

Bootstrap skapar en privat venv under användarens datafolder och installerar de
exakta versionerna i requirements-filerna från PyPI. Den använder varken sudo,
administratörsrättigheter, ett globalt pip-mål eller `curl | sh`. Om den befintliga
Windows-checkoutens venv redan innehåller terminalberoendena kan launchern använda
den. Installation sker bara när bootstrap uttryckligen körs.

Termux använder samma två Python-kommandon. Installera Python och dess pip/venv
via Termux först. Om psutil eller PyCryptodome behöver kompileras krävs Termux
Clang och make. Ett valfritt Rust-baserat wallet-SDK kan även kräva Rust/Cargo.
Bootstrap installerar inte OS-paket och försöker inte ändra Termux globala pip.
Exempel på operatörens separata paketsteg, när dessa saknas:

```sh
pkg install python python-pip clang make
python support/gg-cli/bootstrap.py
python gg-cli.py
```

Termux är Android/Bionic, inte vanlig glibc-Linux. Linux-wheels eller en lyckad
Windows-installation bevisar därför inte att native-paketen fungerar där.

## Engångskommandon och JSON

Beredskap för separat publikt testnät och huvudnät beskrivs med samma
headless-kod som desktopstatus. En lokal testkörning kan hållas igång explicit:

```text
python gg-cli.py --json --command network.readiness
python gg-cli.py --foreground --command dag.live_start
```

Det andra kommandot kör åtta oberoende **lokala** producenter med verkliga
signaturer och varierad takt tills Ctrl+C. Det startar ingen publik nodtjänst.
I den interaktiva sessionen finns även `dag.live_stop` (paus), `dag.status`
och `dag.stop`. Ett annat engångskommando styr inte en redan körande process.
Utan `--foreground` städas sessionens egna motorer som tidigare vid exit.

Läs [lanseringsgränserna](knowledge/dagoblin-launch-readiness.md) före publik
drift. Första enhetsprovet gäller Windows, Linux och Termux på lokalt nätverk.

## Privat LAN-prov: Windows, Linux och Termux

Starta Windows som koordinator via Desktop → DAGoblin → LAN. Spara den
**publika bootstrapfilen** och kopiera den med källpaketet till Linux och
telefonen. På varje enhet skapas egna tillfälliga nycklar i RAM; bootstrapfilen
innehåller inga privata nycklar. Från Linuxpaketets mapp:

```sh
python3 gg-cli.py --foreground --command "lan.start label=Linux allow_test_tokens=true auto_produce=false" --bootstrap-file gg-lan-bootstrap.json
```

På telefonen: samma kommando med `label=Termux`. Använd `python` om det är
tolkens namn. `--invite-out` behövs inte för automatisk annonsering.
Ingen manuell IP-adress behövs: bootstrap anger koordinatorn och operativsystemet
väljer den egna adressen. Den signerade inbjudan annonseras till koordinatorn.
Windows visar högst två kandidater före ditt uttryckliga sessionsval.
En misslyckad annonsering lämnar parningen öppen med felstatus för nytt försök.

Tre peers delar sex producenter, två signerare per enhet. Förslags-DAG:en
överför tomma signerade förslag med verkliga föräldrar. Det uttryckliga
testtokenvalet aktiverar en separat koordinatorordnad GG-LAN(TEST)-ledger;
inga finansiella överföringar eller DAG-finalitetscertifikat ingår. Aktuell fysisk Linux-/Termuxruntime
har anslutit i det första fysiska provet, men kompletta tokenvarv och full
slutkvittering är ännu inte godkända. Se [hela provet](knowledge/dagoblin-lan.md).

`--foreground` visar status och hålls öppet till Ctrl+C. Ett separat
engångskommando kan inte styra den processen. Interaktiv CLI har samma
`lan.*`-kommandon i `:`-fältet. Exportfiler måste ha nya namn; befintliga filer
skrivs aldrig över. RAM-läget kräver ny parning efter processomstart.

För beständig nodidentitet och verifierad historik väljs en egen profil redan
vid första start. Exempel för Linux (Termux använder `python`):

```sh
python3 gg-cli.py --foreground --command "lan.start profile=LinuxNode label=Linux allow_dag_transactions=true auto_produce=false" --bootstrap-file gg-lan-bootstrap.json
```

Efter stopp återupptas samma profil och signerade roster:

```sh
python3 gg-cli.py --foreground --command "lan.resume profile=LinuxNode"
```

Windows kan skapa sin egen profil på samma sätt i CLI. Profiler delas inte
mellan apparater. Windows använder aktuell användares DPAPI; Linux/Termux
frågar efter ett dolt profillösenord i den riktiga terminalen. Lösenord lämnas
aldrig som kommandoargument. Befintliga profiler skrivs inte över och saknade
eller skadade filer skapar inte en ny identitet automatiskt. Återupptagen nod
startar ingen gammal produktion. Ett nytt eget ändligt jobb begärs uttryckligen
med `--own-production` eller i samma interaktiva CLI-process.

Roster binder LAN-adress och port. Adressbyte eller förlorad profil kräver
utredd återhämtning; nycklar kopieras inte från någon annan nod. Detta gäller
den ändliga privata DAG-labben: det inför inte pruning, kanonisk finalitet eller
skydd mot återställning av en hel äldre giltig diskbild. Lagringskvoter och
beständig/RAM-status syns i `lan.status` och Desktopobservationen.

En nod som endast ska hämta och verifiera väljer `node_role=replica` vid
första `lan.start`, exempelvis tillsammans med `profile=TermuxReplica`.
Den signerade deltagarlistan binder rollen. Replikan har inga producentsignerare
anslutna till DAG-motorn, och mottagarna avvisar block från dess reserverade
producentplatser även om signaturen är korrekt. Rollen bevaras vid
`lan.resume`. Standardrollen `producer` behåller den tidigare funktionen.
En replika verifierar fortfarande mottagen historik; den är inte en lättklient
eller en konsensusvalidator. Den begränsar inte andra noders egna produktion.
Det äldre synkroniserade treproducentprovet kräver en producentroster och
väljs separat från egna ändliga produktionsjobb.

En Windowskoordinator kan också köras helt i interaktiv CLI. Starta
`python gg-cli.py` och kör följande i samma sessions `:`-fält, ett kommando
i taget. Linux och telefonen startas med den exporterade bootstrapfilen
innan kandidaterna granskas och sessionen skapas:

```text
lan.start label=Windows allow_test_tokens=true auto_produce=false
lan.export_bootstrap path=gg-lan-bootstrap.json
lan.status
lan.session_create {"distribute":true,"enable_test_tokens":true}
lan.circle_start duration_ms=10000 batch=1 amount_atomic=1000000
```

`lan.status` ska först visa Windows och de två förväntade kandidaterna.
`lan.session_create` är ditt uttryckliga val av dessa tre peers. Använd
`lan.pause` för att pausa egna producenter, `lan.distribute` för ett nytt
distributionsförsök och `lan.stop` för att avsluta den egna sessionen.
Alla tre startkommandon måste uttryckligen tillåta testtokens för att
`enable_test_tokens=true` ska accepteras. `amount_atomic=1000000` är en
GG-LAN(TEST) med sex decimaler. Cirkelprovet signerar på respektive apparat,
mäter kvitterade överföringar och kontrollerar att alla tre har samma
kvittokedja. `lan.circle_stop` avbryter provet. Testtokens har inget ekonomiskt
värde; saldo och kvitton är inte DAG-konsensus eller huvudnätsaktivitet.
Automatisk förslagsproduktion är avstängd under parning och tokenprov. Kör
batch-1-provet direkt efter ny parning; fasta sessions- och transportkvoter
höjs inte av denna uppdatering. `lan.produce interval_ms=250` är ett separat
uttryckligt val för ett senare förslagsprov, inte ett steg före tokenprovet.

```sh
python gg-cli.py --once --json
python gg-cli.py --once --view marketplace --width 100 --height 30
python gg-cli.py --command help --json
python gg-cli.py --command wallet.status --json
python gg-cli.py --command wallet.watch --args '{"chain_id":"eip155:1","address":"0x0000000000000000000000000000000000000001","label":"Bevakning"}' --json
```

JSON-citering i sista exemplet är för ett POSIX-skal; PowerShell kräver korrekt
citering för den aktuella Python-versionen. `--args` är ett publikt JSON-objekt,
inte skalkod. Inga lösenord, fröfraser eller privata nycklar får anges i argv.
Publika bevakningsadresser ger ingen signeringsrätt. Externa läsningar görs först
vid ett uttryckligt refresh-/katalogkommando, inte som dold bakgrundspollning.

## Wallet och mänskligt godkännande

`wallet.create` skapar som standard en **PAPER-wallet med 24 engelska BIP39-ord**
och rollen `TRADING`. Välj 12/24 ord, `TRADING`/`STORAGE` och `PAPER`/`AI` i
formuläret med `n`. Båda metoderna ger en användarägd adress; AI-läget äger inte
nyckeln och ger ingen stående rätt att flytta tillgångar.

PAPER kräver först ett uttryckligt ja till pappersförvaringen. Orden visas
numrerade på en separat lokal terminalyta tills du trycker Enter eller Esc.
Därefter besvaras tre slumpvis valda ordkontroller dolt. GG sparar bara adress
och uppsättningsmetadata, ingen PAPER-fras eller privat signerarnyckel. AI väljs
uttryckligen och kräver ett lösenord två gånger för lokalt krypterat valv och
portabel krypterad frasåterställning. Samma exakta skapandegodkännande krävs före
publiceringen i registret.

Nyckelhärledningen gäller för närvarande **Solana**, med SLIP-0010-sökvägen
`m/44'/501'/0'/0'`. En annan wallet måste använda samma sökväg för att återställa
samma adress. Att en adress kan bevakas på andra kedjor innebär inte stöd för
nyckelhärledning eller signering där.

PAPER, bevakning, publika saldon och GG:s testnät använder inte solders eller Qt.
AI och Solana-signering kräver det valfria SDK:t:

```sh
python support/gg-cli/bootstrap.py --wallet-signing
```

Det installerar exakt solders 0.29.0, jsonalias 0.1.1 och typing_extensions 4.16.0.
På stödda Windows-/Linux-arkitekturer finns distributionshjul från leverantören.
Termux kan behöva bygga solders från Rust-källkod. Det Android-bygget är **inte
verifierat här** och SDK-installationen kan misslyckas. Watch-/GG-nätverksläget
behöver inte detta SDK och fortsätter vara separat, liksom PAPER-flödet.

I helskärmens `:`-fält kan samma publika kommandon anges:

```text
wallet.create label="Min paperwallet" method=PAPER count=24 purpose=TRADING
wallet.restore_phrase label="Återställd wallet" method=PAPER purpose=STORAGE
wallet.recovery pubkey=DIN_OFFENTLIGA_SOLANA_ADRESS
wallet.export_recovery pubkey=DIN_OFFENTLIGA_SOLANA_ADRESS path="ABSOLUT_LOKAL_SÖKVÄG"
```

`wallet.restore_phrase` frågar efter frasen dolt; den hör aldrig hemma i
kommandot. `wallet.recovery` visar en AI-wallets sparade ord privat efter dolt
lösenord och nytt godkännande. `wallet.export_recovery` kopierar endast den
krypterade frasfilen till en ny lokal fil. `wallet.backup`/`wallet.restore` är
fortsatt den separata äldre signerbackupen, inte samma format som frasfilen.

Ordvisningen kräver helskärmens privata TTY-yta; använd gärna minst 40×24 tecken.
`--json` och vanlig engångsutdata har ingen sådan yta och avvisar skapande,
frasåterställning och ordvisning före generering/dekryptering. Orden hamnar inte
i status, JSON, normal terminalhistorik eller publika modellfält. GG:s egen
capture spärras tills den privata ytan är rensad; andra program och kameror
omfattas inte av den spärren.

Senare ordvisning gäller AI-wallets som faktiskt skapats/återställts med detta
lagrade mnemonicflöde. En äldre/importerad rå signerarnyckel har ingen ursprunglig
BIP39-fras som GG kan återskapa automatiskt. Nya ord skulle kunna ge en annan
adress och uppfinns därför aldrig. PAPER sparar medvetet inga ord: senare
återställning kräver ägarens papperskopia. Detta är valda förvaringsmetoder,
utan låsning till GG-konto eller AI.

Lösenord läses dolt i terminalen, aldrig via kommandoraden. Windows använder
användarens DPAPI-valv. Den portabla POSIX-vägen använder det lösenordskrypterade
valvet. Skapa/backup/restore och verklig sändning visar en konkret publik
operationsbeskrivning och kräver ett uttryckligt `ja`/`yes` i terminalen. Det
finns ingen `--yes`-flagga. Om en terminal/prompt saknas avvisas operationen.
Godkännandet är bundet till just den operationen, förbrukas efter försöket och
ersätter aldrig desktopens pågående arbetsuppgift. En ändrad mottagare, fil,
RPC-identitet, granskningspost eller utgångstid kräver ny granskning.

## Priser och färger

Walletens `r` / `wallet.refresh` läser de valda kontonas saldon och gör ett
begränsat prisjobb för deras native-tillgångar och positiva tokenpositioner.
Nyupptäckta Solana-mintar ingår. Status och uppstart gör inga prisanrop; ingen
automatisk minutloop startas. CoinGeckos explicita identiteter prioriteras,
sedan kan exakta kedje-/tokenadresser användas hos DEX Screener/GeckoTerminal.
Adaptrar finns för sju EVM-kedjor, Solana och TRON. BTC/KAS/ADA behåller sina
native-källor. Pump-fallbacken är begränsad till verifierade direkta SOL-/USDC-
kurvor och ett verkligt färskt USD-ankare. Jobb begränsas till 64 tillgångar;
cache återanvänds i minst 60 sekunder. En notering är indikativ, inte en handel.

Alla tokens har inte en tillgänglig prisväg. Exempel-minten
`6TY5cDkAD3BN5L8MEXAcd2LysxWRAiji8TJSHUBapump` får nu en verifierad indikativ
reservnotering efter rättat stöd för den officiella historiska151-byte
Pump-allokeringen och legitimt bränt mintutbud. Ett tomt/avvisat svar från andra
marknader gör fortfarande aldrig priset noll. I projektcheckouten finns mer underlag i
`knowledge/token-market-pricing.md`.

Terminalen läser samma `config/gg-palette.json` som desktopens kontroller:
neutrala gråtoner och gemensamma semantiska accentfärger. Paletten bygger på
valda xterm256-färger från GG:s terminalrenderare; den påstås inte vara ett
universellt Codex-tema. Ingen Qt-import behövs för färgerna.

## GG-nätverket

### DAGoblin på Windows, Linux och Termux

Den gemensamma LAN-koden kör tre separat ägda peers. Det nya valbara
DAG-testläget bär signerade testtransaktioner **i DAG-blocken**. Det kräver
uppdaterad kod, ny parning och `allow_dag_transactions=true` på alla tre:

```sh
python gg-cli.py --foreground --command "lan.start label=Termux allow_dag_transactions=true auto_produce=false" --bootstrap-file gg-lan-bootstrap.json
```

På Linux används `python3` och `label=Linux`. Bootstrapen ska vara den nya
publika fil som den uppdaterade Windowskoordinatorn skapade. Inga privata
nycklar flyttas mellan apparaterna. Foregroundprocessen måste vara kvar;
ett nytt engångskommando styr inte den gamla processen.

Den interaktiva koordinatorns kommandon, eller desktopens motsvarande
LAN-kontroller, skapar och kör det tidsbegränsade provet:

```text
lan.session_create distribute=true enable_dag_transactions=true
lan.dag_stress_start duration_ms=10000 transactions_per_block=16 interval_ms=100
lan.dag_stress_stop
```

Lokalt verifierade DAG-transaktioner och nätverksbekräftad genomströmning
visas separat. En gemensam bekräftelse kräver samma verkliga blockmängd och
tillstånd hos alla tre. Det är ett icke-finansiellt, ofinaliserat testprotokoll.
Den tidigare `lan.circle_start` mäter en separat kvittoledger och får inte
räknas som DAG-TX. Tusentals TX/block och flera hundra block/s är mål att
belastningsprova, inte uppmätta egenskaper eller garantier för dessa profiler.
Se [det gemensamma LAN-underlaget](../../knowledge/dagoblin-lan.md).

### Lokala protokollprov

Parallell DAG kan provas separat utan nodbinär eller nätverk:

```sh
python gg-cli.py --command dag.test --json
```

Utvecklingsspåret heter **DAGoblin**. Den lokala testmotorn har ingen global
slutlighet. Forskningsunderlag och förslag till kapacitetsanpassad takt finns i
`knowledge/research/dagoblin/README.md`, även i de tre källpaketen.
Planeraren är helt offline och använder inga walletnycklar:

```text
python support/dagoblin/analyze.py --json
python support/dagoblin/analyze.py --input capacity.json
```

För körda TESTNET-prov tar operationen `certified_observation_window`
verifierade räknarställningar från samma nod med monotona tidsavstånd från
provstart. En ökning som kan ha inträffat i flera sekunder ger osäkra
sekundvärden. Ett oförändrat certifierat tillstånd kan belägga ett uppehåll.
`protocol.status` och CLI:ns förgrundsrapport visar
`certified_observed_monotonic_ns` för färska SDK-avläsningar tillsammans
med certifikathöjd, genesis och tillståndsrot. Använd samma nod och
anslutningsgeneration under fönstret. Upprepade rapporter med samma
avläsningstid är en enda mätpunkt.
Med `allow_boundary_brackets: true` får den första mätpunkten ligga före
fönstret och den sista efter det. `certified_deltas_within_window` anger
minsta och största möjliga ökning i själva fönstret. En ökning som korsar
en gräns räknas bara i den övre gränsen.

Den skiljer Gbit/s, Gib/s och GiB/s och räknar på länk, signerare/verifierare,
disk och minnesfönster. Exakta rationaltal visas som strängar. Resultaten är
villkorade kapacitetsscenarier, inte uppmätt TPS. Bytebaserade tak och estimat
från p95-servicetider redovisas separat; p95 ger ingen säker körtakt.
Okänd exekverings-/kvorum-
kapacitet får inte tolkas som obegränsad. Den ändrar inte provmotorns gränser
eller startar någon nätverkslast. Se arkitekturdokumentet för säkra återförsök
och långsamma enheter.

Det ändliga provet skapar två vågor med 24 signerade förslag och åtta
testtransaktioner per förslag, kontrollerar verkliga föräldralänkar och stänger
sin egen RAM-session. I TUI:ns `:`-fält finns `dag.start`, `dag.wave`,
`dag.status` och `dag.stop`; `dag.wave blocks=24 transactions_per_block=8`
använder samma motor som desktop. Status skapar inga nya block eller arbetare.
Olika engångskommandon delar ingen levande session.

Detta är fyra producenttrådar på en dator och ett experimentellt lager för
signerade förslag, inte nätverkskonsensus eller kanonisk finalitet. Gränserna
är högst 32 förslag, 512 transaktioner totalt per jobb och sju verkliga
föräldrar per förslag. Det finns inga riktiga tillgångar. Se
[DAG-protokollet och kvarstående arbete](../../knowledge/gg-parallel-dag.md).

Motorn är valfri. Installera/bygg den uttryckligen med dess separata verktyg:

```sh
python support/gg-consensus/install_toolchain.py --native-only
```

Se support/gg-consensus/README.md för leverantör, verifiering och plattformskrav.
Fyra separata CometBFT-validatorprocesser på **en dator och en operatör** är ett
lokalt testnät med statisk validatorlista, inte ett publikt decentraliserat nät.
Nycklar finns bara i nodsessionens RAM. TUI:n håller sin uttryckligt startade
session levande och stoppar endast sina egna noder när den avslutas. Separata
engångskommandon delar inte en levande nodsession. Ingen anslutning görs till
desktopens befintliga testnod eller en godtycklig RPC-port.

Ett ändligt funktionstest som startar och stannar sina egna fyra noder:

```sh
python gg-cli.py --command network.test --json
```

I helskärm: `1` wallet, `2` marketplace, `3` nätverk, pilar väljer rad och Enter
visar detaljer. `/` söker och `?` visar kommandon. Wallet: `a` bevaka, `n` skapa,
`e` mottagaradress, `f` förbered, `s` skicka granskad, `t` token, `k` backup,
`o` återställ fras eller äldre backup, `m` visa AI-ord privat och `g` exportera
krypterad frasåterställning. Marketplace: `l` växlar lokalt/publikt, `u` hämtar publik katalog
och `a` registrerar ett lokalt objekt. Nätverk: `p` startar, `x` stoppar, `v`
kör feltest och `b` mäter 32 verifierade överföringar. `q` avslutar.

## Filer, beroenden och källpaket

I den signerade monetära LAN-sessionen kan kommandot
`lan.financial_submit_file path=/absolut/sökväg/payments.json producer_index=0 transactions_per_block=5000`
dela den offentliga betalningsfilen i högst åtta egna block. Filens schema är
`gg.financial.signed-payments.v1`; kontosignaturer och nätverksankare kontrolleras.
Producentens lokala index måste tillhöra den egna skyddade nodprofilen.
Originalen lagras atomiskt före sändning. Ett förbrukat sändningsförsök
upprepas inte; vid förlorat svar undersöks det befintliga originalets
certifierade utfall. Kö- eller mempoolsvar innebär
inte att betalningarna utförts: använd SDK-certifierat kontotillstånd och
verifierade kvitton. Privata nycklar ska inte ingå i betalningsfilen.
Detta är ett begränsat privat LAN-flöde; kapacitetsmålet och publik drift är
fortfarande separata acceptanskrav.

Standard: `%LOCALAPPDATA%/GoldGoblins/gg-terminal` på Windows respektive
`$XDG_DATA_HOME/goldgoblins/gg-terminal` (eller `~/.local/share/...`) på POSIX.
`GG_TERMINAL_STATE_ROOT` och `GG_TERMINAL_DATA_ROOT` kan peka på egna privata
terminalmappar. Launchern sätter backendens sökvägar innan backend importeras.
Ärvda `GG_DESKTOP_*`-värden väljer inte desktopens tillstånd automatiskt.

Grundberoenden: prompt_toolkit 3.0.53, wcwidth 0.2.14, psutil 7.2.2,
PyCryptodome 3.23.0, bech32 1.2.0 och mnemonic 0.21. wcwidth 0.2.14 är ett avsiktligt fryst,
rent Python-hjul för portabilitet; det är inte den senaste wcwidth-versionen.
Installation använder `--no-deps` med den explicit deklarerade beroendelistan.
Inga Qt-/webbläsarpaket eller privata användardata ingår i terminal-ZIP:arna.

Källpaket skapas lokalt efter källfrysning:

```sh
python support/gg-cli/build_release.py --platform all --output-dir .runtime/gg-terminal-release
```

Byggaren använder en granskad fillista och vägrar oväntade backend-importer.
Den kopierar inga användarprofiler, `.runtime`, venvs, nycklar, tillståndsdatabaser
eller Go-binärer. Manifestet innehåller endast publika källfiler och deras
integritetsuppgifter. Alla plattformsarkiv innehåller samma programkod.

Den befintliga projekt-README:n anger [GoldGoblins/GG](https://github.com/GoldGoblins/GG)
som repository. Arkiven är förberedda för en GitHub-release men ingen publicering,
push eller uppladdning görs av dessa verktyg. En GitHub-kopia innehåller ändringen
först efter att projektägaren faktiskt har publicerat den.

Verifierade leverantörssidor:
[prompt_toolkit 3.0.53](https://pypi.org/project/prompt_toolkit/3.0.53/),
[wcwidth 0.2.14](https://pypi.org/project/wcwidth/0.2.14/),
[psutil](https://pypi.org/project/psutil/),
[PyCryptodome 3.23.0](https://pypi.org/project/pycryptodome/3.23.0/),
[solders 0.29.0](https://pypi.org/project/solders/0.29.0/).
### Externa signerare och skyddad överlämning

`examples/native_payment.py` kan skapa ett native-v7-original med en extern
signeringsfunktion. Funktionen får bara bytes att signera; privata nycklar
behöver inte lämnas till GG. Kodexemplet hanterar inte plånbokens lagring,
användarens betalningsgranskning eller ägarskapet över en nonce.

Den gemensamma Python-kärnan erbjuder nu `ExternalDocumentJournal` i
`backend.gg_external_payment_sender` och `OwnedLightExternalPaymentRelay` i
`backend.gg_external_payment_relay`. Journalen behåller det exakta signerade
originalet och synkar ett förbrukat sändningsförsök före första överlämningen.
Ett förlorat svar ger ett oklart utfall som ska undersökas med kvittobevis.
En ny nonce eller automatisk omsändning får inte användas som felåterhämtning.
Mottagarens lagringskvitto betyder inte att betalningen är `APPLIED`.

Anroparen måste äga en redan startad autentiserad `LightProtocolNode`, dess
profiler och en uttrycklig `OwnedPublicVerification`. Samma absoluta deadline
(högst 60 sekunder), samma verifierarinstans och journalens exakta
`cancellation`-händelse binds till hela betalningsförsöket. Konstruera adaptern
och anropa journalen inom verifierarens `activated()`-scope. Stäng först
adaptern och verifieraren, därefter journalen och den egna noden. Om stängning
ger `STOP_PENDING` ska de exakta resurserna behållas tills avvecklingen är
bekräftad. En vanlig adapterstängning lämnar den befintliga LIGHT-transporten
öppen; avbrott under ett osäkert IPC-anrop kan göra just den transporten
obrukbar. Den ersätts inte automatiskt.

Den nya journalens skydd mot filutbyte kräver för närvarande Windows.
På andra plattformar avvisas skapandet; detta begränsar inte befintliga
GG-CLI-konton eller det fristående kodexemplets format. Den nya adapterns
verkliga transport- och betalningsacceptans redovisas separat från källproven.
Den ersätter inte heller granskningen av LIGHT-nodens befintliga uppstarts-
och certifikathantering. Hjälparna ger ingen ny rösträtt, endpoint, automatisk
bakgrundskörning eller rätt att skapa en ny genesis.
