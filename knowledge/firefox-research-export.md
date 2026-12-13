# Firefox: valda länkar till GG RESEARCH

Tillägget i `integrations/firefox-research` använder en synlig verktygsknapp,
activeTab och Native Messaging. Det lämnar bara uttryckligt valda länkreferenser
till den befintliga källjournalen. En ny länkkö är pausad. En befintlig kö behåller
sitt läge. Exporten startar ingen hämtning och ger ingen agent ny behörighet.

På Windows förbereder `gg-firefox.cmd setup --directory SÖKVÄG` ett värdmanifest.
Lägg till `--register` endast vid uttrycklig installation för den aktuella
användaren. Det registrerar manifestet i HKCU för Firefox; ett annat befintligt
manifest skrivs inte över. Inga administratörsrättigheter behövs. Den medföljande
`gg-firefox-native.cmd` kör en enda JSON-förfrågan över stdin/stdout och avslutas.

För utvecklingsprov kan användaren själv läsa in tilläggets manifest som
tillfälligt tillägg i Firefox via about:debugging. Permanent distribution följer
Firefox vanliga signerings- och tilläggsinstallation. Inloggning och eventuella
webbläsarbehörigheter hanteras synligt av användaren.

Knappen samlar visningsfönstret, markerat sidområde eller första träffen för ett
angivet CSS-område. Granska kryssrutorna och välj Exportera. Ursprungssida,
område, scrollfönster, budget och eventuell avkapning följer samma sparade
underlag i RESEARCH. Destinationstext, underlänkar, bilder och video är olästa.
En konturmarkering ändrar inte textfärg, bakgrund eller tangentbordsfokus.

Gränser: en aktuell sida, högst 5 000 undersökta element, 512 länkar och 256 KiB
per meddelande. Ej laddat material och återstående mängd efter avkapning är
okända. Inga automatiska scrollningar eller Visa mer-klick utförs. Länk- och
bildstatus beskriver just denna export; tidigare research kan ha annan status.

Tilläggets popup och källjournalen kan provas isolerat utan installerat Firefox.
Det ersätter inte ett faktiskt Firefoxprov med installerat tillägg och värd.

Arkitekturen följer Mozillas dokumentation för
[Native Messaging](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/Native_messaging)
och [scripting.executeScript](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/API/scripting/executeScript).
Utvecklingsinstallation beskrivs i
[Firefox Extension Workshop](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/).
