# DAGoblin: gränssnitt för egna klienter och arbetsenheter

CLI och Desktop använder `backend.terminal_service.TerminalService` och samma
`protocol.*`-dispatcher. En annan klient får presentera samma kommandon med
ett eget gränssnitt. Den får inte ersätta signatur-, nonce-, kvitto-,
registrerings- eller konsensusregler med egna godkännanderegler.

## Session och identitet

En tjänstesession äger sina öppna profiler och processer. En ny fristående
CLI-process är en ny session; den tar inte över en annan sessions signerare.
Behåll samma tjänst för granskning, bekräftelse och status. Ett offentligt
observationsdokument är en läsvy, aldrig ett fjärrstyrnings- eller signeringstillstånd.

`protocol.connect` väljer Light eller REPLICA från en betrodd sparad
nätverkskatalog. `protocol.join_*` bygger en egen lokal enhetsidentitet från
betrodda offentliga nätverksfiler. Det skapar ingen wallet, genesis eller
rösträtt. Ett anslutningskort binder adress och transportnyckel till samma
nätverk. Vanliga fullnoder använder den registrerade producentens
SDK-certifierade nod-/ägarbindning och dubbla kortsignaturer.

Ett autentiserat proofrelä kan svara på `state_compact` med samma
certifikatpaket som `state` utan fältet `genesis`. Klienten kontrollerar
`genesis_hash`, lägger tillbaka sin lokalt verifierade genesis och
verifierar certifikatet. Om ett äldre relä uttryckligen svarar
`GG_PROTOCOL_RELAY_METHOD` använder klienten `state` under resten av anslutningen.

Walletadresser visas som `0x` följt av 64 hextecken. Producentnycklar,
nodnycklar, block-, transaktions- och andra protokoll-ID:n är hex utan `0x`.
Detta är nätverkets Ed25519-kontoadress, inte en Ethereum-adress på 20 byte.
SDK-verifierat kontobevis avgör om en mottagarwallet är registrerad. En
förlorad anslutning eller misslyckad verifiering får inte visas som bevisad
frånvaro eller ett grönt mottagarkonto.

`protocol.recipient_check` kan exportera ett offentligt SDK-bevis till en ny
fil när anroparen anger `proof_path`. Kommandot använder samma kontroll av
färskhet, exakt adress och nätverk som Desktop. Klienten väljer adressen
självständigt och verifierar filen mot sin förankrade genesis. Filen innehåller
en verifierbar saldobild eller ett frånvarobevis vid certifikatets höjd. Den
lokala webbläsarverifieraren kan kontrollera samma JSON när verifieraren är
förankrad i rätt kedja. Walletadressen anges oberoende av bevisfilen.

## Granska, bekräfta, läs utfall

| Arbete | Gemensam API-familj |
| --- | --- |
| Walletregistrering | `protocol.wallet_*` |
| Betalning och kvitto | `protocol.payment_*`, `protocol.recipient_check` |
| Egen producent | `protocol.producer_registration_*` |
| Poolvillkor och Light-arbete | `protocol.pool_info`, `protocol.pool_work_start/stop` |
| Egen pool och utbetalningar | `protocol.pool_operator_*` |
| Offentliga styrningsförslag | `protocol.governance_*` |
| Enheter och transportpolicy | `protocol.host_*` |

Granskningar är begränsade, engångsanvända och bundna till exakt egen källa,
nodsession, konton och oförändrat kontrakt. Bekräfta bara det användaren såg.
En vanlig ny blockhöjd är inte en ny användaravsikt; ändrad nonce, avgift,
kommitté, policy eller förslagskropp kräver däremot ny granskning.

Status, återanslutning och kvittokontroll skickar inte ekonomiska original.
Ett godkänt intag eller en mempoolbekräftelse är inte ett utförandebevis.
Endast ett SDK-verifierat kvitto för exakt original och rätt nätverk visar
utfallet. Gamla eller oklara sändningsförsök får aldrig återställas för ett
automatiskt nytt försök. Samma regel gäller egna tredjepartsgränssnitt.

Poolvillkor är operatörens signerade löfte. En andel ger ingen konsensussäkrad
utbetalningsgaranti. Skilj på funnet arbete, bevarad andel, certifierad inkomst,
skyddat utbetalningsoriginal, försökt sändning och SDK-certifierad betalning.

## CPU, FPGA och ASIC

Den befintliga arbetsmanifest- och lösningsvägen kan användas av externa
arbetare. Ett arbete binds till nätverk, certifierat tillstånd, producent,
blockinnehåll, arbetaridentitet, mål och tids-/höjdfönster. En extern beräknare
får inte byta dessa fält, välja en annan utbetalningswallet eller flytta en
lösning till ett annat jobb. SDK-verifiering av lösningen kvarstår oavsett
vilken hårdvara som räknade den. Delade pooljobb binder dessutom den signerade
assignmenten till användarens granskade poolvillkor.

En hårdvaruadapter ansvarar för enhetens in-/utmatning och avbrott. Den ändrar
inte nätverkets konsensus eller skapar privata nycklar åt användaren. Inga
leverantörsspecifika FPGA-/ASIC-drivrutiner eller fysiska telefonresultat
påstås finnas enbart för att manifestformatet är öppet.

## Konsensusgräns och kapacitet

Wallets, webbplatser och egna klienter kan använda de offentliga primitiva
funktionerna. Ett eget gränssnitt ger inte rätt att införa nya on-chain-regler.
Nya konsensusfunktioner följer den versionsstyrda styrningsvägen och dess
kvorum. Lokala administratörer har inte ensidig nätverksauktoritet.

Kapacitetsmålet 200–300 block/s med 5 000 unika utförda transaktioner per block
är kvar, med lägre eller högre takt efter verkliga resurser. Det är inte ett
mätresultat. För en egen fullnods betalningskö anger `protocol.submit_account`
med `transactions_per_block` hur många betalningar noden får lägga i varje
block. Standard är 5 000. Det gemensamma formatet tillåter upp till 50 000
betalningar per block inom befintliga byte- och resursgränser. Kön behöver
inte nå den valda storleken för att noden ska kunna skapa ett block.

`protocol.mine_start` kan använda `produce_empty=false` för att skapa nya
block först när det finns betalningar i kön. `max_blocks_per_submission` styr
hur många färdiga block noden får skicka tillsammans, från 1 till 8. Ett
uteblivet svar på ett inskick leder till fortsatt kontroll av certifierad
selektion innan producenten får gå vidare.

Med `account_profile` och `produce_empty=false` kan en ändlig körning med
en producent välja en öppen, verifierad wallet på samma nätverk. Starten
binder kön till walletens redan signerade noncegräns. Desktop och CLI-menyn
granskar valet innan de startar. Arbetaren fyller på från den skyddade
journalen när föregående block har valts, inom gränsen för körningen.
Betalningskvitton visar utfallet.

Light behöver inte lagra eller köra hela nätverkets fullnodshistorik.
Signaturer och bevis har verklig byte- och beräkningskostnad; en färdig klientvy
bevisar varken några få byte per transaktion eller världsomfattande kapacitet.
