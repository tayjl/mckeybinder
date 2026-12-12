# Conventions sources

`src/mckeybinder/conventions.json` holds 58 ordered rules (23 strong, 35 weak). The first rule whose regex
matches the lowercased key id decides, so specific rules sit before generic ones. `strong` means an official
default or near-universal habit, and only strong rules may *suggest* a key for a currently unbound key. `weak`
rules are only used to re-home a key that clashes.

## Web sources (defaults and community conventions)
- Sophisticated Backpacks defaults (B open, C inventory interaction, Alt+Z/X upgrades, middle-mouse sort):
  https://www.curseforge.com/minecraft/mc-mods/sophisticated-backpacks, https://pokehaven.wiki/pages/Sophisticated_Backpacks.html
- Traveler's Backpack (B): https://modrinth.com/mod/travelersbackpack
- Xaero's Minimap (B waypoint, U list, Y settings, Z enlarge, **I / O zoom in / out**):
  https://modrinth.com/mod/xaeros-minimap ("Zoom in and out key bindings (I and O by default)", "Z by default" for
  enlarge), https://xaerosminimap.org/. Note: newer releases (26.5.3 changelog) changed the zoom defaults to unbound;
  I/O is still the long-standing default, and the rules are weak (only used to re-home a clashing key).
- Ping Wheel (Mouse 5 to ping): https://modrinth.com/mod/ping-wheel
- JourneyMap (J map, B waypoint, Ctrl+J minimap, =/- zoom; applies to non-Xaero map zoom keys): https://teamjm.github.io/journeymap-docs/latest/Client%20Docs/basic-usage/
- JEI/EMI/REI (R recipes, U uses, A bookmark, Ctrl+F search, Ctrl+O overlay): https://craftane.com/mctutorials/how-to-install-jei-minecraft
- Ok Zoomer / OptiFine-style zoom (C): https://modrinth.com/mod/ok-zoomer
- Curios (G): https://github.com/Zombiebear99/Curios
- Inventory Profiles Next / sorting: https://github.com/haunterdev/InventoryProfilesNext-1.12.2/blob/main/README.md
- Simple Voice Chat (V menu, G groups, M mute, N disable, H hide icons, Caps Lock PTT):
  https://modrepo.de/minecraft/voicechat/wiki/key_bindings, https://cursefire.com/minecraft/mc-mods/simple-voice-chat
- TaCZ (R reload, G fire select, H inspect, Z refit): https://www.minecraft-guides.com/mod/timeless-and-classics-zero-tacz/wiki/controls-and-keybinds/
- Emotecraft (B wheel): https://docs.zigythebird.com/emotecraft/gettingstarted/using/
- Modpack-author keybind guides (FTB Chunks M, FTB Ultimine `, Iron Jetpacks V/H/,/., Mekanism numpad toggles):
  https://wiki.tmdmguild.com/books/minecraft/page/client-keybinds
- All the Mons default options (Iron Jetpacks, Create tool menu, Ponder W, Mekanism):
  https://github.com/AllTheMods/All-the-Mons/blob/main/config/defaultoptions/keybindings.txt
- AE2 wireless terminal keys are unbound by default; Ctrl+G/Ctrl+F is community practice:
  https://www.reddit.com/r/allthemods/comments/10n9u2l/atm_8_ae2_wireless_crafting_terminal_keybind_not/
  and https://refinedmods.com/refined-storage/wireless-networking/wireless-grid.html (RS wireless grid also unbound).

## Local instances (`local-instances`) - "observed default in local packs"
These rules have no web source: the values are defaults observed in local packs, not a documented mod default.
(Searches for Tom's Storage and Quiver defaults found only modpack-author overrides or "unbound", so no URL was cited.)
29 options.txt files across FTB App, Modrinth (both dirs), Prism and vanilla were mined for keyword -> key
frequency (bound keys only). Highlights: backpack open B (22 of ~35 bound), map M (17) / Xaero minimap settings Y (11),
zoom C (8), vein/ultimine `` ` `` (5), reload R (10), quiver V (7), Tool Belt keys R/V, ping wheel mouse 5.
Used for: backpack-misc, toms-storage-terminal, tool-belt, quiver, radial-wheels, instant waypoint, and as
tie-breakers.

## Not covered (no real convention found)
- Waystones, Patchouli and Refined Storage grids have no meaningful default key (unbound or hover-only), so no rule.
  RS wireless keys are covered by the generic `wireless-terminals` rule.
- Emote slots (Quark/Emotecraft) are unbound by default and deliberately left alone.
