# Kompakt testlagring

Användarkrav 2026-11-06: behåll användbar kunskap och nödvändigt underlag,
städa återskapningsbar testdata efter körningen. Detta dokument ger ingen
utökad behörighet att radera filer.

## Före och under ett test

Använd en ny ägd TemporaryDirectory. Återanvänd installerade verktyg i stället
för att kopiera binärer, SDK:er eller virtuella miljöer till varje körning.
Normal scratchbudget är 512 MiB och minst 10 GiB ska vara ledigt. Motivera
större försök inom den aktuella uppgiften och behåll acceptanskriteriet.

`backend.test_artifact_budget.ArtifactBudget` skapar och städar en egen
testkatalog, även vid undantag. Lägg explicita `check_budget()` mellan
långvariga moment. Inträde, slutkontroll och egna kontrollpunkter mäter logiska
filstorlekar och ledigt utrymme; de begränsar inte processens kontinuerliga
eller högsta diskanvändning. För externa noder behövs också nodens egna
lagringsgränser och avstängning inom uppgiften.

```python
from pathlib import Path
import tempfile
from backend.test_artifact_budget import ArtifactBudget

with ArtifactBudget(Path(tempfile.gettempdir()).resolve()) as run:
    fixture = run.path / "fixture.txt"
    fixture.write_text("small reproducible fixture", encoding="utf-8")
    run.check_budget()
# Katalogen är nu städad. Spara endast ett kuraterat resultat utanför den.
```

Hjälparen äger bara den katalog den själv skapade. Den städar inga gamla
rapporter. Oväntad katalogidentitet avbryter städning för granskning.
Använd den inte för aktiv runtime, användardata eller fientliga parallella
filsystemändringar.

## Det som får sparas

En normal rapport är högst 1 MiB och anger syfte, exakt kommando och
källversion, verkliga resultat inklusive fel och okända fall, mätomfattning,
viktiga fynd, begränsningar och hur provet återskapas. Undvik en ny rapport
om samma uppgift redan har ett kvitto som bara behöver kompletteras.

`write_report()` accepterar kuraterade fält, kräver avslutad testmiljö och
skriver aldrig över en rapport. Vanliga credentialmönster maskeras, men det
är ingen fullständig hemlighetsdetektor: mata aldrig in råloggar, nycklar,
personliga payloads eller inloggningsuppgifter. Ett misslyckat budgetprov
förblir FAIL även om anropande kod fångar undantaget.

Behåll en minimal reproducerare bara för ett konkret olöst fel, normalt
högst 16 MiB med tydligt skäl. Hela databaser, WAL, stdout-dumpar,
återbyggbara cache-/källträd och binärkopior är inte standardunderlag.

## Efteråt

Städa i finally eller context manager, även när testet misslyckas. Kontrollera
att inga noder fortsätter skriva. Bevara refererade rapporters sökvägar och
nödvändig aktiv runtime. Rensa endast data som aktuell uppgift äger och
omfattar; använd inte lagringsregeln som ett stående raderingsmandat.

Om gamla råbevis tas bort ska sammanfattningen ange
`HISTORICAL_REPORT_ONLY`: den historiska rapporten finns kvar, men hela den
gamla körningen kan inte återverifieras från kvarvarande filer. Ett nytt prov
ska skapa färska små fixtures. Redovisa bevarat underlag och faktiskt
frigjort utrymme utan att göra planerade byte till uppmätt resultat.

Regressionerna körs med:

```powershell
.\.venv-windows\Scripts\python.exe -B -m unittest tests.test_test_artifact_budget
```
