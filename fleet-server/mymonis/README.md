# Passenger timetable server / myMonis

Source snapshot of the deployed passenger adapter, including MONIS, MKS, Rzeszow,
rail, FlixBus/KMLB importers, planner, native myBus protocol and automatic refresh.
Generated generations, APKs, controller telemetry, credentials and private AI notes
are not source code and are not included.

## Local preparation
Python 3.11+ (on Windows install `tzdata` if ZoneInfo cannot find Europe/Warsaw).
Run in this directory:

```powershell
python -X utf8 build_mybus_compat.py
python -X utf8 build_combined.py
python -W ignore::ResourceWarning -X utf8 -m unittest discover -s tests -q
```

The included data/schedules.json and original-departures.json are source timetable
snapshots. references/mks-current.* is a public MKS snapshot, not controller data.
Refresh public MKS data with refresh_mks.py before production use.

The parent fleet server imports this folder as `mymonis`; run its server.py with
--data pointing to a private runtime directory. Never commit that directory.
Regional and Everything generations require feed import/build first. See
build_regional.py and import_region_gtfs.py. Automatic refresh preserves the last
validated generation; it does not invent missing GPS or timetable times.

## Driver deviation
For a real online controller, passenger departure and vehicle timetable views
use the deviation reported by the driver even if the last GPS fix is old or the
vehicle is far from the first stop. SRG positive means ahead, negative means late;
arrival-time shift has the opposite sign. Offline/simulated vehicles do not
supply live deviation. Scheduled source times are not overwritten.

## Deployment changes 2026-12-10
- Pilzno Zajezdnia legacy alias 163 resolves to shared platform 134.
- Latest deployed planner optimizations preserved in source.
- refresh_all.py updates the existing Everything profile with conditional feed
  downloads and an atomic validated generation switch; failed builds retain old data.
- Prior local SRG 1.5.10-1.5.13 changes are in Git history, not rebuilt by this patch.

## MONIS line consolidation (database version 49)
MONIS and the former MONIS-with-nonbreaking-space are one MONIS line. Original route variants and all departure times remain intact. Origin metadata is stored separately and shown in departure details; BĄK and official MKS lines stay independent. The merge validates route-key collisions instead of overwriting them.
