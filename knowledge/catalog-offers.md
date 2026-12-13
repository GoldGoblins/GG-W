# Erbjudanden och källvillkor i paketregistret

EXTENSIONS läser villkor från det befintliga paketets `catalog_terms`.
Fältet stöds i JSON-manifest, i en uttrycklig lokal paketdeklaration och som
ett JSON-objekt på en frontmatterrad i `SKILL.md`. Befintlig paketexport,
importgranskning och import bevarar fältet. Ingen extern källa hämtas.

Varje erbjudande anger `id`, `provider`, exakt `model`, `modalities`, `plan`,
`source`, `period`, `price`, `access`, `quota`, `subscription` och `drift`.
`source` samt varje delpost har en egen `source` med offentlig HTTPS-`url`,
`checked_at` och `valid_until`. Datum är ISO 8601 med tidszon; en okänd
giltighetsgräns är `null`. Källan är en deklarerad referens. En importerad
kontrolltid bevisar inte att GG har läst den externa källan.

- `period`: `starts_at`, `ends_at`, vardera datum eller `null`.
- `price`: `kind` (`SIGNUP_CREDIT`, `RECURRING_FREE_TIER`, `PAID`, `UNKNOWN`),
  `basis` (text eller `null`) och `source`.
- `access`: `requirements` (textlista), `seat_type`, `admin_enable`,
  `api_credits` (text eller `null`) och `source`.
- `quota`: `pool_id`, `capacity`, `remaining`, `unit`, `reset_at`, `rollover`
  och `source`. Okända värden är `null`; kapacitet/kvar är ändliga icke-negativa
  tal. Poolidentiteten gäller inom en provider. Återställning och rollover är
  separata uppgifter.
- `subscription`: `reported_plan` (text eller `null`) och `source`.
- `drift`: `reported_status` (`SUCCEEDED`, `FAILED`, `UNKNOWN`) och `source`.

Rotobjektet har `schema: "gg.workbench.catalog-terms.v1"` och en `offers`-lista.
Alla fält ovan krävs; okända skalärer är uttryckligen `null`. Högst 16
erbjudanden, 16 strängar per lista och totalt 16 KiB accepteras. Inga fält för
kontoverifiering, effektbehörighet eller körkommandon får importeras.

På den vanliga vägen: granska/importera den portabla paketmappen i COMMANDS,
återöppna dess sparade Datavalv-genväg, uppdatera paketregistret och öppna
SETTINGS → EXTENSIONS. Erbjudanden och egna källdatum finns i paketets tooltip
och filter. VILLKOR öppnar samma uppgifter i en rullbar, markerbar läsvy och
begär den vanliga statiska förkontrollen. Den befintliga explicita baselineåtgärden sparar lästa lokala
källbytes med villkoren. Nästa katalogläsning knyter den senaste sparade
villkorsposten till exakt samma paketidentitet. Namnlikhet räcker inte.

En källa äldre än 30 dagar, en passerad giltighetsgräns eller erbjudandets
slutdatum gör visningen historisk. Framtida uppgifter är obekräftade. Råvillkor,
deras källor och paketets `source_revision` ändras inte av tidens gång.
Historiska villkor visas fortsatt, men aktuell prisform blir okänd. Ett
misslyckat aktuellt underlag kan inte radera en tidigare sparad baseline.
Även efter en ny tom baseline visas senaste sparade icke-tomma åtkomstfält
med sina egna ursprungliga källor och snapshotdatum. Exakt erbjudandeidentitet,
provider, modell, modalitet och plan måste stämma; fälten ger ingen behörighet.
Samma bevaring gäller senaste kända prisform och prisgrund, med respektive
ursprunglig priskälla, deklarerad kontrolltids ålder och snapshotdatum.
En senare `UNKNOWN`/`null`-prispost gör inte ett äldre pris aktuellt och döljer
inte dess sparade källunderlag.

Delade pooler räknas en gång per provider över modeller och paket. Motstridiga
eller åldrade observationer ger okänd deklarerad kvarvarande kapacitet.
Även en konsekvent deklaration är inte verifierad kontokapacitet:
`usable_quota`/`usable_remaining` är alltid `null`, `account_access` är
`UNKNOWN` och drift/abonnemang är endast rapporterade uppgifter. Funktionen
har ingen konto- eller provideranslutning och tilldelar ingen authority.
