"""Local, single-owner transports. Construction and import do not open devices."""
import asyncio
import ipaddress
import json
import re
import secrets
import time


class AdapterError(RuntimeError):
    pass


class NoCapture(AdapterError):
    """The one normal, pollable negative answer in a learning session."""


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Doppelter JSON-Schlüssel")
        result[key] = value
    return result


def _json(data):
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=_object)
    if not isinstance(obj, dict):
        raise ValueError("JSON-Objekt erwartet")
    return obj


def raw_fields(code):
    """Validate before sending; never pass configuration metadata to firmware."""
    if not isinstance(code, dict):
        raise ValueError("IR-Code fehlt")
    hz, us = code.get("frequency_hz"), code.get("timings_us")
    if not (type(hz) is int and 20000 <= hz <= 60000 and isinstance(us, list)
            and 1 <= len(us) <= 256 and all(type(n) is int and 1 <= n <= 30000 for n in us)
            and sum(us) <= 250000):
        raise ValueError("IR-Code fehlt oder liegt außerhalb der RAW-Grenzen")
    return {"frequency_hz": hz, "timings_us": list(us)}


def local_host(host):
    ip = ipaddress.IPv4Address(host) if isinstance(host, str) else None
    if ip is None or not any(ip in net for net in _LAN):
        raise ValueError("Shelly benötigt eine explizite private LAN-IPv4-Adresse (RFC 1918)")
    return str(ip)


_LAN = tuple(map(ipaddress.IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


async def _rpc(host, method, params):
    # One direct POST. No DNS, environment proxy, credentials, redirects or retry.
    import aiohttp
    timeout = aiohttp.ClientTimeout(total=3)
    async with aiohttp.ClientSession(timeout=timeout, trust_env=False,
                                     auto_decompress=False) as session:
        async with session.post(f"http://{host}/rpc/{method}", json=params,
                                allow_redirects=False) as reply:
            if reply.status != 200:
                raise AdapterError(f"{method}: HTTP {reply.status}")
            data = bytearray()
            async for chunk in reply.content.iter_chunked(4096):
                data.extend(chunk)
                if len(data) > 16384:
                    raise AdapterError("Shelly-Antwort zu lang")
            return _json(data)


def _open_port(port):
    import serial
    return serial.Serial(port, baudrate=115200, bytesize=8, parity="N", stopbits=1,
                         timeout=0.05, write_timeout=0.5)


class RealAdapter:
    def __init__(self, port=None, *, rpc=None, open_port=None, boot_wait=2.0):
        self.port = port
        self._rpc = rpc or _rpc
        self._open_port = open_port or _open_port
        self._boot_wait = boot_wait
        self._serial = None
        self._serial_lock = asyncio.Lock()
        self._plug_locks = {}
        self._id = secrets.randbits(32)
        self._blocked = False

    def _check(self):
        if self._blocked:
            raise AdapterError("Adapter gesperrt: Zustand prüfen, nicht automatisch wiederholen")

    async def plug(self, host, on):
        host = local_host(host)
        if type(on) is not bool:
            raise ValueError("Boolescher Sollzustand erwartet")
        async with self._plug_locks.setdefault(host, asyncio.Lock()):
            self._check()
            try:
                ack = await self._rpc(host, "Switch.Set", {"id": 0, "on": on})
                if type(ack.get("was_on")) is not bool or "error" in ack:
                    raise AdapterError("Switch.Set nicht bestätigt")
                state = await self._rpc(host, "Switch.GetStatus", {"id": 0})
                if (state.get("output") is not on or "error" in state
                        or type(state.get("id")) is not int or state["id"] != 0):
                    raise AdapterError("Kanal 0 meldet nicht den angeforderten Zustand")
                return True  # Engine requires positive confirmation even for OFF.
            except BaseException:
                self._blocked = True
                raise

    async def _worker(self, func, *args):
        # A cancelled to_thread wrapper does NOT stop serial I/O. Keep ownership
        # until the bounded operation finishes, before releasing the stream.
        task = asyncio.create_task(asyncio.to_thread(func, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self._blocked = True
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            if not task.cancelled():
                task.exception()  # observe worker failure, preserve caller cancellation
            raise

    def _open(self):
        self._serial = self._open_port(self.port)

    def _exchange(self, action, fields):
        stream = self._serial
        ident = self._id
        self._id = (ident + 1) & 0xffffffff
        wire = json.dumps(dict(version=1, id=ident, action=action, **fields),
                          separators=(",", ":")).encode("ascii") + b"\n"
        deadline = time.monotonic() + 2.0
        if stream.write(wire) != len(wire):
            raise AdapterError("Unvollständiger serieller Schreibvorgang")
        line = bytearray()
        while time.monotonic() < deadline:
            chunk = stream.read(max(1, min(512, stream.in_waiting)))
            if time.monotonic() >= deadline:
                break
            for idx, byte in enumerate(chunk):
                if byte != 10:
                    if len(line) == 4096:
                        raise AdapterError("Serielle Antwort zu lang")
                    line.append(byte)
                    continue
                # ROM boot text can precede hello, never a command ACK.
                if action == "hello" and not line.lstrip().startswith(b"{"):
                    line.clear()
                    continue
                obj = _json(line)
                if (type(obj.get("id")) is not int or obj["id"] != ident
                        or idx != len(chunk) - 1):
                    raise AdapterError("Unerwartete Antwort auf serieller Verbindung")
                if obj.get("status") != "ok":
                    if (set(obj) == {"id", "status", "code"}
                            and action == "capture" and obj.get("status") == "error"
                            and obj.get("code") == "no_capture"):
                        raise NoCapture("Noch kein Frame")
                    raise AdapterError(f"Station hat {action} nicht bestätigt")
                keys = {"id", "status"}
                if action == "hello":
                    keys.add("version")
                elif action == "capture":
                    keys.update(("frequency_hz", "frequency_assumed", "timings_us"))
                if obj.keys() != keys:
                    raise AdapterError("Unerwartete Felder in serieller Bestätigung")
                if action == "hello" and (type(obj.get("version")) is not int or obj["version"] != 1):
                    raise AdapterError("Station unterstützt nicht Protokoll v1")
                return obj
        raise TimeoutError(f"{action}: keine rechtzeitige Stationsantwort")

    async def _request_locked(self, action, fields):
        self._check()
        if not self.port:
            raise ValueError("Kein expliziter serieller Port angegeben")
        try:
            if self._serial is None:
                await self._worker(self._open)
                await asyncio.sleep(self._boot_wait)
                self._check()
                await self._worker(self._exchange, "hello", {})
            self._check()
            return await self._worker(self._exchange, action, fields)
        except NoCapture:
            raise
        except BaseException:
            self._blocked = True
            raise

    async def ir(self, code_dict):
        fields = raw_fields(code_dict)
        async with self._serial_lock:
            await self._request_locked("send_raw", fields)

    async def led(self, color):
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Farbe als #rrggbb erwartet")
        async with self._serial_lock:
            await self._request_locked("led", {"color": color})

    async def delay(self, ms):
        self._check()
        if type(ms) is not int or ms < 0:
            raise ValueError("Nichtnegative ganzzahlige Wartezeit erwartet")
        await asyncio.sleep(ms / 1000)

    async def learn(self, on_ready=None):
        async with self._serial_lock:
            await self._request_locked("learn_start", {})
            end = time.monotonic() + 30
            try:
                if on_ready is not None:
                    on_ready()
                while time.monotonic() < end:
                    try:
                        reply = await self._request_locked("capture", {})
                    except NoCapture:
                        await asyncio.sleep(0.2)
                        continue
                    if reply.get("frequency_assumed") is not True:
                        raise AdapterError("Unerwartetes Aufnahmeformat")
                    return raw_fields(reply)
                raise TimeoutError("Kein IR-Frame innerhalb des Lernfensters")
            finally:
                # Never append another command to an uncertain stream. Firmware
                # also disarms learning itself after 60 seconds.
                if not self._blocked:
                    await self._request_locked("learn_stop", {})

    async def close(self):
        self._blocked = True
        async with self._serial_lock:
            if self._serial is not None:
                try:
                    await self._worker(self._serial.close)
                finally:
                    self._serial = None
