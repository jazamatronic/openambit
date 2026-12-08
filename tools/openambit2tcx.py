#!/usr/bin/env -S python3 -u

from argparse import ArgumentParser
from datetime import datetime, timedelta, timezone
import logging
import xml.etree.ElementTree as etree

from log import Log
from tcx import Tcx

LOG_LEVEL_DEFAULT = logging.INFO
LOG_LEVEL_VERBOSE = logging.DEBUG
LOG_FMT = "[%(levelname)5s][%(name)12s] %(message)s"

# TCX only allows these three sports, keyed by Header ActivityTypeName or Activity
TCX_SPORT_MAP = {
    "Running": "Running",
    "Treadmill": "Running",
    "Trail running": "Running",
    "Cycling": "Biking",
    "Indoor cycling": "Biking",
    "Mountain biking": "Biking",
}

def tcx_sport(log: Log) -> str:
    return TCX_SPORT_MAP.get(log.activity_type_name) or TCX_SPORT_MAP.get(log.activity_name, "Other")

def convert_log_to_tcx(log_file_path: str, tcx_file_path: str = "", sport: str = ""):

    logger = logging.getLogger("convert_log_to_tcx")

    if not tcx_file_path:
        #jja - python 3.8 doesn't have removesuffix
        #tcx_file_path = f"{log_file_path.removesuffix('.log')}.tcx"
        tcx_file_path = f"{log_file_path[:-4]}.tcx"
    logger.debug("tcx_file_path = %s", tcx_file_path)

    with open(log_file_path, "r") as log_file:
        root = etree.parse(log_file)

        tcx = Tcx()

        log_element = root.find("Log")
        if log_element is None:
            logger.error("Get Log FAILED")
            return

        log = Log.from_xml(log_element)
        if not log:
            logger.error("Get Log.from_xml FAILED")
            return

        # TCX times are UTC; the header DateTime is local time
        start_datetime = log.utc_start
        if not start_datetime:
            # No GPS fix, so no UTC in samples: convert the local header time with this
            # computer's time zone (assumed to be the watch's)
            start_datetime = log._datetime.astimezone(timezone.utc).replace(tzinfo=None)
            logger.info("No UTC timestamp in log, start %s local = %s UTC (system time zone)",
                log._datetime, start_datetime)
        if not sport:
            sport = tcx_sport(log)
        logger.debug("sport = %s", sport)
        activity = Tcx.Activity(id=start_datetime, name=log.activity_name, sport=sport)

        last_time: int | None = None
        last_trackpoint_time: datetime | None = None
        distance = 0
        altitude: float | None = None
        position: Tcx.Activity.Lap.Track.Trackpoint.Position | None = None
        heart_rate: int | None = None
        cadence: int | None = None
        lap = Tcx.Activity.Lap()
        track = Tcx.Activity.Lap.Track()

        for sample in log.sample_list:

            if isinstance(sample, Log.PeriodicSample):

                seconds = int(sample.time / 1000)
                _datetime = sample.utc or start_datetime + timedelta(seconds=seconds)

                if sample.heart_rate is not None:
                    heart_rate = sample.heart_rate
                if sample.distance is not None:
                    distance = sample.distance
                if sample.altitude is not None:
                    altitude = sample.altitude
                if sample.cadence is not None:
                    cadence = sample.cadence

                # Periodic samples carry HR, so always emit them (at most every 5 s),
                # without a position: repeating the last GPS fix would add fake jitter
                if last_time is None or seconds - last_time >= 5:
                    last_time = seconds
                    if last_trackpoint_time is None or _datetime > last_trackpoint_time:
                        last_trackpoint_time = _datetime
                        trackpoint = Tcx.Activity.Lap.Track.Trackpoint(
                            _datetime,
                            distance=distance,
                            altitude=altitude,
                            heart_rate=heart_rate,
                            cadence=cadence)
                        track.add_trackpoint(trackpoint)

            elif isinstance(sample, Log.GpsSmallSample):

                _datetime = sample.utc
                if last_trackpoint_time is not None and _datetime <= last_trackpoint_time:
                    continue
                last_trackpoint_time = _datetime

                position = Tcx.Activity.Lap.Track.Trackpoint.Position(
                    float(sample.latitude) / 10000000,
                    float(sample.longitude) / 10000000)

                trackpoint = Tcx.Activity.Lap.Track.Trackpoint(
                    _datetime,
                    distance=distance,
                    altitude=altitude,
                    position=position,
                    heart_rate=heart_rate,
                    cadence=cadence)

                track.add_trackpoint(trackpoint)

            elif isinstance(sample, Log.LapInfoSample):

                sample_lap = sample.lap
                if "Interval" not in sample_lap.type:
                    continue

                # Lap DateTime is local time, prefer the sample's UTC stamp
                _datetime = sample.utc or sample_lap._datetime

                # Lap complete
                lap.total_time = sample_lap.duration
                lap.distance = sample_lap.distance
                if "Low" in sample_lap.type:
                    lap.intensity = "Resting"
                if len(track.trackpoint_list) > 0:
                    lap.add_track(track)
                lap.finalize()
                if len(lap.track_list) > 0:
                    activity.add_lap(lap)

                # New lap
                last_time = None
                lap = Tcx.Activity.Lap(_datetime)
                track = Tcx.Activity.Lap.Track()

        # Lap complete
        if len(track.trackpoint_list) > 0:
            lap.add_track(track)
        lap.finalize()
        if len(lap.track_list) > 0:
            activity.add_lap(lap)

        tcx.add_activity(activity)
        tcx.export(tcx_file_path)
        return tcx_file_path

def main():
    parser = ArgumentParser(prog="openambit2tcx", description="Convert Ambit log file to tcx")
    parser.add_argument("log_path", help="Path to input log file")
    parser.add_argument("-o", "--out", default="", help="Path to output tcx file")
    parser.add_argument("-s", "--sport", default="", choices=["", "Running", "Biking", "Other"],
        help="TCX sport (default: from log activity type, Other if unknown)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    log_level = LOG_LEVEL_DEFAULT
    if args.verbose:
        log_level = LOG_LEVEL_VERBOSE
    logging.basicConfig(format=LOG_FMT, level=log_level)

    convert_log_to_tcx(args.log_path, args.out, args.sport)

if __name__ == "__main__":
    main()
