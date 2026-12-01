"""Engine contracts, using no devices, network or project configuration."""
import asyncio
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine


def fixture():
    return {
        "devices": {"pc": {"color": "#000000"}, "tv": {"color": "#abcdef", "plug": "p"}},
        "initial": "pc", "plugs": {"p": {"host": "192.0.2.1"}},
        "codes": {"wake": {"frequency_hz": 38000, "timings_us": [9000, 4500, 560]}},
        "functions": {
            "on": {"kind": "plug", "target": "p", "on": True},
            "wait": {"kind": "delay", "ms": 500},
            "wake": {"kind": "ir", "code": "wake"},
            "select": {"kind": "profile", "target": "tv"},
            "start": {"kind": "sequence", "steps": ["on", "wait", "wake", "select"]}},
        "bindings": {"pc": {"BTN_LEFT": "start"}}}


class ValidationTests(unittest.TestCase):
    def test_bad_values_and_dangling_references(self):
        edits = [
            ((), "initial", "lost"), (("devices", "tv"), "plug", "lost"),
            (("devices", "tv"), "color", "#000"), (("plugs", "p"), "host", "bad/"),
            (("bindings",), "lost", {}), (("bindings", "pc"), "BTN_LEFT", "lost"),
            (("functions", "on"), "on", 1), (("functions", "on"), "target", "lost"),
            (("functions", "select"), "target", "lost"), (("functions", "wake"), "code", []),
            (("functions", "wait"), "ms", True), (("functions", "wait"), "ms", -1),
            (("functions", "wait"), "ms", engine.MAX_DELAY_MS + 1),
            (("functions", "start"), "steps", ["lost"]),
            (("functions", "start"), "steps", ["on"] * (engine.MAX_STEPS + 1)),
            (("functions", "wait"), "kind", "other"),
            (("codes", "wake"), "frequency_hz", 19999),
            (("codes", "wake"), "timings_us", []), (("codes", "wake"), "timings_us", [1] * 257),
            (("codes", "wake"), "timings_us", [0]), (("codes", "wake"), "timings_us", [30001]),
            (("codes", "wake"), "timings_us", [30000] * 9),
            ((), "devices", {str(i): {"color": "#000000"} for i in range(engine.MAX_ENTRIES + 1)})]
        for path, key, value in edits:
            with self.subTest(path=path, key=key):
                cfg = fixture()
                node = cfg
                for component in path:
                    node = node[component]
                node[key] = value
                with self.assertRaises(ValueError):
                    engine.Engine(cfg, engine.DryAdapter())

    def test_cycles_depth_and_shared_subtree_work_budget(self):
        for mode in ("direct", "indirect", "shared", "deep"):
            with self.subTest(mode=mode):
                cfg = fixture()
                f = cfg["functions"]
                if mode == "direct":
                    f["start"]["steps"].append("start")
                elif mode == "indirect":
                    f["loop"] = {"kind": "parallel", "steps": ["start"]}
                    f["start"]["steps"].append("loop")
                else:
                    previous = "wait"
                    for i in range(12 if mode == "shared" else engine.MAX_DEPTH):
                        f[str(i)] = {"kind": "sequence", "steps": [previous] * (2 if mode == "shared" else 1)}
                        previous = str(i)
                with self.assertRaises(ValueError):
                    engine.validate_config(cfg)

    def test_save_round_trip_and_failure_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "cfg.json")
            cfg = fixture()
            engine.save_config(path, cfg)
            self.assertEqual(engine.load_config(path), cfg)
            original = path.read_bytes()
            cfg["functions"]["wait"]["ms"] += 1
            for operation in ("fsync", "replace"):
                with self.subTest(operation=operation), patch.object(engine.os, operation, side_effect=OSError):
                    with self.assertRaises(OSError):
                        engine.save_config(path, cfg)
                    self.assertEqual(path.read_bytes(), original)
                    self.assertEqual(list(path.parent.iterdir()), [path])
            engine.save_config(path, cfg)
            self.assertEqual(engine.load_config(path), cfg)
            cfg["initial"] = "missing"
            with self.assertRaises(ValueError):
                engine.save_config(path, cfg)
            self.assertEqual(engine.load_config(path)["initial"], "pc")

    def test_load_rejects_bad_size_depth_duplicate_and_bad_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "cfg.json")
            duplicate = b'{"initial":"pc",' + json.dumps(fixture()).encode()[1:]
            for data in (b" " * (engine.MAX_FILE_BYTES + 1), b"[" * 2000, duplicate,
                         json.dumps(dict(fixture(), initial="lost")).encode()):
                path.write_bytes(data)
                with self.assertRaises(ValueError):
                    engine.load_config(path)


class EngineTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmation_then_delay_then_ir_and_profile(self):
        cfg = fixture()
        plug_started, confirm = asyncio.Event(), asyncio.Event()
        delay_started, elapsed = asyncio.Event(), asyncio.Event()

        class Adapter(engine.DryAdapter):
            async def plug(self, host, on):
                plug_started.set()
                await confirm.wait()
                return await super().plug(host, on)

            async def delay(self, ms):
                delay_started.set()
                await elapsed.wait()
                await super().delay(ms)

        adapter = Adapter()
        runner = engine.Engine(cfg, adapter)
        task = asyncio.create_task(runner.run("start"))
        await asyncio.wait_for(plug_started.wait(), 1)
        with self.assertRaisesRegex(RuntimeError, "busy"):
            await runner.run("wake")
        self.assertEqual(adapter.events, [])
        self.assertFalse(delay_started.is_set())
        confirm.set()
        await asyncio.wait_for(delay_started.wait(), 1)
        self.assertEqual(adapter.events, [("plug", "192.0.2.1", True)])
        self.assertEqual(runner.profile, "pc")
        elapsed.set()
        await asyncio.wait_for(task, 1)
        self.assertEqual(adapter.events, [("plug", "192.0.2.1", True), ("delay", 500),
                                         ("ir", cfg["codes"]["wake"]), ("led", "#abcdef")])
        self.assertEqual(runner.profile, "tv")
        self.assertFalse(runner.busy)

    async def test_ambiguous_failed_and_timed_out_plug_never_advance(self):
        for ack in (None, False, 1, TimeoutError()):
            with self.subTest(ack=ack):
                adapter = engine.DryAdapter()
                runner = engine.Engine(fixture(), adapter)
                with patch.object(adapter, "plug", return_value=ack,
                                  side_effect=ack if isinstance(ack, Exception) else None) as plug:
                    with self.assertRaises((RuntimeError, TimeoutError)):
                        await runner.run("start")
                    plug.assert_awaited_once_with("192.0.2.1", True)
                self.assertEqual(adapter.events, [])
                self.assertEqual(runner.profile, "pc")
                await runner.run("wait")
                self.assertEqual(adapter.events, [("delay", 500)])

    async def test_nested_parallel_limit_and_cancellation_drain(self):
        cfg = fixture()
        cfg["functions"].update({
            "inner": {"kind": "parallel", "steps": ["wait"] * engine.MAX_PARALLEL},
            "outer": {"kind": "parallel", "steps": ["inner", "inner"]}})
        full, release = asyncio.Event(), asyncio.Event()
        active = started = 0

        async def hold(ms):
            nonlocal active, started
            active += 1
            started += 1
            try:
                self.assertLessEqual(active, engine.MAX_PARALLEL)
                if active == engine.MAX_PARALLEL:
                    full.set()
                await release.wait()
            finally:
                active -= 1

        adapter = engine.DryAdapter()
        runner = engine.Engine(cfg, adapter)
        with patch.object(adapter, "delay", side_effect=hold):
            task = asyncio.create_task(runner.run("outer"))
            await asyncio.wait_for(full.wait(), 1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual((active, started, runner.busy), (0, engine.MAX_PARALLEL, False))
            release.set()
            await asyncio.wait_for(runner.run("outer"), 1)
            self.assertEqual(started, engine.MAX_PARALLEL * 3)

    async def test_cancel_keeps_engine_busy_during_async_adapter_cleanup(self):
        cfg = fixture()
        cfg["functions"]["pair"] = {"kind": "parallel", "steps": ["wait", "wait"]}
        entered, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        calls = 0
        cleaned = []

        async def hold(ms):
            nonlocal calls
            calls += 1
            second = calls == 2
            if second:
                entered.set()
            try:
                await asyncio.Future()
            finally:
                if second:
                    cleaning.set()
                    await release.wait()
                    cleaned.append(True)

        runner = engine.Engine(cfg, engine.DryAdapter())
        with patch.object(runner.adapter, "delay", side_effect=hold):
            task = asyncio.create_task(runner.run("pair"))
            await asyncio.wait_for(entered.wait(), 1)
            task.cancel()
            await asyncio.wait_for(cleaning.wait(), 1)
            try:
                task.cancel()  # a second stop must not cancel the adapter cleanup
                await asyncio.sleep(0)
                with self.assertRaisesRegex(RuntimeError, "busy"):
                    await runner.run("wake")
            finally:
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 1)
        self.assertEqual(cleaned, [True])
        self.assertFalse(runner.busy)

    async def test_parallel_failure_stops_queued_actions_and_outer_sequence(self):
        cfg = fixture()
        cfg["functions"].update({
            "group": {"kind": "parallel", "steps": ["on"] + ["wait"] * engine.MAX_PARALLEL + ["wake"]},
            "start": {"kind": "sequence", "steps": ["group", "wake", "select"]}})
        active = 0
        all_busy = asyncio.Event()

        async def fail(*args):
            await all_busy.wait()
            raise OSError("no ack")

        async def block(ms):
            nonlocal active
            active += 1
            try:
                if active == engine.MAX_PARALLEL - 1:
                    all_busy.set()
                await asyncio.Future()
            finally:
                active -= 1

        adapter = engine.DryAdapter()
        runner = engine.Engine(cfg, adapter)
        with patch.object(adapter, "plug", side_effect=fail), patch.object(adapter, "delay", side_effect=block) as delay:
            with self.assertRaisesRegex(OSError, "no ack"):
                await asyncio.wait_for(runner.run("start"), 2)
            self.assertEqual(delay.await_count, engine.MAX_PARALLEL - 1)
        self.assertEqual((active, runner.profile, runner.busy), (0, "pc", False))
        self.assertEqual(adapter.events, [])

    async def test_profile_not_changed_on_led_error(self):
        runner = engine.Engine(fixture(), engine.DryAdapter())
        with patch.object(runner.adapter, "led", side_effect=OSError):
            with self.assertRaises(OSError):
                await runner.run("select")
        self.assertEqual(runner.profile, "pc")

    async def test_real_gui_simulates_bound_function_without_mutating_draft(self):
        try:
            import gui
        except ModuleNotFoundError as exc:
            if exc.name not in {"tkinter", "_tkinter"}:
                raise
            self.skipTest("Tkinter nicht installiert")
        draft = gui.Draft(fixture())
        draft.bind("pc", "KEY_POWER", "start")
        before = copy.deepcopy(draft.cfg)
        fid = draft.cfg["bindings"]["pc"]["KEY_POWER"]
        events = await gui.simulate(draft.cfg, fid)
        self.assertEqual([e[0] for e in events], ["plug", "delay", "ir", "led"])
        self.assertEqual(draft.cfg, before)


if __name__ == "__main__":
    unittest.main()
