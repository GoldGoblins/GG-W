# DAGoblin: samma kärna, två presentationer

Användarens beslut den 14 november 2026: CLI är nätverkets grund. GG AI
Desktop är ett valfritt gränssnitt ovanpå samma kommandon. En vanlig användare
ska kunna ansluta och använda nätverket med knappar, Enter eller numrerade
menyval, utan att behöva AI, interna sökvägar eller handskrivna anslutningsplaner.

## Gemensamma regler

- Nätverksfunktioner implementeras i det gemensamma Python-/CLI-kommandolagret.
  Desktop presenterar resultatet; det får inte ha egna regler för signering,
  noncer, kvitton, mining, wallets eller konsensus.
- En knapp eller ett menyval ska genomföra hela det valda arbetsflödet. De
  detaljerade operatörskommandona kan finnas kvar för avancerad användning.
- Manuella betalningar granskas och bekräftas i det aktuella gränssnittet.
  Assistentens åtgärder följer den befintliga uppgiftsbundna godkännandekanalen.
  Inget automatiskt återförsök får skapa eller skicka en ekonomisk transaktion.
- Samma befintliga genesis, skyddade identiteter, original och historik används.
  En anslutningsreparation skapar aldrig en ny kedja eller ersättningsnycklar.

## Anslutning

**Anslut** ska hitta en fungerande anslutning till det valda nätverket och visa
ett begripligt fel om ingen fungerar. Automatik får använda sparade signerade
anslutningskort och kända, betrodda bootstrap-källor för samma genesis. Ett
osignerat fynd får inte välja nätverk eller ersätta dess förtroenderot.

En sparad endpoint eller gammal statusfil bevisar inte kontakt. Anslutningen
ska autentiseras och aktuella SDK-verifierade uppgifter ska finnas innan den
visas som ansluten. Föråldrade endpoints prövas inte som om de vore aktuella.
Återanslutning av observationskanalen får inte återköra betalning, registrering
eller annat signeringsarbete.

## Två enkla nodval

- **Light** använder klientens befintliga verifieringsväg och begär relevanta
  bevis, utan att automatiskt börja minea, producera block eller rösta.
- **Vanlig nod** använder rollen `REPLICA`. Validering med rösträtt kräver den
  separata kommittéprocessen; mining och blockproduktion startas uttryckligen.

Båda valen ska dimensioneras efter datorns eller mobilens resurser och
användarens inställningar. Ett rollval får inte tyst ändras för att kringgå ett
resursproblem. Anpassningen ändrar lokalt resursutrymme och arbetstakt, inte
konsensusregler eller verifieringskrav. Kapacitetsmålet är fortfarande
200–300 block/s × 5000 unika utförda TX/block; en resursprofil bevisar ingen TPS.

## Vad som finns i koden och vad som återstår

`protocol.device_plan` är ett gemensamt läsande kommando för dimensionering av
CPU, trådar och minne. Desktop-adaptern anropar samma dispatcher. Operatörens
`protocol.start_plan` kan skriva samma beräknade resursprofil i både LIGHT-
och REPLICA-inställningar genom `device_limits` i sina interna alternativ.
Planen är en begäran; SDK READY och den befintliga OS-policyn visar vad som
faktiskt tillämpades. Processens minnesgräns är inte en minnesreservation.

`protocol.connect` använder den gemensamma katalogen över signerade
nätverksunderlag. Light prövar sparade signerade relaykort för samma genesis;
vanlig nod använder bootstrapens P2P-adresser. Saknad konfiguration eller flera
nätverk kräver ett uttryckligt val. Det finns ingen publik katalogtjänst eller
automatisk tillit till osignerade nätverksfynd.

CLI öppnar en numrerad meny vid vanlig start i en terminal. `--menu` väljer den
uttryckligen; `--connect light` respektive `--connect node` ansluter direkt.
`--tui` öppnar den mer detaljerade terminalvyn. Desktop visar samma kommandon
i en flytande Ledger-ruta utan skärmtoning. Resursinställningar sparas och
dimensioneras mot aktuell enhet vid nästa anslutning. De ändrar inte en redan
körande process i efterhand.

Lägena har skilda beständiga nodprofiler men samma ägare, wallet och genesis.
Light-lägets höga verifierade fjärrcertifikat får aldrig behandlas som om en
fullnod redan lagrat motsvarande lokala kedjehistorik. Fullnoden synkar därför
sin egen lokala databas; ursprungliga profiler, certifikatgolv och nonce-skydd
behålls. Gamla kataloger utan explicit ursprungligt nodläge uppdateras från
sin befintliga startplan, aldrig genom gissning eller sänkta säkerhetsgränser.

En process som svarat READY visas inte som ekonomiskt redo förrän aktuell
SDK-verifiering och kontobevis slutförts. Sparad kontakt är inte livekontakt.
Riktigt lokalt byte mellan vanlig CLI-nod och Light har verifierats mot samma
wallet och befintliga kedja. Fysisk mobilkörning, publik upptäckt och
kapacitetsmålen kräver separata prov. Nya wallets utan registreringsavgift
kräver den certifierade v8-regeln i `dagoblin-wallet-registration.md`.
Den har aktiverats på den befintliga lokala testkedjan; varje anslutning måste
fortfarande verifiera sin egen aktuella policy.

## Första start på en ny enhet

CLI-menyval 14, **Lägg till nätverk / ny enhet**, och nätverksrutans motsvarande
val använder samma `protocol.join_review`, `protocol.join_confirm` och
`protocol.join_cancel`. Användaren väljer nätets betrodda offentliga
bootstrapfil och signerade anslutningsfil, granskar nät och enhetsnamn och
bekräftar. Inga interna profilnamn eller handskrivna JSON-planer behövs.

Kärnan skapar en egen lokal nodidentitet och en signerad offentlig klientfil,
förbereder en vilande Light-anslutning och sparar den i den vanliga katalogen.
Den skapar ingen wallet eller genesis och startar ingen anslutning eller mining.
Privata nycklar stannar i enhetens befintliga skyddade lagring. Ändrade filer,
bytt källa och en redan förbrukad granskning avvisas; en ofullständig lokal
installation bevarar identiteterna och sin statusfil.

Den offentliga klientfilen behöver fortfarande godkännas hos nätverksvärden
innan Light får ansluta. Filen innehåller ingen privat nyckel. Ett signerat
anslutningskort som pekar på loopback gäller bara samma dator; en fysisk mobil
behöver värdens uttryckligen konfigurerade privata LAN-adress. En vanlig nod
behöver också nåbara P2P-adresser. Första-startflödet annonseras därför som
Light, utan att ändra bootstrapens gamla adresser eller konsensusregler.

Wallets som skapas i en sparad, aktiv anslutning knyts till just den anslutningen
för framtida återöppning. Det sparar lokal åtkomst, inte tillstånd att registrera
eller sända igen. Återanslutning återupptar aldrig en registrering eller betalning.

## Återanslutning

CLI-menyval 18 och nätverksrutans **Återanslut** anropar samma
`protocol.reconnect`. Kommandot återöppnar den senast valda, sparade
anslutningen med samma ägare, genesis, nodprofiler och wallets. En annan
nätverkskatalogpost väljs aldrig som en gissning. Sparade resursinställningar
dimensioneras på nytt. Validatorer, värdrelayer och pågående ekonomiskt arbete
öppnas inte om av detta klientkommando.

En ihågkommen, vilande Light-klient får automatiskt försöka återställa ett
tillfälligt transportbortfall högst tre gånger inom en gemensam 45-sekundersram.
Den automatiska möjligheten förbrukas för den uttryckliga anslutningen; den
startar inte en ny oändlig försökscykel. Signatur-, bevis-, konflikt-, ankare-,
lagrings- eller återspelningsfel får inte behandlas som vanliga nätavbrott.
Vanliga noder använder manuell återanslutning; deras SDK:s P2P-återanslutning
är ett separat befintligt beteende.

Även manuell Light-återanslutning har den ändliga transportbudgeten. En vanlig
nod lämnas däremot efter säker öppning till sin ordinarie asynkrona
historiksynkning. Light-försökens timer får inte avbryta en legitim längre
fullnodssynkning. Status är **Verifierar** tills den nya nodsessionen faktiskt
har verifierad kontakt; avbryt och ett nytt uttryckligt anslutningsval gäller
fortfarande direkt.

Återanslutning kör bara vilande startplaner. Registrering, betalning, mining och
utbetalning återspelas aldrig. Gamla original, försöksspärrar och certifikatgolv
bevaras. En osäker stängning får inte följas av en ny nod eller transport.
Avbryt signalerar direkt till det aktuella försöket; en gammal timer eller ett
gammalt köat svar får inte stänga en senare anslutning. En köad återanslutning
får inte börja stänga nytt ekonomiskt arbete som hann starta före dess tur.

Status visar väntan, återanslutning och verifiering utan grönt anslutningsbesked
från en gammal cache. **Återställd** kräver aktuell SDK-verifierad kontakt från
den nya nodsessionen. Efter uttömda försök kan användaren välja Återanslut igen.
Detta beskriver koden och dess riktade kontroller, inte fysisk mobilacceptans.

## Enkel mining

CLI-menyval 19 och 20 samt nätverksrutans producentdel använder kärnans
befintliga `protocol.producer_open`, `protocol.mine_start` och
`protocol.mine_stop`. Användaren väljer en egen producentslot och en ändlig
körtid, granskar valet och bekräftar före start. Standard är 60 sekunder;
kärnans intervall är 1–3600 sekunder. Light byter inte roll och börjar inte
minea genom detta val.

Gränssnitten visar körningens faktiska status och fel. En startad arbetstråd
är inget bevis på ett certifierat block eller utbetald belöning. Mining startas
inte om av återanslutningen. Detta enkla producentflöde ersätter inte de
separata pool-, registrerings- eller kommittéfunktionerna.

## Poolarbete för Light

CLI-menyval 21 och 22 samt samma kollapsade miningruta erbjuder poolarbete
för en ansluten Light-klient. Användaren väljer sin verifierade, registrerade
wallet och en ändlig körtid. `protocol.pool_info` hämtar en signerad
poolbeskrivning och verifierar producentens registerbevis, nätverk,
anslutningsidentitet och mottagarkonto. Förhandsvisningen bokar inget jobb
och skapar inget producentoriginal.

Före bekräftelse visas poolnamn, provision och den egna mottagarwalleten.
`protocol.pool_work_start` får beskrivningens `expected_pool`-hash. Kärnan
kontrollerar samma villkor före start och binder varje begärt jobb till dem;
ändrade villkor kräver ny granskning. `protocol.pool_work_stop` kräver ingen
ny nätverkskontakt. Light byter inte nodroll och återupptar inte arbete
automatiskt efter ett avbrott.

Andelar, mottagna andelar och hittat nätverksarbete är arbetsresultat, inga
betalningskvitton. Beskrivningen är pooloperatörens signerade löfte om
villkoren. Den gör inte utbetalningen till ett konsensuskrav: operatören
ansvarar fortfarande för poolbokföring och utbetalningar. En faktisk
utbetalning kräver sitt eget SDK-verifierade kvitto. Det avancerade äldre
arbetsprotokollet finns kvar; gränssnitten använder den granskade vägen.

## Värdens parning

På den befintliga validatorn används **Skapa anslutningsfiler** före enhetens
första start. `protocol.host_invite_export` exporterar samma befintliga signerade
bootstrap och ett signerat anslutningskort för den valda privata adressen.
Exporten startar ingen lyssnare och ger ingen klient åtkomst. Ingen genesis,
wallet eller ny konsensusidentitet skapas. Loopback fungerar bara på samma dator.

När den nya enheten har skapat sin offentliga klientfil väljer värden **Para ny
enhet**. `protocol.host_pair_review` verifierar filens signaturer och nätbindning.
`protocol.host_pair_confirm` tillämpar den exakta, uttryckligen granskade
anslutningen. `protocol.host_remove_review` och samma bekräftelseväg tar bort en
parad enhet. `protocol.host_clients` ger gränssnitten en lista med namn att välja
från; användaren ska inte skriva eller kopiera interna klientnycklar.

Godkända klienter och spärrade identiteter bevaras i en lokalt ägarsignerad
värdpost. En spärrad identitet får inte återkomma bara för att en äldre startplan
fortfarande nämner den. Parning ger transportåtkomst, aldrig rätt att signera
för någon annans wallet, producera block eller rösta i konsensus.

Vid första delningen tillåts verifierade nätverksbevis och självständigt signerade
operationer, inklusive walletregistrering. Betalningsmottagning och mining
aktiveras inte av parningen. En redan konfigurerad relays uttryckliga policy
bevaras. Om relayn behöver öppnas om visas det i granskningen. Pågående
överföring eller annat känsligt arbete ska bli klart innan en ny parning
genomförs. Borttagning får däremot inte kunna blockeras av den borttagna
klientens trafik eller av uteblivet färskt kvorum. Redan signerade ekonomiska
begäranden behåller sina original och kvittokontroller även om anslutningen stängs.
Noden och GG-applikationen startas inte om av parningen. Andra anslutna
Light-klienter kan behöva återansluta när deras relay öppnas om.

Bootstrap-validatorernas befintliga signerade anslutningsfiler fungerar fortsatt.
En vanlig fullnod kan också dela en anslutning när en av dess egna registrerade
producenter har ett SDK-certifierat registerbevis som binder producent, ägare
och nodnyckel. Den nya anslutningsfilen signeras av både noden och ägaren och
innehåller detta bevis. Det ger transportidentitet, ingen rösträtt. Light
verifierar fortfarande varje aktuellt tillstånd mot den befintliga genesis.

Värdens skyddade post behåller den verifierade anslutningsfilen. En senare
återkallelse eller avstängning kan använda samma oförändrade identitetsbevis
utan att kräva färskt kvorum. En osignerad nodannons får aldrig ersätta denna
bindning eller välja en ny genesis. Första delningen kräver en egen redan
registrerad producent; CLI-val 24 och Desktop har samma registreringsflöde.

## Pooloperatör

CLI-val 23 och **Min pool / utbetalningar** i Desktops befintliga resursruta
använder `protocol.pool_operator_status`, `protocol.pool_operator_review`,
`protocol.pool_operator_confirm` och `protocol.pool_operator_cancel`.
Skapa eller öppna en pool med dess exakta befintliga provision och egna
registrerade belöningswallet. Producentens registerbevis måste binda samma
belöningskonto. Öppning ändrar inte gamla villkor eller skapar en ny wallet.

Pooldelning är en uttrycklig ändring av den befintliga reläpolicyn. Den
bevarar adress, parade klienter, spärrar, registrerings- och betalningspolicy.
Granskningen visar om det egna producenthandtaget måste öppnas för att
utfärda blockjobb. Den startar ingen kontinuerlig miner. **Sluta dela**
behöver inte färskt kvorum och får inte stoppas av inkommande klienttrafik.
Varje serverjobb har en egen ändlig sessionsgräns; ett gammalt miningstopp
eller en gammal miningtid får inte styra ett nytt poolanrop.

Inkomster tas bara från SDK-certifierade belöningsbevis. Förberedelse och
signering av en utbetalning behåller det exakta skyddade originalet. Separat
bekräftad sändning väljer just den bevarade kontobatchen och kan inte dra med
nästa batch. Den gör ett ändligt lokalt arbetsförsök utan kontinuerlig miner.
Både producentens och kontots beständiga sändningsspärrar måste vara skrivna
före det möjliga RPC-anropet. Ett förbrukat eller oklart sändningsförsök
skickas aldrig om automatiskt. Lokalt ofärdigt arbete som fortfarande är
verifierat osänt kan fortsättas uttryckligen med samma oförändrade original.
En ny operatörsutbetalning omfattar högst 5 000 mottagare och en sändning;
större fördelningar väljs i separata sidor utan ändrade tidigare original.

Kvittokontroll använder ett gemensamt valt certifikat för sidans bevis och
befintlig `PoolBook.remember_applied` för att bokföra betald skuld. Varje
sidkontroll omfattar högst 32 betalningar och söker i högst 256 senaste egna
producentoriginal. Olösta fall visas som olösta; kända delresultat bevaras.
En nonce eller köbekräftelse ersätter aldrig det exakta betalningskvittot.

## Producentregistrering och nätverksstyrning

CLI-val 24 och Desktops producentregistrering använder samma
`protocol.producer_registration_*`. Välj egen verifierad wallet, ledig egen
producentslot, namn och plattform. Granskningen visar avgiftstak, engångsarbete
och det exakta registreringsförsöket. Ingen kontinuerlig mining eller rösträtt
startas som följd av registreringen. Status läser utfallet och sänder inte igen.

CLI-val 25 och **Nätverksstyrning / förslag** använder samma
`protocol.governance_*`. Offentliga förslag och insamlade signaturer sparas
atomiskt i användarens avgränsade lokala förslagskatalog. Ursprungliga
förslagskroppar bevaras och nya signaturer slås samman med befintliga verifierare.
Import och export gäller offentliga dokument, aldrig privata nycklar.
Förslag väljs ur en lista; interna hashvärden är inte ett användarkommando.

Kommittéförslag kan byggas med medlemsval och röstmakt. Egen röst, teknisk
beredskapsförklaring, samtycke och inlämning är separata uttryckliga handlingar.
En lokal administratör eller en installerad uppdatering ger inte ensidig rätt
att ändra nätverkets regler. Den befintliga versionsstyrda kvorumprocessen
avgör certifierad aktivering; samlade signaturer är inte i sig aktivering.

Bekräftelse använder ett färskt verifierat tillstånd. Vanliga nya block får
passera om avsikt, regler, kommitté, kontoidentitet, nonce, avgift och giltiga
aktiveringsfönster är oförändrade. Ändras något relevant krävs ny granskning.
Exakt samma valda tillstånd används genom de skyddade signeringshjälparna.

## Byggordning

Användarens instruktion är att färdigställa hela funktionsbygget före fler
tester. Källändringarna ovan ska därför inte beskrivas som körverifierade.
En tidigare förberedd liveplan är uppskjuten under bygget. Appomstart sköts av
användaren. Kapacitetsmål, faktisk säkerhet och fysisk fler-enhetskörning kräver
senare belägg; en tillagd knapp eller ett nytt kommando bevisar dem inte.

`protocol.recipient_check` och CLI-menyns mottagarkontroll använder samma
SDK-verifierade kontobevis som Desktops testbetalningsruta. Autentiserad frånvaro
och misslyckad verifiering hålls isär. Testbetalningskärnan vägrar signera till
ett konto vars färska bevis visar frånvaro. Detta ändrar ingen konsensusregel.

Testbetalningens köintag sker i den gemensamma kärnan under dess kontrollås.
En upptagen kö ger `BUSY_NOT_QUEUED` utan att förbruka engångsspärren.
När kön är tillgänglig kontrolleras exakt källa, nätverk, nonce och utkast igen.
Spärren skrivs beständigt före köposten; ett fel därefter ger ett konservativt
läsbart men inte omsändbart tillstånd. Ett beständigt intagsindex känner igen
samma begäran även när den gamla köposten är DONE. Äldre köposter omfattas också.

UI-köns accepterade callback är skild från kärnans betalningsintag.
`DISPATCH_PENDING` betyder att köintaget ännu inte är bekräftat; `ADMITTED`
bevisar endast intag, aldrig utförd betalning. Stopp, ändrat utkast och sena
svar får inte återställa en konsumerad spärr eller skriva över en nyare
UI-operation. Endast verifierade kvitton och kontobevis visar ekonomiskt utfall.

Desktop kan starta och stoppa det redan förberedda lokala testnätet från den
befintliga nätverksrutan. När testnätet kör använder enhetsparningen dess ägda
Node C. Parningsbegäran skickas till samma protokollfunktioner som CLI använder,
med exakt hjälpprocess, nodidentitet och källepok bundna till begäran. Varje
begäran läses tillbaka med sitt eget kommando-ID; ett försenat svar skickas
aldrig om automatiskt. En separat aktiv nod i Desktop behåller företräde.

Testnätets parningsläge visar dess aktuella anslutningsstatus och befintliga
parningskontroller. Vanliga nod-, wallet- och operatörsfunktioner fortsätter att
använda den gemensamma CLI-tjänsten. Statusfältet för parningskällan är en lokal
observation; certifikat och kontobevis verifieras fortfarande av protokollkärnan.
