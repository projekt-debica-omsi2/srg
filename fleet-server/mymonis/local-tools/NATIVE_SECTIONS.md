# Native sections, one scrollable list

2026-12-11, confirmed user choice: sections such as Autobusy — Dębica,
Autobusy — Warszawa, Tramwaje — Kraków, Pociągi. No city tabs. Original blue
bus cells and red tram/train cells, without altering original visual resources.
Published myBus 2.8.9-monis.18 / code174, myMonis 0.19-wszystko / code172.

NativeSections.java builds a recycled ListView using the existing native route
cell adapter. Section membership comes from SRG_CITY_ROUTES joined to the
native direction transport, never from stop-name guesses. Duplicate padded
and bare route numbers are shown once per city/mode, with natural number order.
Columns follow screen width/font scale; route buttons use the available width.
The original search, number-to-directions and favorite-star actions remain.

Checkboxes save city + transport + line in app-private SharedPreferences.
They filter only the vehicle-position response (g4.e.B), not stop departures,
the planner or notification services. The same number in another city is
distinct. The 'Wszystkie linie' checkbox disables filtering. An active selection
with zero checked lines hides all vehicles. A bounded cache of 2048 variant
lookups avoids repeated scans at each position refresh. Old on-board variants
are assigned by line/mode only when exactly one city is possible.

Opening directions passes city and mode in the Activity intent. A ThreadLocal
SQL restriction exists only during the synchronous native direction lookup,
cleared in finally. Trim comparisons keep old padded MKS line numbers usable;
the database and displayed numbers themselves are not rewritten.

Build: compile NativeSections.java against the Android SDK, D8 min-api19,
disassemble the helper dex, then native_sections_patch.py decoded --helpers
helper-smali. Apply after removal of legacy CityTabs hooks, before apktool build
and signing. Do not include vendor APKs or timetable databases in source Git.

Validation:
- Both final APKs installed over previous versions on Android emulator.
- Native instrumentation: expected city/mode headers, no city tabs; selected
  Warszawa102 appears while Kraków102 is hidden; persisted selection and reset;
  direction query restricted to the chosen city without leaking its scope;
  search still filters; duty label and waiting/running markers still render.
- Large local fixture added 12,632 city/mode/line records from the current real
  catalogue; both tests pass under a 192 MiB Java heap limit. Final sampled Java
  heap 18/22 MiB, not peak memory or process RSS. Rows are recycled, not all
  inflated into one enormous grid. Screenshots inspected for blue bus sections
  and red train buttons. These are emulator results, not physical-device tests.
- Current live database sanity: direction variants present for Dębica bus1,
  Warszawa bus102 and tram1, Kraków tram1.
- All 884 original visual resource/asset entries unchanged in each APK;
  package/version, same signing certificate and public-download SHA256 checked.
- Streaming/resumable timetable installation from versions16/0.17 retained.
