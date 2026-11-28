# DAGoblin: eget testnät på den här datorn

Detta är vår DAGoblin-kedja: protokoll v7 och den installerade, versionsbundna
CometBFT-kärnan. Fyra riktiga validatorprocesser delar en signerad TESTNET-
genesis och separata skyddade ägar-, validator- och governanceprofiler.
Fyra processer på samma dator är ett fysiskt felområde.

Den separata Hardhat/EVM-demonstrationen under `TESTNET` är en annan funktion.
Nätet visas i den befintliga grafen under **CRYPTO → NÄTVERK → DAGoblin/DAG**.
Ingen extra panel tillförs. De fyra ägda testnoderna grupperas automatiskt och
en faktisk nodkälla visas; fyra repliker summeras aldrig till nätverkstrafik.
Uttryckligt källval och en redan ägd LAN-nod har företräde. Efter stopp kan en
begränsad historisk graf visas, tydligt märkt som äldre data utan aktuell kontakt.

## Starta, kontrollera och stoppa

- CLI-kommandot **start** återöppnar samma skyddade profiler och samma genesis.
  Saknas nätet förbereds en ny separat lokal testmiljö. Befintliga andra
  användarprofiler skrivs inte över.
- CLI-kommandot **probe** använder en uttrycklig signerad betalning på 1 000 000
  testenheter från den första nodens governancekonto till det andra. Ett enda
  begränsat arbetsprov producerar just det blocket. Resultatet räknas som lyckat
  först efter verifierat `APPLIED`-kvitto samt saldo- och noncebevis.
- CLI-kommandot **stop** avbryter arbete och stänger de ägda noderna. Väntande godkännanden
  och gamla köade starter får inte starta nätet efter stoppet. `STOP_PENDING`
  betyder att stoppet fortfarande pågår; det är inte ett färdigt stopp.

Assistentens skrivande/nätverksskapande åtgärder använder programmets vanliga
ja/nej-fråga i chatten. En manuellt ifylld testbetalning granskas däremot i
betalningsrutan: **Skicka → granska mottagare och belopp → Godkänn → kvitto**.
Rutan använder samma flytande Ledger-ram som Wallet/Settings, utan modal
skärmtoning eller blockering av chatten. Granskningen reserverar bara ett
osignerat utkast. Bekräftelsen gäller exakt det utkastet och kontrollerar på
nytt källa, nonce och körning; dubbelklick ger ingen extra sändning. Efter
omstart återställs bara den befintliga begärans identitet för kvittokontroll,
aldrig dess godkännande. **Kontrollera kvitto** följer samma begäran utan ny
signering. Stopp är en direkt frigöring av redan ägda resurser.

CLI från projektroten använder den installerade Pythonmiljön:

```powershell
.\gg-local-testnet.cmd status
.\gg-local-testnet.cmd start
.\gg-local-testnet.cmd probe
.\gg-local-testnet.cmd live
# new-live kräver att föregående live-serie är helt avslutad:
.\gg-local-testnet.cmd --count 20 --interval-seconds 5 new-live
.\gg-local-testnet.cmd stop
```

CLI returnerar publik JSON-status och begär åtgärden utan att blockera
under hela starten. Följ `status` tills `RUNNING` och fyra aktuella, certifierade
noder visas. Ett start-ACK är inte bevis för fungerande konsensus.

På andra Python-plattformar är motsvarande ingång `python3 gg-local-testnet`.
Det är en gemensam kodväg; fysisk Linux-/telefonkörning har inte verifierats av
det lokala Windowsprovet. Skyddad profilinmatning på andra plattformar följer
deras befintliga synliga upplåsningsflöde.

### En separat CLI-validator på den befintliga kedjan

Välj ett ledigt validatorindex i den installerade testnätsprofilen.
`testnet_root` pekar på den absoluta testnätskatalogen och låter den
fristående CLI:n behålla sitt eget övriga användartillstånd. Kärnan jämför
den angivna genesis med den signerade topologin och öppnar bara den valda
profilen. Exemplet använder nod B med index 1 och en tidsbegränsad session.

```powershell
$testnetRoot = Join-Path $env:LOCALAPPDATA 'GoldGoblins/gg-ai-desktop/dagoblin-local-testnet'
$pin = Get-Content -LiteralPath (Join-Path $testnetRoot 'public/pin.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$startCommand = "protocol.local_validator_start index=1 expected_generation=0 genesis_hash=$($pin.genesis_hash) testnet_root='$testnetRoot'"
.\gg-cli.cmd --interactive --view network --duration-seconds 120 --command $startCommand
```

## Vad som bevaras

### Synligt ändligt liveprov och adresser

`gg-local-testnet.cmd live` beställer ett separat journalfört prov med normalt
60 betalningar och fem sekunders mellanrum inom hjälparens befintliga
15-minutersgräns och uttryckligt valda diskbudget (512 MiB som standard).
CLI kan uttryckligen välja `--count` 1–100 och
`--interval-seconds` 1–30; det planerade spannet får vara högst 840 sekunder.
Varje betalning är 1 000 000 atomära testenheter mellan två av testnätets
skyddade konton. Endast native-verifierat `APPLIED` tillsammans med aktuella
kontobevis ökar räknaren. Tomma block eller fyra kopior av samma kedja räknas
inte som extra betalningar.

Liveprovet använder sin egen `live-workload.json`; det gamla engångsprovet
och dess kvitto återanvänds inte för att skapa ny trafik. En avslutad begäran
verifierar samma sparade betalningar vid omförsök och skapar ingen ny serie.
Ett separat **new-live** beställer uttryckligen en ny serie på samma kedja.
Den avslutade föregångarens exakta journal arkiveras först; nya filnamn,
nästa konto-nonce och nya transaktions-ID:n används. En ofullständig serie
får inte ersättas med en ny. Arkivgränser stoppar arbetet utan att radera historik.

Ett avbrott med okänt signerings-/utförandeutfall kräver granskning.
`recover` kan verifiera att ett sparat original redan är `APPLIED`. Ett säkert
första sändningsförsök kräver beständigt bevis för att inget försök gjorts.
Redan försökt eller okänd sändning får inte återsändas automatiskt; ett nytt
miningbevis eller en omstart återställer inte sändningsspärren. Markeringen
sparas före transport. Ett avbrott mellan markering och transport kan därför
kräva manuell utredning även om inget paket hann lämna processen.
Inga profiler, noncer, signaturer eller genesis nollställs som återställningsmetod.

Efter en lång paus räcker ett historiskt certifikat inte för att signera nytt.
Nätet måste först ge ett nytt verifierat certifikat och dess protokollklocka
hinna ikapp. Gränsen skyddar mot ett nytt blocks tidsstämpel framför den
verifierade nätverkstiden. Historiska bevis fortsätter vara historiska under
uppvärmningen; UI visar synkronisering i stället för aktuell signering.

Kontoadresser visas som `0x` följt av den kompletta 64-teckens nyckeln.
Inmatning med detta prefix normaliseras före granskning. Det interna
64-teckensformatet, nycklar, signerade dokument och genesis behålls exakt.
Dessa 66-teckensadresser är DAGoblin-adresser. Ethereum har ett annat
adressformat och kräver separat kompatibilitet; se
[Ethereum-konton](https://ethereum.org/developers/docs/accounts).

Den befintliga DAG-vyn kan visa de riktiga noderna automatiskt eller genom sin
källväljare. Verifierade
`PAYMENT_APPLIED`-händelser visar `0x`-avsändare/mottagare; de skapas efter
verifiering och ändrar inte kedjans räknare. Den separata experimentvyn med
åtta lokala producenter är ett annat arbetsfall. CLI och Desktop använder
samma backend; fönstrets layout ändras inte för betalningsprovet.

Nätet lagras i en separat privat arbetskatalog under GG:s användartillstånd,
`dagoblin-local-testnet`. Krypterade profiler ligger under dess egna `data`-
träd; den publika operatörsceremonin ligger i `public`. Den kontrollerande
hjälpprocessen äger nycklar/leases och de fyra nativeprocesserna. Desktop
läser publika observationer och öppnar inga extra validatorer.

En omstart får inte skapa nya nycklar, ny genesis, nollställa signerhistorik
eller radera ofullständiga filer i smyg. Förlorade, ändrade eller partiella
profiler kräver uttrycklig hantering. Återupptagning validerar alla signerade
publika dokument, loopbackendpoints, profiler, peer-identiteter och startplaner.
Automatisk mining, pooler och extra relayjobb finns inte i startplanen.

Överföringsprovet är idempotent per lokal miljö. Ett nytt klick efter ett
lyckat prov verifierar färska bevis för samma betalning. Efter ett avbrott
bevaras samma autentiserade signerade original och samma identifierade core.
Saknas säker evidens visas granskningsbehov; en ny betalning signeras inte
automatiskt som ersättning. Kärnans nonce-regler förhindrar dubbelt monetärt
utförande. Klientens sändningsspärr är ett separat skydd och utlovar inte att
peer-gossip bara överför varje transaktion en gång.

## Hälsa och resursram

- Fyra aktuella, anslutna och certifierade noder: `RUNNING`.
- Tre: `DEGRADED`; den oförändrade kommitténs kvorum kan fortfarande nås.
- Två: `WAITING_FOR_QUORUM`; lägre kvorum har inte införts.
- Historiska certifikat märks separat från aktuell kontakt. En gammal
  statusfil eller död hjälpprocess får inte se ut som ett levande nät.

Den aktuella provramen är högst **900 sekunder** per start och normalt **512 MiB**
tillstånd, med minst 10 GiB ledig disk. En växande befintlig kedja får vid en
ny start uttryckligen ges **1 GiB** eller högst **2 GiB**, exempelvis
`gg-local-testnet.cmd --max-bytes 2147483648 start`. Det behåller samma genesis,
profiler och historik; ingen pågående budget höjs automatiskt. Anslutningsvyn
föreslår en startbudget utifrån senast uppmätt tillstånd och visar den på
startknappen. Välj en annan budget i samma fält vid behov. Desktop kontrollerar
lagringen före godkännandet. Startkommandot kontrollerar gränsen på nytt före
köning, och godkännandet gäller budgeten som visas för användaren.
Detta är en ändlig provbudget, inte protokollets kapacitet eller ett nytt
acceptansresultat. Testernas separata scratchbudget ändras inte.
Gränserna kontrolleras under drift;
de är inte en operativsystemsgräns för alla filskrivningar. Nödvändig aktiv
historik bevaras när nätet stoppas. Ingen oändlig bakgrundsmining aktiveras.
Nätet stannar automatiskt när körtiden löper ut och kan därefter startas igen
med samma profiler genom den kontrollerade vägen.

LOW-resursprofilen begränsar varje primär nativeprocess till 512 MiB, varav
Go-heapens 256 MiB ingår. Det är inte ett sammanlagt RAM-löfte för datorn;
Python, GG och eventuella korta verifieringsprocesser tillkommer.

## Desktop och separat CLI på samma dator

Den 18 november verifierades en betalning från Desktop till en separat full
CLI-replika på den befintliga genesisen. Den lokala resultatfilen
`GUI-FULL-CLI-PAYMENT-RESULT-2026-11-18F.json` redovisar verifiering under
drift och efter kall återstart. Resultatet här bygger på den sparade rapporten.

CLI kör i en egen synlig terminal med samma användares observationslagring.
Desktop visar den uttryckligen valda nodkällan i den befintliga DAG-vyn;
räknare summeras aldrig mellan repliker eller klienter. Se
[operatörsguiden](dagoblin-protocol-operators.md) för ändlig interaktiv start
och kontokommandon i samma session.

En separat provkörning i båda riktningarna ska verifiera en ny
finansieringsbetalning till CLI-kontot och en ny betalning tillbaka.
Båda sidor ska oberoende verifiera samma genesis,
`APPLIED`-kvitton och kontobevis vid samma certifierade höjd och tillståndsrot.
Efter stopp och kall återöppning ska samma kvitton, saldon och noncer kunna
verifieras utan ny sändning. Genesis får inte göras om och tidigare signerade
transaktioner får inte skickas igen som testtrafik.

Hjälparens interna `CLIENT_*`-åtgärder är begränsade kontroller för detta lokala
acceptansprov. De startar ingen publik wallet-tjänst och ändrar inte den
signerade bootstrapen eller den befintliga väljarkommittén. Ett lyckat prov
skulle visa lokal samverkan; fysisk mobil-/flerdatorkörning, kapacitetsmålen,
publik säkerhet och mainnet kräver fortfarande egna verifierade prov.

## Verifierat lokalt den 12 november 2026

Ett riktigt fyrprocessnät startade och gav verifierade konsensuscertifikat.
Den fjärde validatorn stoppades. De tre återstående certifierade det enda
testbetalningsblocket: mottagaren fick exakt 1 000 000 enheter, avsändarens
nonce gick 0 → 1 och kvittot var `APPLIED`. Avbrott i den nya kontrollvägen
återhämtades med samma signerade original utan en andra betalning.

Den fjärde noden återanslöt. Hela nätet stoppades och startades kallt med samma
genesis och exakt samma publika topologi. Alla fyra återkom med certifikat;
färska konto- och kvittobevis verifierade samma tillstånd och nonce 1.

Provet påvisar lokal funktion och beständighet på denna Windowsdator. Det
är inte ett test av fyra fysiska felområden, strömavbrott, publik säkerhet,
5000 TX/block, hundratals block/s eller mainnetberedskap. Dessa separata
acceptanskrav i leveranskontraktet har inte markerats färdiga.

## Nästa dator eller mobil

Den här miljön binder signerade endpoints till **127.0.0.1**. Att kopiera eller
redigera adresserna gör den inte till ett LAN-nät. Nästa steg är en uttrycklig
LAN-/relay- och klientceremoni med verkliga adresser, egen skyddad identitet
på varje enhet och samma granskade nätverksunderlag. Telefonens LIGHT-roll
är skild från en validator och behövs inte för de fyra väljarnas kvorum.

Se [operatörsguiden](dagoblin-protocol-operators.md). Endast avsedda publika
bootstrap-/inbjudningsfiler överförs där. Privata profiler och nycklar ska inte
kopieras till telefonen eller läggas i chatten.

## Tomgång och förlustfri loggkomprimering

Den uppdaterade kärnan väntar på nytt arbete med en tomgångstimer på en sekund.
Denna periodiska tomgångstakt håller den certifierade protokollklockan aktuell
för befintliga betalnings- och miningkontroller. Efter arbete behålls de
bevisblock som krävs för certifiering och ett ändligt kommittébyte; enbart
klockändringen i ett tomt bevisblock skapar ingen fortsatt omedelbar blockkedja.
Mempoolen väcker konsensus direkt vid nytt arbete, utan att invänta timern.
Ensekundstimern är därför inget tak på transaktioner eller block under arbete.
Detta ändrar inte historiska transaktioner, tillståndshashar eller full verifierad
replay. Tomgången är begränsad, inte helt blockfri.

Färskhet räknas från den SDK-verifierade signerade headerns tid
(`certificate_time_ns`). Applikationens protokolltid (`certified_time_ns`) hör
till det certifierade tillståndet en höjd tidigare och behålls separat.
En ny avläsning gör aldrig en gammal header färsk. Mining och sändning måste
fortfarande passera sina kontroller av epoch, arbetsankare och återstående
arbetsfönster; en färsk header ersätter inte dessa kontroller.

`gg-local-testnet storage-review` granskar de fyra stoppade nodernas verkliga
SDK-/applikationstillstånd och WAL med den verifierade native-kärnan.
`gg-local-testnet storage-apply` utför den valda granskningen; samma funktioner
finns i anslutningsrutan som **Granska lagring** och **Komprimera granskad logg**.
Desktop använder vanligt chattgodkännande för den exakta granskade operationen.
`gg-local-testnet storage-cancel` avbryter mellan säkra steg.

Endast en avslutad sammanhängande loggprefix får ersättas med förlustfria,
hashverifierade gzip-original utanför native-katalogen. Den nödvändiga
ENDHEIGHT-markören och hela efterföljande rålogg, inklusive senaste slutna fil
och huvudfil, bevaras. Genesis, signerade transaktionsoriginal, SDK-databaser
och validatorns signeringstillstånd ändras inte. Osäkra eller ofullständigt
återhämtade tillstånd avvisas; ingen saknad markör uppfinns.

Operationen håller befintliga start-/profillås, är begränsad till 300 sekunder
och högst 32 MiB övergående filinnehåll per segment. Ett varaktigt förlopp per
fil möjliggör återhämtning efter avbrott; hela satsen påstås inte vara atomisk.
Komprimeringen bevarar information. En Merkle-rot eller cache ger däremot inte
i sig rätt att hoppa över historisk validering. Read-only-granskningen är
uttryckligen inte ett nytt konsensuscertifikat eller en driftbehörighet.
