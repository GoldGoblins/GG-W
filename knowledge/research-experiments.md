# Lokala experiment och granskningsutkast

Öppna RESEARCH → jämförelse → Experiment och granskningsrapporter. Samma ändliga
operationer finns i `gg-research workbench experiment_create` med JSON på stdin.
Ingen operation startar modeller, nätverk eller experimentkod. Värden och
statusförklaringar är attribuerade deklarationer, aldrig automatisk faktasanning.

Skapa först ett experimentobjekt:

```json
{"title":"Eget fryst prov","start_month":"2026-01","end_month":"2026-03",
 "sample_seed":"sample-1","sample_size":1,"variants":["candidate"],
 "attempt_seeds":["seed-1"],"method":{"kind":"DELTA_LOSS",
 "direction":"LOWER_IS_BETTER","description":"Rapporterat värde minus baslinje",
 "unit":"reported units"},"denominator":1,"filter":"Inga extra filter",
 "steps":"Frys källor; spara samtliga försök; bedöm; skriv rapport",
 "population":[{"case_id":"case-1","month":"2026-01","baseline_raw":10,
 "references":[],"component_versions":{}}]}
```

`population` är hela frysta urvalsramen, inklusive uttryckligt uteslutna fall med
`exclude_reason`. Urvalet rangordnas med SHA256 av versionsnamn, seed och case-ID;
det är reproducerbart och ändrar inte Pythonprogrammets slumpgenerator. Alla
månader redovisas, även utan valda fall eller observationer. Variants/attempt_seeds
definierar förväntade försöksslotar; upprepade försök måste ha egna attempt-ID:n.

Spara en lista råförsök via knappen eller `experiment_append`:

```json
{"experiment_id":"det sparade ID:t","expected_revision":1,"attempts":[
 {"attempt_id":"attempt-1","case_id":"case-1","variant":"candidate",
  "seed":"seed-1","state":"FAILED","raw_value":null,
  "failure":"Försöket avbröts innan mätning","assessment_text":"Kvar att utreda"}],
 "workflow_state":"INTERRUPTED"}
```

Tillstånd är SUCCESS, FAILED eller ABORTED. Även misslyckade och upprepade försök
bevaras; inget bästa-försök väljs automatiskt. Bedöm med `experiment_assess`
(`experiment_id`, `expected_revision`, `as_of`, `max_age_days`, `open_objection`).
Rå siffra, bedömningstext och härledd förlust visas separat. Positiv DELTA_LOSS är
en försämring. Okänd metod/nämnare, saknad baslinje, uteblivet eller blockerat försök
ger synlig lucka. Median/topplista över kända förluster anger sin begränsning.

Källreferenser använder existerande Workbench-observationer, exempelvis från
`observe`. Varje `references`-post har `session`, `observation_id`, `version`,
`offset` och `length`. Ursprunglig text måste finnas och version/span stämma.
Källknappen återöppnar samma observation och position. Om den ändrats eller saknas
visas felet och det tidigare sparade utdraget som historisk snapshot.

Sammansatta försök använder `components` med `component_id`, `period`,
`data_version`, `state`, `value`, `references`, `observed_at`, `effective_at`, `note`.
Fallets `component_versions` väljer uttryckligen komponentversion. OBSERVED och
INACTIVE kräver källunderlag; INACTIVE kräver explicit 0. MISSING får inget numeriskt
värde. LATER_CHANGE/CONTRADICTION, motsägande värden i samma period/version,
saknad eller för gammal observationstid blockerar måttet med förklaring.
Senare perioders status skriver inte om tidigare period. Källans deklarerade
observationstid, gällande tid och Workbenchs journalföringstid är separata.

`experiment_draft` sparar rapportsteget. `experiment_open_experiment` kan öppna
senaste eller en uttrycklig äldre revision. Research, bedömning och rapport har
egna vanliga observationsartefakter och förblir tillgängliga efter avbrott.
Rapportframgång, okänd intäkt och ej utförd extern effekt är separata fält.

`experiment_export` tar `experiment_id`, `revision`, `path` och `format` HTML/PDF.
Målet måste vara en ny lokal fil. HTML är självständig med riktiga rad- och
källankare, en graf från samma rader och exakt sparad källtext. PDF byggs med
installerad QtPrintSupport/PyMuPDF och interna GoTo-länkar till de tryckta
källutdragen. Ingen fysisk skrivare används. Korta rapporter tillåter högst128
rader; större leveranser kräver ett nytt uttryckligt avgränsat urval.
