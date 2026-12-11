# Live MKS positions independent of the phone's RJ version

2026-12-11: myBus 2.8.9-monis.19 / code175, myMonis 0.20-wszystko / code173.

Combined GetVehicles previously skipped MKS for an empty selection. It also
assigned a shared bare line number exclusively to another city when that line
appeared in the extra network. It now fetches MKS for an unfiltered map and
sends shared line numbers to both sources. A request belonging only to one
source does not turn an empty filter into an unrestricted fetch of the other.
MKS line/vehicle/live-course constraints remain, while phone RJ direction and
track lists no longer exclude older live MKS variants. Existing source course
and route responses remain authoritative; archived files are not overwritten.

NativeSections now uses source provenance for the MKS city checkbox. Combined
converts every non-MKS vehicle ID to negative, while MKS IDs remain positive.
This rule is used only for the combined/regional/wszystko endpoints and the
official MKS host. A positive MKS vehicle therefore belongs to Dębica even when
its old variant cannot be found in the phone's current RJ and another city has
the same line number. Other cities continue to match their own variant/city.
The 'Wszystkie linie' option still disables this additional native map filter.

Validation:
- 126 Python tests passed; final resource-lifetime adjustment additionally
  checked with all 13 combined-profile tests.
- Public combined GetVehicles changed from zero positions before the fix to
  13 live MKS records in the verification snapshot. This is a snapshot count,
  not a promised permanent number of transmitting vehicles.
- BOTH final APKs' real native g4.e.B parsers fetched and parsed all 13 MKS
  records from the running local fleet server, not just a synthetic fixture.
- Both Android instrumentation runs also passed selection of an unknown old
  MKS variant, exclusion of a different line and of Warszawa tram1 when only
  Dębica bus1 is selected; sections/search/directions/reset/duty/clock retained.
- Same signing certificate, package/version and public SHA256 checked; all 884
  original visual resource/asset entries unchanged in each APK. Streaming and
  resume of timetable downloads retained. Tested on emulator, not a phone.

The server can show only live positions actually published by MKS. An archive
does not manufacture a GPS fix for a vehicle that does not transmit one.
