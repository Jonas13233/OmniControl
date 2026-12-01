"""Offline-GUI-Tests; Speichertests schreiben nur in ein temporäres Verzeichnis."""
import asyncio
import copy
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import gui
except ModuleNotFoundError as exc:
    if exc.name not in {"tkinter", "_tkinter"}:
        raise
    raise unittest.SkipTest("Tkinter nicht installiert.") from exc


def fixture():
    cfg = gui.new_config()
    cfg["plugs"]["p"] = {"host": "192.168.10.10"}
    cfg["devices"]["tv"] = {"color": "#112233", "plug": "p"}
    cfg["functions"] = {"leuchten": {"kind": "led", "color": "#123456"},
                        "warten": {"kind": "delay", "ms": 10},
                        "schalten": {"kind": "plug", "target": "p", "on": True},
                        "abend": {"kind": "sequence", "steps": ["leuchten"]},
                        "gruppe": {"kind": "parallel", "steps": ["abend", "schalten"]}}
    return cfg


class DraftTests(unittest.TestCase):
    def test_no_dangling_refs_or_indirect_cycles(self):
        cfg = fixture()
        draft = gui.Draft(cfg)
        for group, name in [("plugs", "p"), ("functions", "abend"), ("devices", "pc")]:
            with self.assertRaises(ValueError):
                draft.delete(group, name)
        for steps in [["gruppe"], ["unbekannt"]]:
            with self.assertRaises(ValueError):
                draft.steps("abend", steps)
        self.assertEqual(draft.cfg, cfg)
        self.assertFalse(draft.dirty)
        draft.bind("tv", "KEY_HOME", "warten")
        with self.assertRaises(ValueError):
            draft.delete("functions", "warten")
        draft.delete("devices", "tv")
        draft.delete("functions", "warten")
        self.assertNotIn("tv", draft.cfg["bindings"])
        self.assertIn("tv", cfg["devices"])

    def test_real_dry_engine_parallel_and_profile_do_not_modify_draft(self):
        cfg = fixture()
        cfg["functions"]["tvwahl"] = {"kind": "profile", "target": "tv"}
        cfg["functions"]["abend"]["steps"].append("tvwahl")
        before = copy.deepcopy(cfg)
        events = asyncio.run(gui.simulate(cfg, "gruppe"))
        self.assertGreaterEqual(len(events), 2)
        self.assertEqual(cfg, before)


class TkTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = gui.tk.Tk()
        except gui.tk.TclError as exc:
            self.skipTest(f"Kein Tk-Display: {exc}")
        self.addCleanup(self.root.destroy)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.json"
        self.app = gui.App(self.root, fixture(), self.path)
        self.root.geometry("840x540")
        # Tk leitet Callback-Ausnahmen normalerweise nur an stderr.
        self.errors = []
        self.root.report_callback_exception = lambda typ, val, tb: self.errors.append(val)
        self.root.update()

    def tearDown(self):
        if hasattr(self, "errors"):
            self.assertEqual(self.errors, [])

    def drag(self, source, i, target, position):
        self.root.update()
        x, y, _, h = source.bbox(i)
        source.event_generate("<ButtonPress-1>", x=x + 2, y=y + h // 2)
        x = target.winfo_rootx() + position[0] - source.winfo_rootx()
        y = target.winfo_rooty() + position[1] - source.winfo_rooty()
        source.event_generate("<B1-Motion>", x=x, y=y)
        source.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.root.update()

    def palette_index(self, fid):
        return list(self.app.palette.get(0, "end")).index(fid)

    def test_resize_and_theme_preserve_editor(self):
        a = self.app
        before = copy.deepcopy(a.cfg)
        for width, height, compact in [(480, 600, True), (1000, 620, False)]:
            self.root.geometry(f"{width}x{height}")
            self.root.update()
            self.assertEqual(a.compact, compact)
            self.assertGreater(a.keys.winfo_height(), 40)
            self.assertLessEqual(a.keys.winfo_rootx() + a.keys.winfo_width(),
                                 self.root.winfo_rootx() + width)
        a.dark.set(True)
        a.change_theme()
        self.assertEqual(a.preference.read_text(), "dark")
        self.assertEqual(a.palette.cget("background"), "#181c22")
        self.assertEqual(a.swatch.cget("background"), before["devices"]["pc"]["color"])
        self.assertFalse(a.model.dirty)
        self.assertEqual(a.cfg, before)
        self.assertFalse(self.path.exists())

    def test_table_theme_colors(self):
        a = self.app
        for dark, field, fg in [(True, "#181c22", "#edf1f7"), (False, "#ffffff", "#18222c")]:
            a.dark.set(dark)
            a.apply_theme()
            for state, bg, ink in [((), field, fg), (("selected",), "#305b80", "white")]:
                self.assertEqual(a.style.lookup("Treeview", "background", state), bg)
                self.assertEqual(a.style.lookup("Treeview", "foreground", state), ink)

    def test_drop_on_remote_per_device_and_roundtrip(self):
        a = self.app
        a.profile.set("tv")
        a.devices.event_generate("<<ComboboxSelected>>")
        self.root.update()
        x, y, _, h = a.keys.bbox("KEY_HOME")
        self.drag(a.palette, self.palette_index("schalten"), a.keys, (x + 5, y + h // 2))
        self.assertEqual(a.cfg["bindings"]["tv"], {"KEY_HOME": "schalten"})
        self.assertFalse(a.cfg["bindings"]["pc"])
        self.assertTrue(a.model.dirty)
        self.assertFalse(self.path.exists())
        self.assertTrue(a.save())
        self.assertEqual(gui.load_config(self.path), a.cfg)
        self.assertFalse(a.model.dirty)
        with patch.object(gui, "save_config", side_effect=OSError("schreibgeschützt")), \
                patch.object(gui.messagebox, "showerror"):
            a.unbind_selected()
            self.assertFalse(a.save())
            self.assertTrue(a.model.dirty)
            self.assertIn("KEY_HOME", gui.load_config(self.path)["bindings"]["tv"])

    def test_drop_append_insert_move_and_remove(self):
        a = self.app
        a.dest.select(1)
        self.root.update()
        self.drag(a.palette, self.palette_index("schalten"), a.stepbox, (15, 85))
        self.assertEqual(a.step_ids(), ["leuchten", "schalten"])
        x, y, _, h = a.stepbox.bbox(0)
        self.drag(a.palette, self.palette_index("warten"), a.stepbox, (x + 2, y + h // 2))
        self.assertEqual(a.step_ids(), ["warten", "leuchten", "schalten"])
        self.drag(a.stepbox, 2, a.stepbox, (x + 2, y + h // 2))
        self.assertEqual(a.step_ids(), ["schalten", "warten", "leuchten"])
        a.stepbox.selection_clear(0, "end")
        a.stepbox.selection_set(0)
        a.move(1)
        self.assertEqual(a.step_ids(), ["warten", "schalten", "leuchten"])
        a.remove_step()
        self.assertEqual(a.step_ids(), ["warten", "leuchten"])

    def test_custom_key_reassignment_and_cancel_close(self):
        a = self.app
        a.palette.selection_set(self.palette_index("warten"))
        with patch.object(gui.simpledialog, "askstring", return_value="KEY_F13"):
            a.custom_key()
        self.assertEqual(a.keys.selection(), ("KEY_F13",))
        a.palette.selection_clear(0, "end")
        a.palette.selection_set(self.palette_index("abend"))
        a.bind_selected()
        self.assertEqual(a.cfg["bindings"]["pc"], {"KEY_F13": "abend"})
        with patch.object(gui.messagebox, "askyesnocancel", return_value=None):
            a.close()
        self.assertTrue(a.root.winfo_exists())
        self.assertTrue(a.model.dirty)
        self.assertFalse(self.path.exists())

    def test_simulation_button_logs_events(self):
        a = self.app
        a.palette.selection_set(self.palette_index("schalten"))
        adapters = []
        real_adapter = gui.DryAdapter
        def capture():
            adapter = real_adapter()
            adapters.append(adapter)
            return adapter
        with patch.object(gui, "DryAdapter", side_effect=capture):
            a.test_palette()
            end = time.monotonic() + 3
            while a.busy and time.monotonic() < end:
                self.root.update()
                time.sleep(.01)
        self.assertEqual(a.status.get(), "Simulation beendet.")
        self.assertEqual(len(adapters), 1)
        expected = adapters[0].events
        self.assertTrue(expected)
        self.assertEqual(a.output.get("1.0", "end-1c"), "\n".join(map(str, expected)))
        self.assertFalse(a.model.dirty)
        self.assertFalse(self.path.exists())

    def test_bad_file_is_not_replaced_at_startup(self):
        broken = b"{broken"
        self.path.write_bytes(broken)
        with patch.object(gui, "CONFIG", self.path), patch.object(gui.messagebox, "showerror") as error:
            self.assertEqual(gui.main(), 1)
        error.assert_called_once()
        self.assertEqual(self.path.read_bytes(), broken)

    def edit_dialog(self, group, name, ident, fields, kind=None):
        a = self.app
        def fill():
            dialog = next(c for c in self.root.winfo_children() if isinstance(c, gui.EntityDialog))
            dialog.ident.set(ident)
            if kind:
                dialog.kind.set(gui.KINDS[kind])
                dialog.details()
            for key, value in fields.items():
                dialog.fields[key].set(value)
            dialog.ok()
        self.root.after(50, fill)
        timeout = self.root.after(2500, lambda: [
            c.cancel() for c in self.root.winfo_children() if isinstance(c, gui.EntityDialog)])
        try:
            with patch.object(gui.messagebox, "showerror") as error:
                dialog = gui.EntityDialog(a, group, name)
            error.assert_not_called()
            self.assertEqual(dialog.result, ident)
        finally:
            self.root.after_cancel(timeout)

    def test_real_forms_all_action_types(self):
        a = self.app
        self.edit_dialog("plugs", None, "licht", {"host": "192.168.10.20"})
        self.edit_dialog("devices", None, "raum", {"plug": "licht", "color": "#AABBCC"})
        self.edit_dialog("devices", "raum", "raum", {"color": "#445566"})
        self.assertEqual(a.cfg["devices"]["raum"], {"plug": "licht", "color": "#445566"})
        self.edit_dialog("codes", None, "ir1", {"frequency_hz": "38000", "timings_us": "250, 400"})
        actions = [
            ("ir", {"code": "ir1"}, {"code": "ir1"}),
            ("delay", {"ms": "8"}, {"ms": 8}),
            ("plug", {"target": "licht", "on": "Aus"}, {"target": "licht", "on": False}),
            ("profile", {"target": "raum"}, {"target": "raum"}),
            ("led", {"color": "#AABBCC"}, {"color": "#aabbcc"}),
            ("sequence", {}, {"steps": []}), ("parallel", {}, {"steps": []}),
        ]
        for kind, fields, expected in actions:
            self.edit_dialog("functions", None, kind, fields, kind)
            self.assertEqual(a.cfg["functions"][kind], {"kind": kind, **expected})
        a.group.set(gui.LABEL["functions"])
        a.refresh_catalog("ir")
        with patch.object(gui.messagebox, "askyesno", return_value=True):
            a.delete()
        self.assertNotIn("ir", a.cfg["functions"])
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
