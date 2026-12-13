# GG CLI — Windows, Linux och Termux

En gemensam headless-kodbas med tre installationsvägar. Samma signerade
protokoll och samma CLI-kommandon används på dator och telefon. Ingen Qt,
webbläsare eller desktopinstallation behövs.

Detta är källkod med uttrycklig installation av beroenden, inte en fristående
EXE/APK. Repositoriet är `GoldGoblins/GG-CLI`; den fullständiga desktopkoden
för det gemensamma LAN-provet finns i [GoldGoblins/GG-W](https://github.com/GoldGoblins/GG-W).

## DAGoblin TESTNET

För den finansiella TESTNET-kedjan används **`protocol.*`** och en gemensamt
granskad signerad genesis. Välj en egen validator, full replika eller LIGHT-
klient. LIGHT verifierar bevis utan rösträtt. De äldre `lan.*`-proven längre ned är
separata testlägen. Nätverksvyn visar regelversionen från nodens verifierade
certifikat. En senare uppgradering använder samma signerade genesis.

Starta `python gg-cli.py` för den numrerade menyn och välj **Light** eller
**Vanlig nod**. Med ett redan sparat betrott nätverk går det också att köra
`python gg-cli.py --connect light` eller `python gg-cli.py --connect node`.
Båda lägena anpassar Go-samtidighet och minnesgränser efter enheten och
sparade resursinställningar vid anslutning. **Status** visar de gränser
som har verifierats. Windows tillämpar ett CPU-tak på nodens egna
nativeprocesser. På Linux och Termux styr CPU-inställningen den
automatiska Go-samtidigheten. Vanlig nod är en replika; mining och
rösträtt är separata val. Lägena behåller olika nodhistorik men samma wallet.
Ny enhet kräver betrott nätverksunderlag och egen skyddad identitet enligt
operatörsguiden. `--tui` visar den fullständiga terminalvyn. Desktop är en
annan presentation av samma kärna. Se [gränssnittskontraktet](knowledge/dagoblin-interface-contract.md).

Menyn har också betalning med granskning/godkännande, historik och separat
kvittokontroll samt walletregistrering/status. Registrering har noll
tokenavgift och ett lokalt engångsarbete efter nätverkets certifierade
aktivering av v8 eller senare regler. Den startar ingen fortsatt mining. Ingen uppgradering eller
ny genesis sker automatiskt. Se [registreringskontraktet](knowledge/dagoblin-wallet-registration.md).

Ny enhet förbereds med menyval 14. Värden exporterar betrodda offentliga filer
med 17 och parar eller tar bort enheten med 15 respektive 16. Menyval 18
återansluter samma sparade nätverk och wallets utan att upprepa betalningar.
Light har begränsade automatiska transportförsök; fullnodens historiksynkning
har sin vanliga livscykel. Menyval 19 och 20 ger bekräftad, tidsbegränsad
miningstart respektive stopp via samma protokollkärna som Desktop.
Light-poolarbete startas med 21 efter val av registrerad wallet, signerade
poolvillkor och körtid; 22 stoppar arbetet. Utbetalningar är pooloperatörens
ansvar och bevisas med separata betalningskvitton.
Menyval 23 hanterar egen pool, delning, inkomster och exakta skyddade
utbetalningsoriginal. 24 registrerar en egen producent; 25 hanterar offentliga
styrningsförslag och egna röster med nätverkets befintliga kvorumregler.
Vanliga fullnoder kan dela signerade producentcertifierade anslutningsfiler.
Desktop använder samma kommandon och verifieringsregler.

### Patch notes · 2026-12-13 · Kommandon utan nodstart och uppföljning av kvitton

- `python gg-cli.py --command help --json` visar kommandon och argument utan att
  starta terminaltjänsten. Enhetsplanering och granskning av genesis och
  bootstrap kan köras lokalt med standardinställningarna.
- En egen nod söker efter betalningskvitton på den senaste historiksidan
  vid uppföljning. En uttrycklig historiksökning går vidare till äldre sidor.
- Källpaketen för Windows, Linux och Termux delar nu textmaskering med
  skrivbordsappen utan att behöva ladda dess forskningsverktyg eller Qt.

### Patch notes · 2026-11-28 · Portabla bevis och betalningars arbetsfönster

- Konton och kvitton kan läsas mot samma valda certifikat på flera noder.
  Exporten inkluderar nödvändiga verifierade kommittéövergångar när de finns
  tillgängliga. `protocol.account_verify` kontrollerar ett exporterat
  kontobevis fristående med en betrodd nätverkspin och den begärda adressen.
- Signerade SDK-sidor kan exporteras mot samma slutcertifikat. Analysen räknar
  ett identiskt block i gränsen mellan två sidor en gång.
- Mining och arbetsförnyelse kan upptäcka redan före hashningen när
  inlämningsbudgeten inte räcker ens för minsta möjliga giltiga anrop.
  Köstatus visar vilken betalning som väntar.

### Patch notes · 2026-11-28 · Signerade köbetalningar och SDK-historik

- Öppna **Betalningar / kvitton** och tryck `g` för att granska nästa
  signerade betalning i producentens kö. Sändningen kräver en bekräftelse
  och kvittot följs upp med originalets transaktions-ID.
- En vilande manuell Light-reläkö för en annan avsändare kan dela producent
  med den lokala kön. Pågående arbete och signeringsreservationer har företräde.
- Inkluderingsanalysen använder signerade SDK-headerfönster för att skilja
  certifierade höjder utan betalningar från luckor i den observerade historiken.

### Patch notes · 2026-11-28 · Betalningskö och arbetsfönster

- Noden kan kontrollera en tillfälligt otillgänglig epokföregångare igen på
  samma certifikathöjd. Nya betalningsbatcher dimensioneras efter det
  verifierade arbetsfönstret vid lokal produktion och poolproduktion.
- En redan signerad betalning som står näst i kön kan granskas med
  `protocol.payment_prepare` och argumenten `profile` och
  `queued_transaction_id`. Granska originalet och bekräfta med
  `protocol.payment_confirm` och det returnerade `review_id` i samma körande
  tjänst. Walletsignaturen bevaras. Om sändningssvaret saknas kan du följa
  upp med `protocol.payment_status` och verifierade kvitton.

### Ändringar i den här uppdateringen

- Betalningar från skyddade konton granskas före bekräftelse. Light skickar
  det signerade originalet via den autentiserade reläanslutningen. Inlämning
  och verifierad inkludering visas som skilda tillstånd.
- Producenten kan förnya arbetsbeviset när arbetsfönstret har flyttats.
  Betalningarna, signaturerna och avgiftsgränserna bevaras. En granskad
  manuell förnyelse använder `protocol.work_renew_review` och
  `protocol.work_renew_confirm`.
- Ett tidsatt miningjobb kan välja flera ägda producentplatser med
  `protocol.mine_start`. En lokal betalningskö och en aktiv reläkö kan
  arbeta samtidigt inom samma resursbudget. `protocol.scan_inclusion`
  kan användas för att kontrollera verifierad inkludering.

Efter Pythoninstallationen kan installation och lokal status kontrolleras:

```text
python gg-cli.py --check --json
python gg-cli.py --json --command protocol.status
```

Kontrollen startar inga noder och laddar inte ned något. En versions- och
källverifierad nativekärna behövs utöver Pythonberoendena. Den installerade
kärnan hos samma användare kan återanvändas på en desktopdator. Terminalens
UI-/wallettillstånd är separat; skyddade DAGoblin-profiler använder enhetens
gemensamma profillager och dess ägar-/signerarlås. På en ny enhet med rätt byggförutsättningar
görs kärnbygget uttryckligen:

```text
python support/gg-consensus/install_toolchain.py --native-only
```

Bygget kan hämta versionsbundna beroenden. Linux/Termux behöver Go med minst
versionen i `support/gg-consensus/toolchain.json`. Android/arm64 är
experimentellt; en käll-ZIP eller korskompilering bevisar inte att den
aktuella versionen har körts på en fysisk telefon.

Följ [operatörsceremonin](knowledge/dagoblin-protocol-operators.md) för lokala
skyddade profiler, granskad genesis, väljares acceptanser, bootstrap och
klient-/relaykort. En plan skapad av `protocol.start_plan` kan sedan köras
under ett ändligt foregroundprov:

```text
python gg-cli.py --foreground --duration-seconds 60 --command "protocol.run path=ceremony/my-run/run.json"
```

Behåll noden och ge fler kommandon i samma terminalsession:

```text
python gg-cli.py --interactive --view network --command "protocol.run path=ceremony/my-run/run.json"
```

Tryck `:` för kontots öppna-/granska-/signera-kommandon. Granskningsavsikten
lever i samma process. Separat krypterade profiler kan öppnas individuellt:
starta med `--interactive --command "protocol.owner_open profile=MyOwner"`,
öppna sedan validator/konto med `:protocol.validator_open` respektive
`:protocol.account_open` med deras egna `profile=...`, och kör till sist
`:protocol.run path=ceremony/my-run/run.json`. En färsk portabel `protocol.run`
använder annars ett gemensamt upplåsningsflöde för planens profiler.
Lösenord matas dolt och hör aldrig hemma i kommandon eller historik.

En redan installerad kärna kan väljas med miljövariabeln `GG_CONSENSUS_TOOLS`
(absolut verktygskatalog). Versions-, käll- och binärkontrollerna kvarstår.

Kör skyddade profilkommandon i en riktig terminal utan `--json` när dold
lösenordsinmatning eller bekräftelse behövs. Hemligheter hör inte hemma i
argument eller överförda filer. Ctrl+C eller tidsgränsen stoppar den egna
runtimeprocessen och bevarar profiler/historik. Ett nytt engångskommando
styr inte en redan körande session. En lyckad kökvittens är inte ett
betalningskvitto; kräv SDK-verifierat `APPLIED` och kontobevis.

Signerade `127.0.0.1`-adresser gäller bara samma dator. Nästa dator eller
telefon behöver en uttrycklig nätverksceremoni med riktiga adresser och egen
skyddad identitet, inte redigerad bootstrap eller kopierade privata profiler.
Historiska fysiska LAN-prov nedan gäller den äldre provvägen. Den aktuella
nativeklientens verifiering per plattform beskrivs separat.

## Hämta koden

Klona repositoriet eller hämta och packa upp dess käll-ZIP. Följ sedan rätt
installationsväg från repots huvudmapp. Python **3.10 eller senare** behövs.
Installationskommandot laddar uttryckligen ned de exakt versionslåsta
Pythonberoendena från PyPI till en privat miljö för den aktuella användaren.
Det använder inte global pip, sudo eller administratörsrättigheter.

### Windows

Installera Python 3.10+ om det saknas och öppna PowerShell i repots mapp:

```powershell
.\install\windows.cmd --check
.\install\windows.cmd --launch
```

`--check` visar bara planen. Det andra kommandot installerar beroendena och
öppnar CLI med den installerade miljöns exakta Python, även om datorn också
har andra Python-/desktopmiljöer. Om `py` saknas används `python`.

### Linux

Python, pip och venv ska finnas från distributionens egna paket. Därefter:

```sh
sh install/linux.sh --check
sh install/linux.sh --launch
```

Installationen kräver inte root. Om ett versionslåst beroende behöver byggas
från källkod behövs plattformens vanliga C-kompilator och byggverktyg.

### Android med Termux

Öppna Termux och installera vid behov dess egna Python-/byggpaket:

```sh
pkg install python python-pip clang make
sh install/termux.sh --check
sh install/termux.sh --launch
```

Kör skriptet med `sh` som ovan; en vanlig Linuxsökväg för shebang krävs inte.
Termux är Android/Bionic. En lyckad Windows-/Linuxinstallation bevisar inte
att alla dess Pythonberoenden fungerar på varje telefon. Den första fysiska
telefonen har anslutit i LAN-provet, men ett komplett tokencirkelprov är
fortfarande inte godkänt.

Alla tre skript är tunna anrop till samma `install.py`. `--launch` öppnar CLI,
men startar ingen nod. Utelämna flaggan om du bara vill installera miljön.
Installation och användardata ligger utanför repot; inga privata nycklar eller
inloggningar ingår i källpaketet. Det valfria Solana-SDK:t installeras bara
med `--wallet-signing` och behövs inte för LAN-noden.

## Första kontrollen

```text
python gg-cli.py --json --command network.readiness
python gg-cli.py --json --command lan.status
```

Använd `python3` om det är tolkens namn. En statusläsning skapar inga
identiteter och startar ingen nätverksnod. `network.readiness` redovisar
skillnaden mellan privat LAN-prov och ett ännu inte färdigt publikt nätverk.

## Windows → Linux → telefon

Windows kan vara koordinator i GG AI Desktop → DAGoblin → LAN, eller i en
interaktiv CLI-session. Koordinatorn sparar en **publik bootstrapfil** som
kopieras till Linux och telefonen. Filen innehåller koordinatorns publika
identitet och endpoint, inga privata nycklar.

Linux ansluter exempelvis så här från paketets mapp:

```sh
python3 gg-cli.py --foreground --command "lan.start label=Linux allow_dag_transactions=true auto_produce=false" --bootstrap-file gg-lan-bootstrap.json
```

I Termux används `python` och `label=Termux`. `--invite-out` behövs inte
för automatisk annonsering. Den egna LAN-adressen väljs automatiskt.
Varje peer annonserar sin signerade publika inbjudan till koordinatorn;
Windows granskar de två kandidaterna och godkänner den gemensamma sessionen.
Ingen manuell IP-letning behövs när klienterna väl har startats.

Välj också `profile=LinuxNode` vid första `lan.start` för krypterade egna nycklar
och beständig verifierad historik. Efter stopp används
`python3 gg-cli.py --foreground --command "lan.resume profile=LinuxNode"`.
Samma profil behåller identitet, signerad roster, konton och nästa sekvens;
gamla produktionsjobb återupptas inte. Linux/Termux begär profillösenord dolt i
terminalen. Windows använder DPAPI. Lägg aldrig lösenord i argument eller
bootstrapfiler. Profiler är lokala per apparat och skrivs inte över. LAN-adress
och port förblir bundna till den signerade sessionen. Utan profil fortsätter
det tidigare RAM-läget med ny parning efter omstart. Detta är en ändlig privat
LAB-journal, inte kanonisk DAG-finalitet eller obegränsad produktionslagring.

`node_role=replica` vid första start väljer en full verifierande replika med
avstängd blockproduktion. Rollen är signerad, kontrolleras vid admission och
återställs med profilen. Standardrollen är `producer`. Full replika innebär
verifiering av mottagen historik och är inte en DAG-lättklient eller en
konsensusvalidator. Andra noders egna produktionsjobb fortsätter oberoende.

Detta val gäller signerade, icke-finansiella testtransaktioner **i DAGoblin-
blocken**. Alla tre behöver uppdaterad kod och uttryckligt deltagarval före
ny parning. Windows väljer DAG-testtransaktioner i LAN-dialogen och kör sedan
ett tidsbegränsat prov där samma graf visar verkliga block, föräldralänkar,
verifierade DAG-TX och mättider. Motsvarande kommandon i en interaktiv
koordinatorsession är:

```text
lan.session_create distribute=true enable_dag_transactions=true
lan.dag_stress_start duration_ms=10000 transactions_per_block=16 interval_ms=100
lan.dag_stress_stop
```

Backend annonserar den aktuella testprofilens gränser. De är programgränser,
inte uppmätt hårdvarukapacitet. Tusentals TX/block och flera hundra block/s är
ett framtida prestandamål. Lokal validering och autentiserat gemensamt
bekräftat resultat redovisas separat; inget prov ger kanonisk finalitet.
Den äldre `allow_test_tokens`-/`lan.circle_start`-vägen är en separat
kvittoledger och väljs inte samtidigt med DAG-testtransaktionsläget.

En separat engångsprocess styr inte en redan körande CLI-process. Använd
samma interaktiva sessions `:`-fält för `lan.*`-kommandon. Foregroundläget
visar status tills Ctrl+C och städar bara sina egna trådar och socketar.
Efter processomstart krävs ny parning. Befintliga exportfiler skrivs inte över.

`allow_test_tokens=true` är ett uttryckligt tillval för det privata
GG-LAN(TEST)-provet. Windowskoordinatorn ska också startas med detta tillval
(eller motsvarande kryssruta i Desktop). När alla tre kandidater granskats
kan samma interaktiva koordinator-session köra:

```text
lan.session_create distribute=true enable_test_tokens=true
lan.circle_start duration_ms=10000 batch=1 amount_atomic=1000000
```

`lan.circle_stop` avbryter provet. Varje apparat signerar själv; koordinatorn
ordnar testöverföringarna och signerar kvitton som alla tre verifierar.
Saldon och nonce är exakta heltal. Dessa testtokens saknar ekonomiskt värde
och är inte kanoniskt finaliserade DAG-transaktioner. Provet begränsas till
högst 60 sekunders gemensam arbetsbudget och en fast kvittokvot, följt av
högst en sekund för avstängningsmeddelanden. Verkligt uppmätt TX/s rapporteras
separat från block-/förslagshastigheten och bildfrekvensen.

Börja direkt efter ny parning med batch **1** i **10 sekunder**. Automatisk
förslagsproduktion är avstängd under parning/tokenprov; startkommandot anger
`auto_produce=false`. Befintliga ändliga sessions-/transportkvoter är kvar.
Höj därefter uttryckligen upp till
batch 16 när alla tre bekräftar samma kvittokedja och kompletta varv. Desktop
har motsvarande kontroller för batch 1–16 och längd 1–60 sekunder. En felkod
eller saknad slutkvittering betyder ett ofullständigt prov, även om verkliga
signerade överföringar redan hunnit bokföras. Felaktiga prov räknas inte som PASS.

Vid uppdatering: stoppa den egna peeren med Ctrl+C, kör `git pull`, starta
om och para alla tre igen med en ny publik bootstrap. Hämta även uppdaterad
GG-W på desktopdatorerna; en separat engångsprocess uppdaterar inte kod i en
redan körande nod.

[Hela CLI-handboken](support/gg-cli/README.md) ·
[LAN-provet](knowledge/dagoblin-lan.md) ·
[Protokoll- och lanseringsgränser](knowledge/dagoblin-launch-readiness.md)

## Verifierad omfattning

Windowskontrollerna använder disponibla lokala processer och isolerade
testdata. Tre loopbackprocesser är inte tre verifierade fysiska enheter.
Det första observerade Windows/Linux/Termux-provet registrerade 16 signerade
testöverföringar men avbröts med fel före ett komplett varv. Koordinatorns
saldon var då Windows 984, Termux 1016 och Linux 1000 GG-LAN(TEST); detta är
inte ett påstående om den senare sessionens aktuella saldon. Detta är
ett partiellt resultat, inte ett godkänt tokencirkelprov. Efter denna
källuppdatering återstår full omstart, ny parning och ett nytt fysiskt prov.

Publikt testnät och huvudnät är inte aktiverade av en installation. CLI delar
de gränser och den status som den aktuella backendkoden faktiskt rapporterar.
