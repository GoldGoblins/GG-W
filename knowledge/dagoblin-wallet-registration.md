# Walletregistrering och säkra mottagare

Status: **byggt; v8 aktiverat på den befintliga lokala testkedjan**.
Källan omfattar versionsstyrd uppgradering, avgiftsfri walletregistrering,
LIGHT-/CLI-/Desktop-flöde och kontroll av betalningsmottagare. Det är inget
påstående om fullständig liveacceptans av nätverket. En ny avgiftsfri wallet
har registrerats med SDK-verifierat utfall på samma kedja. Andra nätverk måste
fortfarande verifiera och aktivera sin egen policy. Befintlig TESTNET-genesis,
historik, konton och signerade original ska bevaras. Dokumentet ger ingen
behörighet att signera, sända eller aktivera en uppgradering.

## Efterföljande ändringar av kända regler

Utökningen för efterföljande regeländringar är **implementerad och verifierad
offline, men ännu inte aktiverad på testkedjan**. Den återanvänder samma omröstning, signerade
lokala beredskap, avgiftsmandat och skyddade engångsinlämning som första
v7→v8-övergången. Första stödda regelfamilj är den befintliga walletpolicyn.
Andra regelfamiljer kräver en granskad implementation som noderna känner till;
ett förslag kan inte få nätverket att köra godtycklig kod.

Den ursprungliga uppgraderingsposten bevaras. Senare beslut binds till exakt
föregående regelversion, beslut och kommitté. Varje beslut får ett eget
beständigt kvitto i den befintliga operationsjournalens Merkle-träd, medan
nodtillståndet bara håller aktuell policy och högst en väntande ändring.
Gamla uppgraderings- och walletkvitton ska fortsätta verifieras.

CLI och Desktop använder samma befintliga förslagsflöde. Version och
föregångare hämtas från certifierat tillstånd; en väntande ändring måste
aktiveras innan nästa förslag kan lämnas in. Aktiveringshöjd avser
applikationens **tillståndshöjd**; SDK-certifikatets höjd ligger ett steg före.
Ett äldre ännu inte inlämnat förslag löper ut vid sin utgångshöjd. Ett redan
certifierat beslut följer sin bestämda aktiveringshöjd.

Ändrad walletpolicy kan göra ett gammalt registreringsarbete ogiltigt vid
aktiveringen. Det medför ingen automatisk omsignering eller omsändning.
Avgiftsfri registrering, samma walletnycklar och tidigare konton bevaras;
vanliga betalningars saldon och noncer migreras inte av denna regelfamilj.
Native- och klientproven omfattar två regeländringar i följd, aktiveringsgräns,
äldre kvitton, kall återläsning och arkivåterställning i tillfälliga fixturer.
Det är ingen aktivering på den befintliga testkedjan. Varken denna text,
ett nytt bygge eller en appomstart aktiverar en regeländring.

## Nuvarande mottagarskydd i applikationen

`protocol.recipient_check address=0x…` använder SDK-verifierat medlemskaps-
eller frånvarobevis för exakt adress, aktuellt nätverk och samma certifierade
tillstånd. Saknad kontakt, gammalt kedjetillstånd eller ogiltigt bevis är
**inte verifierbar**, aldrig ett påhittat frånvarobevis. Kontrollen signerar
eller sänder ingen betalning. CLI-menyn har valet **Kontrollera mottagaradress**.

Desktops befintliga testbetalningsruta använder samma kommando genom sin
ägda nod. Beskedet binds till exakt adress, vald avsändarnod, nätverk och
aktuell hjälparkörning; det går ut efter 15 sekunder. Adressändring tar bort
grönt besked direkt. Skicka är spärrat innan ett giltigt konto har verifierats.
Den gemensamma testbetalningskärnan kontrollerar mottagarens färska kontobevis
igen före signering och avvisar autentiserad frånvaro utan signering eller
sändning. Ett tidigare skickat originals kvitto kan fortfarande kontrolleras
utan ny sändning.

Native v7 tillåter att en extern klient skapar ett mottagarkonto vid första
insättningen. Den nya källan spärrar detta efter uttrycklig v8-aktivering i
båda betalningsvägarna; gamla v7-förlopp behåller sina regler. **Grönt betyder
ett existerande konto enligt det certifierade tillståndet**, inte att en
uppgradering är aktiverad eller att mottagarens personliga identitet är
verifierad. CLI kan exportera en färsk verifierad kontobevisfil med `proof_path`.
Den lokala webbläsarverifieraren visar registrerad wallet och verifierad
frånvaro som olika utfall. Anslutningen till GGScan återstår.
Ett signerat v8-fixturprov verifierar exporten i både den inbyggda SDK-kärnan
och WebAssembly. Ett nyregistrerat nollkonto behåller saldo noll och nonce
ett, medan bevisad frånvaro saknar saldo och nonce i klientresultatet.

## Användarens avsikt

Förhindra felsändningar genom att kontrollera den exakta walletadressen före
betalning. Endast walletadresser visas som `0x` följt av 64 gemena hextecken.
Nod-, producent- och ägarnycklar samt transaktionshashar och andra ID:n visas
utan `0x`. De befintliga nyckelrutorna ska behålla sin uppdelning.

Genesis skapar nätets första wallets en gång. Därefter ska en ny wallet
skapas och registreras genom en redan körande och verifierad nod. Den privata
nyckeln genereras på ägarens enhet och lämnar den aldrig. Noden hjälper till
med verifierad nätkontakt och registrering av den publika adressen.

Användaren har valt **ingen tokenavgift för walletregistrering**. CLI:n på
den registrerande enheten utför engångsarbetet för en kortlivad nodutmaning.
En mobil använder LIGHT-läget och en verifierad fullnod. Registreringen
startar ingen fortsatt mining, blockproduktion eller röstning. Sådana roller
kräver separata uttryckliga startval. Arbetstakt och trådantal kan anpassas
lokalt; klientens uppgift om sin hårdvara får inte sänka verifieringskraven.

Registret ska följa av nätverkets giltiga registreringar. UI och GGScan ska
använda samma verifierbara källa, utan en separat administrativ adresslista.

## Vad kodgranskningen visade

V7 skapar en tidigare frånvarande mottagare vid första insättningen
i både `financialAccountTree.transfer` och den optimerade betalningsvägen.
Obligatorisk registrering kräver därför den versionsstyrda konsensusändringen.
En lokal adressbok eller en sökträff i en explorer räcker inte för att införa
regeln.

SDK-kontobevis stöder medlemskap och autentiserad frånvaro för en oberoende
begärd adress. Den nya registreringen skapar saldo noll och nonce ett:
registreringen förbrukar nonce noll. Alla giltiga äldre konton fortsätter
kännas igen. Gamla registreringsbevis eller signaturer uppfinns inte i efterhand.

Det finns ett självsignerat offentligt `gg.protocol.account-card.v1`, men
det saknar genesisbindning och bevisar inte konsensusregistrering. Ingen
GGScan-implementation eller URL identifierades i det granskade källträdet.
En GGScan-koppling får inte påstås vara färdig av ett lokalt uppslag.

Kryptografisk nyckelgenerering kan inte matematiskt förbjudas utanför nätet.
Garantin ska vara att en aktiv wallet och en giltig betalningsmottagare
kräver nätverkets registrering. Kryptografiskt säker slump behövs fortfarande.

## Versionsbundet kontrakt implementerat i källan

1. Ett uttryckligt TESTNET-förslag binder genesis, aktuell kommitté,
   verifierad byggkälla, aktiveringshöjd och walletpolicy. Befintlig
   kommitté beslutar med strikt mer än två tredjedelar av röstvikten och
   samma röstande medlemmars beredskapssignaturer. Inga nya adminnycklar införs.
2. Walletens lokala nyckel signerar ett oföränderligt registreringsoriginal
   genom den befintliga avgiftsauktoriseringen: egen adress, nonce noll och
   tokenavgift noll. Arbetsbeviset binds till samma kropp och signatur men
   ingår inte i kroppens signaturåtagande. Arbetsomslaget kan därför förnyas
   utan omsignering när den ekonomiska epoken byts.
3. Separata, certifierade walletankare styr giltigheten med aktuell och
   föregående höjd/root. Avgiftsfri registrering kräver aktiv policy,
   autentiserad kontofrånvaro och walletnyckelns eget engångsarbete. Native
   kontrollerar dubbletter, nyckelroller, kontogräns och blockkvot innan
   signatur och arbete; ett giltigt original skapar nollkontot med nonce ett.
4. Aktiveringshöjden skiljer reglerna. Därefter avvisas oregistrerade
   betalningsmottagare i båda betalningsvägarna med särskilt utfall och
   noll avgift för just denna avvisning. Genesis och gamla regler ändras inte.
5. Original och transportförsök journalförs före sändning. Kvitto och status
   sänder inget igen. Utgången registreringskropp omsigneras eller
   återställs inte automatiskt. Relay-köer får pensionera utgångna poster
   endast mot en ny SDK-certifierad höjd; äldre poster behandlas konservativt.

## Mottagarkontroll i UI och CLI

- **Grönt:** exakt adress på rätt nätverk har ett giltigt registreringsbevis,
  eller ett giltigt äldre konto som erkänns av aktiveringsregeln.
- **Rött och spärrat:** adressformatet är fel eller ett giltigt bevis visar
  att adressen är oregistrerad.
- **Kan inte verifieras och spärrat:** nätkontakt, bevis, källa eller version
  saknas, har bytts, är för gammal eller gav timeout. Det får inte visas som
  ett bevis för frånvaro.

Adressändring tar bort ett gammalt grönt resultat. Exakt mottagare, nätverk
och aktuell registrering kontrolleras igen före signering. Ett grönt resultat
identifierar en registrerad wallet, inte en viss person eller mottagaravsikt.
GGScan kan förmedla bevis; dess söksvar är ingen självständig auktoritet.

## Kvar före aktivering

Byggkällan är ingen aktivering. Operatörer måste uttryckligen välja
aktiveringshöjd, giltighet, arbetskrav och kvot, bygga den verifierade kärnan
och genomföra acceptansen mot det befintliga nätet innan ett förslag skickas.
Själva uppgraderingsoperationen använder den befintliga avgiftsbetalda vägen
och ett finansierat konto; endast walletregistreringen har nollavgiftsregeln.

Arbetsbevis flyttar beräkningskostnad till registreraren. Nätverket har ändå
kostnader för trafik, verifiering och beständig lagring. Skyddet behöver
billig tidig avvisning, dubblettskydd, begränsade köer och resursbudgetar per
nod, samt prov mot bottrafik och lagringstillväxt. Detta är ingen garanti
mot överbelastning och inget uppmätt kapacitetsresultat.

Acceptans ska omfatta identisk gammal återspelning, aktiveringsgränsen, båda
betalningsvägarna, fel nätverk/roll/signatur, utgången och återanvänd utmaning,
dubbel registrering, avgiftsfrihet, kraschatomicitet, kallstart, LIGHT-bevis,
äldre klienter och begränsad resursåtgång under angrepp.

Kapacitetsmålet 200–300 block/s med 5 000 transaktioner per block ligger
kvar som mål. Denna ändring innehåller inget uppmätt genomströmningsresultat
och bevisar inte denna kapacitet på en viss dator eller mobil.

Referens för kostnadsasymmetri och återanvändningsskydd: Adam Back,
[Hashcash — A Denial of Service Counter-Measure (2002)](https://inet.haw-hamburg.de/teaching/ws-2018-19/technik-und-technologie-vernetzter-systeme/papers/hashcash2002.pdf).

## Explicit operatörsflöde för protokolluppgraderingen

Byggkällan har en uppgraderingsadapter för befintlig TESTNET-genesis.
Den äldre v7→v8-övergången är aktiverad enligt statusen ovan; efterföljande
v2-regeländringar är endast verifierade offline och inte aktiverade där.
Körande certifierad nod, befintliga
skyddade kommittéprofiler och separata uttryckliga operatörsval krävs. Ingen
ny genesis, ny administratörsnyckel eller automatisk aktiveringshöjd skapas.

CLI:s kommandofält accepterar ett kommandonamn följt av ett JSON-objekt.
`protocol.upgrade_draft` tar `activation_height`, `expires_height`,
`wallet_registration` och en ny utfil `path`. Policyobjektet måste innehålla
`schema: "gg.financial.wallet-policy.v1"`, `work_target`, `max_work_heights`
och `max_registrations_per_block`. Höjder och kvoter är exakta decimalsträngar;
arbetsmålet är 64 gemena hextecken. Operatören väljer alla policyvärden.
Den installerade, verifierade byggkällan binds automatiskt till förslaget.
Ett uttryckligen angivet `source_commitment` måste matcha denna byggkälla.

Efter ett uttryckligen framtaget `upgrade-draft.json` är arbetsgången:

```text
protocol.upgrade_review {"intent_path":"upgrade-draft.json"}
protocol.upgrade_readiness {"profile":"ValidatorA","intent_path":"upgrade-draft.json","path":"upgrade-ready-A.json"}
protocol.upgrade_ballot {"profile":"ValidatorA","intent_path":"upgrade-ready-A.json","path":"upgrade-vote-A.json"}
protocol.upgrade_collect {"intent_paths":["upgrade-vote-A.json","upgrade-vote-B.json"],"path":"upgrade-collected.json"}
protocol.upgrade_review {"intent_path":"upgrade-collected.json"}
```

Profilnamnen och filerna ovan är exempel; varje aktuell kommittémedlem gör
sina egna uttryckliga beredskaps- och röststeg. Utfilen måste vara ny och
innehåller bara det publika operationsunderlaget. Privata nycklar lämnar sina
befintliga skyddade profiler. Beredskap binder kontots, nodens, ägarens och
validatorns signaturer till samma förslag och verifierade lokala byggkälla.
Det är operatörens intygande, **inte fjärrmätning av någon annans programkod**.

Insamling får bara förena identiska förslagskroppar. Motstridiga signaturer,
fel nätverk, fel kommitté eller utgångna förslag avvisas. Ett delvis insamlat
förslag kan exporteras men får `submission_ready: false`. Slutligt underlag
kräver strikt mer än två tredjedelar av aktuell röstvikt och beredskap för
exakt samma röstande medlemmar. Ingen signatur läggs till eller tas bort
automatiskt för att nå gränsen.

När underlaget uttryckligen godkänts används den befintliga avgiftsbetalda
operationsvägen: `protocol.operation_review` med finansierad kontoprofil och
`intent_path`, sedan separata `protocol.operation_sign` och
`protocol.operation_submit`. `protocol.operation_outcome` kontrollerar samma
originals certifierade utfall utan omsändning. Först ett certifierat beslut
och den valda aktiveringshöjden kan aktivera registreringsregeln. Dessa
källändringar innebär inget sådant beslut.

## Lokal verifieringsomfattning, 14 november 2026

Native-provet kör riktiga SDK-tillståndsövergångar, framtida aktivering,
avgiftsfri registrering med nonce ett, felaktiga signaturer, quorum,
dubbletter, utgångstid, mottagarregler i båda betalningsvägarna och kall
återläsning. Den skyddade Pythonjournalen kontrolleras med verkliga lokala
signaturer och uttryckliga SDK-testgränser. Desktopkontrollen laddar riktig
QML och bevarad dashboardgeometri med syntetiska tillstånd. Native och WASM
är byggda från samma aktuella källgraf; fristående CLI-källpaket kontrolleras
separat. Detta ersätter inte ett nytt liveprov från Desktop och separat CLI
på det sparade nätet, mobilprov, angreppsprov eller kapacitetsacceptans.
