"""CLI for the OmniControl engine; no device access on import or in dry mode."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from adapters import RealAdapter, local_host


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    sub = parser.add_subparsers(dest="command", required=True)
    test = sub.add_parser("test", help="Funktion simulieren (Standard) oder einmal live ausführen",
                          allow_abbrev=False)
    test.add_argument("fid")
    learn = sub.add_parser("learn", help="Einmalige Aufnahme in die lokale Konfiguration",
                           allow_abbrev=False)
    learn.add_argument("code")
    learn.add_argument("--replace", action="store_true", help="Vorhandenen Code ersetzen")
    daemon = sub.add_parser("daemon", help="Explizite HID-Eventpfade überwachen",
                            allow_abbrev=False)
    daemon.add_argument("paths", nargs="+")
    for cmd in (test, learn, daemon):
        mode = cmd.add_mutually_exclusive_group()
        mode.add_argument("--live", action="store_true", help="Reale Gerätezugriffe erlauben")
        if cmd is test:
            mode.add_argument("--dry", action="store_true", help="Hardwarefrei simulieren (Standard)")
        cmd.add_argument("--serial", metavar="PORT", help="Expliziter USB-UART-Gerätepfad")
    args = parser.parse_args(argv)
    if args.command in {"learn", "daemon"} and not args.live:
        parser.error(f"{args.command} benötigt --live (auch HID-Eingaben sind Hardware)")
    if args.command == "learn" and (not args.serial or not args.code.strip()):
        parser.error("learn benötigt --serial PORT und eine nichtleere Code-ID")
    return args


def preflight(cfg, fids, port):
    """Check all reachable leaves BEFORE a live batch, including parallel branches."""
    seen = set()
    todo = list(fids)
    while todo:
        fid = todo.pop()
        if fid in seen:
            continue
        seen.add(fid)
        func = cfg["functions"][fid]
        kind = func["kind"]
        if kind in {"sequence", "parallel"}:
            todo.extend(func["steps"])
        elif kind == "plug":
            local_host(cfg["plugs"][func["target"]]["host"])
        if kind in {"ir", "led", "profile"} and not port:
            raise ValueError(f"{fid}: --serial PORT fehlt")


async def execute(args):
    from engine import DryAdapter, Engine, load_config, save_config

    cfg = load_config(args.config)
    if not args.live:
        if args.command != "test":
            raise ValueError("Hardwarezugriff benötigt --live")
        dry = DryAdapter()
        await Engine(cfg, dry).run(args.fid)
        print(json.dumps(dry.events, ensure_ascii=False))
        return

    adapter = RealAdapter(args.serial)
    try:
        if args.command == "learn":
            if args.code in cfg["codes"] and not args.replace:
                raise ValueError("Code-ID vorhanden; zum bewussten Ersetzen --replace angeben")
            code = await adapter.learn(lambda: print(
                "Empfänger bereit: jetzt die Taste der Originalfernbedienung kurz drücken.",
                flush=True))
            if load_config(args.config) != cfg:
                raise ValueError("Konfiguration während der Aufnahme geändert; nicht gespeichert")
            cfg["codes"][args.code] = code
            save_config(args.config, cfg)
            print("RAW-Frame gespeichert; 38-kHz-Träger angenommen, nicht gemessen.")
        elif args.command == "test":
            preflight(cfg, [args.fid], args.serial)
            await Engine(cfg, adapter).run(args.fid)
            print("Adapteraufrufe beendet; AV-Gerätezustand nicht gemessen.")
        elif args.command == "daemon":
            from inputs import listen
            preflight(cfg, (fid for binds in cfg["bindings"].values() for fid in binds.values()),
                      args.serial)
            await listen(Engine(cfg, adapter), args.paths)
        else:
            raise ValueError("Unbekannter Befehl")
    finally:
        await adapter.close()


def main(argv=None):
    args = parse_args(argv)
    try:
        asyncio.run(execute(args))
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Abgebrochen: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
