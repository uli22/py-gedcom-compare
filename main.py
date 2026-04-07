"""
GEDCOM-Vergleichstool – vergleicht zwei GEDCOM-Dateien nebeneinander.
"""

import csv
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

INPUT_DIR = Path(__file__).parent / "input"

_MONTHS = {
    "JAN": "01", "FEB": "02", "MAR": "03", "APR": "04",
    "MAY": "05", "JUN": "06", "JUL": "07", "AUG": "08",
    "SEP": "09", "OCT": "10", "NOV": "11", "DEC": "12",
}


def _gedcom_date_to_iso(raw: str) -> str:
    """Wandelt ein GEDCOM-Datum ('5 MAR 1843') in 'YYYY-MM-DD' um."""
    parts = raw.strip().split()
    if len(parts) == 3:
        day, mon, year = parts
        mon_num = _MONTHS.get(mon.upper(), "")
        if mon_num and year.isdigit() and day.isdigit():
            return f"{year}-{mon_num}-{int(day):02d}"
    if len(parts) == 2:
        mon, year = parts
        mon_num = _MONTHS.get(mon.upper(), "")
        if mon_num and year.isdigit():
            return f"{year}-{mon_num}"
    if len(parts) == 1 and parts[0].isdigit():
        return parts[0]
    return raw.strip()


def _norm_name(name: str) -> str:
    """Normalisiert einen GEDCOM-Namen für den Vergleich."""
    return " ".join(name.replace("/", " ").lower().split())


def _surname(name: str) -> str:
    """Extrahiert den Nachnamen (zwischen //) aus einem GEDCOM-Namen."""
    if "/" in name:
        parts = name.split("/")
        return parts[1].strip() if len(parts) > 1 else ""
    return ""


def _given(name: str) -> str:
    """Extrahiert den Vornamen aus einem GEDCOM-Namen."""
    if "/" in name:
        return name.split("/")[0].strip()
    return name.strip()


def _format_name_display(name: str) -> str:
    """Formatiert für die Anzeige: NACHNAME Vorname.
    Da Treeview kein partielles Fettdrucken unterstützt, wird der
    Nachname in Großbuchstaben gesetzt (visuelle Hervorhebung).
    """
    sn = _surname(name)
    gn = _given(name)
    if sn and gn:
        return f"{sn.upper()} {gn}"
    if sn:
        return sn.upper()
    return " ".join(name.replace("/", " ").split())


def _sort_key_name(display_name: str) -> tuple:
    """Sortierschlüssel für einen bereits formatierten Namen (NACHNAME Vorname)."""
    parts = display_name.strip().split(None, 1)
    surname = parts[0].lower() if parts else ""
    given = parts[1].lower() if len(parts) > 1 else ""
    return (surname, given)


def parse_gedcom(path: Path) -> dict:
    """
    Liest eine GEDCOM-Datei vollständig ein.
    Rückgabe-Dict enthält:
      path, individuals, families, sources, places (set),
      indi: {xref: {"name": str}},
      fam:  {xref: {"husb": xref|None, "wife": xref|None,
                    "chil": [xref], "marr_date": str}}
    """
    result = {
        "path": str(path),
        "individuals": 0,
        "families": 0,
        "sources": 0,
        "places": set(),
        "indi": {},
        "fam": {},
    }
    cur_tag = None      # INDI / FAM / SOUR
    cur_xref = None
    cur_l1_tag = None   # aktueller Level-1-Subtag im Record

    try:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            for raw in fh:
                line = raw.strip()
                if not line:
                    continue
                parts = line.split(" ", 2)
                level = parts[0]
                rest = parts[1:]

                if level == "0":
                    cur_tag = cur_xref = cur_l1_tag = None
                    if len(rest) >= 2 and rest[0].startswith("@"):
                        xref, tag = rest[0], rest[1]
                        if tag == "INDI":
                            result["individuals"] += 1
                            result["indi"][xref] = {"name": ""}
                            cur_tag, cur_xref = "INDI", xref
                        elif tag == "FAM":
                            result["families"] += 1
                            result["fam"][xref] = {
                                "husb": None, "wife": None,
                                "chil": [], "marr_date": "",
                            }
                            cur_tag, cur_xref = "FAM", xref
                        elif tag == "SOUR":
                            result["sources"] += 1

                elif level == "1" and cur_xref:
                    tag = rest[0] if rest else ""
                    val = rest[1] if len(rest) > 1 else ""
                    cur_l1_tag = tag
                    if cur_tag == "INDI" and tag == "NAME":
                        result["indi"][cur_xref]["name"] = val
                    elif cur_tag == "FAM":
                        if tag == "HUSB":
                            result["fam"][cur_xref]["husb"] = val
                        elif tag == "WIFE":
                            result["fam"][cur_xref]["wife"] = val
                        elif tag == "CHIL":
                            result["fam"][cur_xref]["chil"].append(val)

                elif level == "2" and cur_xref:
                    tag = rest[0] if rest else ""
                    val = rest[1] if len(rest) > 1 else ""
                    if tag == "PLAC" and val:
                        result["places"].add(val.strip())
                    if cur_tag == "FAM" and cur_l1_tag == "MARR" and tag == "DATE":
                        result["fam"][cur_xref]["marr_date"] = _gedcom_date_to_iso(val)

    except OSError as exc:
        result["error"] = str(exc)

    return result


def read_fam_block(path: Path, xref: str) -> list[str]:
    """Liest die rohen GEDCOM-Zeilen für einen FAM-Datensatz aus der Datei."""
    lines: list[str] = []
    inside = False
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as fh:
            for raw in fh:
                stripped = raw.strip()
                if stripped.startswith("0 "):
                    if inside:
                        break
                    if stripped.startswith(f"0 {xref} FAM"):
                        inside = True
                        lines.append(raw.rstrip())
                elif inside:
                    lines.append(raw.rstrip())
    except OSError:
        pass
    return lines


def _family_key(fam: dict, indi: dict) -> tuple:
    """Erzeugt einen normalisierten Vergleichsschlüssel für eine Familie."""
    husb = _norm_name(indi.get(fam["husb"], {}).get("name", "")) if fam["husb"] else ""
    wife = _norm_name(indi.get(fam["wife"], {}).get("name", "")) if fam["wife"] else ""
    children = frozenset(
        _norm_name(indi.get(c, {}).get("name", "")) for c in fam["chil"]
    )
    return (husb, wife, children)


def compare_families(data_a: dict, data_b: dict) -> dict:
    """
    Vergleicht Familien anhand normalisierter Vater/Mutter/Kinder-Namen.
    Rückgabe:
      identical_count: int,
      only_in_a: [(xref, key), ...],
      only_in_b: [(xref, key), ...]
    """
    keys_a = {xref: _family_key(fam, data_a["indi"]) for xref, fam in data_a["fam"].items()}
    keys_b = {xref: _family_key(fam, data_b["indi"]) for xref, fam in data_b["fam"].items()}

    set_a = set(keys_a.values())
    set_b = set(keys_b.values())

    identical = set_a & set_b
    only_a = [(xref, k) for xref, k in keys_a.items() if k not in set_b]
    only_b = [(xref, k) for xref, k in keys_b.items() if k not in set_a]

    # Familien mit gleichen Eltern, aber unterschiedlichen Kindern
    parents_only_a: dict[tuple, list] = {}
    for xref, k in keys_a.items():
        if k not in set_b:
            pk = (k[0], k[1])
            parents_only_a.setdefault(pk, []).append(xref)

    parents_only_b: dict[tuple, list] = {}
    for xref, k in keys_b.items():
        if k not in set_a:
            pk = (k[0], k[1])
            parents_only_b.setdefault(pk, []).append(xref)

    shared_parents = set(parents_only_a.keys()) & set(parents_only_b.keys())
    same_parents_a = {xref for pk in shared_parents for xref in parents_only_a[pk]}
    same_parents_b = {xref for pk in shared_parents for xref in parents_only_b[pk]}

    return {
        "identical_count": len(identical),
        "only_in_a": only_a,
        "only_in_b": only_b,
        "same_parents_a": same_parents_a,
        "same_parents_b": same_parents_b,
    }


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GEDCOM Vergleich")
        self.resizable(True, True)
        self.geometry("1200x640")

        self.file_vars = [tk.StringVar(), tk.StringVar()]
        self.data = [None, None]
        self._fam_rows: list[tuple] = []
        self._sort_col_id: str | None = None
        self._sort_reverse: bool = False

        self._build_ui()

    # ------------------------------------------------------------------
    # UI-Aufbau
    # ------------------------------------------------------------------
    def _build_ui(self):
        pad = {"padx": 8, "pady": 6}

        # ---- Dateiauswahl-Bereich ----
        file_frame = ttk.LabelFrame(self, text="Dateien")
        file_frame.pack(fill="x", **pad)

        side_colors = ["#c0392b", "#27ae60"]   # A = Rot, B = Grün
        for idx in range(2):
            row = ttk.Frame(file_frame)
            row.pack(fill="x", padx=6, pady=3)
            tk.Label(
                row, text=f" {'AB'[idx]} ", bg=side_colors[idx], fg="white",
                font=("TkDefaultFont", 9, "bold"), relief="flat", padx=3,
            ).pack(side="left", padx=(0, 6))
            ttk.Label(row, text="Datei:", width=5).pack(side="left")
            ttk.Entry(row, textvariable=self.file_vars[idx], width=70).pack(
                side="left", expand=True, fill="x", padx=(4, 4)
            )
            ttk.Button(
                row,
                text="Durchsuchen…",
                command=lambda i=idx: self._browse(i),
            ).pack(side="left")

        # ---- Vergleiche-Button ----
        ttk.Button(self, text="Vergleichen", command=self._compare).pack(pady=4)

        # ---- Notebook (Tabs) ----
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, **pad)

        overview_frame = ttk.Frame(self.notebook)
        self.notebook.add(overview_frame, text="Übersicht")
        self._build_overview_tab(overview_frame)

        fam_frame = ttk.Frame(self.notebook)
        self.notebook.add(fam_frame, text="Familienvergleich")
        self._build_families_tab(fam_frame)

        help_frame = ttk.Frame(self.notebook)
        self.notebook.add(help_frame, text="Hilfe / Über")
        self._build_help_tab(help_frame)

        self.status = ttk.Label(self, text="", anchor="w")
        self.status.pack(fill="x", padx=8, pady=(0, 4))

    def _build_help_tab(self, parent):
        txt = tk.Text(parent, wrap="word", font=("TkDefaultFont", 10),
                      relief="flat", state="normal", padx=12, pady=10)
        vsb = ttk.Scrollbar(parent, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)

        txt.tag_configure("h1", font=("TkDefaultFont", 14, "bold"), spacing3=6)
        txt.tag_configure("h2", font=("TkDefaultFont", 11, "bold"), spacing1=10, spacing3=2)
        txt.tag_configure("body", font=("TkDefaultFont", 10), lmargin1=16, lmargin2=16)
        txt.tag_configure("bullet", font=("TkDefaultFont", 10), lmargin1=24, lmargin2=40)
        txt.tag_configure("sep", foreground="#aaaaaa")

        def h1(t):  txt.insert("end", t + "\n", "h1")
        def h2(t):  txt.insert("end", t + "\n", "h2")
        def body(t): txt.insert("end", t + "\n", "body")
        def li(t):  txt.insert("end", "  \u2022  " + t + "\n", "bullet")
        def sep():  txt.insert("end", "\u2500" * 80 + "\n", "sep")

        h1("📊 GEDCOM Compare")
        body("Version 0.3   –   April 2026")
        body("Autor: Hans Ulrich Frink")
        body("Erstellt unter Verwendung von GitHub Copilot mit Claude Sonnet 4.6")
        sep()

        h2("📂 Dateien laden")
        li('Klicke „Durchsuchen…“ bei Datei A (rot) und Datei B (grün).')
        li('Das Startverzeichnis ist automatisch ./input.')
        li('„Vergleichen“ startet die Analyse beider Dateien.')

        h2("📊 Tab: Übersicht")
        li('Zeigt für beide Dateien: Dateiname, Personenanzahl (INDI), Familien (FAM), Quellen (SOUR) und eindeutige Orte (PLAC).')

        h2("👨‍👩‍👧‍👦 Tab: Familienvergleich")
        li('Zeigt alle Familien, die nicht in beiden Dateien identisch sind.')
        li('Identisch = gleicher Vater, gleiche Mutter, gleiche Kindermenge (nach normalisiertem Namen).')
        li('Zeilenfarbe: Rot = nur in Datei A  |  Grün = nur in Datei B.')
        li('Spalten Seite, Fam-ID, Heirat, Vater, Mutter sind sortierbar (Klick auf Kopfzeile).')
        li('Vater und Mutter werden mit GEDCOM-ID angezeigt, Nachname in GROSSBUCHSTABEN.')
        li('Kinder je Familie alphabetisch nach Nachname sortiert.')

        h2("🔍 Filter & Suche")
        li('„Alle Abweichungen“: alle nicht-identischen Familien.')
        li('„Nur in A“ / „Nur in B“: Einschränkung auf eine Seite.')
        li('„Gleiche Eltern, andere Kinder“: Familien, bei denen Va1=Va2 und Mu1=Mu2, aber die Kinderliste abweicht.')
        li('Das Suchfeld filtert live über alle Spalten (Groß-/Kleinschreibung egal). ✕ leert das Feld.')

        h2("📄 Familiendetail")
        li('Klick auf eine Zeile öffnet ein Detailfenster mit Zusammenfassung, aufgelösten Kinderdaten (Name, ID, FAMC) und dem kompletten GEDCOM-Rohdatensatz der Familie.')
        li('Das Fenster aktualisiert sich bei jedem Klick, ohne sich zu stapeln.')

        h2("💾 CSV-Export")
        li('Zeilen im Familienvergleich mit Klick / Strg+Klick markieren.')
        li('„Markierte → CSV“ speichert die Auswahl als UTF-8-BOM CSV (Excel-kompatibel).')
        sep()
        h2("⚖️  Lizenz – MIT License")
        body(
            "Copyright (c) 2026  Hans Ulrich Frink\n"
            "\n"
            "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
            "of this software and associated documentation files (the \"Software\"), to deal\n"
            "in the Software without restriction, including without limitation the rights\n"
            "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
            "copies of the Software, and to permit persons to whom the Software is\n"
            "furnished to do so, subject to the following conditions:\n"
            "\n"
            "The above copyright notice and this permission notice shall be included in all\n"
            "copies or substantial portions of the Software.\n"
            "\n"
            "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
            "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
            "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
            "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
            "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
            "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
            "SOFTWARE."
        )
        txt.config(state="disabled")

    def _build_overview_tab(self, parent):
        columns = ("merkmal", "datei_a", "datei_b")
        self.tree_overview = ttk.Treeview(
            parent, columns=columns, show="headings", height=10
        )
        self.tree_overview.heading("merkmal", text="Merkmal")
        self.tree_overview.heading("datei_a", text="Datei A")
        self.tree_overview.heading("datei_b", text="Datei B")
        self.tree_overview.column("merkmal", width=220, anchor="w")
        self.tree_overview.column("datei_a", width=340, anchor="center")
        self.tree_overview.column("datei_b", width=340, anchor="center")

        vsb = ttk.Scrollbar(parent, orient="vertical", command=self.tree_overview.yview)
        self.tree_overview.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree_overview.pack(fill="both", expand=True)

        self.tree_overview.tag_configure("odd",  background="#f0f4ff")
        self.tree_overview.tag_configure("even", background="#ffffff")

    def _build_families_tab(self, parent):
        self.fam_summary = ttk.Label(
            parent, text="Noch kein Vergleich durchgeführt.", anchor="w", padding=(6, 4)
        )
        self.fam_summary.pack(fill="x")

        # Filterleiste
        filter_bar = ttk.Frame(parent)
        filter_bar.pack(fill="x", padx=4, pady=(0, 2))
        ttk.Label(filter_bar, text="Anzeigen:").pack(side="left")
        self._filter_var = tk.StringVar(value="alle")
        for val, lbl in [
            ("alle",         "Alle Abweichungen"),
            ("only_a",       "Nur in A"),
            ("only_b",       "Nur in B"),
            ("same_parents", "Gleiche Eltern, andere Kinder"),
        ]:
            ttk.Radiobutton(
                filter_bar, text=lbl, variable=self._filter_var, value=val,
                command=self._apply_filter,
            ).pack(side="left", padx=4)
        ttk.Button(
            filter_bar, text="Markierte → CSV", command=self._export_csv
        ).pack(side="right", padx=6)

        # Suchleiste
        search_bar = ttk.Frame(parent)
        search_bar.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Label(search_bar, text="Suche:").pack(side="left")
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._apply_filter())
        search_entry = ttk.Entry(search_bar, textvariable=self._search_var, width=40)
        search_entry.pack(side="left", padx=(4, 4))
        ttk.Button(
            search_bar, text="✕", width=2,
            command=lambda: self._search_var.set("")
        ).pack(side="left")

        # Treeview
        columns = ("seite", "id", "heirat", "vater", "mutter", "kinder")
        self.tree_fam = ttk.Treeview(parent, columns=columns, show="headings")
        self.tree_fam.heading("seite",  text="Seite ▲▼",
                              command=lambda: self._sort_col("seite"))
        self.tree_fam.heading("id",     text="Fam-ID ▲▼",
                              command=lambda: self._sort_col("id"))
        self.tree_fam.heading("heirat", text="Heirat ▲▼",
                              command=lambda: self._sort_col("heirat"))
        self.tree_fam.heading("vater",  text="Vater \u25b2\u25bc",
                              command=lambda: self._sort_col("vater"))
        self.tree_fam.heading("mutter", text="Mutter \u25b2\u25bc",
                              command=lambda: self._sort_col("mutter"))
        self.tree_fam.heading("kinder", text="Kinder")
        self.tree_fam.column("seite",  width=50,  anchor="center")
        self.tree_fam.column("id",     width=90,  anchor="w")
        self.tree_fam.column("heirat", width=95,  anchor="center")
        self.tree_fam.column("vater",  width=195, anchor="w")
        self.tree_fam.column("mutter", width=195, anchor="w")
        self.tree_fam.column("kinder", width=460, anchor="w")

        vsb = ttk.Scrollbar(parent, orient="vertical",   command=self.tree_fam.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal", command=self.tree_fam.xview)
        self.tree_fam.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right",  fill="y")
        hsb.pack(side="bottom", fill="x")
        self.tree_fam.pack(fill="both", expand=True)

        self.tree_fam.tag_configure("only_a", background="#ffe0e0")
        self.tree_fam.tag_configure("only_b", background="#d6f5d6")
        self.tree_fam.bind("<<TreeviewSelect>>", self._on_row_select)

    # ------------------------------------------------------------------
    # Aktionen
    # ------------------------------------------------------------------
    def _browse(self, idx: int):
        initial = str(INPUT_DIR) if INPUT_DIR.is_dir() else "/"
        path = filedialog.askopenfilename(
            title=f"GEDCOM-Datei {'A' if idx == 0 else 'B'} wählen",
            initialdir=initial,
            filetypes=[("GEDCOM-Dateien", "*.ged *.GED"), ("Alle Dateien", "*.*")],
        )
        if path:
            self.file_vars[idx].set(path)

    def _compare(self):
        paths = [self.file_vars[0].get().strip(), self.file_vars[1].get().strip()]
        if not paths[0] or not paths[1]:
            self.status.config(text="Bitte beide Dateien auswählen.", foreground="red")
            return

        self.data = [parse_gedcom(Path(p)) for p in paths]

        for i, d in enumerate(self.data):
            if "error" in d:
                self.status.config(
                    text=f"Fehler beim Lesen von Datei {'A' if i == 0 else 'B'}: {d['error']}",
                    foreground="red",
                )
                return

        self._fill_overview()
        self._fill_families()
        self.status.config(text="Vergleich abgeschlossen.", foreground="green")

    def _fill_overview(self):
        for row in self.tree_overview.get_children():
            self.tree_overview.delete(row)

        a, b = self.data
        rows_data = [
            ("Dateiname",       Path(a["path"]).name,  Path(b["path"]).name),
            ("Personen (INDI)", a["individuals"],       b["individuals"]),
            ("Familien (FAM)",  a["families"],          b["families"]),
            ("Quellen (SOUR)",  a["sources"],           b["sources"]),
            ("Orte (PLAC)",     len(a["places"]),       len(b["places"])),
        ]
        for i, (label, val_a, val_b) in enumerate(rows_data):
            tag = "odd" if i % 2 else "even"
            self.tree_overview.insert("", "end", values=(label, val_a, val_b), tags=(tag,))

    def _fill_families(self):
        a, b = self.data
        result = compare_families(a, b)

        identical = result["identical_count"]
        n_only_a = len(result["only_in_a"])
        n_only_b = len(result["only_in_b"])

        self.fam_summary.config(
            text=(
                f"Identisch: {identical}  |  "
                f"Nur in A ({Path(a['path']).name}): {n_only_a}  |  "
                f"Nur in B ({Path(b['path']).name}): {n_only_b}  |  "
                f"Gesamt A: {a['families']}  |  Gesamt B: {b['families']}"
            )
        )

        def resolve(xref, indi):
            if not xref:
                return ""
            name = _format_name_display(indi.get(xref, {}).get("name", ""))
            return f"{name} ({xref})" if name else xref

        def children_str(chil_list, indi):
            names = [
                _format_name_display(indi.get(c, {}).get("name", ""))
                for c in chil_list
            ]
            names = [n for n in names if n]
            names.sort(key=_sort_key_name)
            return "  |  ".join(names)

        same_parents_a = result["same_parents_a"]
        same_parents_b = result["same_parents_b"]

        self._fam_rows = []
        for xref, _ in result["only_in_a"]:
            fam = a["fam"][xref]
            self._fam_rows.append((
                "A", xref,
                fam["marr_date"],
                resolve(fam["husb"], a["indi"]),
                resolve(fam["wife"], a["indi"]),
                children_str(fam["chil"], a["indi"]),
                "only_a",
                xref in same_parents_a,
            ))
        for xref, _ in result["only_in_b"]:
            fam = b["fam"][xref]
            self._fam_rows.append((
                "B", xref,
                fam["marr_date"],
                resolve(fam["husb"], b["indi"]),
                resolve(fam["wife"], b["indi"]),
                children_str(fam["chil"], b["indi"]),
                "only_b",
                xref in same_parents_b,
            ))

        self._sort_col_id = None
        self._sort_reverse = False
        self._apply_filter()

    def _sort_col(self, col: str):
        """Sortiert _fam_rows nach der gewählten Spalte und aktualisiert die Anzeige."""
        if self._sort_col_id == col:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_col_id = col
            self._sort_reverse = False

        # Tupel: seite=0, xref=1, heirat=2, vater=3, mutter=4, kinder=5, tag=6, is_same_parents=7
        col_idx = {"seite": 0, "id": 1, "heirat": 2, "vater": 3, "mutter": 4}[col]

        def key(row):
            val = row[col_idx]
            if col == "id":
                digits = "".join(c for c in val if c.isdigit())
                return int(digits) if digits else 0
            if col in ("vater", "mutter"):
                name_part = val.split("(")[0].strip()
                return _sort_key_name(name_part)
            return val.lower()

        self._fam_rows.sort(key=key, reverse=self._sort_reverse)
        self._apply_filter()

    def _apply_filter(self):
        for row in self.tree_fam.get_children():
            self.tree_fam.delete(row)

        flt = self._filter_var.get()
        needle = self._search_var.get().lower() if hasattr(self, "_search_var") else ""

        for seite, xref, heirat, vater, mutter, kinder, tag, is_sp in self._fam_rows:
            show = flt == "alle" or flt == tag or (flt == "same_parents" and is_sp)
            if show and needle:
                haystack = " ".join([seite, xref, heirat, vater, mutter, kinder]).lower()
                show = needle in haystack
            if show:
                self.tree_fam.insert(
                    "", "end",
                    values=(seite, xref, heirat, vater, mutter, kinder),
                    tags=(tag,),
                )

    def _on_row_select(self, event=None):
        sel = self.tree_fam.selection()
        if not sel or self.data[0] is None:
            return
        values = self.tree_fam.item(sel[0], "values")
        if not values:
            return
        seite, xref = values[0], values[1]
        self._show_detail(seite, xref)

    def _show_detail(self, seite: str, xref: str):
        data_idx = 0 if seite == "A" else 1
        d = self.data[data_idx]
        path = Path(d["path"])
        badge_color = "#c0392b" if seite == "A" else "#27ae60"
        file_label = f"  Datei {seite}: {path.name}  –  {xref}"

        # Aufgelöste Zusammenfassung
        fam = d["fam"].get(xref, {})
        indi = d["indi"]

        def res(ref):
            if not ref:
                return "–"
            name = _format_name_display(indi.get(ref, {}).get("name", ""))
            return f"{name}  ({ref})" if name else ref

        children = [
            res(c) for c in fam.get("chil", [])
        ]
        children.sort(key=lambda n: _sort_key_name(n.split("(")[0].strip()))

        summary = [
            f"Familie {xref}   –   Datei {seite}: {path.name}",
            f"Heirat : {fam.get('marr_date', '') or '–'}",
            f"Vater  : {res(fam.get('husb'))}",
            f"Mutter : {res(fam.get('wife'))}",
            "",
            f"Kinder ({len(children)}):",
        ] + [f"  • {c}" for c in children]

        raw = read_fam_block(path, xref)
        summary += ["", "─" * 70, "GEDCOM-Rohdaten:", ""] + raw

        # Kinder-Details: Name, ID, FAMC
        chil_refs = fam.get("chil", [])
        if chil_refs:
            summary += ["", "─" * 70, f"Kinder-Details ({len(chil_refs)}):", ""]
            chil_sorted = sorted(
                chil_refs,
                key=lambda c: _sort_key_name(
                    _format_name_display(indi.get(c, {}).get("name", ""))
                ),
            )
            for c_ref in chil_sorted:
                c_name = _format_name_display(indi.get(c_ref, {}).get("name", "")) or "–"
                summary.append(f"  ID   : {c_ref}")
                summary.append(f"  Name : {c_name}")
                summary.append(f"  FAMC : {xref}")
                summary.append("")

        # Persistentes Detailfenster
        if not hasattr(self, "_detail_win") or not self._detail_win.winfo_exists():
            self._detail_win = tk.Toplevel(self)
            self._detail_win.title("Familiendetail")
            self._detail_win.geometry("680x500")
            self._detail_header = tk.Label(
                self._detail_win, text="", anchor="w",
                font=("TkDefaultFont", 10, "bold"), padx=8, pady=5,
            )
            self._detail_header.pack(fill="x")
            frm = ttk.Frame(self._detail_win)
            frm.pack(fill="both", expand=True, padx=4, pady=(2, 4))
            self._detail_text = tk.Text(
                frm, wrap="none", font=("Courier New", 9),
                state="disabled", relief="flat",
            )
            vsb2 = ttk.Scrollbar(frm, orient="vertical",   command=self._detail_text.yview)
            hsb2 = ttk.Scrollbar(frm, orient="horizontal", command=self._detail_text.xview)
            self._detail_text.configure(yscrollcommand=vsb2.set, xscrollcommand=hsb2.set)
            vsb2.pack(side="right",  fill="y")
            hsb2.pack(side="bottom", fill="x")
            self._detail_text.pack(fill="both", expand=True)

        self._detail_win.title(f"Familiendetail – {xref} (Datei {seite})")
        self._detail_header.config(text=file_label, bg=badge_color, fg="white")
        self._detail_text.config(state="normal")
        self._detail_text.delete("1.0", "end")
        self._detail_text.insert("end", "\n".join(summary))
        self._detail_text.config(state="disabled")
        self._detail_win.lift()

    def _export_csv(self):
        selected = self.tree_fam.selection()
        if not selected:
            self.status.config(
                text="Keine Zeilen markiert. Bitte Zeilen mit Klick/Strg+Klick markieren.",
                foreground="orange",
            )
            return
        path = filedialog.asksaveasfilename(
            title="CSV speichern",
            defaultextension=".csv",
            filetypes=[("CSV-Dateien", "*.csv"), ("Alle Dateien", "*.*")],
        )
        if not path:
            return
        headers = ["Seite", "Fam-ID", "Heirat", "Vater", "Mutter", "Kinder"]
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            for item in selected:
                writer.writerow(self.tree_fam.item(item, "values"))
        self.status.config(
            text=f"{len(selected)} Zeile(n) exportiert → {Path(path).name}",
            foreground="green",
        )


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
