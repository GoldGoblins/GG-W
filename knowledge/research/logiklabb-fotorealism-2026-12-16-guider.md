# Logiklabb · 234 guider för fotorealistisk 3D

16 december 2026 · [Analys, mätningar och rekommenderade prov](./logiklabb-fotorealism-2026-12-16.md)

Blender 52, Unreal Engine 60, Unity 52 varav 23 i HDRP-manualen och 29 hos Catlike Coding, Godot 32, Three.js 13 och LearnOpenGL 25. Forskningsartiklar, projektsidor, användarens bilder och lokal källkod räknas separat. Inga dubblerade adresser eller alternativa språkversioner ingår i antalet.

## Granskade guider

Varje numrerad rad är en egen guide, ett kapitel eller en teknisk manualsida med praktisk vägledning. Sökordet återfanns i det granskade innehållet. Rådet i sista kolumnen är min tillämpning på GG. Källorna beskriver olika versioner och renderare och deras inställningar kan inte kopieras rakt av till WebGL. För Blender anges manualens versionsgren vid länken, där dev kan ändras. Där användes indexerade manualavsnitt. För övriga grupper användes text från öppnade sidor. Avsnittsgranskning innebär att video, kommentarer, övriga flikar och alla reglage i programmens gränssnitt inte ingår.

### Blender · 52

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 1 | [Principled BSDF · latest](https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/principled.html) | Coat | Skilj vaxets ytglans från spridningen under druvans skal. Bedöm Coat Weight och Subsurface Radius separat. |
| 2 | [Principled Hair BSDF · latest](https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/hair_principled.html) | Melanin | Variera pigment mellan hårstrån och styr den första reflexens bredd med egen roughness för vargpäls. |
| 3 | [Glass BSDF · dev](https://docs.blender.org/manual/en/dev/render/shader_nodes/shader/glass.html) | Rotation | Anpassa glansriktningen efter tangenten i räfflat glas. Kontrollera rotationen med ett långt reflexljus. |
| 4 | [Principled Volume · 3.1](https://docs.blender.org/manual/en/3.1/render/shader_nodes/shader/volume_principled.html) | Temperature | Håll isär densitet, rökfärg och temperaturdriven emission när elden vid stranden utvärderas. |
| 5 | [Bump Node · 4.4](https://docs.blender.org/manual/en/4.4/render/shader_nodes/vector/bump.html) | Filter width | Lägg porer i Height och justera Distance och Filter Width innan styrkan höjs. Kontrollera flimmer. |
| 6 | [Displacement Node · 4.4](https://docs.blender.org/manual/en/4.4/render/shader_nodes/vector/displacement.html) | subdivided | Dela upp underlaget innan verklig displacement och kalibrera höjd i samma längdenhet som modellen. |
| 7 | [Normal Map Node · 3.6](https://docs.blender.org/manual/en/3.6/render/shader_nodes/vector/normal_map.html) | tangent | Välj tangentrum för deformerbara ytor och jämför styrka noll och ett vid roterad belysning. |
| 8 | [Image Texture Node · 3.5](https://docs.blender.org/manual/en/3.5/render/shader_nodes/textures/image.html) | interpolation | Testa interpolering och kantläge på bladatlasen. Undvik att intilliggande blad läcker in. |
| 9 | [Noise Texture Node · 3.0](https://docs.blender.org/manual/en/3.0/render/shader_nodes/textures/noise.html) | scale | Bryt kopplingen mellan brusets frekvens och provrutnätet som kan ge regelbundna fläckar i havet. |
| 10 | [Voronoi Texture Node · 3.0](https://docs.blender.org/manual/en/3.0/render/shader_nodes/textures/voronoi.html) | Randomness | Använd lägsta nödvändiga dimension för cellmönster. Utvärdera Randomness på markens sprickor. |
| 11 | [Environment Texture Node · 5.0](https://docs.blender.org/manual/en/5.0/render/shader_nodes/textures/environment.html) | Non-Color | Läs miljökartans färgrymd korrekt och kontrollera filtreringen i små starka ljuskällor. |
| 12 | [Fresnel Node · 4.5](https://docs.blender.org/manual/en/4.5/render/shader_nodes/input/fresnel.html) | BSDF | Låt brytningsindex och ytans normal styra reflexandelen vid flacka vinklar. |
| 13 | [Texture Coordinate Node · latest](https://docs.blender.org/manual/en/latest/render/shader_nodes/input/texture_coordinate.html) | UV map | Ange UV-set uttryckligen för separat bakning. Kontrollera att instanserna får avsedda koordinater. |
| 14 | [Bevel Node · latest](https://docs.blender.org/manual/en/latest/render/shader_nodes/input/bevel.html) | samples | Jämför Bevel Radius och Samples som referens för ljus runt stenhörn. Modellera synliga profilkanter. |
| 15 | [Layer Weight Node · latest](https://docs.blender.org/manual/en/latest/render/shader_nodes/input/layer_weight.html) | Facing | Granska Facing längs silhuetten. Använd vinkelvikten sparsamt där fibrer fångar kantljus. |
| 16 | [Render Baking · 2.80](https://docs.blender.org/manual/en/2.80/render/cycles/baking.html) | selected to active | Baka högupplöst form till valt mål med Selected to Active. Justera bur och strålavstånd vid genomslag. |
| 17 | [Sampling · 5.3](https://docs.blender.org/manual/en/5.3/render/cycles/render_settings/sampling.html) | Denoising | Jämför brusgräns, sampel och avbrusning på små bladnerver. Kontrollera även följden av bildrutor. |
| 18 | [Light Paths · dev](https://docs.blender.org/manual/en/dev/render/cycles/render_settings/light_paths.html) | Transparent | Mät separat hur genomskinliga studsar påverkar täta lövverk och hur glansstudsar påverkar reflexer. |
| 19 | [Performance · 5.0](https://docs.blender.org/manual/en/5.0/render/cycles/render_settings/performance.html) | BVH | Jämför minne och tid för kurvornas acceleration i pälsreferensen före ökad hårtäthet. |
| 20 | [Cycles Volumes · latest](https://docs.blender.org/manual/en/latest/render/cycles/render_settings/volumes.html) | Step size | Halvera volymens steglängd och jämför förlorade småskaliga former mot renderingstiden. |
| 21 | [Cycles Object Settings · 3.0](https://docs.blender.org/manual/en/3.0/render/cycles/object_settings/object_data.html) | shadow terminator | Inspektera skugggränsen på gles geometri. Mät först felet med oförändrad Shadow Terminator. |
| 22 | [Reducing Noise · 5.3](https://docs.blender.org/manual/en/5.3/render/cycles/optimizations/reducing_noise.html) | Filter Glossy | Jämför indirekta studsar och Filter Glossy mot en ren referens. Kontrollera förlorade ljusdetaljer. |
| 23 | [Color Management · 3.6](https://docs.blender.org/manual/en/3.6/render/color_management.html) | color space | Lås OCIO-konfiguration, exponering och vytransform för att jämföra samma scen i två motorer. |
| 24 | [Light Objects · 5.1](https://docs.blender.org/manual/en/5.1/render/lights/light_object.html) | soft shadows | Separera ljuskällans storlek från spotkonens kant när halvskuggan ställs in. |
| 25 | [World Environment · 5.0](https://docs.blender.org/manual/en/5.0/render/lights/world.html) | emission | Använd omgivningens riktade ljus för skuggfärgen och kontrollera dess bidrag i nattläget. |
| 26 | [Cameras · 3.6](https://docs.blender.org/manual/en/3.6/render/cameras.html) | focus | Matcha sensor, brännvidd, fokusavstånd och bländare innan närbilder jämförs. |
| 27 | [Passes · latest](https://docs.blender.org/manual/en/latest/render/layers/passes.html) | Cryptomatte | Spara separata material-, ljus- och objektpass. Avgör om en avvikelse kommer från pigment eller belysning. |
| 28 | [Subdivision Surface Modifier · 3.0](https://docs.blender.org/manual/en/3.0/modeling/modifiers/generate/subdivision_surface.html) | topology | Kontrollera topologin och profilens krympning när Subdivision Levels höjs på nos, ögon och klövar. |
| 29 | [Solidify Modifier · 5.0](https://docs.blender.org/manual/en/5.0/modeling/modifiers/generate/solidify.html) | offset | Ange tjocklek och Offset för segelkanter. Granska baksidor och normalriktning. |
| 30 | [Decimate Modifier · 5.0](https://docs.blender.org/manual/en/5.0/modeling/modifiers/generate/decimate.html) | triangles | Mät triangelantal efter Decimate och jämför plana partier och silhuett var för sig. |
| 31 | [Displace Modifier · 5.0](https://docs.blender.org/manual/en/5.0/modeling/modifiers/deform/displace.html) | Midlevel | Lås texturkoordinater, nollhöjd och styrka så att stenytan behåller kontakt med marken. |
| 32 | [Distribute Points on Faces · 5.1](https://docs.blender.org/manual/en/5.1/modeling/geometry_nodes/point/distribute_points_on_faces.html) | Poisson Disk | Använd Poisson Disk och minimiavstånd för växter. Styr täthet separat från fördelningen. |
| 33 | [Instance on Points Node · 5.0](https://docs.blender.org/manual/en/5.0/modeling/geometry_nodes/instances/instance_on_points.html) | Rotation | Välj grenvarianter som instanser och orientera dem med fördelningens lokala rotation. |
| 34 | [Realize Instances Node · 5.0](https://docs.blender.org/manual/en/5.0/modeling/geometry_nodes/instances/realize_instances.html) | attributes | Behåll delade instanser tills export kräver geometri. Kontrollera vilka färgattribut som överlever. |
| 35 | [Raycast Node · 4.5](https://docs.blender.org/manual/en/4.5/modeling/geometry_nodes/geometry/sample/raycast.html) | interpolating | Rikta strålar mot marken och använd träffpunkt och interpolerad normal för placering av småsten. |
| 36 | [Curve to Mesh Node · 5.4](https://docs.blender.org/manual/en/5.4/modeling/geometry_nodes/curve/operations/curve_to_mesh.html) | profile | Ge rankor och klängen avsmalnande kurvprofil och begränsa spetsiga skarvar i krökar. |
| 37 | [Seams · 5.0](https://docs.blender.org/manual/en/5.0/modeling/meshes/uv/unwrapping/seams.html) | seam | Lägg sömmar på baksidan av stolpar och längs naturliga övergångar i kroppen. |
| 38 | [UV Operators · 5.0](https://docs.blender.org/manual/en/5.0/modeling/meshes/editing/uv.html) | Angle Based | Jämför vinkelbaserad och konform UV-utveckling med ett rutmönster på böjda ytor. |
| 39 | [UV Editing · 3.6](https://docs.blender.org/manual/en/3.6/modeling/meshes/uv/editing.html) | Round to Pixels | Variera UV-öarnas förskjutning med bibehållen fiberriktning. Kontrollera pixelpassning runt sömmar. |
| 40 | [Texture Paint · latest](https://docs.blender.org/manual/en/latest/sculpt_paint/texture_paint/introduction.html) | UV texture | Provmåla över UV-sömmar och verifiera att redigerade bilder följer med efter omladdning. |
| 41 | [Physical Properties · latest](https://docs.blender.org/manual/en/latest/physics/cloth/settings/physical_properties.html) | pressure | Ställ in seglets tygstyvhet och massa. Skilj vindlast för öppet tyg från tryck i en sluten volym. |
| 42 | [Collisions · 5.3](https://docs.blender.org/manual/en/5.3/physics/cloth/settings/collisions.html) | distance | Kontrollera kollisionsavstånd vid masten och självkontakt när seglet viker sig. |
| 43 | [Cache · latest](https://docs.blender.org/manual/en/latest/physics/cloth/settings/cache.html) | Cache | Ogiltigförklara simuleringscachen efter ändrad segelform. Jämför samma bildrutor vid ombakning. |
| 44 | [Glare Node · 5.0](https://docs.blender.org/manual/en/5.0/compositing/types/filter/glare.html) | intensity | Justera ljusspridning efter att ljusnivåerna säkrats. Kontrollera att skummet behåller lokal kontrast. |
| 45 | [Denoise Node · 5.2](https://docs.blender.org/manual/en/5.2/compositing/types/filter/denoise.html) | Denoising Normal | Använd normal och albedo som stöd vid avbrusning av offlinebilden. Granska bladkonturer mot himlen. |
| 46 | [Vector (Motion) Blur Node · 3.1](https://docs.blender.org/manual/en/3.1/compositing/types/filter/vector_blur.html) | Maximum Speed | Begränsa extrema rörelsevektorer och kontrollera strimmor runt vingspetsar. |
| 47 | [Cryptomatte Node · 4.4](https://docs.blender.org/manual/en/4.4/compositing/types/mask/cryptomatte.html) | matte | Isolera bär och blad med separata objektmasker för att mäta deras ljusfördelning var för sig. |
| 48 | [glTF 2.0 · 3.6](https://docs.blender.org/manual/en/3.6/addons/import_export/scene_gltf2.html) | actions | Testa exportläget för animationer och spela upp varje klipp efter återimport. |
| 49 | [Raytracing · 4.4](https://docs.blender.org/manual/en/4.4/render/eevee/render_settings/raytracing.html) | light leaks | Jämför strålsteg och återbruk av grannprover vid tunna väggar där ljus kan läcka. |
| 50 | [Light Probe Volume · dev](https://docs.blender.org/manual/en/dev/render/eevee/light_probes/volume.html) | surfel | Justera probförskjutning och ytsamplingsdensitet nära arkader. Kontrollera skuggsidan. |
| 51 | [EEVEE Material Settings · 3.6](https://docs.blender.org/manual/en/3.6/render/eevee/materials/settings.html) | Refraction | Kontrollera versionsspecifika begränsningar för genomskinliga skuggor och skärmbaserad brytning. |
| 52 | [GPU Rendering · 5.1](https://docs.blender.org/manual/en/5.1/render/cycles/gpu_rendering.html) | GPU Compute | Kontrollera att vald beräkningsenhet faktiskt används av referensscenen och logga minnesbehovet. |

### Unreal Engine · 60

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 53 | [Physically Based Materials](https://dev.epicgames.com/documentation/en-us/unreal-engine/physically-based-materials-in-unreal-engine) | Roughness | Behandla rena material som metall eller dielektrikum. Justera glansens bredd med Roughness och kontrollera uppmätt basfärg. |
| 54 | [Material Inputs](https://dev.epicgames.com/documentation/en-us/unreal-engine/material-inputs-in-unreal-engine) | anisotropic | Kontrollera Specular och riktad anisotropi under roterande ljus på metallbeslag. |
| 55 | [Shading Models](https://dev.epicgames.com/documentation/en-us/unreal-engine/shading-models-in-unreal-engine) | Clear Coat | Välj ljusmodell per yta. Jämför tvåsidigt blad, lackskikt och vanlig ogenomskinlig sten. |
| 56 | [Material Blend Modes](https://dev.epicgames.com/documentation/en-us/unreal-engine/material-blend-modes-in-unreal-engine) | Opacity Mask Clip Value | Ställ Opacity Mask Clip Value mot bladets uppmätta täckning i flera mipnivåer. |
| 57 | [Adding Detail Textures to Unreal Engine Materials](https://dev.epicgames.com/documentation/en-us/unreal-engine/adding-detail-textures-to-unreal-engine-materials) | Detail texturing | Blanda separat detaljnormal och fin färg i korrekt fysisk skala på bryggplankorna. |
| 58 | [Using Texture Masks](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-texture-masks-in-unreal-engine) | Alpha Channel | Packa oberoende materialmasker och kontrollera varje kanal efter export och komprimering. |
| 59 | [Using the Emissive Material Input](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-the-emissive-material-input-in-unreal-engine) | Emissive Strength | Håll lågans emissionsfärg och ljusstyrka oberoende. Kontrollera hur starkt den faktiskt belyser omgivningen. |
| 60 | [Using Fresnel in Your Unreal Engine Materials](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-fresnel-in-your-unreal-engine-materials) | BaseReflectFractionIn | Kalibrera reflex vid vinkelrät infallsvinkel innan kantreflexen på ett bär bedöms. |
| 61 | [Using Bump Offset](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-bump-offset-in-unreal-engine) | height map | Prova höjdkartans parallax för fogar och granska glidning längs flacka blickvinklar. |
| 62 | [Using Transparency](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-transparency-in-unreal-engine-materials) | reflections | Mät kostnad och sortering av överlappande transparenta ytor mot havet. |
| 63 | [Using Refraction](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-refraction-in-unreal-engine) | IOR | Kontrollera brytningsindex med en glasreferens och normalrörelse med en separat vattenreferens. |
| 64 | [Lit Translucency](https://dev.epicgames.com/documentation/en-us/unreal-engine/lit-translucency-in-unreal-engine) | TranslucencyLightingVolumeOuterDistance | Jämför genomlyst volyms räckvidd mot dess upplösning nära bryggan. |
| 65 | [Creating and Using Material Instances](https://dev.epicgames.com/documentation/en-us/unreal-engine/creating-and-using-material-instances-in-unreal-engine) | Scalar Parameter | Skapa materialfamiljer med namngivna parametrar för fukt, ålder och pigment som delas av många instanser. |
| 66 | [Storing Custom Data in Materials](https://dev.epicgames.com/documentation/en-us/unreal-engine/storing-custom-data-in-unreal-engine-materials-per-primitive) | Custom Primitive Data | Lägg individens mognad i instansdata. Kontrollera att skilda färger kan ritas tillsammans. |
| 67 | [Streaming Virtual Texturing](https://dev.epicgames.com/documentation/en-us/unreal-engine/streaming-virtual-texturing-in-unreal-engine) | Lookups | Räkna uppslag per virtuell textur och kontrollera samplartypen innan en stor atlas delas. |
| 68 | [Runtime Virtual Texturing](https://dev.epicgames.com/documentation/en-us/unreal-engine/runtime-virtual-texturing-in-unreal-engine) | RVT | Avgränsa bakad markinformation till rätt område och prova övergången mellan sten och terräng. |
| 69 | [Virtual Texturing Settings and Properties](https://dev.epicgames.com/documentation/en-us/unreal-engine/virtual-texturing-settings-and-properties-in-unreal-engine) | Material Attributes | Bestäm vilka kanaler som behöver plats i en marksida och testa sidkanter i sned vy. |
| 70 | [Nanite Virtualized Geometry](https://dev.epicgames.com/documentation/en-us/unreal-engine/nanite-virtualized-geometry-in-unreal-engine) | triangle | Jämför källmeshens täthet mot synlig skärmdetalj. Använd resultatet som måttstock för egna detaljnivåer. |
| 71 | [Foliage Mode](https://dev.epicgames.com/documentation/en-us/unreal-engine/foliage-mode-in-unreal-engine) | clusters | Fördela instanser i mindre rumsliga grupper för att undvika att ett helt skogsparti försvinner samtidigt. |
| 72 | [Procedural Foliage Tool](https://dev.epicgames.com/documentation/en-us/unreal-engine/procedural-foliage-tool-in-unreal-engine) | Foliage Type | Testa fröspridning, konkurrens och ålder för att skilja naturligt skogsbryn från planterade rader. |
| 73 | [Landscape Materials](https://dev.epicgames.com/documentation/en-us/unreal-engine/landscape-materials-in-unreal-engine) | LandscapeLayerBlend | Blanda marklager med lokala vikter och höjd. Kontrollera hål där alla lager går mot noll. |
| 74 | [Grass Quick Start](https://dev.epicgames.com/documentation/en-us/unreal-engine/grass-quick-start-in-unreal-engine) | Noise Scale | Separera gräsfördelningens storskaliga brus från individuella tuvor och följ underlagets vikt. |
| 75 | [Landscape Quick Start Guide](https://dev.epicgames.com/documentation/en-us/unreal-engine/landscape-quick-start-guide-in-unreal-engine) | Paint mode | Förbered jämförbara tvärsnitt genom höjd och målad biomyta för att hitta färgskarvar. |
| 76 | [Creating Landscapes](https://dev.epicgames.com/documentation/en-us/unreal-engine/creating-landscapes-in-unreal-engine) | draw calls | Välj terrängsektionernas storlek mot antal ritanrop och mät fel vid kustens krökning. |
| 77 | [Importing Static Mesh LODs Using FBX](https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-static-mesh-lods-using-fbx-in-unreal-engine) | LOD | Behåll gemensam skala, pivot och materialordning vid import av alternativa detaljnivåer. |
| 78 | [Using UV Channels With Static Meshes](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-uv-channels-with-static-meshes-in-unreal-engine) | unwrap | Kontrollera kanalindex mellan material, UV-utveckling och belysningskarta efter import. |
| 79 | [Understanding Lightmapping](https://dev.epicgames.com/documentation/en-us/unreal-engine/understanding-lightmapping-in-unreal-engine) | padding | Håll ljuskartans öar unika och reservera marginal för filtrering mellan ljusa och mörka sidor. |
| 80 | [Generating Lightmap UVs](https://dev.epicgames.com/documentation/en-us/unreal-engine/generating-lightmap-uvs-in-unreal-engine) | Min Lightmap Resolution | Anpassa UV-packningen efter den minsta verkliga ljuskartan där modellen visas. |
| 81 | [Lumen Technical Details](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-technical-details-in-unreal-engine) | Screen Traces | Testa när en ljuskälla lämnar skärmen. Mät vad skärmspårningen behöver få från scenens lagrade ljus. |
| 82 | [Lumen Global Illumination and Reflections](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-global-illumination-and-reflections-in-unreal-engine) | reflections | Bedöm indirekt diffus belysning och reflektion separat i forumets arkader. |
| 83 | [Lumen Performance Guide](https://dev.epicgames.com/documentation/en-us/unreal-engine/lumen-performance-guide-for-unreal-engine) | ambient occlusion | Budgetera indirekt ljus och lokala kontaktskuggor separat så att samma skugga inte multipliceras två gånger. |
| 84 | [Sky Atmosphere Component](https://dev.epicgames.com/documentation/en-us/unreal-engine/sky-atmosphere-component-in-unreal-engine) | Mie Anisotropy | Jämför Mie-anisotropi vid motljus och sidoljus mot samma horisont från mark och omloppsbana. |
| 85 | [Sky Lights](https://dev.epicgames.com/documentation/en-us/unreal-engine/sky-lights-in-unreal-engine) | bounce | Kontrollera omgivningsljusets uppdatering under dygnet och kostnaden för fler ljusstudsar. |
| 86 | [Directional Lights](https://dev.epicgames.com/documentation/en-us/unreal-engine/directional-lights-in-unreal-engine) | Cast Static Shadows | Jämför solens nära och avlägsna skuggor där ett träd möter en bergssida. |
| 87 | [Using IES Light Profiles](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-ies-light-profiles-in-unreal-engine) | IES Profile | Använd verklig ljusfördelning som referens för lyktor. Skilj riktningens profil från total styrka. |
| 88 | [Volumetric Fog](https://dev.epicgames.com/documentation/en-us/unreal-engine/volumetric-fog-in-unreal-engine) | volumetric scattering | Styr varje lampas bidrag till dimman så att eld inte lämnar en lång ljussvans. |
| 89 | [Exponential Height Fog](https://dev.epicgames.com/documentation/en-us/unreal-engine/exponential-height-fog-in-unreal-engine) | Inscattering Color | Matcha dimmans infallande färg mot himlen vid horisonten. Behåll fasta ytor ogenomskinliga. |
| 90 | [Volumetric Cloud Component](https://dev.epicgames.com/documentation/en-us/unreal-engine/volumetric-cloud-component-in-unreal-engine) | Ray marching | Jämför sekundära molnstrålar med en lösning för avlägsna skuggor och granska molnens undersida. |
| 91 | [Virtual Shadow Maps](https://dev.epicgames.com/documentation/en-us/unreal-engine/virtual-shadow-maps-in-unreal-engine) | invalidate | Mät om rörliga grenar gör stora delar av skuggcachen ogiltiga. |
| 92 | [Distance Field Soft Shadows](https://dev.epicgames.com/documentation/en-us/unreal-engine/distance-field-soft-shadows-in-unreal-engine) | Light Source Angle | Styr halvskuggan med solens källvinkel och kontrollera djupstyrd uppskalning vid räcken. |
| 93 | [Using Distance Field Ambient Occlusion](https://dev.epicgames.com/documentation/en-us/unreal-engine/using-distance-field-ambient-occlusion-in-unreal-engine) | Sky Light | Granska hur indirekt himmelsljus skärmas av under täta trädkronor med och utan avståndsfält. |
| 94 | [Contact Shadows](https://dev.epicgames.com/documentation/en-us/unreal-engine/contact-shadows-in-unreal-engine) | Contact Shadow Length | Ställ kontaktskuggans längd i världsenheter och kontrollera övergången mellan stöd och mark. |
| 95 | [Screen Space Reflections](https://dev.epicgames.com/documentation/en-us/unreal-engine/screen-space-reflections-in-unreal-engine) | Max Roughness | Begränsa skärmreflektioner efter råhet och undersök vad som syns vid bildkanten. |
| 96 | [Reflections Captures](https://dev.epicgames.com/documentation/en-us/unreal-engine/reflections-captures-in-unreal-engine) | indirect specular | Håll indirekt spegelbidrag från miljön skilt från direkt solreflex. |
| 97 | [Planar Reflections](https://dev.epicgames.com/documentation/en-us/unreal-engine/planar-reflections-in-unreal-engine) | Normal Distortion Strength | Trimma normalförvrängning och vilka objekt som ritas i lagunens spegelpass. |
| 98 | [Hardware Ray Tracing](https://dev.epicgames.com/documentation/en-us/unreal-engine/hardware-ray-tracing-in-unreal-engine) | Ray Lighting Mode | Jämför belysning beräknad vid reflektionsträffen med lagrade ytvärden på rörliga djur. |
| 99 | [Path Tracer](https://dev.epicgames.com/documentation/en-us/unreal-engine/path-tracer-in-unreal-engine) | High Resolution | Använd en konvergerad vägspårad kontrollbild för att lokalisera fel i realtidsbilden. |
| 100 | [Post Process Effects](https://dev.epicgames.com/documentation/en-us/unreal-engine/post-process-effects-in-unreal-engine) | Post Process Volume | Dokumentera standardeffekter och börja bildjämförelsen med linsartefakter avslagna. |
| 101 | [Auto Exposure](https://dev.epicgames.com/documentation/en-us/unreal-engine/auto-exposure-in-unreal-engine) | log luminance | Lås exponeringen under materialprovet och mät därefter anpassning vid utgång från en mörk skog. |
| 102 | [Color Grading and the Filmic Tonemapper](https://dev.epicgames.com/documentation/en-us/unreal-engine/color-grading-and-the-filmic-tonemapper-in-unreal-engine) | Slope | Ställ tonkurvans lutning efter kontroll av ljusa och mörka material i samma exponering. |
| 103 | [Cinematic Depth of Field](https://dev.epicgames.com/documentation/en-us/unreal-engine/cinematic-depth-of-field-in-unreal-engine) | f-stop | Justera fokus och bländartal med skärpedjup avstängt i första detaljgranskningen. |
| 104 | [Bloom](https://dev.epicgames.com/documentation/en-us/unreal-engine/bloom-in-unreal-engine) | Convolution Boost | Kontrollera vilka HDR-pixlar som föder bloom. Granska reflexer på våta blad före förstärkning. |
| 105 | [Temporal Super Resolution](https://dev.epicgames.com/documentation/en-us/unreal-engine/temporal-super-resolution-in-unreal-engine) | convergence | Mät tiden till detaljerna stabiliseras efter ett kameraklipp och efter snabb flygning. |
| 106 | [Anti Aliasing and Upscaling](https://dev.epicgames.com/documentation/en-us/unreal-engine/anti-aliasing-and-upscaling-in-unreal-engine) | ghosting | Jämför kantfilter vid samma inre upplösning och leta efter eftersläpning mot lövverk. |
| 107 | [Rendering High Quality Frames with Movie Render Queue](https://dev.epicgames.com/documentation/en-us/unreal-engine/rendering-high-quality-frames-with-movie-render-queue-in-unreal-engine) | timeline | Lås referenssekvensens bildrutor, tidsprov och uppvärmning så att rörelse går att upprepa. |
| 108 | [Groom Scalability and Performance with Unreal Engine](https://dev.epicgames.com/documentation/en-us/unreal-engine/groom-scalability-and-performance-with-unreal-engine) | voxelized | Mät kostnaden för päls utanför bilden som fortfarande projicerar skuggor. |
| 109 | [Single Layer Water Shading Model](https://dev.epicgames.com/documentation/en-us/unreal-engine/single-layer-water-shading-model-in-unreal-engine) | scattering | Skilj absorption, spridning och reflex i vatten. Prova kontrollerade djup i samma vinkel. |
| 110 | [Simulating Waves Using The Water Waves Asset](https://dev.epicgames.com/documentation/en-us/unreal-engine/simulating-waves-using-the-water-waves-asset-in-unreal-engine) | Num Waves | Variera vågornas antal och riktningar och leta efter återkommande toppar från hög höjd. |
| 111 | [Water Meshing System and Surface Rendering](https://dev.epicgames.com/documentation/en-us/unreal-engine/water-meshing-system-and-surface-rendering-in-unreal-engine) | wireframe | Granska vattennätet i trådvy under rörelse och jämför nivåövergångar mot mönster i skummet. |
| 112 | [Decal Materials](https://dev.epicgames.com/documentation/en-us/unreal-engine/decal-materials-in-unreal-engine) | DBuffer | Låt lagningar på väggar ändra normal och råhet lokalt utan att färga hela fasaden. |

### Unity HDRP 14 · 23

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 113 | [Lit Shader](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Lit-Shader.html) | Transparent | Välj ogenomskinlig Lit för bär med ljusspridning och kontrollera kostnaden innan en transparent variant övervägs. |
| 114 | [Mask Map and Detail Map](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Mask-Map-and-Detail-Map.html) | sRGB | Importera maskkanaler som linjära data. Ge detaljkartan en egen skala och verifiera kanalernas betydelse. |
| 115 | [Layered Lit Shader](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Layered-Lit-Shader.html) | Main Layer | Låt underlagets höjd och normal påverka överliggande jord- och mosslager. |
| 116 | [Double Sided](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Double-Sided.html) | normal | Kontrollera baksidans normalläge med en roterande bladskiva där mittnerven syns från båda håll. |
| 117 | [Shadows in HDRP](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Shadows-in-HDRP.html) | bias | Mät skuggatlasens åtgång per kaskad och ställ bias per ljus med tunna föremål. |
| 118 | [Light Layers](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Light-Layers.html) | Light Layers | Isolera lyktans verkliga mottagare och kontrollera sambandet mellan ljus- och skugglager. |
| 119 | [Light Component](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Light-Component.html) | Aspect Ratio | Matcha lampans kon och bildförhållande mot avtrycket på marken vid ett känt avstånd. |
| 120 | [Local Volumetric Fog](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Local-Volumetric-Fog.html) | Mask | Använd en lokal volymmask för fukt i en dal. Jämför samma vy med avstängd mask. |
| 121 | [Volumetric Lighting](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Volumetric-Lighting.html) | ghosting | Kontrollera volymupplösning och tidsåterbruk runt en rörlig lykta. |
| 122 | [Reflection Probe](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Reflection-Probe.html) | Influence | Lokalisera var miljöreflexens inflytande ska börja och sluta i en hydda. |
| 123 | [Planar Reflection Probe](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Planar-Reflection-Probe.html) | Proxy Volume | Matcha reflektionsprobens korrigeringsvolym mot kajens geometri och testa rörelse längs bryggan. |
| 124 | [Volumes](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Volumes.html) | priority | Ange olika prioritet på överlappande väder- och undervattensvolymer för entydigt resultat. |
| 125 | [Anti Aliasing](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Anti-Aliasing.html) | TAA | Håll isär tidsfiltreringens kamerahistorik mellan översikten och den stora vyn. |
| 126 | [Dynamic Resolution](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Dynamic-Resolution.html) | target | Använd flera konsekutiva GPU-mätningar för ändring av upplösning så att kvaliteten inte pendlar. |
| 127 | [Underwater](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/WaterSystem-underwater.html) | collider | Kontrollera gränsen för undervattensvyn mot faktisk havshöjd och testa passage i båda riktningarna. |
| 128 | [Caustics](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/WaterSystem-caustics.html) | Caustics Resolution | Granska vilken vågskala som driver ljusmönstret på bottnen. Kontrollera aliasering vid ändrad upplösning. |
| 129 | [Foam](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/WaterSystem-foam.html) | Simulation Foam Amount | Anpassa skummängdens respons på vind med lugn vik och öppet hav som skilda prov. |
| 130 | [Decal Projector](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Decal-Projector.html) | instances | Instansiera lokala slitageavtryck där upprepade väggar behöver variation. |
| 131 | [Decal Shader](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Decal-Shader.html) | metallic | Välj uttryckligen vilka kanaler ett avtryck får skriva för att undvika oavsiktligt metalliska ytor. |
| 132 | [HDRP Camera](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/HDRP-Camera.html) | HDAdditionalCameraData | Dokumentera kamerans extra renderingsinställningar per vy före jämförelse av två bildutgångar. |
| 133 | [Physical Light Units](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Physical-Light-Units.html) | candela | Håll isär ljusstyrka, belysningsstyrka och luminans för att kalibrera sol, lykta och skylt. |
| 134 | [Custom Pass](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Custom-Pass.html) | Custom Pass | Välj var ett extra pass läser scenen så att gränssnittet förblir skarpt. |
| 135 | [Custom Post Process](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@14.0/manual/Custom-Post-Process.html) | full-screen | Separera fullskärmseffektens parametrar från dess shader och kontrollera att den körs en gång. |

### Unity med Catlike Coding, SRP och vatten · 15

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 136 | [Texture Distortion](https://catlikecoding.com/unity/tutorials/flow/texture-distortion/) | UV coordinates | Använd ett provmönster för att se om flödesförvrängningen återställs med synlig puls. |
| 137 | [Directional Flow](https://catlikecoding.com/unity/tutorials/flow/directional-flow/) | derivative | Vrid vågdetaljer längs den lokala strömmen och kontrollera övergångar mellan riktningar. |
| 138 | [Waves](https://catlikecoding.com/unity/tutorials/flow/waves/) | amplitude | Låt våghöjd påverka hörnens positioner och jämför silhuetten med enbart normalrörelse. |
| 139 | [Looking Through Water](https://catlikecoding.com/unity/tutorials/flow/looking-through-water/) | absorption | Beräkna färgdämpning längs sträckan i vatten och skydda föremål framför ytan från brytning. |
| 140 | [Directional Shadows](https://catlikecoding.com/unity/tutorials/custom-srp/directional-shadows/) | ReserveDirectionalShadows | Reservera endast skuggutrymme för aktiva riktade ljus som har synliga skuggkastare. |
| 141 | [Shadow Masks](https://catlikecoding.com/unity/tutorials/custom-srp/shadow-masks/) | SampleBakedShadows | Kontrollera hur en rörlig kropp tar emot en statisk skugga när den passerar en arkad. |
| 142 | [Point and Spot Lights](https://catlikecoding.com/unity/tutorials/custom-srp/point-and-spot-lights/) | GetOtherLightCount | Begränsa antal lokala ljus per område och kontrollera avståndsövergången när fler lyktor syns. |
| 143 | [Point and Spot Shadows](https://catlikecoding.com/unity/tutorials/custom-srp/point-and-spot-shadows/) | atlas | Hantera full skuggatlas utan att ljuset försvinner eller börjar blinka. |
| 144 | [Post Processing](https://catlikecoding.com/unity/tutorials/custom-srp/post-processing/) | PostFX | Separera efterbehandlingens inställningar från rendermålet så samma kameratur kan jämföras utan effekter. |
| 145 | [HDR](https://catlikecoding.com/unity/tutorials/custom-srp/hdr/) | buffers | Testa mellanbuffertarnas format med kända ljusvärden över ett och kontrollera var de klipps. |
| 146 | [Color Grading](https://catlikecoding.com/unity/tutorials/custom-srp/color-grading/) | Color Filter | Börja från neutral färgjustering. Kontrollera vitbalans och kontrast före en kreativ gradering. |
| 147 | [Particles](https://catlikecoding.com/unity/tutorials/custom-srp/particles/) | billboard | Animera vattendamm med tidsstyrd textur och kontrollera synliga kortkanter i motljus. |
| 148 | [Render Scale](https://catlikecoding.com/unity/tutorials/custom-srp/render-scale/) | rescal | Kontrollera att skalförändringar uppdaterar färg, djup och slutlig storlek samtidigt. |
| 149 | [FXAA](https://catlikecoding.com/unity/tutorials/custom-srp/fxaa/) | contrast | Undersök var kontrastbaserad kantutjämning suddar ut tunna grässtrån. |
| 150 | [Measuring Performance](https://catlikecoding.com/unity/tutorials/basics/measuring-performance/) | batcher | Jämför faktisk tid, gruppering och ritanrop vid samma objektantal innan fler instanser släpps fram. |

### Unity med Catlike Coding, Rendering · 14

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 151 | [Rendering 3](https://catlikecoding.com/unity/tutorials/rendering/part-3/) | detail | Separera UV-skala för helhetsfärg och detaljmönster. Kontrollera detaljens neutrala mittvärde. |
| 152 | [Rendering 4](https://catlikecoding.com/unity/tutorials/rendering/part-4/) | world space | Inspektera världsnormalerna i falskfärg efter ojämn skalning och normalisera före belysning. |
| 153 | [Rendering 6](https://catlikecoding.com/unity/tutorials/rendering/part-6/) | height | Kontrollera höjddata med lutning i två riktningar och jämför med bakade tangentnormaler. |
| 154 | [Rendering 7](https://catlikecoding.com/unity/tutorials/rendering/part-7/) | clip space | Matcha skuggans djupkonvention mot scenpasset och granska inställningarna i lägsta kvalitetsläget. |
| 155 | [Rendering 8 · Reflections](https://catlikecoding.com/unity/tutorials/rendering/part-8/) | ShadeSH9 | Jämför indirekt diffus belysning från sfäriska harmonier på ytor med olika riktning. |
| 156 | [Rendering 10](https://catlikecoding.com/unity/tutorials/rendering/part-10/) | occlusion | Svep styrkan på ocklusionskartan från noll för att identifiera redan inbakade skuggor. |
| 157 | [Rendering 11](https://catlikecoding.com/unity/tutorials/rendering/part-11/) | alpha | Prova flera alfatrösklar mot en fast bladkontur och granska hål mellan bladflikar. |
| 158 | [Rendering 12](https://catlikecoding.com/unity/tutorials/rendering/part-12/) | GetAlpha | Dela beräkning av alfamask mellan färg och skugga och kontrollera projektionen på en vit vägg. |
| 159 | [Rendering 13](https://catlikecoding.com/unity/tutorials/rendering/part-13/) | draw calls | Jämför framåt- och uppskjuten belysning när antalet lampor ökar, inklusive skuggpassens kostnad. |
| 160 | [Rendering 14](https://catlikecoding.com/unity/tutorials/rendering/part-14/) | fog | Kontrollera att dimma appliceras en gång vid flera direkta ljusbidrag. |
| 161 | [Rendering 16](https://catlikecoding.com/unity/tutorials/rendering/part-16/) | static | Klassificera orörliga delar före ljusbakning så att rankor som rör sig i vind inte fryses fast. |
| 162 | [Rendering 18](https://catlikecoding.com/unity/tutorials/rendering/part-18/) | meta pass | Kontrollera vad materialets indirekta ljuspass får för färg och emission vid tidsförändring. |
| 163 | [Rendering 19](https://catlikecoding.com/unity/tutorials/rendering/part-19/) | instancing | Kontrollera instansstöd i varje shaderpass, även skuggan, med olika färg per individ. |
| 164 | [Rendering 20](https://catlikecoding.com/unity/tutorials/rendering/part-20/) | normal map | Jämför platt normalmappad yta mot parallax i sned vy och mät fel vid konturen. |

### Godot · 32

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 165 | [Standard Material 3D and ORM Material 3D](https://docs.godotengine.org/en/stable/tutorials/3d/standard_material_3d.html) | Preserve Alpha Test Coverage | Bevara alfamaskens täckning i mipkedjan och granska växtlighetens yta i motljus på avstånd. |
| 166 | [3D lights and shadows](https://docs.godotengine.org/en/stable/tutorials/3d/lights_and_shadows.html) | Caster Mask | Testa vilka små ljus som behöver egna skuggkastare och mät ljuskällornas överlapp. |
| 167 | [Environment and post-processing](https://docs.godotengine.org/en/stable/tutorials/3d/environment_and_post_processing.html) | CameraAttributes | Koppla exponering och skärpedjup till rätt kamera så att väderbyte inte oavsiktligt ändrar optiken. |
| 168 | [Physical light and camera units](https://docs.godotengine.org/en/stable/tutorials/3d/physical_light_and_camera_units.html) | ISO | Lås fysisk ljusskala och kamerakänslighet i en liten kalibreringsscen. |
| 169 | [Reflection probes](https://docs.godotengine.org/en/stable/tutorials/3d/reflection_probes.html) | Update Mode | Uppdatera miljöprober efter verklig förändring och kontrollera skillnaden mot kontinuerlig uppdatering. |
| 170 | [Volumetric fog and fog volumes](https://docs.godotengine.org/en/stable/tutorials/3d/volumetric_fog.html) | Ambient Inject | Mät Ambient Inject i dimman separat från direkt solljus på fjällsluttningen. |
| 171 | [Using decals](https://docs.godotengine.org/en/stable/tutorials/3d/using_decals.html) | Albedo Mix | Testa enbart normalavtryck och jämför med ett avtryck som också ändrar färg på muren. |
| 172 | [Using GridMaps](https://docs.godotengine.org/en/stable/tutorials/3d/using_gridmaps.html) | UV2 | Återanvänd UV2 i byggmoduler och kontrollera ljusläckor där två moduler möts. |
| 173 | [3D antialiasing](https://docs.godotengine.org/en/stable/tutorials/3d/3d_antialiasing.html) | msaa | Jämför geometriutjämning och uppskalningens skärpa på både lövkanter och blänk. |
| 174 | [Using Lightmap global illumination](https://docs.godotengine.org/en/stable/tutorials/3d/using_lightmap_gi.html) | UV2 | Ge stillastående objekt en separat UV2 och kontrollera denna efter återimport före ljusbakning. |
| 175 | [Introduction to global illumination](https://docs.godotengine.org/en/stable/tutorials/3d/global_illumination/introduction_to_global_illumination.html) | screen-space ambient occlusion | Bedöm indirekt ljus på stora ytor först och små kontaktskuggor separat intill pelare. |
| 176 | [Signed distance field global illumination (SDFGI)](https://docs.godotengine.org/en/stable/tutorials/3d/global_illumination/using_sdfgi.html) | Bounce Feedback | Testa indirekt återkoppling och provbias med tunn vägg mellan uteplats och mörkt rum. |
| 177 | [Using Voxel global illumination](https://docs.godotengine.org/en/stable/tutorials/3d/global_illumination/using_voxel_gi.html) | Baking | Skilj lagrad voxelupplösning från materialens stödda kanaler och verifiera vad som faktiskt bakas. |
| 178 | [Faking global illumination](https://docs.godotengine.org/en/stable/tutorials/3d/global_illumination/faking_global_illumination.html) | Energy | Gör ett billigt kontrollprov med svagt sekundärljus och jämför överljus i skuggade hörn. |
| 179 | [Mesh level of detail (LOD)](https://docs.godotengine.org/en/stable/tutorials/3d/mesh_lod.html) | threshold | Följ projekterat pixelfel och granska när rankans klänge behöver riktig geometri. |
| 180 | [Visibility ranges (HLOD)](https://docs.godotengine.org/en/stable/tutorials/3d/visibility_ranges.html) | Fade Mode | Byt flera buskar mot en samlad fjärrmodell med överlapp. Kontrollera att skogen inte blir genomskinlig. |
| 181 | [Occlusion culling](https://docs.godotengine.org/en/stable/tutorials/3d/occlusion_culling.html) | depth prepass | Mät vad stora byggnader faktiskt skymmer vid gång genom staden innan ocklusionsdata byggs. |
| 182 | [Animating thousands of fish with MultiMeshInstance3D](https://docs.godotengine.org/en/stable/tutorials/3d/vertex_animation/animating_thousands_of_fish.html) | side to side | Variera simfas och böjning längs fiskens kropp per instans utan att duplicera hela fisknätet. |
| 183 | [Optimizing 3D performance](https://docs.godotengine.org/en/stable/tutorials/performance/optimizing_3d_performance.html) | Distance Fade | Begränsa små ljus och avtryck efter avstånd och mät effekten på den tyngsta stadsvyn. |
| 184 | [Optimization using MultiMeshes](https://docs.godotengine.org/en/stable/tutorials/performance/using_multimesh.html) | vertices | Dela stora grupper av identisk geometri rumsligt så att hela planetens skog inte behandlas samtidigt. |
| 185 | [Using the SurfaceTool](https://docs.godotengine.org/en/stable/tutorials/3d/procedural_geometry/surfacetool.html) | normal mapping | Generera tangenter efter UV och normaler och kontrollera att normalmappen reagerar korrekt. |
| 186 | [Using the ArrayMesh](https://docs.godotengine.org/en/stable/tutorials/3d/procedural_geometry/arraymesh.html) | uvs | Verifiera att positioner, UV och index hör till samma hörn vid procedurgenerering. |
| 187 | [Creating a 3D particle system](https://docs.godotengine.org/en/stable/tutorials/3d/particles/creating_a_3d_particle_system.html) | Draw Pass | Välj tydlig partikelgeometri för vattenstänk och kontrollera antal pass och livstid. |
| 188 | [3D Particle trails](https://docs.godotengine.org/en/stable/tutorials/3d/particles/trails.html) | width | Låt spårens bredd och tvärsnitt följa rörelsen hos skumstråk bakom båten. |
| 189 | [3D Particle collisions](https://docs.godotengine.org/en/stable/tutorials/3d/particles/collision.html) | Resolution | Jämför höjdfältets detalj med partikelstorlek vid regn på tak och svår geometri. |
| 190 | [3D Particle attractors](https://docs.godotengine.org/en/stable/tutorials/3d/particles/attractors.html) | Strength | Använd ett lokalt kraftfält för att skilja damm undan en passerande kropp. |
| 191 | [Screen-reading shaders](https://docs.godotengine.org/en/stable/tutorials/shaders/screen-reading_shaders.html) | BackBufferCopy | Kontrollera när skärmbilden kopieras före brytning och vilka transparenta lager som saknas i den. |
| 192 | [Advanced post-processing](https://docs.godotengine.org/en/stable/tutorials/shaders/advanced_postprocessing.html) | screen space | Återskapa scenposition från djup med rätt projektionskonvention före dimma eller kontaktskugga. |
| 193 | [Custom post-processing](https://docs.godotengine.org/en/stable/tutorials/shaders/custom_postprocessing.html) | SCREEN_PIXEL_SIZE | Skala filtreringssteg efter bildens pixelstorlek när upplösningen ändras. |
| 194 | [Available 3D formats](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html) | glTF | Kontrollera att valt utbytesformat bevarar material, skala och animationer i testobjektet. |
| 195 | [Advanced Import Settings](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/advanced_import_settings.html) | extracting materials | Kontrollera att lokala materialjusteringar överlever uppdaterad modellimport. |
| 196 | [Importing images](https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_images.html) | sRGB | Prova målformatets HDR-komprimering och undvik att behandla redan linjära ljusvärden som sRGB. |

### Three.js · 13

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 197 | [Color Management](https://threejs.org/manual/pages/color-management.html) | sRGB | Märk färgtexturer med sRGB och tolka materialdata linjärt. Kontrollera slutkodningen i varje visningsväg. |
| 198 | [Materials](https://threejs.org/manual/pages/materials.html) | roughness | Jämför metallhalt och råhet i ett provrutnät under samma miljöljus. |
| 199 | [Shadows](https://threejs.org/manual/pages/shadows.html) | shadowMesh | Skilj projektionsskugga från enkel markkontakt när solen flyttas. |
| 200 | [Lights](https://threejs.org/manual/pages/lights.html) | AmbientLight | Växla mellan himmelsljus och riktat ljus och leta efter förlorad volym i skuggorna. |
| 201 | [Textures](https://threejs.org/manual/pages/textures.html) | Texture | Mät texturminne utifrån upplösning, kanalformat och mipkedja. Kontrollera förminskning i sneda vinklar. |
| 202 | [Loading a .GLTF File](https://threejs.org/manual/pages/load-gltf.html) | gLTF | Läs in en glTF-referens och kontrollera struktur och begränsningslåda innan den jämförs med procedurformen. |
| 203 | [Fog](https://threejs.org/manual/pages/fog.html) | fog color | Synkronisera dimfärg och bakgrund och granska var horisonten börjar synas. |
| 204 | [Post Processing](https://threejs.org/manual/pages/post-processing.html) | EffectComposer | Kontrollera ordningen mellan scen, effekt och slututmatning med en effekt i taget. |
| 205 | [Render Targets](https://threejs.org/manual/pages/rendertargets.html) | render target | Kontrollera storlek och sidförhållande för spegelpasset när fönstret ändras. |
| 206 | [Cleanup](https://threejs.org/manual/pages/cleanup.html) | resource | Frigör utgångna terrängcellers delade resurser först när sista användaren lämnat dem. |
| 207 | [Custom BufferGeometry](https://threejs.org/manual/pages/custom-buffergeometry.html) | normal | Dela hörn där positionen är gemensam men UV eller normal skiljer sig åt vid hårda kanter. |
| 208 | [Cameras](https://threejs.org/manual/pages/cameras.html) | near | Granska kamerans avståndsgränser utifrån i en andra vy för att hitta klippning. |
| 209 | [Scene Graph](https://threejs.org/manual/pages/scenegraph.html) | sphereGeometry | Bygg en lokal hierarki av stam, gren och blad så att vinden flyttar fästena tillsammans. |

### OpenGL med LearnOpenGL · 25

| Nr | Guide | Sökord | Kontroll i Logiklabb |
|---:|---|---|---|
| 210 | [Depth testing](https://learnopengl.com/Advanced-OpenGL/Depth-testing) | gl_FragCoord | Kontrollera hur nära och fjärrplan påverkar djupupplösningen vid bark, vattenyta och kust. |
| 211 | [Blending](https://learnopengl.com/Advanced-OpenGL/Blending) | alpha | Testa binär täckning mot blandning för löv och spara kontinuerlig genomskinlighet till verkliga mellanlägen. |
| 212 | [Face culling](https://learnopengl.com/Advanced-OpenGL/Face-culling) | front fac | Kontrollera lindningsordning på speglad geometri och baksidor som ska vara synliga. |
| 213 | [Framebuffers](https://learnopengl.com/Advanced-OpenGL/Framebuffers) | framebuffer | Kontrollera framebufferstatus, format, djup och färgbilagor när den linjära scenbufferten skapas. |
| 214 | [Cubemaps](https://learnopengl.com/Advanced-OpenGL/Cubemaps) | direction | Använd en riktningstestad miljökub och kör ett sömprov över alla sex sidor. |
| 215 | [Instancing](https://learnopengl.com/Advanced-OpenGL/Instancing) | leaf | Flytta bladens varierande transform och färg till instansattribut och följ antalet ritanrop. |
| 216 | [Anti Aliasing](https://learnopengl.com/Advanced-OpenGL/Anti-Aliasing) | SSAA | Använd högre upplösning som kontroll för kantfel. Jämför samma utsnitt med multisampling. |
| 217 | [Advanced Lighting](https://learnopengl.com/Advanced-Lighting/Advanced-Lighting) | diffuse component | Prova flack infallsvinkel på en blank kurva och kontrollera att reflexen inte klipps i förtid. |
| 218 | [Gamma Correction](https://learnopengl.com/Advanced-Lighting/Gamma-Correction) | Linear | Avkoda färg före ljusberäkning och gör visningskodningen en enda gång. |
| 219 | [Shadow Mapping](https://learnopengl.com/Advanced-Lighting/Shadows/Shadow-Mapping) | light | Mät självskugga och glapp vid marken när djupbias och filterradie ändras. |
| 220 | [Point Shadows](https://learnopengl.com/Advanced-Lighting/Shadows/Point-Shadows) | cubemap | Testa skuggdjup i alla riktningar från en lykta och kontrollera kanterna mellan kubsidorna. |
| 221 | [Normal Mapping](https://learnopengl.com/Advanced-Lighting/Normal-Mapping) | normal | Kontrollera tangentbas och normalriktning över speglade UV-sömmar i en våt sten. |
| 222 | [Parallax Mapping](https://learnopengl.com/Advanced-Lighting/Parallax-Mapping) | displacement | Begränsa parallax till insidan av ytan och kontrollera var geometrisk relief krävs. |
| 223 | [HDR](https://learnopengl.com/Advanced-Lighting/HDR) | strength | Bevara ljus över ett i flyttal fram till exponering och tonmappning. |
| 224 | [Bloom](https://learnopengl.com/Advanced-Lighting/Bloom) | threshold | Extrahera ljusa områden från HDR och mät om suddningen spiller över mörka löv. |
| 225 | [Deferred Shading](https://learnopengl.com/Advanced-Lighting/Deferred-Shading) | G-buffer | Beräkna bandbredden för normal, material och djup innan belysning flyttas till ett separat pass. |
| 226 | [SSAO](https://learnopengl.com/Advanced-Lighting/SSAO) | depth | Rikta provhalvsfären efter normalen och begränsa djupavstånd så att avlägsna ytor inte mörknar. |
| 227 | [PBR Theory](https://learnopengl.com/PBR/Theory) | microfacet | Kalibrera mikroytefördelning och energidelning på en uppsättning kulor med varierande råhet. |
| 228 | [PBR Lighting](https://learnopengl.com/PBR/Lighting) | radiance | Kontrollera direktbelysningen med en enda definierad ljuskälla innan indirekt ljus läggs till. |
| 229 | [Diffuse irradiance](https://learnopengl.com/PBR/IBL/Diffuse-irradiance) | irradiance | Förintegrera diffus himmelsbelysning och jämför vertikala och horisontella ytor. |
| 230 | [Specular IBL](https://learnopengl.com/PBR/IBL/Specular-IBL) | pre-compute | Filtrera spegelmiljön per råhetsnivå och kontrollera hjälptabellen vid flacka vinklar. |
| 231 | [Cascaded Shadow Maps](https://learnopengl.com/Guest-Articles/2021/CSM) | PCF | Dela solskuggans avstånd i intervall och följ en skuggkant när den går mellan två intervall. |
| 232 | [Area Lights](https://learnopengl.com/Guest-Articles/2022/Area-Lights) | Cosine | Jämför en stor öppning som ytljus med en punktkälla i samma valv. |
| 233 | [Skeletal Animation](https://learnopengl.com/Guest-Articles/2020/Skeletal-Animation) | Slerp | Interpolera ledrotationer och kontrollera viktövergångar när ett hjortben böjs. |
| 234 | [Model](https://learnopengl.com/Model-Loading/Model) | FlipUVs | Kontrollera UV-orientering, modellhierarki och dubbelladdade texturer i importen. |
