"""Run with the SerialBridge sketch on a USB-connected Arduino."""

import argparse

from opendali import Command, Controller, SerialBus, Target

parser = argparse.ArgumentParser()
parser.add_argument("port", help="e.g. /dev/ttyACM0")
parser.add_argument("--short", type=int, default=0)
parser.add_argument("--level", type=int, help="optional arc code 0..254")
args = parser.parse_args()
lamp = Target("short", args.short)
with SerialBus(args.port) as bus:
    controller = Controller(bus)
    if args.level is not None:
        controller.send(lamp.level(args.level))
    reply = controller.query(lamp.command(Command.QUERY_ACTUAL))
    print("No reply" if reply is None else f"Actual arc level {reply}")
