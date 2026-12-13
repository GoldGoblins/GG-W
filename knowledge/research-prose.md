# Lokal textgranskning

Öppna **RESEARCH → TEXT**, välj **Kort sakprosa** eller **Teknisk förklaring**, skriv text och välj **Granska**. Varje stycke får tio uttryckliga ja/nej-frågor. YES betyder att en ordlista, enkel meningsgräns eller längdregel träffade; det är ingen objektiv kvalitetsdom. Ordlistorna innehåller svenska och engelska uttryck. Profilerna väljer olika synliga längdgränser.

Välj stycke och klicka på en träff för att markera dess första exakta textspann. Fler träffar har antal; högst 32 positioner visas per fråga. Original och redigerbart förslag visas bredvid varandra. Den enkla förslagsrutinen kan stryka listade förstärkningar och metainledningar, men tar inte bort reservationer. Kontrollera alltid betydelse, citat och siffror. Övriga regelträffar har konkreta redigeringsråd.

Skriv ett eget förslag och motivering och välj **Acceptera** eller **Avvisa**. Beslutet beskriver din deklarerade redaktionella bedömning. Ingen originalfil skrivs om. **Granskningsdata** visar kopierbar JSON med hela originalet, exakta styckespann, profil, regelrevision, ursprungliga träffar och dina förslag/beslut. Spara texten genom ett vanligt eget filflöde om du behöver en beständig leverans; vyn är ett utkast i RAM och återöppnar inte tidigare körningar automatiskt.

Ändrad indata eller profil märker den tidigare granskningen som inaktuell men bevarar den tills en ny granskning lyckas. Ny källa/profil får nya förslag; en oförändrad omgranskning behåller dina val. Fel och gränsöverskridanden behåller föregående granskning. Text behandlas bokstavligt, inklusive Markdown/kod; grammatisk analys och faktakontroll ingår inte.

Den gemensamma datafunktionen nås också med `gg-research workbench prose_analyze` och `prose_review`, med ett JSON-objekt på stdin. `prose_analyze` tar `text` och valfri `profile` (`CONCISE_SV` eller `TECHNICAL_SV`). `prose_review` tar samma original, profil, `expected_revision` och `edits` med `id`, `proposal`, `comment` och `decision` (`DRAFT`, `ACCEPTED`, `REJECTED`). Den räknar om analysen och avvisar fel revision, okänt stycke och dubbla ändringar. Funktionerna läser eller skriver inga filer, kör inga modeller och ger ingen åtgärdsbehörighet.

Gränser: 131 072 Unicode-tecken, högst 256 stycken, 8 192 tecken per stycke och 2 048 tecken per motivering. Ett helt tomt underlag får eget EMPTY-utfall. Blankrader avgränsar stycken; punkter, frågetecken och utropstecken används som enkel meningsgräns. Förkortningar och citat kan därför ge träffar som författaren vill avvisa.
