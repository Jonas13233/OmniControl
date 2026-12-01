"""OmniControl: lokaler Tk-Editor. Die Simulation verwendet nur den DryAdapter."""
import asyncio
import copy
import ipaddress
import queue
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, messagebox, simpledialog, ttk

from engine import DryAdapter, Engine, load_config, save_config


CONFIG = Path(__file__).resolve().with_name("config.json")
REMOTE = (
    "KEY_POWER", "KEY_HOME", "KEY_BACK", "KEY_LEFT", "KEY_UP", "KEY_RIGHT",
    "KEY_ENTER", "KEY_DOWN", "KEY_MENU", "KEY_VOLUMEDOWN", "KEY_MUTE",
    "KEY_VOLUMEUP", "KEY_PREVIOUSSONG", "KEY_PLAYPAUSE", "KEY_NEXTSONG",
)
LABEL = dict(devices="Geräte", plugs="Steckdosen", functions="Funktionen", codes="IR-Codes")
KINDS = dict(plug="Steckdose schalten", delay="Warten", ir="Infrarot senden",
             led="LED-Farbe", profile="Gerät wählen", sequence="Makro: nacheinander",
             parallel="Makro: gleichzeitig")
MACROS = {"sequence", "parallel"}


def new_config():
    return {"devices": {"pc": {"color": "#3778bd", "plug": ""}}, "plugs": {},
            "functions": {}, "codes": {}, "bindings": {"pc": {}}, "initial": "pc"}


def color(value):
    if not re.fullmatch(r"#[\da-fA-F]{6}", value, re.ASCII):
        raise ValueError("Farbe bitte als #rrggbb eingeben.")
    return value.lower()


def number(value, lower, label):
    try:
        result = int(value)
    except ValueError:
        raise ValueError(f"{label}: Ganze Zahl ab {lower} erwartet.") from None
    if result < lower:
        raise ValueError(f"{label}: Ganze Zahl ab {lower} erwartet.")
    return result


class Draft:
    """Der Entwurf besitzt die Daten; ungültige Bearbeitungen bleiben ohne Wirkung."""

    def __init__(self, cfg):
        self.cfg = copy.deepcopy(cfg)
        self.dirty = False

    def put(self, group, name, data, *, new):
        name = name.strip()
        if not name or any(ord(c) < 32 for c in name):
            raise ValueError("Eine nichtleere ID ohne Steuerzeichen eingeben.")
        exists = name in self.cfg[group]
        if new and exists:
            raise ValueError("Diese ID gibt es bereits.")
        if not new and not exists:
            raise ValueError("Unbekannte ID.")
        if group == "functions":
            # Nur der geänderte Knoten kann einen neuen Zyklus schließen.
            pending, seen = list(data.get("steps", [])), set()
            while pending:
                child = pending.pop()
                if child == name:
                    raise ValueError("Ein Makro darf sich auch indirekt nicht selbst aufrufen.")
                if child not in self.cfg["functions"]:
                    raise ValueError(f"Unbekannte Funktion: {child}")
                if child not in seen:
                    seen.add(child)
                    pending.extend(self.cfg["functions"][child].get("steps", []))
        if self.cfg[group].get(name) != data:
            self.cfg[group][name] = data
            self.dirty = True

    def delete(self, group, name):
        c = self.cfg
        if group == "devices" and name == c["initial"]:
            raise ValueError("Das Startgerät darf nicht gelöscht werden.")
        refs = []
        if group == "plugs":
            refs += [k for k, v in c["devices"].items() if v.get("plug") == name]
        if group == "functions":
            refs += [f"{d}/{k}" for d, m in c["bindings"].items()
                     for k, f in m.items() if f == name]
        for f, v in c["functions"].items():
            target = {"plug": ("plugs", "target"), "profile": ("devices", "target"),
                      "ir": ("codes", "code")}.get(v["kind"])
            if target and target[0] == group and v[target[1]] == name:
                refs.append(f)
            if group == "functions" and name in v.get("steps", []):
                refs.append(f)
        if refs:
            raise ValueError("Zuerst die Verweise lösen: " + ", ".join(refs))
        del c[group][name]
        if group == "devices":
            c["bindings"].pop(name, None)
        self.dirty = True

    def bind(self, device, key, fid):
        if not re.fullmatch(r"KEY_[A-Z0-9_]+", key):
            raise ValueError("Linux-Tastennamen wie KEY_HOME eingeben.")
        if device not in self.cfg["devices"] or fid not in self.cfg["functions"]:
            raise ValueError("Gerät und Funktion wählen.")
        bindings = self.cfg["bindings"].setdefault(device, {})
        if bindings.get(key) != fid:
            bindings[key] = fid
            self.dirty = True

    def unbind(self, device, key):
        if key in self.cfg["bindings"].get(device, {}):
            del self.cfg["bindings"][device][key]
            self.dirty = True

    def steps(self, macro, items):
        obj = self.cfg["functions"].get(macro, {})
        if obj.get("kind") not in MACROS:
            raise ValueError("Zuerst ein Makro wählen oder anlegen.")
        self.put("functions", macro, {**obj, "steps": items}, new=False)


async def simulate(cfg, fid):
    adapter = DryAdapter()
    engine = Engine(copy.deepcopy(cfg), adapter)
    await engine.run(fid)
    return list(adapter.events)


class EntityDialog(simpledialog.Dialog):
    def __init__(self, app, group, name=None):
        self.app, self.group, self.name = app, group, name
        self.obj = app.model.cfg[group].get(name, {})
        self.fields = {}
        super().__init__(app.root, LABEL[group] + (" – Neu" if name is None else " – Bearbeiten"))

    def body(self, parent):
        parent.columnconfigure(1, weight=1)
        self.ident = tk.StringVar(value=self.name or "")
        ttk.Label(parent, text="ID").grid(row=0, column=0, sticky="w")
        entry = ttk.Entry(parent, textvariable=self.ident, width=30,
                          state="normal" if self.name is None else "readonly")
        entry.grid(row=0, column=1, sticky="ew")
        if self.group == "functions":
            ttk.Label(parent, text="Aktion").grid(row=1, column=0, sticky="w")
            self.kind = tk.StringVar(value=KINDS[self.obj.get("kind", "delay")])
            combo = ttk.Combobox(parent, textvariable=self.kind, state="readonly",
                                 values=list(KINDS.values()))
            combo.grid(row=1, column=1, sticky="ew")
            combo.bind("<<ComboboxSelected>>", lambda _: self.details())
        self.panel = ttk.Frame(parent)
        self.panel.grid(row=2, column=0, columnspan=2, sticky="ew", pady=6)
        self.panel.columnconfigure(1, weight=1)
        self.details()
        return entry

    def buttonbox(self):
        box = ttk.Frame(self)
        ttk.Button(box, text="Übernehmen", command=self.ok).pack(side="left", padx=4)
        ttk.Button(box, text="Abbrechen", command=self.cancel).pack(side="left")
        box.pack(pady=5)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def field(self, key, title, initial="", options=None):
        row = len(self.fields)
        var = tk.StringVar(value=initial)
        self.fields[key] = var
        ttk.Label(self.panel, text=title).grid(row=row, column=0, sticky="w", padx=(0, 8))
        if options is None:
            widget = ttk.Entry(self.panel, textvariable=var)
        else:
            opts = tuple(options)
            var.set(initial if initial in opts else (opts[0] if opts else ""))
            widget = ttk.Combobox(self.panel, textvariable=var, values=opts, state="readonly")
        widget.grid(row=row, column=1, sticky="ew", pady=2)
        if key == "color":
            def choose():
                start = var.get() if re.fullmatch(r"#[0-9a-fA-F]{6}", var.get()) else None
                chosen = colorchooser.askcolor(start, parent=self, title="Farbe wählen")[1]
                if chosen:
                    var.set(chosen)
            ttk.Button(self.panel, text="Palette …", command=choose).grid(row=row, column=2)

    def action_kind(self):
        return next(k for k, title in KINDS.items() if title == self.kind.get())

    def details(self):
        for child in self.panel.winfo_children():
            child.destroy()
        self.fields.clear()
        cfg, obj = self.app.model.cfg, self.obj
        k = self.action_kind() if self.group == "functions" else self.group
        if k != obj.get("kind", k):
            obj = {}
        if k in {"devices", "led"}:
            self.field("color", "Farbe", obj.get("color", "#3778bd"))
        if k == "devices":
            self.field("plug", "Steckdose (optional)", obj.get("plug", ""), ["", *cfg["plugs"]])
        elif k == "plugs":
            self.field("host", "IPv4-Adresse", obj.get("host", ""))
        elif k == "codes":
            self.field("frequency_hz", "Trägerfrequenz (Hz)", obj.get("frequency_hz", 38000))
            self.field("timings_us", "Impuls/Pause (µs, mit Leerzeichen)",
                       " ".join(map(str, obj.get("timings_us", []))))
        elif k in {"plug", "profile", "ir"}:
            key, label, table = {"plug": ("target", "Steckdose", "plugs"),
                                 "profile": ("target", "Gerät", "devices"),
                                 "ir": ("code", "IR-Code", "codes")}[k]
            self.field(key, label, obj.get(key, ""), cfg[table])
            if k == "plug":
                self.field("on", "Schaltzustand", "Ein" if obj.get("on", True) else "Aus",
                           ["Ein", "Aus"])
        elif k == "delay":
            self.field("ms", "Wartezeit (ms)", obj.get("ms", 100))
        elif k in MACROS:
            ttk.Label(self.panel, text="Schritte im Reiter „Makro“ zusammenstellen.").grid()

    def validate(self):
        data = {k: v.get().strip() for k, v in self.fields.items()}
        try:
            if "color" in data:
                data["color"] = color(data["color"])
            if "host" in data:
                try:
                    data["host"] = str(ipaddress.IPv4Address(data["host"]))
                except ipaddress.AddressValueError:
                    raise ValueError("Gültige IPv4-Adresse der Steckdose eingeben.") from None
            if "frequency_hz" in data:
                data["frequency_hz"] = number(data["frequency_hz"], 1, "Trägerfrequenz")
                data["timings_us"] = [number(v, 1, "Impuls/Pause") for v in
                                      data["timings_us"].replace(",", " ").split()]
                if not data["timings_us"]:
                    raise ValueError("Mindestens eine Zeit angeben.")
            if self.group == "functions":
                data["kind"] = k = self.action_kind()
                if k in {"plug", "profile", "ir"} and not data.get("target", data.get("code")):
                    raise ValueError("Zuerst ein passendes Ziel im Katalog anlegen.")
                if k == "plug":
                    data["on"] = data["on"] == "Ein"
                if k == "delay":
                    data["ms"] = number(data["ms"], 0, "Wartezeit")
                if k in MACROS:
                    data["steps"] = list(self.obj.get("steps", []))
            self.app.model.put(self.group, self.ident.get(), data, new=self.name is None)
        except ValueError as exc:
            messagebox.showerror("Eingabe prüfen", str(exc), parent=self)
            return False
        self.result = self.ident.get().strip()
        return True


def keep_choice(combo, var, options):
    options = list(options)
    combo.configure(values=options)
    if var.get() not in options:
        var.set(options[0] if options else "")


def list_panel(parent):
    frame = ttk.Frame(parent)
    box = tk.Listbox(frame, exportselection=False, activestyle="dotbox", width=18, height=8)
    bar = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
    box.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    box.pack(fill="both", expand=True)
    frame.pack(fill="both", expand=True)
    return box


def bar(parent, *actions):
    row = ttk.Frame(parent)
    buttons = [ttk.Button(row, text=label, command=func, width=-1) for label, func in actions]
    def wrap(width):
        used = line = col = 0
        for button in buttons:
            size = button.winfo_reqwidth() + 4
            if used and used + size > width:
                used, line, col = 0, line + 1, 0
            button.grid(row=line, column=col, sticky="w", padx=(0, 2))
            used += size
            col += 1
    wrap(10000)
    row.bind("<Configure>", lambda e: wrap(e.width))
    row.pack(fill="x", pady=4)
    return row


def hit(box, y):
    if not box.size():
        return None
    i = box.nearest(y)
    bounds = box.bbox(i)
    if not bounds or y < 0:
        return None
    if i == box.size() - 1 and y >= bounds[1] + bounds[3]:
        return None
    return i


class App:
    def __init__(self, root, cfg, path=CONFIG):
        self.root, self.path, self.model = root, path, Draft(cfg)
        self.drag = None
        self.busy = False
        self.status = tk.StringVar(value="Bereit. Keine Geräteverbindung.")
        self.profile = tk.StringVar(value=cfg["initial"])
        self.macro = tk.StringVar()
        self.group = tk.StringVar(value=LABEL["devices"])
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self.preference = Path(path).with_name(".omnicontrol-theme")
        try:
            dark = self.preference.read_text(encoding="ascii").strip() == "dark"
        except (OSError, UnicodeError):
            dark = False
        self.dark = tk.BooleanVar(value=dark)
        outer = ttk.Frame(root, padding=8)
        outer.pack(fill="both", expand=True)
        header = ttk.Frame(outer)
        header.pack(fill="x", pady=(0, 5))
        ttk.Label(header, text="OmniControl", font=("TkDefaultFont", 14, "bold")).pack(side="left")
        ttk.Button(header, text="Speichern", command=self.save).pack(side="right")
        ttk.Checkbutton(header, text="Dark Mode", variable=self.dark,
                        command=self.change_theme).pack(side="right", padx=6)
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both", expand=True)
        edit = ttk.Frame(self.tabs, padding=6)
        cat = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(edit, text="Belegungen & Makros")
        self.tabs.add(cat, text="Verwaltung")

        palette = ttk.Labelframe(edit, text="Funktionsliste", padding=4)
        edit.columnconfigure(0, weight=0)
        edit.columnconfigure(1, weight=1)
        edit.rowconfigure(0, weight=1)
        palette.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.palette = list_panel(palette)
        self.palette.configure(width=23)
        bar(palette, ("Simulieren", self.test_palette))
        self.dest = ttk.Notebook(edit)
        self.dest.grid(row=0, column=1, sticky="nsew")
        remote = ttk.Frame(self.dest, padding=5)
        macros = ttk.Frame(self.dest, padding=5)
        self.dest.add(remote, text="Fernbedienung")
        self.dest.add(macros, text="Makro")

        choice = ttk.Frame(remote)
        choice.pack(fill="x")
        self.swatch = tk.Label(choice, text="   ", relief="solid", borderwidth=1)
        self.swatch.pack(side="left")
        ttk.Label(choice, text=" Gerät ").pack(side="left")
        self.devices = ttk.Combobox(choice, textvariable=self.profile, state="readonly")
        self.devices.pack(side="left")
        self.devices.bind("<<ComboboxSelected>>", lambda _: self.refresh_remote())
        ttk.Label(remote, text="Funktion auf eine Taste ziehen.").pack(anchor="w", pady=3)
        table = ttk.Frame(remote)
        table.pack(fill="both", expand=True)
        self.keys = ttk.Treeview(table, columns=("key", "fid"), show="headings", selectmode="browse")
        for col, title in [("key", "Linux-Taste"), ("fid", "Belegte Funktion")]:
            self.keys.heading(col, text=title)
            self.keys.column(col, width=145, minwidth=80)
        scrollbar = ttk.Scrollbar(table, command=self.keys.yview)
        self.keys.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.keys.pack(fill="both", expand=True)
        bar(remote, ("Belegen", self.bind_selected), ("Lösen", self.unbind_selected),
            ("Weitere Taste …", self.custom_key), ("Taste testen", self.test_key))

        pick = ttk.Frame(macros)
        pick.pack(fill="x")
        ttk.Label(pick, text="Makro ").pack(side="left")
        self.macros = ttk.Combobox(pick, textvariable=self.macro, state="readonly")
        self.macros.pack(side="left")
        self.macros.bind("<<ComboboxSelected>>", lambda _: self.refresh_steps())
        self.mode = ttk.Label(pick)
        self.mode.pack(side="left", padx=4)
        ttk.Label(macros, text="Schritte durch Ziehen einfügen oder verschieben.").pack(anchor="w", pady=3)
        self.stepbox = list_panel(macros)
        bar(macros, ("Anhängen", self.append_selected), ("Hoch", lambda: self.move(-1)),
            ("Runter", lambda: self.move(1)), ("Entfernen", self.remove_step),
            ("Makro testen", lambda: self.start_test(self.macro.get())))
        for source in (self.palette, self.stepbox):
            source.bind("<ButtonPress-1>", self.press)
            source.bind("<ButtonRelease-1>", self.release)

        self.catalog_combo = ttk.Combobox(cat, textvariable=self.group, state="readonly",
                                          values=list(LABEL.values()))
        self.catalog_combo.pack(anchor="w")
        self.catalog_combo.bind("<<ComboboxSelected>>", lambda _: self.refresh_catalog())
        self.catalog = list_panel(cat)
        self.catalog.bind("<Double-Button-1>", lambda _: self.entity(False))
        bar(cat, ("Neu …", lambda: self.entity(True)),
            ("Bearbeiten …", lambda: self.entity(False)), ("Löschen …", self.delete))

        out = ttk.Labelframe(outer, text="Simulationsprotokoll · keine Hardware")
        out.pack(fill="x", pady=(6, 2))
        self.output = tk.Text(out, height=4, width=1, state="disabled", wrap="word")
        scroll = ttk.Scrollbar(out, command=self.output.yview)
        self.output.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.output.pack(fill="x", expand=True)
        ttk.Label(outer, textvariable=self.status).pack(anchor="w")
        root.bind("<Control-s>", lambda _: self.save())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.compact = None
        def reflow(event):
            compact = event.width < edit.winfo_fpixels("5.3i")
            if compact == self.compact:
                return
            self.compact = compact
            palette.grid_configure(columnspan=2 if compact else 1, padx=(0, 0 if compact else 6))
            self.dest.grid_configure(row=int(compact), column=0 if compact else 1,
                                     columnspan=2 if compact else 1)
            edit.rowconfigure(0, weight=0 if compact else 1)
            edit.rowconfigure(1, weight=int(compact))
            self.palette.configure(height=2 if compact else 8)
        edit.bind("<Configure>", reflow)
        def resize_log(event):
            if event.widget is root:
                lines = 1 if event.height < root.winfo_fpixels("4.6i") else 4
                if int(self.output.cget("height")) != lines:
                    self.output.configure(height=lines)
        root.bind("<Configure>", resize_log, add="+")
        self.apply_theme()
        self.refresh()

    def change_theme(self):
        self.apply_theme()
        try:
            self.preference.write_text("dark" if self.dark.get() else "light", encoding="ascii")
        except OSError:
            self.status.set("Design für diese Sitzung geändert; Einstellung nicht speicherbar.")

    def apply_theme(self):
        bg, field, fg, active, border = (
            ("#242931", "#181c22", "#edf1f7", "#394452", "#596675") if self.dark.get()
            else ("#eef1f4", "#ffffff", "#18222c", "#d7e2eb", "#8896a3"))
        select = "#305b80"
        self.style.configure(".", background=bg, foreground=fg, fieldbackground=field,
                             bordercolor=border, lightcolor=bg, darkcolor=border,
                             troughcolor=field, arrowcolor=fg, selectbackground=select,
                             selectforeground="white", insertcolor=fg)
        for kind in ("TButton", "TCheckbutton", "Treeview.Heading", "TNotebook.Tab"):
            self.style.map(kind, background=[("active", active), ("selected", active)],
                           foreground=[("disabled", border), ("!disabled", fg)])
        self.style.map("TCombobox", fieldbackground=[("readonly", field)],
                       foreground=[("readonly", fg)])
        # clam sets its own Treeview row background, overriding the base style.
        self.style.configure("Treeview", background=field, fieldbackground=field, foreground=fg)
        self.style.map("Treeview", background=[("selected", select)],
                       foreground=[("selected", "white")])
        self.root.configure(background=bg)
        for name, value in (("*Background", bg), ("*Foreground", fg),
                            ("*Listbox.background", field), ("*Listbox.selectBackground", select),
                            ("*Listbox.selectForeground", "white")):
            self.root.option_add(name, value)
        for widget in (self.palette, self.catalog, self.stepbox, self.output):
            widget.configure(background=field, foreground=fg, selectbackground=select,
                             selectforeground="white", highlightbackground=border)

    @property
    def cfg(self):
        return self.model.cfg

    def refresh(self):
        prev = self.selected_function()
        self.palette.delete(0, "end")
        ids = sorted(self.cfg["functions"])
        for fid in ids:
            self.palette.insert("end", fid)
        if prev in ids:
            self.palette.selection_set(ids.index(prev))
        keep_choice(self.devices, self.profile, sorted(self.cfg["devices"]))
        keep_choice(self.macros, self.macro,
                    [f for f in ids if self.cfg["functions"][f]["kind"] in MACROS])
        self.refresh_remote()
        self.refresh_steps()
        self.refresh_catalog()
        self.title()

    def title(self):
        self.root.title(("• " if self.model.dirty else "") + "OmniControl – Verwaltung")

    def refresh_remote(self, selected=None):
        selected = selected or self.selected_key()
        mapping = self.cfg["bindings"].get(self.profile.get(), {})
        self.swatch.configure(background=self.cfg["devices"][self.profile.get()]["color"])
        self.keys.delete(*self.keys.get_children())
        for key in (*REMOTE, *sorted(set(mapping) - set(REMOTE))):
            self.keys.insert("", "end", iid=key, values=(key, mapping.get(key, "—")))
        if selected and self.keys.exists(selected):
            self.keys.selection_set(selected)
            self.keys.see(selected)
        self.title()

    def step_ids(self):
        return self.cfg["functions"].get(self.macro.get(), {}).get("steps", [])

    def refresh_steps(self, index=None):
        self.stepbox.delete(0, "end")
        for i, fid in enumerate(self.step_ids(), 1):
            self.stepbox.insert("end", f"{i}.  {fid}")
        if index is not None and 0 <= index < self.stepbox.size():
            self.stepbox.selection_set(index)
            self.stepbox.see(index)
        obj = self.cfg["functions"].get(self.macro.get())
        self.mode.configure(text=KINDS[obj["kind"]] if obj else "Unter Verwaltung anlegen")
        self.title()

    def group_id(self):
        return next(k for k, v in LABEL.items() if v == self.group.get())

    def refresh_catalog(self, selected=None):
        self.catalog.delete(0, "end")
        group = self.group_id()
        self.catalog_ids = sorted(self.cfg[group])
        for i, name in enumerate(self.catalog_ids):
            obj = self.cfg[group][name]
            if group == "devices":
                desc = f"Farbe {obj['color']} · Steckdose: {obj.get('plug') or 'keine'}"
            elif group == "codes":
                desc = f"{obj['frequency_hz']} Hz · {len(obj['timings_us'])} Zeitwerte"
            elif group == "plugs":
                desc = obj["host"]
            else:
                desc = KINDS[obj["kind"]]
            self.catalog.insert("end", f"{name}   ·   {desc}")
            if name == selected:
                self.catalog.selection_set(i)
                self.catalog.see(i)

    def error(self, msg):
        messagebox.showwarning("Auswahl prüfen", str(msg), parent=self.root)

    def entity(self, new):
        sel = self.catalog.curselection()
        if not new and not sel:
            return self.error("Zuerst einen Eintrag wählen.")
        dialog = EntityDialog(self, self.group_id(), None if new else self.catalog_ids[sel[0]])
        if dialog.result:
            self.refresh()
            self.refresh_catalog(dialog.result)
            if self.group_id() == "functions" and self.cfg["functions"][dialog.result]["kind"] in MACROS:
                self.macro.set(dialog.result)
                self.refresh_steps()

    def delete(self):
        sel = self.catalog.curselection()
        if not sel:
            return self.error("Zuerst einen Eintrag wählen.")
        name, group = self.catalog_ids[sel[0]], self.group_id()
        extra = " Die Belegungen dieses Geräts werden ebenfalls entfernt." if group == "devices" else ""
        if messagebox.askyesno("Löschen", f"„{name}“ wirklich löschen?{extra}", parent=self.root):
            try:
                self.model.delete(group, name)
            except ValueError as exc:
                return self.error(exc)
            self.refresh()

    def selected_function(self):
        selection = self.palette.curselection()
        return self.palette.get(selection[0]) if selection else ""

    def selected_key(self):
        selection = self.keys.selection()
        return selection[0] if selection else ""

    def assign(self, fid, key):
        try:
            self.model.bind(self.profile.get(), key, fid)
        except ValueError as exc:
            return self.error(exc)
        self.refresh_remote(key)

    def bind_selected(self):
        if not self.selected_key() or not self.selected_function():
            return self.error("Funktion und Taste auswählen.")
        self.assign(self.selected_function(), self.selected_key())

    def unbind_selected(self):
        self.model.unbind(self.profile.get(), self.selected_key())
        self.refresh_remote()

    def custom_key(self):
        if not self.selected_function():
            return self.error("Zuerst die zu belegende Funktion auswählen.")
        key = simpledialog.askstring("Weitere Taste", "Linux-Tastenname (KEY_…):", parent=self.root)
        if key is not None:
            self.assign(self.selected_function(), key.strip())

    def set_steps(self, ids, index):
        try:
            self.model.steps(self.macro.get(), ids)
        except ValueError as exc:
            return self.error(exc)
        self.refresh_steps(index)

    def append_selected(self):
        fid = self.selected_function()
        if not fid:
            return self.error("Zuerst eine Funktion auswählen.")
        ids = self.step_ids()
        self.set_steps([*ids, fid], len(ids))

    def move(self, distance):
        selection = self.stepbox.curselection()
        ids = list(self.step_ids())
        if selection and 0 <= (j := selection[0] + distance) < len(ids):
            ids.insert(j, ids.pop(selection[0]))
            self.set_steps(ids, j)

    def remove_step(self):
        selection = self.stepbox.curselection()
        if selection:
            ids = list(self.step_ids())
            ids.pop(selection[0])
            self.set_steps(ids, min(selection[0], len(ids) - 1))

    def press(self, event):
        index = hit(event.widget, event.y)
        self.drag = None if index is None else (event.widget, index)

    def release(self, event):
        drag, self.drag = self.drag, None
        if not drag:
            return
        source, i = drag
        target = self.root.winfo_containing(event.x_root, event.y_root)
        if target is self.keys and source is self.palette:
            key = self.keys.identify_row(event.y_root - self.keys.winfo_rooty())
            if key:
                self.assign(source.get(i), key)
        elif target is self.stepbox:
            ids = list(self.step_ids())
            y = event.y_root - target.winfo_rooty()
            j = hit(target, y)
            if j is None:
                j = 0 if y <= 1 else len(ids)
            if source is self.stepbox:
                if i == j:
                    return
                fid = ids.pop(i)
                j = min(j, len(ids))  # Verschieben auf die Zielposition
            else:
                fid = source.get(i)
            ids.insert(j, fid)
            self.set_steps(ids, j)

    def log(self, lines):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", "\n".join(map(str, lines)))
        self.output.configure(state="disabled")

    def test_palette(self):
        self.start_test(self.selected_function())

    def test_key(self):
        self.start_test(self.cfg["bindings"].get(self.profile.get(), {}).get(self.selected_key(), ""))

    def start_test(self, fid):
        if self.busy:
            return self.error("Ein Simulationstest läuft bereits.")
        if not fid:
            return self.error("Eine Funktion, ein Makro oder eine belegte Taste wählen.")
        # Keine Tk-Aufrufe im Worker; ein Test sieht nur seinen Start-Schnappschuss.
        cfg = copy.deepcopy(self.cfg)
        result = queue.Queue(maxsize=1)
        self.busy = True
        self.status.set(f"Simuliere {fid} …")
        self.log([])

        def worker():
            try:
                events = asyncio.run(simulate(cfg, fid))
                result.put(("Simulation beendet.", events or ["Keine Adapterereignisse."]))
            except Exception as exc:
                result.put(("Simulation fehlgeschlagen.", [str(exc)]))

        def poll():
            try:
                status, events = result.get_nowait()
            except queue.Empty:
                self.root.after(40, poll)
                return
            self.busy = False
            self.status.set(status)
            self.log(events)

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(40, poll)

    def save(self):
        try:
            save_config(self.path, self.cfg)
        except Exception as exc:
            messagebox.showerror("Speichern fehlgeschlagen", str(exc), parent=self.root)
            return False
        self.model.dirty = False
        self.title()
        self.status.set(f"Gespeichert: {self.path.name}")
        return True

    def close(self):
        if self.model.dirty:
            answer = messagebox.askyesnocancel("Ungespeicherte Änderungen",
                                              "Änderungen vor dem Schließen speichern?", parent=self.root)
            if answer is None or (answer and not self.save()):
                return
        self.root.destroy()


def enable_native_dpi():
    """Request native Windows rendering before Tk creates its first window."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        set_context = ctypes.windll.user32.SetProcessDpiAwarenessContext
    except AttributeError:  # Older Windows: at least use the system DPI.
        ctypes.windll.user32.SetProcessDPIAware()
        return
    set_context.argtypes = [ctypes.c_void_p]
    set_context.restype = ctypes.c_int
    set_context(-4)  # PER_MONITOR_AWARE_V2; an existing manifest policy wins.


def main():
    enable_native_dpi()
    root = tk.Tk()
    root.withdraw()
    root.geometry(f"{min(1080, int(root.winfo_screenwidth() * .93))}x"
                  f"{min(760, int(root.winfo_screenheight() * .85))}")
    try:
        cfg = load_config(CONFIG) if CONFIG.exists() else new_config()
        App(root, cfg)
    except Exception as exc:
        messagebox.showerror("Start fehlgeschlagen", f"{CONFIG}\n{exc}", parent=root)
        root.destroy()
        return 1
    root.deiconify()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
