# Lokalt kvorumprov: 4 → 3 → 2 → återanslutning

Version 0.2, **ÄNDRAD KÖRPLAN — DEN NYA 90-SEKUNDERSFASEN ÄR INTE KÖRD**.
De två tidigare försöken med 48 sekunder för C finns kvar som misslyckade
försök, inte som godkänd återanslutning. Hela målet är öppet.
Planen ändrar inga regler eller behörigheter. Den får prövas först efter att
den aktuella Go-/Python-versionen har granskats, byggts och fått ett nytt
verifierat nativekvitto. Basversionens H15101-prov godkänner inte ändrad källa.

## Omfång och förutsättningar

Samma befintliga TESTNET-genesis och fyra originalprofiler A–D; samma röstvikter
och kvorum tre av fyra. En dator är ett fysiskt felområde. Inga profilkopior,
ny genesis, nya konton, pengar, signeringsavsikter eller ändrade producentroller.
SDK:s vanliga tomma checkpoints får fortsätta; de räknas inte som betalningar.

En ägd hjälpares ordinarie start/stopp avgränsar provet. Under felfaserna används
bara befintliga `STOP_NODE`/`RESUME_NODE` och läsande, SDK-verifierade frågor.
Använd inte `PROBE`, `LIVE`, `NEW_LIVE`, mining/poolarbete, betalnings-/operations-
kommandon eller rå broadcast. Om något sådant arbete redan pågår är provet inte redo.

Varje styrkommando binds internt till exakt hjälparinstans, aktuell generation,
action, nodindex och en **ny** kommandopost. Kräv just den postens `DONE` och
lyckade resultat; gammal status eller ett tidigare DONE räcker inte.
`busy`, avbruten generation, hjälparbyte eller `STOP_PENDING` gör fasen ofullständig.
Inga interna kommandovärden behöver lämnas till användaren.

## Bevisgränsen för noder som stoppats

Efter ett bekräftat stopp krävs kernelterminalitet och frigjorda profilleaser.
Läs sedan begränsat och utan skrivning den **kanoniska** SafePV-filen under
den redan bundna nodprofilens `native/data/priv_validator_state.json`.
Sökvägen följer befintlig `_native_bootstrap`; anropa inte den funktionen för
att hitta filen eftersom dess bootstrap också innehåller privata seeds.
Verifiera ägd rot, identitet, vanlig fillayout och H/R/S-format; behåll endast
behövd höjd/runda/steg och små granskningsuppgifter, inte fil- eller nyckeldumpar.
Okänd, utbytt eller ogiltig SafePV gör provet INCOMPLETE; gissa ingen höjd.

SafePV:s höjd avser SDK-signering. Jämför med **certifikathöjd**, inte AppHash-
tillståndets H−1 eller UI-grafens förslag. En stoppad nodes sista varaktiga
signeringshöjd ger ett konservativt tak för redan publicerade röster.
Redan signerade meddelanden kan fortfarande vara på väg och måste tillåtas
fram till det taket. Ändra eller återställ aldrig SafePV för att få provet att gå vidare.

## Faser och acceptans

| Fas | Handling och bevis | Gräns |
| --- | --- | --- |
| Baslinje | Starta originalprofilerna, verifiera fyra verkligt READY noder, samma genesis/kommitté och ett färskt gemensamt certifikat. Bekräfta global APPLIED=83, C-nonce=82, D-nonce=0 och oförändrade egna original/försöksmarkeringar. | 60 s inklusive kallstart och baslinjefrågor |
| Tre noder | `STOP_NODE` för D/index3. Bevisa avslutat stopp, läs D:s sista SafePV-höjd H_D och behåll A/B/C. Kräv ett korrekt SDK-kvorumcertifikat med höjd **större än H_D** från de tre levande noderna. | 20 s |
| Två noder | `STOP_NODE` för C/index2. Efter terminalitet läses H_C. Sätt H_cut=max(H_C,H_D). A/B ska förbli identifierade och läsbara. Under 12 s får inget giltigt nytt certifikat ha höjd **större än H_cut**. Redan signerad trafik vid eller under H_cut är tillåten. | 22 s inklusive stopp/läsning och observation |
| Åter tre | `RESUME_NODE` för exakt ursprunglig C-profil. D förblir stoppad. Kräv korrekt kall återhämtning och ett nytt certifikat över H_cut med A/B/C; ingen klon eller signerarnollställning. | Högst 90 s; tidigare 48 s i försök 01–02 |
| Åter fyra | `RESUME_NODE` för ursprunglig D. Vänta på inhämtning och verifiera alla fyra vid samma nya höjd/rot, oförändrad genesis, global83 och C/D-noncer82/0. Kontrollera att gamla signerargolv inte sänkts. | 55 s |
| Avslut | Stoppa endast den ägda hjälparen, bevisa terminalitet, frigör journaler och städa ägd scratch. Bevara nödvändig befintlig historik och original. | 20 s |

Fasernas enskilda maxgränser summerar nu till 267 s. De ger inte den tiden
tillsammans: varje fas begränsas också av återstående arbetstid inom **220 s**.
Det kan förkorta en senare fas. Ytterligare 20 s är reserverade för stopp och
städning inom den oförändrade **totalgränsen på 240 s**; hjälparen har samma
240-sekundersgräns. Ett försök som inte hinner blir ofullständigt.
Gränser förnyas inte av polling, återanslutning eller upprepade kommandon.
Normal scratch och befintlig hjälpares runtimegräns är vardera högst 512 MiB,
med minst 10 GiB ledigt och explicita kontrollpunkter. Detta är ingen uppmätt RAM-kvot.
Om nuvarande nödvändiga runtime eller återhämtning inte ryms blir försöket
ofullständigt; höj inte budgeten eller minska acceptanskriteriet i tysthet.

RPC-fel, saknat bevis, avslutad process eller gammal UI-status bevisar inte
att två noder saknar kvorum. För den fasen behövs levande ägda A/B, observerade
SDK-höjder och verifiering av varje påstått nytt certifikat. Ett giltigt certifikat
över H_cut medan C/D verkligen är stoppade är ett allvarligt avsteg som avbryter
provet. En begränsad period utan sådant certifikat är lokalt felprovsbelägg,
inte ett universellt säkerhetsbevis.

Hämta slutbevis för en färsk gemensam höjd snabbt medan den finns i SDK:s
frågefönster; verifiera de fångade publika paketen inom provets gräns. Summa
replikräknare är inte nya betalningar. Kontosaldon jämförs vid samma rot;
eventuell förändring från redan befintlig epochavräkning måste beskrivas separat
och får inte döljas med en obevisad belöningsekvation. Inga nya ekonomiska anrop görs.

## Källor, befintliga tester och redovisning

- Kommandonas ägar-/generationskontroller och kö: [gg_local_testnet.command](../../../backend/gg_local_testnet.py)
  och [controllerproven](../../../tests/test_local_testnet_controller.py)
  (`test_stop_fences_already_approved_start_before_native_admission`,
  `test_distinct_node_commands_report_busy_instead_of_false_dedup`).
- Ägda nodlivscykler: [worker.stop_node/resume_node](../../../backend/gg_local_testnet_worker.py),
  [nod/profilbindning](../../../backend/gg_protocol_node.py),
  [avstängningsproven](../../../tests/test_protocol_shutdown_lifecycle.py).
- SafePV:s spara-före-publicering och återöppning:
  [newSafePV/checkOwnedRecoverySigner](../../../support/gg-consensus/main.go),
  [signerproven](../../../support/gg-consensus/ledger_test.go).
- Kvorum/ankare: [SDK-certifikatverifiering](../../../support/gg-consensus/financial_committee_proof.go)
  och befintliga läsande checkpoint-/kontobevis. Nytt fullständigt körbevis krävs.

En liten privat rapport ska binda käll-/verktygsversion, kommandoresultat,
H_D/H_C/H_cut, observerade certifikathöjder, gemensam slutrot, global83,
kontononcer, noll ekonomiska metodanrop, processavslut och budget/städning.
Bevara FAIL/INCOMPLETE och inflight-observationer; inga råloggar eller extra SDK-/nodkopior.
Dokumentet startar ingen körning; privata försök redovisas separat. Fysisk fleroperatörsacceptans,
hela säkerhetsmodellen och målet 200–300 block/s med 5000 TX/block förblir öppna.

## Ändring 2026-11-13: återanslutning efter kvorumförlust

Försök 01 och 02 bekräftade fyra noder, fortsatt certifiering med tre och en
begränsad period med två levande noder utan certifikat över signerarnas tak.
Båda slutade därefter på C-fasens 48-sekundersgräns och behålls som **FAIL**.
Försök 01 hade dessutom en felaktig väntan på klockbaserad grön status.
Den ändrade harnessen kräver verklig processberedskap och slutförd SDK-start,
följt av samma obligatoriska verifiering av nya gemensamma certifikat.
Processberedskap i sig bevisar inte återanslutning eller betalningsberedskap.

Den oförändrade v7-konfigurationen har i runda noll 30 s för förslag,
15 s för väntan på prevotes och 10 s för väntan på precommits. En tillämplig
timeoutväg kan därför omfatta 55 s, utöver observerad kall återhämtning på
cirka 11,4 s. Väntefaserna är villkorade; exempelvis kan en nil-majoritet
hoppa över prevote-väntan. Detta är varken en minimitid eller en garanti.
I den installerade SDK-koden sätter `enterPrecommitWait` timerflaggan utan
att ändra det exporterade steget från 6 till 7. Steg 6 kan alltså visas
medan en precommit-väntetimer pågår.

C-fasens högsta tid blir därför 90 s inom samma hårda 240/220/20-gränser.
Källan och observationerna motiverar ett längre begränsat försök; de bevisar
inte att tidsgränsen var den enda orsaken eller att nästa försök lyckas.
Den tidigare fasen med tre noder har 20 s, vilket också kan vara kortare än en 30 s väntan
på en frånvarande förslagsgivare; den begränsningen ändras inte i detta steg.
SDK:s konsensustider, kvorum, signaturkrav och säkerhetsregler ändras inte.
Ingen snabb återhämtning påstås.

Rapporten behåller begränsade offentliga start-/peer-/H/R/S-observationer
vid återanslutning och fasfel. Verifierade certifikats tidsstämpel och ålder
redovisas separat vid tre och fyra noder. Ett nytt giltigt men gammalt
certifikat kan visa kedjeprogress över signerartaket; det får inte beskrivas
som aktuell betalningsberedskap. Klockåterhämtning och övrig produktacceptans
förblir egna uttryckliga resultat.
