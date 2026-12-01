"""OmniControl action engine. Importing it performs no I/O.

Adapters are asynchronous: plug(host, on) must return True *only* after the
requested output was confirmed (also for OFF). A missing or ambiguous ACK is
an error. ir(code), led(color) and delay(ms) complete on success or raise.
There is no automatic retry or rollback of already issued commands.
"""
import asyncio
import copy
import ipaddress
import json
import os
import re
import tempfile
from pathlib import Path


MAX_FILE_BYTES = 1024 * 1024
MAX_ENTRIES = 256       # per catalog / binding map
MAX_STEPS = 64          # direct children
MAX_DEPTH = 24
MAX_CALLS = 1024        # expanded calls per run, including empty macros
MAX_PARALLEL = 4        # outstanding adapter calls, including nested groups
MAX_DELAY_MS = 600_000
_KINDS = {"ir": {"code"}, "plug": {"target", "on"}, "delay": {"ms"},
          "led": {"color"}, "profile": {"target"}, "parallel": {"steps"},
          "sequence": {"steps"}}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _fields(obj, required, label, optional=()):
    _require(isinstance(obj, dict) and required <= obj.keys()
             and not (obj.keys() - required - set(optional)), f"{label}: ungültige Felder")


def _catalog(obj, label):
    _require(isinstance(obj, dict) and len(obj) <= MAX_ENTRIES,
             f"{label}: Tabelle erwartet, höchstens {MAX_ENTRIES} Einträge")
    for key in obj:
        _require(isinstance(key, str) and 0 < len(key) <= 128 and key.isprintable()
                 and key == key.strip(), f"{label}: ungültige ID")
    return obj


def _ref(key, table, label):
    _require(isinstance(key, str) and key in table, f"{label}: unbekanntes Ziel")


def _integer(value, low, high, label):
    _require(type(value) is int and low <= value <= high, f"{label}: {low}…{high} erwartet")


def _color(value, label):
    _require(isinstance(value, str) and re.fullmatch(r"#[a-fA-F0-9]{6}", value),
             f"{label}: #rrggbb erwartet")


def _check_macros(functions):
    # Memoize both dimensions: revisiting a shared subtree costs constant time
    # but every occurrence still counts against its parent's expanded budget.
    metrics, active = {}, set()

    def measure(fid):
        if fid in metrics:
            return metrics[fid]
        _require(fid not in active, f"Makrozyklus: {fid}")
        _require(len(active) < MAX_DEPTH, f"Makro zu tief: {fid}")
        active.add(fid)
        depth, calls = 1, 1
        for child in functions[fid].get("steps", ()):
            d, n = measure(child)
            depth, calls = max(depth, d + 1), calls + n
            _require(depth <= MAX_DEPTH and calls <= MAX_CALLS, f"Makro zu groß: {fid}")
        active.remove(fid)
        metrics[fid] = depth, calls
        return depth, calls

    for fid in functions:
        measure(fid)


def validate_config(cfg):
    """Raise ValueError for invalid schema, references, cycles or budgets."""
    names = ("devices", "plugs", "codes", "functions", "bindings")
    _fields(cfg, {*names, "initial"}, "Konfiguration")
    devices, plugs, codes, functions, bindings = (_catalog(cfg[k], k) for k in names)
    _ref(cfg["initial"], devices, "Startprofil")
    for pid, plug in plugs.items():
        _fields(plug, {"host"}, pid)
        _require(isinstance(plug["host"], str), f"{pid}: IPv4-Adresse erwartet")
        ipaddress.IPv4Address(plug["host"])
    for did, device in devices.items():
        _fields(device, {"color"}, did, ("plug",))
        _color(device["color"], did)
        if device.get("plug", "") != "":
            _ref(device["plug"], plugs, did)
    for cid, code in codes.items():
        # Match the station's send_raw bounds in firmware/src/protocol.h.
        _fields(code, {"frequency_hz", "timings_us"}, cid)
        _integer(code["frequency_hz"], 20_000, 60_000, cid)
        times = code["timings_us"]
        _require(isinstance(times, list) and 1 <= len(times) <= 256, f"{cid}: 1…256 Zeitwerte")
        for us in times:
            _integer(us, 1, 30_000, cid)
        _require(sum(times) <= 250_000, f"{cid}: IR-Frame zu lang")
    for fid, fn in functions.items():
        kind = fn.get("kind") if isinstance(fn, dict) else None
        _require(isinstance(kind, str) and kind in _KINDS, f"{fid}: unbekannte Aktion")
        _fields(fn, {"kind"} | _KINDS[kind], fid)
        if kind == "ir":
            _ref(fn["code"], codes, fid)
        elif kind == "plug":
            _ref(fn["target"], plugs, fid)
            _require(type(fn["on"]) is bool, f"{fid}: Schaltzustand muss boolean sein")
        elif kind == "profile":
            _ref(fn["target"], devices, fid)
        elif kind == "led":
            _color(fn["color"], fid)
        elif kind == "delay":
            _integer(fn["ms"], 0, MAX_DELAY_MS, fid)
        else:
            steps = fn["steps"]
            _require(isinstance(steps, list) and len(steps) <= MAX_STEPS,
                     f"{fid}: höchstens {MAX_STEPS} Schritte")
            for child in steps:
                _ref(child, functions, fid)
    for did, mapping in bindings.items():
        _ref(did, devices, "Belegung")
        for key, fid in _catalog(mapping, did).items():
            _require(re.fullmatch(r"(?:KEY|BTN)_[A-Z0-9_]+", key), f"{did}: ungültige Taste")
            _ref(fid, functions, did)
    _check_macros(functions)


def _unique(pairs):
    obj = {}
    for key, val in pairs:
        _require(key not in obj, "Doppelter JSON-Schlüssel")
        obj[key] = val
    return obj


def load_config(path):
    with open(path, "rb") as stream:
        raw = stream.read(MAX_FILE_BYTES + 1)
    _require(len(raw) <= MAX_FILE_BYTES, "Konfigurationsdatei zu groß")
    try:
        cfg = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("JSON zu tief verschachtelt") from exc
    validate_config(cfg)
    return cfg


def save_config(path, cfg):
    """Validate first, then replace in the same directory; no partial target."""
    validate_config(cfg)
    data = (json.dumps(cfg, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    _require(len(data) <= MAX_FILE_BYTES, "Konfigurationsdatei zu groß")
    path = Path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            tmp = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            Path(tmp).unlink(missing_ok=True)


class DryAdapter:
    """Immediate simulated completions, no network/serial I/O or real delay."""

    def __init__(self):
        self.events = []

    async def plug(self, host, on):
        self.events.append(("plug", host, on))
        return True

    async def ir(self, code):
        self.events.append(("ir", copy.deepcopy(code)))

    async def led(self, color):
        self.events.append(("led", color))

    async def delay(self, ms):
        self.events.append(("delay", ms))


class Engine:
    """Single-event-loop engine. cfg is the engine-owned read-only-by-contract snapshot."""

    def __init__(self, cfg, adapter):
        validate_config(cfg)
        self.cfg = copy.deepcopy(cfg)
        self.profile = cfg["initial"]
        self.adapter = adapter
        self.busy = False

    async def run(self, fid):
        if self.busy:
            raise RuntimeError("Engine busy")
        _ref(fid, self.cfg["functions"], "Aufruf")
        self.busy = True
        try:
            await _Run(self).execute(fid)
        finally:
            self.busy = False


class _Run:
    def __init__(self, engine):
        self.engine = engine
        self.slots = asyncio.Semaphore(MAX_PARALLEL)
        self.failed = False

    async def execute(self, fid):
        if self.failed:
            return
        cfg = self.engine.cfg
        fn = cfg["functions"][fid]
        kind = fn["kind"]
        if kind == "sequence":
            for child in fn["steps"]:
                await self.execute(child)
        elif kind == "parallel":
            tasks = [asyncio.create_task(self.execute(child)) for child in fn["steps"]]
            try:
                pending = set(tasks)
                while pending:
                    done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                    for task in done:
                        task.result()
            except BaseException:
                self.failed = True
                # wait does not cancel children. Issue cancellation only here:
                # a second cancel could interrupt an adapter draining pending I/O.
                for task in tasks:
                    if not task.done():
                        task.cancel()
                drain = asyncio.gather(*tasks, return_exceptions=True)
                while not drain.done():
                    try:
                        await asyncio.shield(drain)
                    except asyncio.CancelledError:
                        continue  # retain ownership until every child is done
                raise
        else:
            async with self.slots:
                if self.failed:
                    return
                try:
                    await self._action(kind, fn)
                except BaseException:
                    # Mark before releasing the slot: queued work must not start
                    # while the exception is propagating through nested groups.
                    self.failed = True
                    raise

    async def _action(self, kind, fn):
        cfg, adapter = self.engine.cfg, self.engine.adapter
        if kind == "plug":
            if await adapter.plug(cfg["plugs"][fn["target"]]["host"], fn["on"]) is not True:
                raise RuntimeError("Steckdosenzustand nicht bestätigt")
        elif kind == "delay":
            await adapter.delay(fn["ms"])
        elif kind == "ir":
            await adapter.ir(cfg["codes"][fn["code"]])
        elif kind == "led":
            await adapter.led(fn["color"])
        elif kind == "profile":
            await adapter.led(cfg["devices"][fn["target"]]["color"])
            self.engine.profile = fn["target"]
