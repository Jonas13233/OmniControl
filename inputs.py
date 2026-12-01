"""Linux remote input. Importing this module neither imports evdev nor opens devices."""
import asyncio
import errno
import logging
import os
from contextlib import ExitStack


_LOG = logging.getLogger(__name__)
_VIRTUAL = "OmniControl routed input"
_RETRY_SECONDS = 1.0
_MISSING = {errno.ENODEV, errno.ENOENT, errno.ENXIO, errno.EIO}


class _Actions:
    """Single flight, no backlog: never replay old presses after a macro."""

    def __init__(self, engine):
        self.engine = engine
        self.task = None

    def press(self, fid):
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._run(fid))

    async def _run(self, fid):
        try:
            await self.engine.run(fid)
        except Exception as exc:
            # Do not log pressed keys, adapter payloads or credentials.
            _LOG.warning("Input action failed (%s)", type(exc).__name__)

    async def stop(self):
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)


class _Port:
    """One physical event interface owns at most one virtual device."""

    def __init__(self, dev, ui, codes, engine, actions, down):
        self.dev = dev
        self.ui = ui
        self.c = codes
        self.engine = engine
        self.actions = actions
        self.down = down
        self.forwarded = set()
        self.dirty = False
        self.dropped = False

    def write(self, typ, code, value):
        self.ui.write(typ, code, value)
        self.dirty = True

    def sync(self):
        if self.dirty:
            self.ui.syn()
            self.dirty = False

    def release(self):
        for code in sorted(self.forwarded):
            self.write(self.c.EV_KEY, code, 0)
        self.forwarded.clear()
        self.sync()

    def event(self, ev):
        c = self.c
        if ev.type == c.EV_SYN:
            if ev.code == c.SYN_DROPPED:
                self.release()
                self.dropped = True
            elif ev.code == c.SYN_REPORT:
                if self.dropped:
                    self.down = set(self.dev.active_keys()) if self.ui else set()
                    self.dropped = False
                self.sync()
        elif not self.dropped and self.ui is not None:
            if ev.type == c.EV_REL and self.engine.profile == "pc":
                self.write(ev.type, ev.code, ev.value)
            elif ev.type == c.EV_KEY:
                self.key(ev.code, ev.value)

    def key(self, code, value):
        if value == 0:
            self.down.discard(code)
            if code in self.forwarded:
                self.write(self.c.EV_KEY, code, 0)
                self.forwarded.remove(code)
        elif value == 2:
            if code in self.forwarded:
                self.write(self.c.EV_KEY, code, 2)
        elif value == 1 and code not in self.down:
            self.down.add(code)
            mapping = self.engine.cfg["bindings"].get(self.engine.profile, {})
            names = self.c.bytype[self.c.EV_KEY].get(code, ())
            for name in (names,) if isinstance(names, str) else names:
                if name in mapping:
                    self.actions.press(mapping[name])
                    return
            if self.engine.profile == "pc":
                self.write(self.c.EV_KEY, code, 1)
                self.forwarded.add(code)


async def _virtual(evdev, caps):
    # python-evdev may sleep waiting for the new event node. Other ports
    # must keep reading during hotplug. Retain ownership across cancellation.
    pending = asyncio.create_task(asyncio.to_thread(evdev.UInput, caps, name=_VIRTUAL))
    try:
        return await asyncio.shield(pending)
    except asyncio.CancelledError:
        (await pending).close()
        raise


async def _watch(path, evdev, engine, actions, ports, check_profile):
    c = evdev.ecodes
    while True:
        try:
            with ExitStack() as stack:
                dev = evdev.InputDevice(path)
                stack.callback(dev.close)  # Closing the fd also drops EVIOCGRAB.
                if dev.name == _VIRTUAL:
                    raise ValueError("A routed virtual device cannot be used as input")
                dev.grab()
                caps = {k: v for k, v in dev.capabilities().items()
                        if k in (c.EV_KEY, c.EV_REL) and v}
                down = set(dev.active_keys()) if c.EV_KEY in caps else set()
                ui = await _virtual(evdev, caps) if caps else None
                if ui is not None:
                    stack.callback(ui.close)
                port = _Port(dev, ui, c, engine, actions, down)
                stack.callback(port.release)
                ports.add(port)
                stack.callback(ports.discard, port)
                async for ev in dev.async_read_loop():
                    check_profile()
                    port.event(ev)
        except OSError as exc:
            if exc.errno not in _MISSING:
                raise
        await asyncio.sleep(_RETRY_SECONDS)


async def _profiles(check_profile):
    while True:
        await asyncio.sleep(0.05)
        check_profile()


async def listen(engine, paths):
    """Route exactly these Linux event paths until cancelled. Uses the caller's Engine."""
    if isinstance(paths, (str, bytes)):
        raise ValueError("Expected a list of remote event paths")
    paths = list(dict.fromkeys(os.fspath(p) for p in paths))
    if not paths or any(not isinstance(p, str) or not p.startswith("/dev/input/")
                        or ".." in p.split("/") or any(ch in p for ch in "*?[")
                        for p in paths):
        raise ValueError("Expected explicit /dev/input/ paths, not a discovery pattern")

    import evdev
    actions = _Actions(engine)
    ports = set()
    profile = engine.profile

    def check_profile():
        nonlocal profile
        if profile != engine.profile:
            for port in ports:
                port.release()  # Do not re-arm physically held keys.
            profile = engine.profile

    tasks = [asyncio.create_task(_watch(p, evdev, engine, actions, ports, check_profile))
             for p in paths]
    tasks.append(asyncio.create_task(_profiles(check_profile)))
    try:
        # wait (unlike gather) leaves child cancellation to the cleanup owner.
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await actions.stop()
