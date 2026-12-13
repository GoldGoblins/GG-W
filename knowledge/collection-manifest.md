# Granska en extern samling före indexering

KNOWLEDGE använder originalfilerna. Ett samlingsmanifest beskriver varje del
med ursprung, uppgiven ägare, licens, åtkomst, insamlingsmetod och observationstyp.
Uppgifterna är källdata; de ger ingen ny åtkomst eller behörighet. Okänt anges
som `UNKNOWN` eller tom text. En referens utan lokal fil får ingen påhittad text.

En del kan dessutom ha `bibliography` med exakt fälten `title`, `authors`,
`year`, `identifier`, `course_refs` och `access_mode`. Titeln är obligatorisk
och högst 200 tecken; författare och kursreferenser är listor med högst åtta
poster (160 respektive 256 tecken). Årtal är 1–9999 eller `null`, identifierare
är högst 256 tecken och åtkomst är `OPEN`, `AUTH_REQUIRED` eller `UNKNOWN`.
Exempel: `{"title":"Rotorhandbok","authors":["Ada Exempel"],"year":2025,
"identifier":"ISBN exempel","course_refs":["Mekanik / vecka 2"],"access_mode":"OPEN"}`.

**Spara referenser utan indexering** sparar samtliga deklarationer från det
granskade, oförändrade manifestet, även när inga lokala filer finns. Ingen
fulltext läses eller indexeras av den åtgärden. **Bok- och kurskatalog** söker
och bläddrar bland sparade referenser. Åtkomststatus är uppgiven av källan;
den verifierar inget konto, någon rättighet eller faktisk extern tillgänglighet.
Identiteten är manifestets sökväg och delens nyckel. Lika titlar slås inte ihop.

En separat lokal läskopia kopplas bara efter en lyckad import av de exakta
kontrollerade byten. Senare metadata ersätter aldrig läskopians ursprungliga
bibliografiska uppgifter, revision eller sparade läsposition. **Återuppta lokal
läsning** öppnar den sparade revisionen och positionen genom den vanliga läsaren.
Ändrad metadata märks som äldre lokal läskopia. Saknad originalfil eller en del
som tagits bort i ett senare sparat manifest raderar inte referensen eller den
kvarhållna läsrevisionen. Katalogen visar senaste uttryckligen sparade metadata,
inte en automatisk kontroll av manifestets nuvarande innehåll på disk.

Välj **Granska samling** i materialpanelen och öppna manifestet. Alla delar listas
innan något indexeras. Välj högst 32 lokala delar och tryck **Kontrollera urval**.
Först efter oförändrad bytekontroll kan **Indexera kontrollerat urval** användas.
Ändrade original eller deklarationer kräver en ny granskning.

Originalen ska finnas under manifestets egen mapp. Absoluta sökvägar, `..`,
länkar/junctions, privata mappar och nätadresser som filväg accepteras inte.
Källreferensens `origin` är däremot en deklaration och hämtas aldrig automatiskt.
Manifestet får innehålla 256 delar och vara högst 512 KiB. Ett urval får omfatta
128 MiB och varje original följer KNOWLEDGE:s vanliga format- och storleksgränser.

```json
{
  "schema": "gg.knowledge-collection.v1",
  "title": "Min samling",
  "entries": [
    {
      "key": "manual",
      "file": "original/manual.pdf",
      "origin": "https://example.invalid/manual",
      "owner": "UNKNOWN",
      "license": "UNKNOWN",
      "access": "UNKNOWN",
      "collection_method": "Explicitly retained local copy",
      "observation_type": "DOCUMENT"
    },
    {
      "key": "kommentar",
      "file": "",
      "origin": "https://example.invalid/comment",
      "owner": "UNKNOWN",
      "license": "UNKNOWN",
      "access": "UNKNOWN",
      "collection_method": "Reference only; original not read",
      "observation_type": "COMMENT"
    }
  ]
}
```

Tillåtna observationstyper är `DOCUMENT`, `OBSERVATION`, `COMMENT`, `REPOST`,
`SUMMARY`, `REFERENCE` och `UNKNOWN`. Täckningen räknas per typ. Indexerade
delar är inte ett mått på likvärdiga belägg, saklig kvalitet eller förståelse.
Bilder och sidor som behöver OCR behåller sitt saknade textunderlag.

Sparat utfall återöppnas i **Historik**. Där finns ursprungliga deklarationer,
faktiska delutfall, originalmanifest och rätt sparad läsrevision. En senare
ändring skriver inte om den äldre granskningen. Vid osäker lagring redovisas
redan kända indexeringsutfall; kontrollera historiken före ett nytt försök.

Samma avgränsade funktioner finns i `backend.knowledge_collections` och de
publika kommandona `collection-preview`, `collection-import` och
`collection-history` samt `collection-save` och `collection-catalog` i
`gg-knowledge`. Katalogen visar högst 32 poster per sida och behåller högst
4096 identiteter inom kunskapsbankens vanliga lagringsgräns. GUI binder revisionsvärden automatiskt;
användaren behöver inte kopiera interna värden. Preview läser manifestet,
delarnas filmetadata och endast det valda urvalets innehåll. Import skriver i
den valda lokala kunskapsbanken och historik
läser sparade poster. Ingen modell eller extern hämtning ingår.
