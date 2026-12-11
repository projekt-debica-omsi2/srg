# Shared native line list

2026-12-11: user replaced the earlier city-tab request with one shared list.
myBus 2.8.9-monis.17 (173) / myMonis 0.18-wszystko (171).

native_city_tabs_patch.py now removes the old mount/filter/SQL hooks from a
previously patched decoded APK. The optional --helpers argument is retained
for compatibility with local build scripts. CityTabs.java is a no-op source
shim; it does not add views or restrict variants. SRG_CITY_ROUTES data remains
in the schedule, but no longer restricts the native line list or variant query.
The original native map line selector, transport sections and colors remain.

Both APKs tested by Android instrumentation: no city-tabs view; shared line 1
present; both city variants of line 102 returned together; native duty labels
and waiting/running markers still render. Installed over previous versions.
All 884 original visual resources/assets unchanged per APK. Package/version,
existing certificate and SHA256 of each public download verified. Streaming
and resumable timetable installation from versions 16 / 0.17 retained.
