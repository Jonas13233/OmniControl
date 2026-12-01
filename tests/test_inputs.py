import asyncio
import errno
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import inputs


C = SimpleNamespace(EV_KEY=1, EV_REL=2, EV_SYN=0, SYN_REPORT=0, SYN_DROPPED=3,
                    bytype={1: {10: "KEY_A", 20: ["BTN_MOUSE", "BTN_LEFT"]}})


class Device:
    name = "fake remote"

    def __init__(self):
        self.q = asyncio.Queue()
        self.ready = asyncio.Event()
        self.grabbed = self.closed = False
        self.held = []

    def grab(self):
        self.grabbed = True

    def close(self):
        self.closed = True
        self.grabbed = False

    def capabilities(self):
        return {0: [0], 1: [10, 20], 2: [0, 1], 17: [1]}

    def active_keys(self):
        return self.held

    async def async_read_loop(self):
        self.ready.set()
        while True:
            batch, ack = await self.q.get()
            if batch is None:
                raise OSError(errno.ENODEV, "disconnected")
            for typ, code, value in batch:
                yield SimpleNamespace(type=typ, code=code, value=value)
            ack.set()

    async def send(self, *batch):
        ack = asyncio.Event()
        await self.q.put((batch, ack))
        await asyncio.wait_for(ack.wait(), 2)


class Output:
    def __init__(self):
        self.events = []
        self.closed = False

    def write(self, typ, code, value):
        self.events.append((typ, code, value))

    def syn(self):
        self.events.append((0, 0, 0))

    def close(self):
        self.closed = True


class Engine:
    profile = "pc"
    cfg = {"bindings": {"pc": {"BTN_LEFT": "slow"}}}

    def __init__(self):
        self.calls = []
        self.started = asyncio.Event()
        self.finish = asyncio.Event()

    async def run(self, fid):
        self.calls.append(fid)
        self.started.set()
        await self.finish.wait()


class Routing(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = Engine()
        self.devices = {}
        self.outputs = []
        self.paths = ["/dev/input/by-id/remote-kbd", "/dev/input/by-id/remote-mouse"]
        self.api = SimpleNamespace(ecodes=C, InputDevice=self.open_device, UInput=self.make_ui)
        for ctx in (patch.dict(sys.modules, evdev=self.api), patch.object(inputs, "_RETRY_SECONDS", 0.01)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def open_device(self, path):
        self.assertIn(path, self.paths)
        if path not in self.devices:
            raise FileNotFoundError(errno.ENOENT, "absent")
        return self.devices[path]

    def make_ui(self, caps, name):
        self.assertEqual(caps, {1: [10, 20], 2: [0, 1]})
        ui = Output()
        self.outputs.append(ui)
        return ui

    async def start(self, paths):
        task = asyncio.create_task(inputs.listen(self.engine, paths))

        async def shutdown():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

        self.addAsyncCleanup(shutdown)
        return task

    async def attach(self, path):
        dev = self.devices[path] = Device()
        await asyncio.wait_for(dev.ready.wait(), 2)
        self.assertTrue(dev.grabbed)
        return dev, self.outputs[-1]

    async def test_hotplug_two_grabs_nonblocking_click_and_cleanup(self):
        task = await self.start(self.paths)
        kbd, a = await self.attach(self.paths[0])
        mouse, b = await self.attach(self.paths[1])
        report = (0, 0, 0)
        await kbd.send((1, 10, 1), (1, 20, 1), report)
        await asyncio.wait_for(self.engine.started.wait(), 2)
        await kbd.send((1, 20, 2), (1, 20, 0), (1, 20, 1), report)
        await mouse.send((2, 0, -4), (2, 1, 2), report)
        self.assertEqual(b.events, [(2, 0, -4), (2, 1, 2), report])
        self.assertEqual(a.events, [(1, 10, 1), report])
        del self.devices[self.paths[0]]
        await kbd.q.put((None, None))
        new, out = await self.attach(self.paths[0])
        self.assertTrue(kbd.closed and a.closed)
        self.assertEqual(a.events[-2:], [(1, 10, 0), report])
        self.assertTrue(mouse.grabbed)
        await new.send((1, 10, 1), (1, 10, 2), report)
        self.engine.finish.set()
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(self.engine.calls, ["slow"])
        self.assertEqual(out.events, [(1, 10, 1), (1, 10, 2), report, (1, 10, 0), report])
        self.assertTrue(out.closed and b.closed and mouse.closed and new.closed)

    async def test_profile_change_releases_idle_key_and_filters(self):
        await self.start(self.paths[:1])
        dev, ui = await self.attach(self.paths[0])
        report = (0, 0, 0)
        await dev.send((1, 10, 1), report)
        self.engine.profile = "tv"
        async def released():
            while (1, 10, 0) not in ui.events:
                await asyncio.sleep(.005)
        await asyncio.wait_for(released(), 2)
        await dev.send((2, 0, 4), (1, 20, 1), report)
        self.engine.profile = "pc"
        await dev.send((1, 10, 2), (1, 20, 1), (1, 20, 0), (1, 10, 0), report)
        self.assertEqual(ui.events, [(1, 10, 1), report, (1, 10, 0), report])
        self.assertEqual(self.engine.calls, [])

    async def test_dropped_resets_and_disarms_held_keys(self):
        await self.start(self.paths[:1])
        dev, ui = await self.attach(self.paths[0])
        report = (0, 0, 0)
        await dev.send((1, 10, 1), report)
        dev.held = [20]
        await dev.send((0, 3, 0), (1, 20, 1), (2, 0, 5), report, (1, 20, 2), (1, 20, 1))
        self.assertEqual(ui.events, [(1, 10, 1), report, (1, 10, 0), report])
        self.assertEqual(self.engine.calls, [])
        await dev.send((1, 20, 0), (1, 20, 1))
        await asyncio.wait_for(self.engine.started.wait(), 2)
        self.assertEqual(self.engine.calls, ["slow"])

    async def test_press_ownership_and_non_pc_binding(self):
        dev = self.devices[self.paths[0]] = Device()
        dev.held = [20]  # Already down before the grab: no synthetic press.
        await self.start(self.paths[:1])
        await asyncio.wait_for(dev.ready.wait(), 2)
        ui = self.outputs[0]
        report = (0, 0, 0)
        await dev.send((1, 20, 1), (1, 20, 2), (1, 20, 0), (1, 10, 1), report)
        self.engine.cfg = {"bindings": {"pc": {"KEY_A": "new"}, "audio": {"KEY_A": "mute"}}}
        await dev.send((1, 10, 0), report)
        self.engine.profile = "audio"
        await dev.send((1, 10, 1), (1, 10, 2), (1, 10, 0), report)
        await asyncio.wait_for(self.engine.started.wait(), 2)
        self.assertEqual(self.engine.calls, ["mute"])
        self.assertEqual(ui.events, [(1, 10, 1), report, (1, 10, 0), report])

    async def test_refuse_virtual_or_busy_device(self):
        for virtual in (True, False):
            dev = self.devices[self.paths[0]] = Device()
            if virtual:
                dev.name = inputs._VIRTUAL
            else:
                def busy():
                    raise OSError(errno.EBUSY, "already grabbed")
                dev.grab = busy
            with self.assertRaises(ValueError if virtual else OSError):
                await asyncio.wait_for(inputs.listen(self.engine, self.paths[:1]), 2)
            self.assertTrue(dev.closed)
        self.assertEqual(self.outputs, [])

    async def test_cancel_during_uinput_setup(self):
        dev = self.devices[self.paths[0]] = Device()
        entered = threading.Event()
        finish = threading.Event()

        def delayed(*a, **kw):
            entered.set()
            if not finish.wait(3):
                raise AssertionError("setup not unblocked")
            return self.make_ui(*a, **kw)

        self.api.UInput = delayed
        task = await self.start(self.paths[:1])
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait, 2))
            task.cancel()
            await asyncio.sleep(0)
        finally:
            finish.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(dev.closed and self.outputs[0].closed)

    async def test_no_implicit_discovery(self):
        for paths in ([], self.paths[0], ["/dev/input/event*"], ["/dev/input/../uinput"]):
            with self.assertRaises(ValueError):
                await inputs.listen(self.engine, paths)
