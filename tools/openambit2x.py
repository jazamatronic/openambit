#!/usr/bin/env -S python3 -u

from argparse import ArgumentParser
import logging
import os
import sys
import xml.etree.ElementTree as etree

from log import Log
from openambit2gpx import convert_log_to_gpx
from openambit2tcx import convert_log_to_tcx

LOG_LEVEL_DEFAULT = logging.INFO
LOG_LEVEL_VERBOSE = logging.DEBUG
LOG_FMT = "[%(levelname)5s][%(name)12s] %(message)s"

# Header ActivityType values converted to TCX (sport Other/Biking/Running) instead of GPX:
# activities whose interesting data is heart rate rather than a GPS track.
# See lookupActivityName in src/movescount/movescountxml.cpp
TCX_ACTIVITY_TYPES = {
    0x01,  # Other sports
    0x11,  # Indoor cycling
    0x47,  # Indoor rowing
    0x5d,  # Treadmill
    0x5f,  # Indoor training
}
TCX_ACTIVITY_TYPE_NAMES = {"Aerobics"}

def use_tcx(log: Log) -> bool:
    return log.activity_type in TCX_ACTIVITY_TYPES or log.activity_type_name in TCX_ACTIVITY_TYPE_NAMES

def convert_log_to_x(log_file_path: str, out_dir_path: str = "", average_hr=True):
    """Convert log to GPX or TCX in out_dir_path (default: log directory).
    Return the output file path, or None on failure."""

    logger = logging.getLogger("convert_log_to_x")

    logger.debug("log_file_path = %s", log_file_path)

    log_file_basename = os.path.splitext(os.path.basename(log_file_path))[0]
    logger.debug("log_file_basename = %s", log_file_basename)

    if not out_dir_path:
        out_dir_path = os.path.dirname(log_file_path) or "."
    logger.debug("out_dir_path = %s", out_dir_path)

    with open(log_file_path, "r") as log_file:
        root = etree.parse(log_file)

    log_element = root.find("Log")
    if log_element is None:
        logger.error("Get Log FAILED")
        return None

    log = Log.from_xml(log_element)
    if not log:
        logger.error("Get Log.from_xml FAILED")
        return None

    if use_tcx(log):
        x_file_path = os.path.join(out_dir_path, f"{log_file_basename}.tcx")
        logger.info("%s (%s) -> %s", log_file_basename, log.activity_name, x_file_path)
        convert_log_to_tcx(log_file_path, x_file_path)
    else:
        x_file_path = os.path.join(out_dir_path, f"{log_file_basename}.gpx")
        logger.info("%s (%s) -> %s", log_file_basename, log.activity_name, x_file_path)
        convert_log_to_gpx(log_file_path, x_file_path, average_hr)

    if not os.path.isfile(x_file_path):
        logger.error("Conversion FAILED, no %s", x_file_path)
        return None
    return x_file_path

def main():
    parser = ArgumentParser(prog="openambit2x", description="Convert Ambit log file to gpx or tcx")
    parser.add_argument("log_path", help="Path to input log file")
    # Kept as before: hr averaging is never enabled (store_false with default False)
    parser.add_argument('-no-avg-hr', dest='no_avg_hr', action='store_false', default=False,
        help='Do not average hr over 32 heart beats')
    parser.add_argument("-o", "--out", default="", help="Path to output dir (default: log dir)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    log_level = LOG_LEVEL_DEFAULT
    if args.verbose:
        log_level = LOG_LEVEL_VERBOSE
    logging.basicConfig(format=LOG_FMT, level=log_level)

    if not convert_log_to_x(args.log_path, args.out, args.no_avg_hr):
        sys.exit(1)

if __name__ == "__main__":
    main()
