"""Control gear via an OpenDALI bridge, or try a simulated lamp at short:0."""

import argparse
from contextlib import nullcontext

from .controller import Controller, SerialBus
from .frames import Command, Target
from .sim import Gear, SimBus


def knx_main():
    try:
        from .knx import main as run
    except ModuleNotFoundError as exc:
        if exc.name != "xknx":
            raise
        raise SystemExit("Install the KNX extra with pip install '.[knx]'") from exc
    run()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--port", help="USB serial device")
    mode.add_argument("--simulate", action="store_true")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("scan")
    for name in ("off", "on", "level", "scene", "actual", "status"):
        cmd = sub.add_parser(name)
        cmd.add_argument("target", type=Target.parse)
        if name in ("level", "scene"):
            cmd.add_argument("value", type=int)
    args = parser.parse_args()
    try:
        mock = SimBus(Gear(0, level=128, groups={3}, scenes={0: 210}))
        with nullcontext(mock) if args.simulate else SerialBus(args.port) as bus:
            controller = Controller(bus)
            if args.action == "scan":
                print(controller.scan())
                return
            target = args.target
            if args.action in ("actual", "status"):
                if target.kind != "short":
                    parser.error("queries require a short address")
                op = (
                    Command.QUERY_ACTUAL
                    if args.action == "actual"
                    else Command.QUERY_STATUS
                )
                value = controller.query(target.command(op))
                print(value if value is not None else "NO REPLY")
            else:
                if args.action == "level":
                    frame = target.level(args.value)
                elif args.action == "scene":
                    frame = target.scene(args.value)
                else:
                    frame = target.command(
                        Command.OFF if args.action == "off" else Command.RECALL_MAX
                    )
                controller.send(frame)
                print(f"Sent {frame}")
            if args.simulate:
                print(f"Simulated short:0 level {mock.gear[0].level}")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
