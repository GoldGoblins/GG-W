# Lästa uppgifter om körmiljön

SETTINGS → ACTIVITY → Uppdatera status läser värdens aktuella OS/kernel,
OS-start och namngivna lokala installer-markörer. TMOG → SYSTEM visar samma
källmärkta data. Befintlig telemetri-IPC har en fast läsoperation med fyra
sekunders deadline och stänger den ägda nativeprocessen vid fel. Denna process
är en observatör i värdens OS, inte en VM eller containergäst.
Startens förbrukade tid dras från samma fyra sekunders väntbudget. Därefter
stoppas och inväntas även venv-redirectorns faktiska barn; denna separata
terminalitetskontroll har högst en sekunds väntan. Statusrequests använder den
befintliga seriella Settings-läsaren och staplar inga observatörer.

Windows kernelversion kommer från `ntdll.RtlGetVersion`.
Versionen har tre komponenter (major.minor.build); en faktiskt körande full
kumulativ uppdateringsrevision observeras inte. En notis med en annan eller
extra revisionskomponent matchar inte. Ingen installerad UBR eller frånvaro av
omstartsmarkör får förvandla detta till ett fullständigt patch-/säkerhetskvitto.
De två separata
omstartskällorna är Windows Updates `RebootRequired` och Component Based
Servicings `RebootPending` i HKLM:s native64-bitarsvy. En närvarande markör
redovisas som ett lokalt omstartskrav. Frånvaro ger `NO_MARKER_OBSERVED`, aldrig
ett allmänt besked att OS är uppdaterat eller säkert. Ett nekat eller okänt
markörresultat förblir okänt. OS-/observatörsstart kommer från befintlig psutil.
Varje observation har separat kontrolltid; statusvyn visar provets ålder.

På Linux redovisas körande `uname` och en separat deklaration från bounded
`os-release`. Endast Debian/Ubuntu använder här `/run/reboot-required`;
andra distributioners omstartsschema är uttryckligen okänt. Detta har inte
provats som en körande Linuxgäst i denna Windows-CODE-körning.

Appens patchnummer fångas i förälderns redan laddade `LOADED_PATCH` och skickas
som ett fryst värde. En ny telemetriworker läser aldrig patchfilen för att
beskriva den äldre huvudprocessen. Observatörens processstart kallas inte
huvudappens starttid.
Förälderns PID skickas separat och får sin verkliga starttid läst av OS endast
när den är observatörens verifierade ancestor. Detta hanterar även Windows
venv-redirectorn mellan desktop och den verkliga Pythonobservatören.

Standardkontrollen kontaktar ingen Podman, VM, SSH, provider eller nätkälla.
I ACTIVITY kan användaren uttryckligen lista körande lokala gäster, välja en
etikett och begära Läs vald gäst. Valets ID hanteras internt. Samma val används
av den befintliga TMOG SYSTEM-läsningen; Rensa källval stoppar fortsatt läsning.
En listbegäran återgår till NONE efter sitt kvitto och upprepas inte implicit.

Gästadaptern stöder endast native lokal Linux Podman med `/proc`-proveniens.
`--remote=false` är tvingat, fjärrmiljövariabler skickas inte vidare och info
måste själv ange en lokal Linuxmotor. Den valda containern måste redan köra.
Inspect-PID binds till stabil processstart, fullt container-ID i cgroup och
native PID/mount/UTS/user-namespaces före och efter läsningen; inspect revalideras.
Detta är positiv proveniens för delad värdkernel, inte versionssträngslikhet.
OS-release och distributionsspecifik omstartsmarkör läses fd-relativt under
den bundna processroten. Efter proc-root-länken följs inga gästsymlänkar.
Det finns ingen exec/run/start/pull/machine/SSH-väg i adaptern. Negativ eller
förändrad proveniens ger UNKNOWN utan start eller fallback.

Windows har ingen native lokal Linux/proc-proveniens och anges uttryckligen
som unsupported i denna adapter. En Windowsvärd och en Linux-VM har separata
OS-kärnor, men ett obundet eller remote info-svar får inte intyga en läst lokal
VM. Därför är det äldre explicita `runtime_status()`-API:ts obundna
kernelrelation UNKNOWN, även när dess versionsfält har lästs. Ingen Windows
VM-adapter eller faktisk gäst-LIVE har lagts till genom dessa fält.

Välj bevarat leverantörsunderlag öppnar en lokal JSON-fil i samma appscen.
Den slutna `gg.runtime-vendor-notice.v1` innehåller `source_report` från den
befintliga Source-exporten och `assessment` med `target` (HOST/GUEST), `os`,
`kernel`, `version_scope` (RUNNING_KERNEL_ONLY/OS_RELEASE_AND_KERNEL),
`distribution_id`, `distribution_version`, `vendor`, `claim`
(AFFECTED/FIX_AVAILABLE/NOT_AFFECTED/UNKNOWN), `quote`, `quote_offset`, `scope`
och `explanation`. Releasefält är null vid en ren kernelavgränsning.
Originaltext/version, exakt citat och källans deklarerade tid bevaras; lokal
läsning har en egen tid och filversion. Källa/import är EXTERNAL_UNTRUSTED.
128 KiB fil, 64 KiB originaltext och 2 400 teckens citat är maximala gränser.

Bedömningen knyts bara till faktiskt observerad OS/kernel och eventuell exakt
distributionsversion samt rätt attribuerad leverantör. En annan eller okänd
version ger en förklarad mismatch. Källans ålder och dess tidsursprung visas.
Konsumenten verifierar reproducerbara bytes/citat, inte att filens påstådda
leverantörsursprung är äkta. Ett citerat, versionsmatchande påstående är inget
allmänt SECURE/UPDATED-kvitto, ingen CVE-motor och ingen effektbehörighet.
Alla globala uppdaterings-/säkerhetsfält förblir UNKNOWN. Ingen drift-LIVE
eller läsning av dagens externa leverantörsbesked har gjorts i denna CODE-runda.
