# Valvkontroll och MOC-underhåll

Öppna ett befintligt **Projekturval** i Datavalvet och välj **Valvkontroll**.
Ange projektets tillåtna taggar och MOC-filer relativt den valda källmappen.
En MOC är här en vanlig Markdown-anteckning som länkar direkt till andra
anteckningar. Tom taxonomi eller tom MOC-lista betyder att den delen inte har
definierats, inte att samtliga anteckningar godkänts.

**Granska och spara förslag** läser lokala Markdown-original och sparar en
separat granskningskö. Kontrollen visar taggar utanför taxonomin, saknade eller
tvetydiga länkar, borttagna rubrik-/blockmål, MOC-täckning och möjliga
sammanslagningar. Exakt lika original och ordagrant gemensamma stycken har
skilda belägg; ett överlapp betyder inte att dokumenten säger samma sak.
Kodblock, inlinekod och externa länkar granskas inte som anteckningslänkar.
Lokala bild-/bilagelänkar kontrolleras för existens utan innehållstolkning.

Taggar läses från `#tagg`, `#projekt/namn` och en JSON-lista i frontmatter:

```markdown
---
tags: ["projekt/namn", "beslut"]
---
```

Andra YAML-varianter får okänd syntax i rapporten. Planerade länkar anges som
JSON, till exempel `[{"from":"Plan.md","target":"Nästa steg"}]`. En saknad
länk som är uttryckligen planerad får en framåtreferens i kön; även planerade
länkar som ännu inte skrivits behålls. En redan fungerande planerad länk
redovisas inte som olöst.

**Behåll förslaget** och **Avvisa** sparar en daterad granskningsanteckning.
De ändrar inga original. Öppna originalet och använd det vanliga granskade
redigeringsflödet när en faktisk ändring ska göras. Vid ändrad fil visas att
förslaget gäller den äldre versionen; gamla förslag och beslut skrivs inte om.
En återöppnad rapports versionsstatus gäller de observerade originalen. Nya
filer och nya länkar kräver en ny kontroll.

En flyttad originalfil följs genom samma verifierade filidentitet som övriga
Datavalvet. En annan fil som återanvänder sökvägen får aldrig ersätta den.
Om originalet eller rotmappen inte längre kan identifieras blir status okänd.
Relativa länkar använder Datavalvets vanliga prioritet; fragment i länkar är
inte taggar. Inlinekod skiljer på olika antal backticks, även när kortare
backticks finns inuti ett kodspann. Kontrolldialogen stängs när Datavalvet
döljs eller byter värd.

Gränserna är 128 anteckningar, 4 MiB text, 4 096 katalogposter och 256 förslag.
Kontrollen har en observationsbudget på 0,5 sekunder mellan lässtegen. En
gräns, oläsbar fil eller utebliven del ger **PARTIAL** med synliga luckor.
Saknat material i en partiell inventering blir olöst, inte bevisat borttaget.
MOC-täckning är direkta observerade länkar, inte ett mått på kunskapskvalitet.
Högst 64 rapporter och 4 096 granskningsbeslut sparas; gränsen ger ett tydligt
fel och raderar inget automatiskt.

Samma funktioner nås via det befintliga `gg-knowledge vault request.json`:
`lint`, `lint-history`, `lint-review` och `lint-open`. De använder samma
projekturval, skyddade filupplösning och versionskontroller som Datavalvet.
GUI binder referenserna automatiskt. Ingen nätåtkomst, modell, automatisk
MOC-uppdatering eller sammanslagning startas av kontrollen.
