# Native timetable download

Published 2026-12-11: myBus 2.8.9-monis.16 (172), myMonis 0.17-wszystko (170).

The original loader and background updater buffered the complete gzip in
ByteArrayOutputStream, copied it using toByteArray and removed the old database
before downloading. NativeSchedule streams with 64 KiB buffers to persistent
.srg-part/.srg-meta files. Range + If-Range resumes only an identical ETag;
changed generations restart safely. A validated gzip/SQLite is atomically
renamed over the previous database. Progress is throttled; free disk is checked.

Compile NativeSchedule.java against the Android SDK, run D8 with min-api 19,
disassemble the resulting dex, then run native_schedule_patch.py with decoded
APK and helper-smali directories. The patch changes both MainLoaderActivity$c
and MainActivity$b, preserving native completion and offline handling. Rebuild
and sign with the existing package's certificate. Never include third-party
APK binaries in the source repository.

HTTP serving is in schedule_download.py, before profile/catalogue loading.
It uses a stable ETag, a single open file handle and bounded copying, including
206, 416 and If-Range generation changes. Unknown routes fall through normally.

Validation on Android emulator, heap limit 192 MiB:
- Cancelled after 4,024,837 bytes, process ended; next process sent matching
  Range/If-Range and installed the full ~159 MB gzip / ~806 MB SQLite.
- Peak Java heap sampled every 25 ms: 4 MiB (not total process RSS).
- Invalid replacement rejected; existing database version 7 retained.
- Both APKs installed over their previous versions and passed native city-tab,
  distinct city/transport variants, duty label and waiting/running marker tests.
- All 884 original visual resource/asset entries unchanged in each APK;
  certificate, manifest versions and public download SHA256 verified.
- Python suite: 122 tests passed, including HTTP resume/active-pointer tests.

This verifies the emulator and implementation, not a physical phone crash log.
Large schedules still require network transfer, disk space and SQLite validation.
