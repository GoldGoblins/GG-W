# DAGoblin: uppgraderingar och säkerhetsincidenter

Dokumentversion: **0.3, 2026-11-16**. Status: **OPERATIV SPECIFIKATION FÖR BEFINTLIG TESTNET; GENERELLA UPPGRADERINGAR OCH ÅTERHÄMTNING SAKNAR RUNTIMEVÄG**.

Detta dokument anger handlingsregler inom nuvarande funktioner. Det ändrar
ingen kod, konsensusregel, behörighet eller godkänd målmiljö. Operatörskrav
nedan är inte automatiskt implementerade spärrar. Källkod, paketkvitto eller
denna specifikation ger ingen publik drift-, mainnet- eller åtgärdsbehörighet.

## Ursprunglig avsikt

Användare ska kunna bygga egna wallets, appar, webbplatser och andra gränssnitt
ovanpå samma gemensamma nätverk. GG Desktop är ett valbart gränssnitt; CLI är
den funktionella basen. Att ändra ett gränssnitt kräver ingen konsensusomröstning.
Att spendera någon annans tillgångar kräver fortfarande ägarens giltiga
auktorisation, och nya tillgångs-/handelsfunktioner behöver verkliga protokollregler.

Den gemensamma grunden ska kunna förbättras genom omröstning och uttryckligt
operatörsdeltagande. Säkerhetsfel ska kunna åtgärdas snabbt. Assistenten kan
förbereda kod, tester och beslutsunderlag men har ingen egen administratörsnyckel,
bakdörr, stående uppgraderingsrätt eller rätt att ersätta operatörernas samtycke.

## Verifierade källfakta och tidigare fynd

- Ursprunglig TESTNET-genesis är `gg.native.genesis.v7`. En regelversion i
  tillståndet ändrar inte denna genesis. Pinnad genesis valideras lokalt; ett
  korrekt format bevisar inte att en obekant pin är den avsedda kedjan.
- Den historiska `gg.financial.protocol-upgrade.v1` stöder endast v7→v8.
  `gg.financial.protocol-upgrade.v2` stöder därefter N→N+1, N≥8, endast för
  `gg.financial.wallet-policy.v1`: `work_target`, `max_work_heights` och
  `max_registrations_per_block`. Föregående regelrot och kvittonyckel binds
  exakt. Policyn kräver icke-noll 256-bitars arbetstarget, arbetsfönster från
  `floor(genesisens max_work_heights/2)+2` till genesisens max samt 1–32
  registreringar per block. Ingen kod hämtas eller körs från förslaget.
- Nativekärnan verifierar föregångarkommitténs governancekontoröster och
  matchande konto-, nod-, ägar- och validatorsamtycken för samma förslag.
  Befintligt medlemsbyte har separat regelverk och förändringsbudget.
- Skyddade journaler bevarar original, förbrukad försöksrätt och lokala
  certifikatgolv. SDK-verifierad historik är inte i sig bevis på att en
  återställd diskbild är den senaste eller att signerarnycklar är okomprometterade.

Källor: [pin och SDK-verifiering](../../../backend/gg_financial_protocol.py)
(`validate_pin`, `verify_selected`),
[uppgraderingsformat och skyddad signering](../../../backend/gg_protocol_upgrade.py)
(`validate_upgrade_body`, `verify_upgrade_intent`, `_sign`),
[native besluts- och aktiveringsväg](../../../support/gg-consensus/financial_protocol_rule_upgrades.go)
(`applyProtocolRuleUpgrade`, `activateProtocolRuleUpgrade`) samt
[kommittéregler](../../../backend/gg_financial_economy.py)
(`committee_change_plan`).

Tidigare källprov omfattade två efterföljande beslut, historiska kvitton,
kall återläsning och arkivåterställning. En registerlåsning och ett CheckTx-fel
vid aktiveringsgränsen rättades. Detta är avgränsade källfynd, inte generell
incidentacceptans. Senare actual20 verifierade samma walletpolicy aktiv som
v9 varmt i fyra verkliga CLI-validatorer; dess privata driver förblir
INCOMPLETE eftersom kallfasen inte startade. Separata read-only cold21
verifierade samma v9-beslut och oförändrat operationskvitto efter kall replay
i alla fyra CLI-validatorer, utan nya ekonomiska eller governanceförsök.
Båda fallen stängde de exakt ägda nativeprocesserna kooperativt. Dessa
versionsbundna körningskvitton bevisar inte ändrade policyvärden, generella
migreringar, fysiskt oberoende drift eller komplett S5. Dokumentändringen
kör inga aktörer.

## Beslut för nuvarande TESTNET

Användaren bad om det säkraste valet med både kvorumlåsning och en adminwallets
framtida risker i åtanke. Följande gäller för nuvarande drift:

1. För stödda regeluppgraderingar krävs **strikt mer än två tredjedelar av hela
   föregångarkommitténs röstvikt**, samt matchande beredskap. För total vikt P krävs `floor(2P/3)+1`.
   Offlinenoder ingår i nämnaren. Ingen ensam adminwallet, AI-nyckel, lägre
   nödtröskel eller lokal tidsgräns får ersätta detta.
2. Använd endast kända format och den uttryckliga, installerade regelimplementationen.
   Okänd regelfamilj, migrering eller bevisversion ger stopp för den beroende
   skriv-/röstrollen; ingen tyst konvertering, fallback eller provisorisk finalitet.
3. Ett certifierat beslut aktiveras på sin fasta applikationstillståndshöjd.
   Lokal hälsa, senare polling, utgångstid eller byte av binär får inte skjuta
   upp eller återkalla ett redan certifierat beslut.
4. Saknat eller misstänkt kvorum ger inget automatiskt återhämtningsmandat.
   Bevara bevis och begränsa lokala effekter. Fortsatt signering kräver att
   förtroendet faktiskt kan återupprättas inom en stödd väg.
5. Bevara samma genesis, skyddade original, noncehistorik, signerartillstånd
   och kvitton. Omstart eller ominstallation återställer ingen försöksrätt.

Kvorumprincipen bevarar säkerhetskravet men garanterar inte framsteg vid
kvorumbortfall eller decentralisering när samma aktör kontrollerar röstvikten.
De fyra validatorerna på en dator är ett fysiskt felområde.
[Gemensam kärnas exakta röstviktsvisning](../../../backend/gg_protocol_governance.py)
(`_summary`) skiljer godkänd vikt, godkänd och beredd vikt samt saknad vikt.
Beredskap intygar operatörens lokalt verifierade bygge; den fjärrmäter inte
andra deltagares kod.

## Exakt stödmatris och operatörens nästa handling

| Ärende | Stöd i nuvarande källa | Operatörens handling |
| --- | --- | --- |
| Wallet/CLI/GUI ovanpå oförändrat protokoll | Oberoende gränssnitt; ägarauktorisation kvarstår. | Granska och installera inom egen behörighet. Gör inget konsensusförslag enbart för presentation. |
| Konsensusekvivalent lokal säkerhets-/resursfix | Lokalt programbyte; ingen ny gemensam regel. | Visa ekvivalens för giltiga/ogiltiga indata, kanoniska bytes, rötter, kvitton och kall replay. Oklart fall behandlas som regeländring tills klassningen är klar. |
| Historisk v7→v8 och efterföljande känd walletpolicy N→N+1 | Implementerat endast för TESTNET och ovanstående policyfamilj. | Följ ceremonin nedan. Läs befintlig regelversion och beslutsrot; återskapa aldrig redan förbrukat original. |
| Kommitté-/röstviktsbyte | Befintlig signerad kommittéoperation, rollsamtycken, genesisbudget och aktivering H+2. Pågående regelbeslut och kommittébyte utesluter varandra. | Använd befintlig väg endast om betrott föregångarkvorum och hela förändringsbudgeten räcker. Ny medlems nycklar måste uppfylla befintlig policy. |
| Okänd regel, godtycklig kod, VM, ny emission/avgiftssemantik eller tillståndsmigrering | Ingen generell executor eller stödd aktivering. | Avstå från beredskap, röst, avgiftssignering och inlämning. En ny implementation och bevisversion behöver separat granskad specifikation och behörighet. |
| Okänd bevis-/wirefamilj eller oförenligt aktiverat tillstånd | Saknar stödd verifiering; acceptans får inte antas. | Avvisa det okända dokumentet. Om rollen kräver en aktiv version som inte kan verifieras: stoppa beroende signering/produktion och behåll verifierbar historik som historik; visa ingen aktuell READY/finalitetsgaranti för det okända tillståndet. |
| Återkalla certifierat regelbeslut eller nedgradera regler genom gammal binär | Saknar sådan operation. Befintlig nonce-cancel gäller ägarauktorisation, inte återkallande av ett antaget regelbeslut. | Bevara beslutet. En ny stödd framåtriktad ändring kräver en egen fullständig ceremoni; skriv inte om historik. |
| Planerad omstart eller befintlig verifierad arkivåterställning | SDK-replay, certifikatgolv och skyddade profiler finns; inget universellt full-disk-skydd. | Följ stopp-/återstartsordningen nedan. Osäker snapshot eller klonad signerare behandlas som återhämtningsincident. |
| Förlorad/komprometterad kontonyckel eller komprometterat historiskt kvorum | Ingen generell kontonyckelåterställning, tillgångsbeslag eller tillitsfri räddningsväg. | Följ rollfallen nedan. Ett nytt profilnamn, en pinfil eller en AI-rekommendation återställer ingen befogenhet. |
| Kvorum saknas på alla tillgängliga vägar | Ingen finalitet eller automatisk kvorumsänkning. | Vänta på betrodda deltagare eller håll den berörda rollen stoppad. Transport-, radio- eller paketkvitto är inte SDK-finalitet. |

Stöd för `cancel`, `committee`, `producer`, `upgrade` och `wallet` är
uttömmande i [operationsgränsen](../../../backend/gg_protocol_operation_submission.py)
(`authorization_from_operation`).
Kommitténs budget och oförändrade rollnycklar för kvarvarande medlem verifieras
av `committee_change_plan`; budgeten gäller varje antaget medlemsbyte.
Ett enstaka obekant inkommande paket ersätter inte ett redan verifierat tillstånd
och utlöser inte i sig ett versionsbyte eller ett operatörsstopp.

## Ceremoni för stödd walletpolicy

Låt **H** vara applikationens beslutshöjd där nativekärnan godtar operationen.
SDK-headern som certifierar tillståndet ligger ett steg högre. Vid admission
måste `H ≤ expires_height ≤ H+65536` och
`H+2 ≤ activation_height ≤ H+65536`. Detta är befintliga gränser, inte
löften om väggtid. Exakt höjdval görs i det konkreta granskade förslaget;
H+2 är ett minimum, inte en garanti att ceremonin hinner färdigt.

1. Utgå från befintlig accepterad pin, samma profiler och ett aktuellt
   SDK-verifierat tillstånd. Kontrollera föregångarkommitté, aktiv regelrot,
   kvittonyckel och att inget uteslutande beslut väntar. En peer får inte
   ersätta pin eller auktorisera sin egen kommitté.
2. Granska installerat byggkvitto och exakt policy, källidentitet samt höjder
   med `protocol.upgrade_draft` och `protocol.upgrade_review`.
   Källidentiteten binder lokalt verifierat bygge; den anger inte ensam
   protokollets semantik eller att en annan operatör har installerat bygget.
3. Varje behörig operatör väljer uttryckligen sitt deltagande.
   `protocol.upgrade_readiness` och `protocol.upgrade_ballot` använder
   skyddade roller och journaler för samma exakta förslag. Ändrat innehåll
   kräver nytt förslag och nya samtycken; gamla signaturer får inte flyttas.
4. `protocol.upgrade_collect` sammanför endast identiska förslagskroppar.
   Kräv strikt viktat kvorum och exakt matchande röst-/beredskapssignerare.
   Export och `submission_ready` är inte certifierat beslut.
5. Granska finansierande kontos befintliga original och nonce. Använd
   `protocol.operation_review` för just förslaget och avgiftstaket;
   signering och en första inlämning går genom befintlig skyddad
   `protocol.operation_sign`/`protocol.operation_submit`-väg.
   Detta dokument ger ingen ny signerings- eller inlämningsrätt.
6. Läs utfallet med `protocol.operation_outcome` och exakt SDK-verifierat
   operationskvitto. Kontrollera därefter väntande/aktiv version och policy
   mot samma beslut. Ett kvitto på admission före aktiveringshöjden är inte
   ett redan aktiverat beslut. Behåll det historiska legacybeslutet och kvittot.
7. Om ingen admission skett innan förslaget går ut ändras inga regler av
   förslaget. Förbrukad eller osäker ekonomisk försöksrätt förblir förbrukad.
   Läs befintligt utfall; gör ingen automatisk omsändning/omsignering eller
   dold ersättning. En ny uttrycklig ceremoni är en annan auktorisation.
   Efter certifierad admission påverkar förslagets utgång inte aktiveringen.

Källor: [ceremonikommandon](../../../backend/gg_protocol_governance.py),
[exakt intent, höjder och skyddad signering](../../../backend/gg_protocol_upgrade.py),
[native beslut, kvitto och aktivering](../../../support/gg-consensus/financial_protocol_rule_upgrades.go),
[utfalls- och legacyregler](../../../backend/gg_protocol_operations.py)
(`outcome`, `validate_rule_receipt`, `governance_original_pending`).
Den befintliga signerade deltagandeytan återanvänder dessa vägar:
[deltagandeflöde](../../../backend/gg_protocol_participation.py).

## Incident, kvorumbortfall och komprometterade roller

Operatören börjar med lokal inneslutning: stoppa den berörda egna signerings-,
produktions- eller ingressrollen, invänta bekräftat stopp och bevara begränsad
diagnostik och original utan hemligheter. Detta stoppar inte andra operatörer.

| Observation | Beslut för aktuell drift |
| --- | --- |
| För få betrodda röster/beredskap, men inget antaget beslut | Samla inga ersättningsröster från obehöriga. Gamla regler fortsätter där giltig konsensus fortfarande finns; frånvaro av kvorum kan stoppa även den. Låt oadmitterat förslag gå ut utan regeländring. |
| Egen nod-/ägarnyckel misstänks | Stäng den egna exponeringen och berörd roll. Återkalla befintlig anslutningsdelning där en sådan stödd funktion finns; detta återkallar inte on-chain-medlemskap eller spenderingsrätt. |
| En validator-/governanceroll misstänks; oberoende betrott föregångarkvorum finns kvar | Granska befintligt kommittébyte, samtycken, oanvända nycklar och förändringsbudget. Genomför bara om den stödda vägen räcker. Inget ensidigt nyckelbyte inom en kvarvarande medlem. |
| Kontonyckel förlorad eller stulen | Ingen generell nyckelrotation/återkravsfunktion finns. Nytt konto återfår inte gamla tillgångar. Ingen operatör eller assistent får beslagta eller omskriva saldo som incidentåtgärd. |
| Betrott kvorum kan inte särskiljas från komprometterat kvorum, eller motstridiga giltiga certifikat observeras | Stoppa berörd skriv-/röstroll, bevara båda bevisen och senast oberoende betrodda ankare. Giltiga signaturer ensamma återupprättar inte förtroendet. Ingen automatiskt vald gren, ny genesis eller fortsatt tillitsfri finalitet påstås. |

Återhämtning utanför befintliga betrodda kommittéregler kräver ett separat
uttryckligt förtroende-/återhämtningsbeslut och en granskad implementation.
Detta dokument skapar ingen sådan väg. Incidentbrådska ger inget kvorumundantag.

## Genesis, färskhet och diskåterställning

**Beslutad förtroendebas:** befintlig accepterad genesis och dess verifierade
kommittéövergångar. En ny klient får sin avsedda pin via en oberoende,
operatörsautentiserad kanal. `protocol.genesis_review` kontrollerar innehållet;
det väljer inte rätt kedja åt operatören. Automatisk tillitsfri bootstrap från
en godtycklig peer eller majoriteten av upptäckta adresser är inte stödd.

**Normal bevarad omstart:** lokala certifikatgolv och SDK-/signerartillstånd
ska vara obrutna och ha en enda aktiv ägare. SDK-replay och aktuell observerad
readiness krävs före rollens återupptagande. En signerare får aldrig köras från
två kopior. Detta fall ska hållas skilt från misstänkt rollback eller stöld.

**Osäker snapshot/full-disk-återställning:** återuppta inte signering med
enbart den återställda kopians egna golv som bevis. Operatören måste kunna
jämföra med en oberoende bevarad, autentiserad referens för samma genesis:
SDK-certifikat med höjd/blockidentitet och tillståndsrot, samt verifierbar
kommitté- och regelkontext. Referensen måste finnas utanför den återställda
diskbildens felområde. Bevara ett litet offentligt bevis, inte en extra full
databaskopia. En manuellt angiven siffra eller en hash utan autentisering räcker inte.

Ankaret är en **lägsta betrodd historisk gräns**, inte bevis på nuläget eller
okomprometterade nycklar. Verifiera dess bevis och kedjans fortsatta kontext
med befintlig SDK; importera inte en obekant tillståndsrot som ny auktoritet.
Ett oberoende ankare som ligger efter kopian visar att kopian är efter.
Ett matchande äldre ankare bevisar inte att ingen senare signering eller
inlämning skett. Om senaste signerartillstånd/engångsjournaler eller fortsatt
betrott kvorum inte kan etableras förblir skriv-/röstrollen stoppad.
Verifierad historik får fortfarande granskas som historik.

Den existerande betalnings- och governanceförkontrollen kräver ett exakt
SDK-verifierat headerklockslag inom fem sekunder från lokal tid och rätt
levande nod. Arbets-/epochgränser gäller separat. Denna färskhetskontroll
ersätter varken ett oberoende rollbackankare eller bedömningen av misstänkt
nyckelkompromiss; felaktig klocka ger stopp, inte förlängt giltighetsfönster.

Källor: [aktuell färskhet](../../../backend/gg_protocol_payments.py) (`_fresh`),
[arbetsgränser](../../../backend/gg_protocol_work_window.py),
[kommittéhistorik](../../../backend/gg_committee_history.py),
[befintlig återställning med certifikatgolv](../../../backend/gg_observer_recovery.py)
och [historiska observercertifikat](../../../backend/gg_observer_profile.py).
**Ingen automatisk oberoende checkpointtjänst, full-disk-monotonitetskontroll
eller generell kompromissåterställning är implementerad av denna policy.**

## Säker stopp-/återstartsordning

1. Stäng berörd ny ingress/signering och avbryt ändligt arbete. Använd befintliga
   stopfunktioner och invänta exakt ägda processer och journaler.
   `STOP_PENDING` eller klick på stopp är inte bevis på avslut.
2. Bevara samma genesis, original, noncehistorik, försöksmarkeringar,
   SafePV-/SDK-tillstånd och certifikatgolv. Rensa inte replayunderlag som
   fortfarande krävs. Spara bara begränsad diagnostik utan hemligheter.
3. Avgör normal bevarad omstart kontra osäker återställning enligt ovan.
   Kontrollera kall historik och obruten unik signerarägare. Återuppta
   inte en misstänkt signerare enbart för att uppstarten lyckas.
4. Läs utfallet för redan försökt eller kraschoklar ekonomisk auktorisation.
   Ingen automatisk omsändning, omsignering, nonceåterställning eller dold
   ersättningstransaktion. En separat befintlig cancel-operation kräver egen
   granskad auktorisation och verifierat utfall; den raderar inte originalet.
5. Återuppta bara uttryckligen vald roll inom godkänd ändlig arbetsperiod,
   efter aktuell SDK-verifiering och strikt readiness. Det här dokumentet
   utlöser ingen omstart, profiländring, nätverkskontakt eller signering.

## Antaganden, acceptans och framtida utökningar

Förtroendeantaganden: operatörens pinförmedling, bygggranskning, klocka,
separata ankarförvaring och bedömning av nyckelkompromiss fungerar inom
angivet felområde. Fler profilnycklar på samma dator gör inte antagandena
oberoende. Det finns inget löfte om finalitet när alla kvorumvägar saknas.

Dessa handlingsregler väljer stopp framför gissad återhämtning när stödet
saknas. De implementerar inte generellt nya bevisfamiljer, migreringar,
kontonyckelrotation eller social kvorumåterhämtning. Sådana utökningar måste
specificera eget wireformat, signerardomäner, avgifter, kompatibilitet,
aktiverings-/återkallanderegler och deterministisk migration innan kod och
aktivering. Nuvarande svar för dem är **otillgängligt**, inte ett dolt standardval.

Verifieringen av denna specifikation är en källbunden dokumentgranskning.
Den tillför inga körresultat och passerar inte hela S4–S8. Fysisk drift,
adversariell nyckel-/diskåterställning, oberoende säkerhetsgranskning,
uthållighet och målkapacitet är separata kvarvarande acceptanskrav.
Gamla fixturepass och lokala fyra-noderspass får inte ersätta dem.

Kravens hemvist är [leveransgrind S4–S5](delivery-contract.json) och
[bekräftad användarriktning](benchmark-contract.json).
[Operatörsrecept](../../dagoblin-protocol-operators.md),
[kommittétester](../../../support/gg-consensus/financial_protocol_test.go),
[efterföljande regeltester](../../../support/gg-consensus/financial_protocol_rule_upgrades_test.go),
[skyddade governanceprofiler](../../../tests/test_protocol_integrated_profiles.py),
[engångsinlämning](../../../tests/test_protocol_operation_submission.py) och
[avstängningslivscykel](../../../tests/test_protocol_shutdown_lifecycle.py)
är befintliga underlag, inte nya testkörningar i denna ändring.

Tidigare research behålls som bakgrund:
[pinnad konsensusspecifikation](https://github.com/cometbft/cometbft/blob/v0.40.0/spec/consensus/consensus.md)
och [operatörernas incidentrapport om olika uppgraderingshöjder](https://github.com/cosmos/incidents/blob/main/hub/2025/0414_upgrade.md).
Gemensam aktiveringshöjd och bevarad historik förblir krav; inga externa
källor har hämtats på nytt under denna dokumentändring.
