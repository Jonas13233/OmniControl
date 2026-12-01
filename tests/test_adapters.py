"""Offline only: no HTTP server, USB port, HID, credentials or hardware."""
import asyncio
import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import adapters
import host
from engine import Engine, load_config, save_config

IP = "192.168.10.11"
CODE = {"frequency_hz": 38000, "timings_us": [100, 50, 100]}


def reply(req, **fields):
    return (json.dumps({"id": req["id"], "status": "ok", **fields}) + "\n").encode()


def ok(req):
    return reply(req, version=1) if req["action"] == "hello" else reply(req)


class Wire:
    def __init__(self, respond=ok):
        self.respond = respond
        self.sent = []
        self.incoming = bytearray()
        self.closed = False

    def write(self, data):
        assert not self.closed and data.endswith(b"\n") and data.count(b"\n") == 1
        req = json.loads(data)
        self.sent.append(req)
        self.incoming.extend(self.respond(req))
        return len(data)

    @property
    def in_waiting(self):
        return min(7, len(self.incoming))  # deliberately fragment all frames

    def read(self, size):
        result = bytes(self.incoming[:size])
        del self.incoming[:size]
        return result

    def close(self):
        self.closed = True

    @property
    def actions(self):
        return [r["action"] for r in self.sent]


def station(wire):
    return adapters.RealAdapter("fake-port", open_port=lambda p: wire, boot_wait=0)


def fixture():
    return {"codes": {"raw": CODE}, "devices": {"pc": {"color": "#223344"}},
            "initial": "pc", "plugs": {"p": {"host": IP}},
            "functions": {"go": {"kind": "sequence", "steps": ["on", "send"]},
                          "on": {"kind": "plug", "target": "p", "on": True},
                          "send": {"kind": "ir", "code": "raw"}},
            "bindings": {"pc": {"KEY_POWER": "go"}}}


class Transports(unittest.IsolatedAsyncioTestCase):
    async def test_real_engine_advances_only_after_matching_readback(self):
        order = []

        async def rpc(hostname, method, params):
            order.append(method)
            return {"was_on": False} if method == "Switch.Set" else {"id": 0, "output": True}

        def responder(req):
            order.append(req["action"])
            return ok(req)

        wire = Wire(responder)
        serial = Mock(Serial=Mock(return_value=wire))
        with patch.dict(sys.modules, serial=serial):
            real = adapters.RealAdapter("fake", rpc=rpc, boot_wait=0)
            await Engine(fixture(), real).run("go")
            await real.close()
        self.assertEqual(order, ["Switch.Set", "Switch.GetStatus", "hello", "send_raw"])
        serial.Serial.assert_called_once_with("fake", baudrate=115200, bytesize=8, parity="N",
                                              stopbits=1, timeout=0.05, write_timeout=0.5)

    async def test_plug_waits_for_status_and_confirms_off(self):
        pending = asyncio.Event()
        calls = []

        async def rpc(h, method, params):
            calls.append((h, method, params))
            if method == "Switch.Set":
                return {"was_on": True}
            await pending.wait()
            return {"output": False, "id": 0}

        real = adapters.RealAdapter(rpc=rpc)
        job = asyncio.create_task(real.plug(IP, False))
        await asyncio.sleep(0)
        self.assertFalse(job.done())
        self.assertEqual(calls, [(IP, "Switch.Set", {"id": 0, "on": False}),
                                 (IP, "Switch.GetStatus", {"id": 0})])
        pending.set()
        self.assertIs(await job, True)

    async def test_rpc_failures_never_advance_or_replay(self):
        for responses in ([TimeoutError()], [{}], [{"was_on": False}, TimeoutError()],
                          [{"was_on": True}, {"id": 0, "output": False}],
                          [{"was_on": True}, {"id": 0, "output": 1}],
                          [{"was_on": True}, {"id": True, "output": True}]):
            with self.subTest(responses=responses):
                rpc, opener = AsyncMock(side_effect=responses), Mock()
                real = adapters.RealAdapter("fake", rpc=rpc, open_port=opener)
                with self.assertRaises((adapters.AdapterError, TimeoutError)):
                    await Engine(fixture(), real).run("go")
                with self.assertRaises(adapters.AdapterError):
                    await real.plug(IP, True)
                self.assertEqual(rpc.await_count, len(responses))
                opener.assert_not_called()

    async def test_disallow_urls_non_lan_and_non_boolean(self):
        rpc = AsyncMock()
        real = adapters.RealAdapter(rpc=rpc)
        for target in ("https://example.test", "1.1.1.1", "localhost", "127.0.0.1"):
            with self.assertRaises(ValueError):
                await real.plug(target, True)
        with self.assertRaises(ValueError):
            await real.plug(IP, 1)
        rpc.assert_not_awaited()

    async def test_direct_post_contract_no_redirects(self):
        async def chunks(size):
            yield b'{"id":0,'
            yield b'"output":false}'
        response = SimpleNamespace(status=200, content=SimpleNamespace(iter_chunked=chunks))

        @contextlib.asynccontextmanager
        async def ctx(value):
            yield value
        timeout = Mock()
        post = Mock(return_value=ctx(response))
        session = Mock(return_value=ctx(SimpleNamespace(post=post)))
        fake = SimpleNamespace(ClientSession=session, ClientTimeout=timeout)
        with patch.dict(sys.modules, aiohttp=fake):
            state = await adapters._rpc(IP, "Switch.GetStatus", {"id": 0})
        self.assertIs(state["output"], False)
        timeout.assert_called_once_with(total=3)
        session.assert_called_once_with(timeout=timeout.return_value, trust_env=False,
                                        auto_decompress=False)
        post.assert_called_once_with(f"http://{IP}/rpc/Switch.GetStatus",
                                     json={"id": 0}, allow_redirects=False)

    async def test_one_handshake_and_serialized_commands(self):
        wire = Wire(lambda req: (b"rst:boot\r\n" if req["action"] == "hello" else b"") + ok(req))
        real = station(wire)
        await asyncio.gather(real.ir(CODE), real.led("#abcdef"))
        await real.close()
        self.assertEqual(wire.actions, ["hello", "send_raw", "led"])
        self.assertEqual(len({r["id"] for r in wire.sent}), 3)
        self.assertTrue(all(r["version"] == 1 for r in wire.sent))
        self.assertEqual({k: wire.sent[1][k] for k in CODE}, CODE)
        self.assertTrue(wire.closed)

    async def test_hello_strictly_correlated_and_versioned(self):
        for respond in (lambda r: reply(r, version=True), lambda r: reply(r, version=2),
                        lambda r: reply(r, id=None, version=1)):
            wire = Wire(respond)
            real = station(wire)
            with self.assertRaises(adapters.AdapterError):
                await real.led("#000000")
            self.assertEqual(wire.actions, ["hello"])
            await real.close()

    async def test_bad_ack_or_framing_blocks_next_operation(self):
        for bad in (lambda r: reply(r, id=(r["id"]+1) % (2**32)),
                    lambda r: reply(r, status="error", code="tx_uncertain"),
                    lambda r: b"x" * 4097, lambda r: b'{"id":1,"id":2}\n'):
            wire = Wire(lambda r: ok(r) if r["action"] == "hello" else bad(r))
            real = station(wire)
            with self.assertRaises((ValueError, adapters.AdapterError)):
                await real.ir(CODE)
            with self.assertRaises(adapters.AdapterError):
                await real.ir(CODE)
            self.assertEqual(wire.actions, ["hello", "send_raw"])
            await real.close()

    async def test_partial_read_has_total_deadline_and_no_retry(self):
        wire = Wire(lambda r: b"{" if r["action"] == "send_raw" else ok(r))
        real = station(wire)
        await real.led("#000000")
        with patch.object(adapters, "time", SimpleNamespace(monotonic=Mock(side_effect=[0, 0, 1, 3]))):
            with self.assertRaises(TimeoutError):
                await real.ir(CODE)
        with self.assertRaises(adapters.AdapterError):
            await real.led("#222222")
        self.assertEqual(wire.actions, ["hello", "led", "send_raw"])
        await real.close()

    async def test_cancel_inflight_does_not_release_stream_to_queued_or_close(self):
        entered, finish = threading.Event(), threading.Event()

        def responder(r):
            if r["action"] == "send_raw":
                entered.set()
                assert finish.wait(2)
            return ok(r)
        wire = Wire(responder)
        real = station(wire)
        task = asyncio.create_task(real.ir(CODE))
        try:
            self.assertTrue(await asyncio.to_thread(entered.wait, 2))
            task.cancel()
            queued = asyncio.create_task(real.led("#010101"))
            close = asyncio.create_task(real.close())
            await asyncio.sleep(0)
            task.cancel()  # repeated cancellation must not orphan the worker
            await asyncio.sleep(0)
            self.assertFalse(task.done() or close.done() or wire.closed)
        finally:
            finish.set()
        with self.assertRaises(asyncio.CancelledError):
            await task
        with self.assertRaises(adapters.AdapterError):
            await queued
        await close
        self.assertEqual(wire.actions, ["hello", "send_raw"])

    async def test_learning_only_polls_no_capture_and_stops_before_return(self):
        responses = iter([{"status": "error", "code": "no_capture"},
                          {**CODE, "frequency_assumed": True}])
        wire = Wire(lambda r: reply(r, **next(responses)) if r["action"] == "capture" else ok(r))
        real = station(wire)
        self.assertEqual(await real.learn(), CODE)
        self.assertEqual(wire.actions, ["hello", "learn_start", "capture", "capture", "learn_stop"])
        await real.close()

    async def test_learning_stops_on_uncorrelated_capture_no_extra_write(self):
        wire = Wire(lambda r: reply(r, id=None) if r["action"] == "capture" else ok(r))
        real = station(wire)
        with self.assertRaises(adapters.AdapterError):
            await real.learn()
        self.assertEqual(wire.actions, ["hello", "learn_start", "capture"])
        await real.close()

    async def test_bad_raw_never_opens_port(self):
        opener = Mock()
        real = adapters.RealAdapter("fake", open_port=opener)
        for bad in (None, {}, {**CODE, "frequency_hz": 10}, {**CODE, "timings_us": [True]},
                    {**CODE, "timings_us": [30000]*9}, {**CODE, "timings_us": [1]*257}):
            with self.assertRaises(ValueError):
                await real.ir(bad)
        opener.assert_not_called()

    async def test_short_write_latches_even_if_peer_replies_ok(self):
        wire = Wire()
        write = wire.write
        wire.write = lambda data: write(data) - int(b"send_raw" in data)
        real = station(wire)
        with self.assertRaises(adapters.AdapterError):
            await real.ir(CODE)
        with self.assertRaises(adapters.AdapterError):
            await real.led("#000000")
        self.assertEqual(wire.actions, ["hello", "send_raw"])
        await real.close()


class Host(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "config.json"
        save_config(self.path, fixture())

    def args(self, *args):
        return host.parse_args(["--config", str(self.path), *args])

    async def test_default_dry_and_daemon_learn_require_live(self):
        with patch.object(host, "RealAdapter", side_effect=AssertionError), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            await host.execute(self.args("test", "go", "--serial", "fake"))
        self.assertEqual(json.loads(out.getvalue()), [["plug", IP, True], ["ir", CODE]])
        for args in (["learn", "p", "--serial", "fake"], ["daemon", "/dev/input/example"],
                     ["learn", "p", "--serial", "fake", "--li"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.args(*args)

    async def test_no_plug_before_missing_code_or_port(self):
        with patch.object(host, "RealAdapter", return_value=AsyncMock()) as new:
            with self.assertRaises(ValueError):
                await host.execute(self.args("test", "go", "--live"))
            new.return_value.plug.assert_not_awaited()
            cfg = fixture()
            cfg["codes"] = {}
            self.path.write_text(json.dumps(cfg), encoding="utf-8")
            with self.assertRaises(ValueError):
                await host.execute(self.args("test", "go", "--live", "--serial", "fake"))
            new.return_value.plug.assert_not_awaited()

    async def test_live_daemon_passes_paths_and_engine(self):
        real = AsyncMock()
        paths = ["/dev/input/fake-a", "/dev/input/fake-b"]
        with patch.object(host, "RealAdapter", return_value=real), patch("inputs.listen") as listen:
            await host.execute(self.args("daemon", "--live", "--serial", "fake", *paths))
        engine, got = listen.await_args.args
        self.assertIs(engine.adapter, real)
        self.assertEqual(got, paths)
        real.close.assert_awaited_once()

    async def test_learn_saves_only_valid_new_frame(self):
        real = AsyncMock()
        real.learn.return_value = CODE
        with patch.object(host, "RealAdapter", return_value=real), contextlib.redirect_stdout(io.StringIO()):
            args = self.args("learn", "new", "--serial", "fake", "--live")
            await host.execute(args)
            self.assertEqual(load_config(self.path)["codes"]["new"], CODE)
            before = self.path.read_bytes()
            with self.assertRaises(ValueError):
                await host.execute(args)
            real.learn.assert_awaited_once()
            args.replace = True
            real.learn.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                await host.execute(args)
            self.assertEqual(before, self.path.read_bytes())


if __name__ == "__main__":
    unittest.main()
