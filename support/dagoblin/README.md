# DAGoblin kapacitetsmodell

Offlineverktyget räknar exakt på angivna resurser. Det startar inga noder,
använder inga privata nycklar och ändrar inga hastighetsgränser.

```text
python support/dagoblin/analyze.py --json
python support/dagoblin/analyze.py --input support/dagoblin/capacity.example.json
```

Exempelfilen är ett **hypotetiskt scenario**, inte en mätning av din dator:
6 Gbit/s, 80 % budget, 1 000 transaktioner à 250 byte och 300 MiB RAM med
100 MiB reserverat, två sekunders datafönster och dubblerad lagringsstorlek.
Den visar hur ett minnesfönster kan bli begränsande även med snabb länk.
Köminnet är bara en del av processens RAM. CPU, GPU, disk, exekvering och
konsensus är ospecificerade i filen och får inte antas oändligt snabba.

Anpassa en egen JSON-fil. Alla tal måste vara heltal eller exakta rationaltal
som `"4/5"`; 0.8 accepteras inte. Enheter är skiftlägeskänsliga:
`Gbit/s` = decimala bit, `Gib/s` = binära bit, `GiB/s` = binära byte.

`capacity_bounds` accepterar `link`, `cpu_sign`, `cpu_verify`, `gpu`, `storage`,
`memory` och `checkpoint`; använd bara relevanta, faktiskt kända parametrar.
Detaljerade fält och standardvärden står vid funktionerna i `analyze.py`.
Ett CPU-steg kan exempelvis anges som
`{"p95_nanoseconds":1000000,"workers":4,"transactions_per_batch":1}`.
Det är ett räkneexempel; använd egna mätvärden. Arbetarna måste kunna använda
sina resurser samtidigt, annars blir summan missvisande.

Resultatets `scenario_*` är ett villkorat scenario. Bytebaserade tak ligger i
`byte_model_upper_bound_*`. Invers p95-tid är ett servicescenario och ger
varken ett matematiskt prestandatak eller en säker schedulerhastighet. För det
behövs uthålligt end-to-end-prov, svanstider och begränsade köer.

Övriga operationer: `wire_budget`, `retained_buffer`, `checkpoint_batch_cost`,
`peer_polling_cost`, `link_bytes_per_second` och `comparison_eligibility`.
De anropas med `{"operation":"namn","parameters":{...}}` via fil eller
`--input -` på stdin. Inga hastighetsvinster eller kryptografiska skydd bevisas
av en deklaration om lika testvillkor.

`signed_inclusion_window` placerar verifierade DAG-inkluderingar per sekund.
Ange `window_seconds` och `start_utc_ns` som två exakta UTC-tider i
nanosekunder för det möjliga startintervallet. `start` och `end` innehåller
`certificate_height`, `certified_blocks`, `certified_transactions` och
`rejected_transactions` från kontrollpunkter på samma verifierade kedja.
Det valfria `certified_time_ns` är kontrollpunktens applikationstid
`state.protocol.time_ns`.

`certified_mining_window.start_utc_ns` innehåller den lokala väggklockans
två tidsvärden runt arbetstrådens start. Använd intervallet när den lokala
klockan är tillförlitlig under provet. Fältet är tomt om klockan gick bakåt vid
starten. `started_monotonic_ns` avser samma start på den monotona klockan.

I `batches` används en rad per SDK-höjd med `first_position`,
`sdk_height`, `time_ns`, `blocks`, `applied` och `rejected`. Som alternativ
kan `pages` innehålla de verifierade JSON-svaren från `protocol.scan_inclusion`
i positionsordning. Ange då `genesis_hash` i båda kontrollpunkterna och
`certificate_hash` i `end`. Det senare är blockhashen i slutcertifikatets
signerade SDK-header, normaliserad till gemener. Alla sidor ska komma från
just det certifikatet. Analysen slår ihop rader på samma SDK-höjd över
sidgränser och stämmer av block, utförda och avvisade mot kontrollpunkterna.

Spara sidorna med `page_path` i [den anslutna GG-CLI:n](../gg-cli/README.md).
Varje efterföljande sida med ett `sdk_window` får börja med föregående sidas
sista DAG-rad om den också innehåller nya rader. Den gemensamma raden måste
stämma exakt och räknas en gång. SDK-fönstret kan då täcka höjder som ligger
mellan den gemensamma raden och första nya raden. En höjd utan täckning
förblir okänd. Den sparade sidan återger vad noden verifierade under
läsningen. För oberoende kryptografisk återverifiering krävs slutcertifikatet
och underliggande historik.

Varje sekund är öppen vid början och stängd vid slutet. Om en kontrollpunkt
saknar tid är kanten okänd. Signerad inkluderingstid och lokal observationstid
mäts var för sig.

[Forskningsunderlag](../../knowledge/research/dagoblin/README.md).
