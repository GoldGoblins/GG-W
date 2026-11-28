# DAGoblin mot Kaspa, Solana, Sui och Bitchat

Avläst 2026-11-15. Primärkällor och aktuell GG-kod; inga jämförande
nätverksinstallationer eller fysiska radioprov har genomförts här.
Publicerade mål, laboratorieresultat och våra egna körningar hålls åtskilda.
Det befintliga [mätkontraktet](benchmark-contract.json) gäller fortfarande.

## Vad användaren vill och vad vi har upptäckt

GG ska förena säkra betalningar, låg klientkostnad, resursanpassade noder och
hög verklig kapacitet. Jämförelsen ska visa både bättre och sämre egenskaper.
Användaren har även krävt kommunikation mellan telefoner utan internet och
därefter uttryckligen bett om GSM/radio för betalningar, andra transaktioner
och den information som behövs för verifiering. En avsändare ska inte behöva
återvända online för att någon annan ska kunna föra ett giltigt original vidare.

Tre funktioner behöver skiljas: att överföra bytes, att verifiera en signatur
och att få ett slutligt betalningskvitto. En radiobärare kan föra samma signerade
original och bevis vidare, men blir inte en ny konsensusauktoritet.
Inget system nedan ger genom enbart meddelandeöverföring bevis för att en helt
isolerad avsändare inte också kopierat samma värde till en annan mottagare.

## Verifierade externa referenser

| System | Relevant referens | Vad jämförelsen faktiskt säger |
|---|---|---|
| Kaspa | Crescendo höjer protokolltakten till 10 block/s. | Blocktakt är inte antal unika godkända betalningar/s eller en viss finalitetstid. [KIP-14](https://github.com/kaspanet/kips/blob/master/kip-0014.md) |
| Solana | Alpenglow/Votor uppges aktivt på mainnet sedan oktober 2026; cirka 150 ms är finalitetsmålet. 200 ms slots är ett annat mått. | Mål och aktiveringsuppgift från projektet, ingen egen latensmätning. Rotor beskrivs fortfarande som senare datadistribution. [Aktuell status](https://solana.com/upgrades/alpenglow) |
| Sui | Mysticeti-dokumentationen anger kontrollerade konsensusprov runt 200 000 TPS och 0,5 s commit. | Konsensusbenchmark, inte vår reproduktion av utförda betalningar på mainnet eller klientens hela kvittolatens. [Konsensus](https://www.docs.sui.io/develop/sui-architecture/consensus) |
| Bitchat | BLE-mesh, vidarebefordran och begränsad lagring för fördröjd leverans. | Relevant telefontransport; meddelandeleverans är inte kedjeavräkning. [Whitepaper](https://github.com/permissionlesstech/bitchat/blob/main/WHITEPAPER.md) |
| DAGoblin | Målet 200–300 block/s × 5 000 unika APPLIED-betalningar/block står kvar. | 1–1,5 miljoner betalningar/s är ett mål, inte ett uppmätt resultat. Lokala funktionsprov och komponentprov visar inte denna kapacitet. |

Kaspa använder PoW/GHOSTDAG. Bedömningen av bekräftelser och omorganisationer
måste använda dess egna nät- och säkerhetsantaganden, inte översätta ett
blockintervall till ett BFT-kvitto. [Primär forskning om finalitet](https://research.kas.pa/t/a-proposal-for-finality-in-ghostdag/66).
GG:s nuvarande lokala validatoruppsättning på en dator är inte samma
decentralisering eller felisolering som oberoende operatörer.

### Maskinkostnad måste jämföras per roll

| Publicerad roll | Publicerad hårdvaruvägledning | Begränsning |
|---|---|---|
| Kaspa Crescendo-nod | 8 kärnor, 16 GB RAM, 256 GB SSD, omkring 40 Mbit/s som minimum i guiden. | Versionsbunden nodguide, inte uppmätt minimikostnad för alla laster. [Guide](https://github.com/kaspanet/rusty-kaspa/blob/master/docs/crescendo-guide.md) |
| Solana/Agave-validator | 12 kärnor/24 trådar och 256 GB RAM eller mer; RPC-indexering kräver mer. | Publicerade rekommendationer. Sidans äldre röstkostnadstext används inte som aktuell Alpenglow-specifikation. [Operatörsguide](https://docs.anza.xyz/operations/requirements) |
| Sui-validator | Föreslagna minimum: 24 fysiska kärnor, 128 GB RAM, 4 TB NVMe och 1 Gbit/s. | Validator, inte en telefonwallet eller tunn RPC-klient. [Validatorguide](https://www.docs.sui.io/operators/validator/validator-config) |
| GG LIGHT | Begränsade relevanta konto-/kvittobevis; ingen global payloadexekvering. | Faktisk telefon-RAM, batteri, CPU och kostnad per egen betalning återstår att mäta. Konfigurerade gränser är inga mätresultat. |

En GG-Light-klient får inte jämföras med en konkurrents fulla validator som
bevis för att GG-konsensus är billigare. Samma princip gäller arkivhistorik,
pruning, återhämtning och tillgänglighet: olika skyldigheter redovisas öppet.

### Bytes per betalning

GG:s befintliga offentliga kodningsvektorer har signerade JSON-original på
499 respektive 509 bytes. Det är syntetiska formatprov, utan certifierad
exekvering eller nätverkstrafik. Se [vektorer](../../../support/gg-cli/examples/native_payment_vectors.json)
och [beskrivning](../../../support/gg-cli/examples/README.md).
En rå Ed25519-signatur är 64 bytes; GG:s nuvarande original skriver den som
128 hextecken. Ett Merkle-hashvärde ersätter inte de data som måste finnas
tillgängliga för verifiering eller återhämtning.

Solanas aktuella v1-format tillåter högst 4 096 bytes; legacy/v0 har andra
gränser. Detta är ett **maximum**, inte storleken på en jämförbar enkel
betalning. Att dividera det med ett GG-exempel skulle ge en missvisande
förbättringskvot. [Versionsgränser](https://solana.com/upgrades/larger-transaction-sizes).

GG har nu native-räknare under SDK-krypteringen för klientens TCP-ström.
De inkluderar handskakning och ramning men inte TCP/IP-huvuden, återsändningar,
andra P2P-socklar eller lokala processrör. Före/efter måste avse samma process
och nodepok. Faktiska radio-/SMS-bytes och airtime behöver egna mätningar.

## Offline, GSM och radio

| Situation | Betydelse och säkerhetsgräns |
|---|---|
| Signering utan nät | Skapar ett giltigt signerat original; visar inte att det utförts. Sui beskriver separat signering och senare nätverksinlämning. [Offline signing](https://www.docs.sui.io/develop/transactions/transaction-auth/offline-signing) |
| Fördröjd inlämning | Solanas durable nonces stödjer denna användning, men dokumentationen nämner möjlig framtida utfasning. En gammal använd nonce återanvänds inte. [Durable nonces](https://solana.com/docs/core/transactions/durable-nonces) |
| Bitchat `/pay` | Aktuell kod transporterar en Cashu-tokensträng via meddelandevägen; appen kontaktar ingen mint. [Kommandokod](https://github.com/permissionlesstech/bitchat/blob/main/bitchat/Services/CommandProcessor.swift) |
| Cashu-avräkning | Mottagarens lyckade swap hos minten invaliderar gamla proofs. Offline tokenmottagning ger inte ensam detta skydd. [NUT-03](https://github.com/cashubtc/nuts/blob/main/03.md) Mintens förvarings- och inlösenrisk kvarstår. [Cashu FAQ](https://docs.cashu.space/faq) |
| Ingen internetanslutning, men kontakt med giltigt GG-kvorum | GSM/radio/lokalt nät kan vara bärare. Samma konsensus- och kvittokrav ska gälla. Detta är målet för adapterarbetet, inte ett genomfört fysiskt radioprov. |
| Avsändarens telefon återkommer aldrig | En mottagare eller relänod kan principiellt föra det signerade originalet till nätverket och ta emot utfallet; avsändarens närvaro är inte en extra signatur. Aktuell nonce, saldo och övriga regler måste fortfarande godkännas. |
| Ingen bärare når någonsin något giltigt kvorum | Nuvarande GG kan inte utfärda ett nytt globalt slutligt kvitto. Kravet på permanent isolerad, vidare spenderbar betalning är fortfarande olöst. |

Bitchats Androidprojekt beskriver BLE och även Wi-Fi Aware där enheten stöder
det. Fysisk räckvidd, batteri, bakgrundskörning och leveransgrad måste provas
på namngivna telefoner. [Android](https://github.com/permissionlesstech/bitchat-android/blob/main/README.md).
Store-and-forward löser vissa avbrott men garanterar inte att en väg någonsin uppstår.

Säker hårdvara är ett annat tillitsval, inte en liten kodningsdetalj. ECB:s
offlinearbete undersöker eSE/eSIM. Enbart en icke exporterbar signeringsnyckel
är inte bevis för att hela saldot och all återställning är skyddade mot
kopiering eller rollback. Det behövs specificerad tillståndssäkerhet och en
granskad hotmodell; ingen variant benämns exploitfri här.
[ECB:s hårdvaruarbete](https://www.ecb.europa.eu/press/intro/news/html/ecb.mipnews260818.en.html),
[offlinebetalningars riskmodell](https://www.federalreserve.gov/econres/feds/a-robust-risk-framework-for-offline-payments.htm).

## Beslut och nästa jämförbara prov

Vald riktning efter användarens GSM/radioinstruktion: återanvänd befintliga
signerade original, operationsauktorisationer och SDK-bevis över flera bärare.
Ingen transport-ACK får markera APPLIED, skapa ny wallet/genesis, försvaga
kvorum, godkänna ett användarbeslut eller automatiskt signera om ett original.
Nya wallets registreras enligt den befintliga nätverkspolicyn.

Den gemensamma paketdelen finns nu som stateless CLI: `--carrier discover`,
`--carrier pack` och `--carrier unpack`. GG2 kan bära hela det befintliga
256 KiB-bevisformatet med ändliga fragment-/minnesgränser. Upptäckt är passiv;
utbytbara profiler beskriver kodning och paketgränser utan att en hittad port
räknas som ansluten. Detta är verifierad lokal kodning/återsammansättning,
inte en färdig radio-/SMS-drivrutin, automatisk gateway eller fysiskt radioprov.

GSM-data kan bära IP. SMS och radiomodem kräver fragmentering och
återsammansättning samt befintlig slutverifiering. En vanlig komradio behöver
ett kompatibelt data-/ljudgränssnitt eller modem/TNC; ett paketformat ensamt är
inte ett fungerande radiosystem. KISS är ett host–TNC-gränssnitt, inte en
betalnings- eller konsensusstandard. [KISS-specifikation](https://www.ka9q.net/papers/kiss.html),
[Dire Wolf](https://github.com/wb2osz/direwolf).

Mät samma enkla värdeöverföring, konfliktnivå, erbjudna last och resursbudget.
Redovisa p50/p95/p99 från inlämning till självständigt verifierat kvitto,
unik lyckad användar-TPS, original/proofs/TCP/radio-bytes, CPU, minnestopp,
batteri där det mäts, köålder, disk och återhämtning. För Solana räcker ett
rått TPS-fält inte för att identifiera lyckade jämförbara betalningar;
RPC-provernas non-vote-antal är ett första filter, inte ett exekveringsbevis.
[RPC-prover](https://solana.com/docs/rpc/http/getrecentperformancesamples).

Offlineprov ska dessutom omfatta förlust, ordningsbyte, dubbletter,
ofullständiga paket, fel genesis, gamla bevis, strömavbrott och samma original
till två mottagare. Transportåterleverans av fragment och dubbelt utförd
ekonomisk transaktion är olika saker; native-reglerna ska förhindra det senare.

Bedömning nu: GG har en sammanhängande CLI-/Desktop-kärna och lokala
funktionsbelägg. Vi ligger efter referenserna i offentlig drift, ekosystem och
verifierad fysisk mobil-/radioanvändning. Högre kapacitet, lägre klientkostnad
och bättre avbrottstålighet är möjliga mätbara förbättringar, ännu inga vunna
egenskaper. Ett numeriskt bättre/sämre-förhållande kräver jämförbara körningar.
