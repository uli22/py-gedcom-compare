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
        "tag_counts": {},           # {tag: count}  – levelunabhängig
        "tag_counts_by_level": {},  # {(level_int, tag): count}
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

                # --- Tag-Häufigkeitsauszählung (alle Level, alle Records) ---
                if level.isdigit() and rest:
                    _lvl = int(level)
                    if _lvl == 0 and rest[0].startswith("@") and len(rest) >= 2:
                        _ctag = rest[1]
                    else:
                        _ctag = rest[0]
                    if _ctag:
                        result["tag_counts"][_ctag] = result["tag_counts"].get(_ctag, 0) + 1
                        _k = (_lvl, _ctag)
                        result["tag_counts_by_level"][_k] = (
                            result["tag_counts_by_level"].get(_k, 0) + 1
                        )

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
                    elif cur_tag == "INDI" and tag == "FAMS" and val.startswith("@"):
                        result["indi"][cur_xref].setdefault("fams", []).append(val)
                    elif cur_tag == "INDI" and tag == "FAMC" and val.startswith("@"):
                        result["indi"][cur_xref].setdefault("famc", []).append(val)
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


def check_gedcom(data: dict) -> list[dict]:
    """
    Prüft eine GEDCOM-Datei auf strukturelle Inkonsistenzen (P1–P7).
    Angelehnt an Gramps __check_xref() und Stage-One-Scan.
    Rückgabe: Liste von {"code", "indi", "fam", "text"}
    """
    issues: list[dict] = []
    indi = data["indi"]
    fam  = data["fam"]

    for i_xref, i_data in indi.items():
        # P1: FAMS verweist auf nicht existierenden FAM-Record
        for f_xref in i_data.get("fams", []):
            if f_xref not in fam:
                issues.append({"code": "P1", "indi": i_xref, "fam": f_xref,
                    "text": f"FAMS {f_xref} in INDI {i_xref} existiert nicht als FAM-Record"})

        # P2: FAMC verweist auf nicht existierenden FAM-Record
        for f_xref in i_data.get("famc", []):
            if f_xref not in fam:
                issues.append({"code": "P2", "indi": i_xref, "fam": f_xref,
                    "text": f"FAMC {f_xref} in INDI {i_xref} existiert nicht als FAM-Record"})

        # P3: FAMS gesetzt, aber FAM kennt INDI nicht als HUSB oder WIFE
        for f_xref in i_data.get("fams", []):
            if f_xref in fam:
                f = fam[f_xref]
                if f["husb"] != i_xref and f["wife"] != i_xref:
                    issues.append({"code": "P3", "indi": i_xref, "fam": f_xref,
                        "text": f"INDI {i_xref} hat FAMS {f_xref}, FAM kennt ihn nicht als HUSB/WIFE"})

        # P4: FAMC gesetzt, aber FAM hat INDI nicht als CHIL
        for f_xref in i_data.get("famc", []):
            if f_xref in fam:
                if i_xref not in fam[f_xref]["chil"]:
                    issues.append({"code": "P4", "indi": i_xref, "fam": f_xref,
                        "text": f"INDI {i_xref} hat FAMC {f_xref}, FAM hat kein CHIL {i_xref}"})

    for f_xref, f_data in fam.items():
        # P5: FAM.HUSB/WIFE existiert nicht als INDI-Record (P7) oder hat kein FAMS zurück (P5)
        for role, ref in [("HUSB", f_data["husb"]), ("WIFE", f_data["wife"])]:
            if ref and ref not in indi:
                issues.append({"code": "P7", "indi": ref, "fam": f_xref,
                    "text": f"FAM {f_xref} {role} {ref} existiert nicht als INDI-Record"})
            elif ref and f_xref not in indi[ref].get("fams", []):
                issues.append({"code": "P5", "indi": ref, "fam": f_xref,
                    "text": f"FAM {f_xref} {role} {ref} hat kein FAMS {f_xref} in INDI"})

        # P6/P7: FAM.CHIL → INDI-Record fehlt oder hat kein FAMC zurück
        for c_xref in f_data["chil"]:
            if c_xref not in indi:
                issues.append({"code": "P7", "indi": c_xref, "fam": f_xref,
                    "text": f"FAM {f_xref} CHIL {c_xref} existiert nicht als INDI-Record"})
            elif f_xref not in indi[c_xref].get("famc", []):
                issues.append({"code": "P6", "indi": c_xref, "fam": f_xref,
                    "text": f"FAM {f_xref} CHIL {c_xref} hat kein FAMC {f_xref} in INDI"})

        # P8: Kind-Nachname weicht vom Vater-Nachnamen ab (Verdacht auf falsche Zuordnung)
        husb_ref = f_data["husb"]
        if husb_ref and husb_ref in indi:
            father_sn = _surname(indi[husb_ref].get("name", "")).lower()
            if father_sn:
                for c_xref in f_data["chil"]:
                    if c_xref not in indi:
                        continue
                    child_sn = _surname(indi[c_xref].get("name", "")).lower()
                    if child_sn and child_sn != father_sn:
                        issues.append({"code": "P8", "indi": c_xref, "fam": f_xref,
                            "text": (
                                f"Kind {c_xref} (NL: {child_sn!r}) in FAM {f_xref} "
                                f"hat anderen NL als Vater {husb_ref} (NL: {father_sn!r})"
                            )})

    return issues


def check_gedcom_cross(data_a: dict, data_b: dict) -> list[dict]:
    """
    P9: Familien mit gleichen Eltern in A und B, aber unterschiedliche Kinder.
    Dateiübergreifender Check – ein Issue je Kind, das nur in einer Datei vorkommt.
    Rückgabe: Liste von {"datei", "code", "indi", "fam", "text"}
    """
    issues: list[dict] = []

    def _pk(fam: dict, indi: dict) -> tuple:
        husb = _norm_name(indi.get(fam["husb"], {}).get("name", "")) if fam["husb"] else ""
        wife = _norm_name(indi.get(fam["wife"], {}).get("name", "")) if fam["wife"] else ""
        return (husb, wife)

    map_a: dict[tuple, tuple] = {}
    for xref, fam in data_a["fam"].items():
        pk = _pk(fam, data_a["indi"])
        if pk == ("", ""):
            continue
        children = {
            _norm_name(data_a["indi"].get(c, {}).get("name", "")): c
            for c in fam["chil"]
        }
        map_a[pk] = (xref, children)

    map_b: dict[tuple, tuple] = {}
    for xref, fam in data_b["fam"].items():
        pk = _pk(fam, data_b["indi"])
        if pk == ("", ""):
            continue
        children = {
            _norm_name(data_b["indi"].get(c, {}).get("name", "")): c
            for c in fam["chil"]
        }
        map_b[pk] = (xref, children)

    for pk in set(map_a) & set(map_b):
        xref_a, children_a = map_a[pk]
        xref_b, children_b = map_b[pk]
        names_a = set(children_a)
        names_b = set(children_b)

        for norm in names_a - names_b:
            c_xref = children_a[norm]
            issues.append({"datei": "A", "code": "P9", "indi": c_xref, "fam": xref_a,
                "text": f"Kind nur in A: FAM {xref_a} hat {c_xref}, fehlt in B (FAM {xref_b})"})

        for norm in names_b - names_a:
            c_xref = children_b[norm]
            issues.append({"datei": "B", "code": "P9", "indi": c_xref, "fam": xref_b,
                "text": f"Kind nur in B: FAM {xref_b} hat {c_xref}, fehlt in A (FAM {xref_a})"})

    return issues


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("GEDCOM Vergleich")
        self.resizable(True, True)
        self.geometry("1200x640")

        self.file_vars = [tk.StringVar(), tk.StringVar()]
        self.data = [None, None]
        self._gedcom_wins: list = [None, None]
        self._fam_rows: list[tuple] = []
        self._sort_col_id: str | None = None
        self._sort_reverse: bool = False
        self._plaus_sort_col: str | None = None
        self._plaus_sort_reverse: bool = False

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
            ttk.Button(
                row,
                text="Anzeigen",
                command=lambda i=idx: self._open_gedcom_viewer(i),
            ).pack(side="left", padx=(4, 0))

        # ---- Vergleiche-Button ----
        ttk.Button(self, text="Vergleichen", command=self._compare).pack(pady=4)

        # ---- Notebook (Tabs) ----
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, **pad)

        overview_frame = ttk.Frame(self.notebook)
        self.notebook.add(overview_frame, text="Übersicht")
        self._build_overview_tab(overview_frame)

        tags_frame = ttk.Frame(self.notebook)
        self.notebook.add(tags_frame, text="Tag-Statistik")
        self._build_tags_tab(tags_frame)

        plaus_frame = ttk.Frame(self.notebook)
        self.notebook.add(plaus_frame, text="Plausibilität")
        self._build_plausibility_tab(plaus_frame)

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
        body("Version 0.4   –   April 2026")
        body("Autor: Hans Ulrich Frink")
        body("Erstellt unter Verwendung von GitHub Copilot mit Claude Sonnet 4.6")
        sep()

        h2("📂 Dateien laden")
        li('Klicke „Durchsuchen…“ bei Datei A (rot) und Datei B (grün).')
        li('Das Startverzeichnis ist automatisch ./input.')
        li('„Vergleichen“ startet die Analyse beider Dateien.')

        h2("📊 Tab: Übersicht")
        li('Zeigt für beide Dateien: Dateiname, Personenanzahl (INDI), Familien (FAM), Quellen (SOUR) und eindeutige Orte (PLAC).')

        h2("🏷️  Tab: Tag-Statistik")
        li('Zählt alle GEDCOM-Tags in beiden Dateien und stellt sie nebeneinander dar.')  # noqa – marker
        li('"Nur Tag": aggregiert über alle Level (z. B. DATE = alle Vorkommen von DATE).')
        li('"Level + Tag": unterscheidet nach GEDCOM-Level, z. B. L1 BIRT vs. L2 DATE unter BIRT. Hilfreich, um strukturelle Unterschiede zwischen den Dateien zu erkennen.')
        li('Spalte "Differenz (B−A)": grün = B hat mehr Vorkommen, rot = A hat mehr.')
        li('Das Balkendiagramm rechts zeigt die Top-20 Tags nach kombinierter Häufigkeit mit je einem roten (A) und grünen (B) Balken pro Tag.')

        h2("� Tab: Plausibilität")
        li('Prüft jede Datei einzeln auf strukturelle GEDCOM-Inkonsistenzen (angelehnt an Gramps __check_xref).')
        li('P1: FAMS-Verweis in INDI zeigt auf nicht existierenden FAM-Record (dangling xref).')
        li('P2: FAMC-Verweis in INDI zeigt auf nicht existierenden FAM-Record (dangling xref).')
        li('P3: INDI hat FAMS @Fxxx@, aber FAM kennt ihn nicht als HUSB oder WIFE.')
        li('P4: INDI hat FAMC @Fxxx@, aber FAM hat kein CHIL mit dieser INDI-ID.')
        li('P5: FAM hat HUSB/WIFE @Ixxx@, aber INDI hat kein FAMS zurück zur Familie.')
        li('P6: FAM hat CHIL @Ixxx@, aber INDI hat kein FAMC zurück zur Familie.')
        li('P7: HUSB/WIFE/CHIL-Verweis in FAM zeigt auf nicht existierenden INDI-Record.')
        li('P8 (intra-Datei): Kind hat anderen Nachnamen als der Vater der Familie – Hinweis auf falsch zugeordnete Kinder.')
        li('P9 (dateiübergreifend): Familien mit gleichen Eltern in A und B haben unterschiedliche Kinder – dasselbe Ehepaar, aber abweichende Kinderliste.')
        li('Filter erlaubt Einschränkung auf Datei A/B oder einzelnen Fehlercode (P1–P9).')

        h2("�👨‍👩‍👧‍👦 Tab: Familienvergleich")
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

    def _build_tags_tab(self, parent):
        # --- Steuerleiste ---
        ctrl = ttk.Frame(parent)
        ctrl.pack(fill="x", padx=6, pady=(4, 2))
        ttk.Label(ctrl, text="Gruppierung:").pack(side="left")
        self._tags_mode = tk.StringVar(value="total")
        ttk.Radiobutton(
            ctrl, text="Nur Tag", variable=self._tags_mode,
            value="total", command=self._fill_tags,
        ).pack(side="left", padx=4)
        ttk.Radiobutton(
            ctrl, text="Level + Tag", variable=self._tags_mode,
            value="by_level", command=self._fill_tags,
        ).pack(side="left", padx=4)
        ttk.Label(ctrl, text="  |  Sortieren:").pack(side="left", padx=(10, 0))
        self._tags_sort = tk.StringVar(value="count_desc")
        ttk.Radiobutton(
            ctrl, text="Tag A–Z", variable=self._tags_sort,
            value="tag_asc", command=self._fill_tags,
        ).pack(side="left", padx=4)
        ttk.Radiobutton(
            ctrl, text="Häufigkeit ↓", variable=self._tags_sort,
            value="count_desc", command=self._fill_tags,
        ).pack(side="left", padx=4)

        # --- PanedWindow: Tabelle links, Diagramm rechts ---
        paned = ttk.PanedWindow(parent, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=6, pady=4)

        # Treeview-Frame
        tv_frame = ttk.Frame(paned)
        paned.add(tv_frame, weight=1)

        columns = ("tag", "count_a", "count_b", "diff")
        self.tree_tags = ttk.Treeview(tv_frame, columns=columns, show="headings")
        self.tree_tags.heading("tag",     text="Tag")
        self.tree_tags.heading("count_a", text="Datei A")
        self.tree_tags.heading("count_b", text="Datei B")
        self.tree_tags.heading("diff",    text="Differenz (B−A)")
        self.tree_tags.column("tag",     width=150, anchor="w")
        self.tree_tags.column("count_a", width=80,  anchor="center")
        self.tree_tags.column("count_b", width=80,  anchor="center")
        self.tree_tags.column("diff",    width=110, anchor="center")
        vsb = ttk.Scrollbar(tv_frame, orient="vertical", command=self.tree_tags.yview)
        self.tree_tags.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree_tags.pack(fill="both", expand=True)
        self.tree_tags.tag_configure("odd",        background="#f0f4ff")
        self.tree_tags.tag_configure("even",       background="#ffffff")
        self.tree_tags.tag_configure("diff_plus",  foreground="#1a7a3c")
        self.tree_tags.tag_configure("diff_minus", foreground="#a01010")

        # Canvas-Diagramm
        chart_lf = ttk.LabelFrame(paned, text="Top-20 nach Häufigkeit (A + B kombiniert)")
        paned.add(chart_lf, weight=2)

        self._tag_canvas = tk.Canvas(chart_lf, bg="white")
        cvsb = ttk.Scrollbar(chart_lf, orient="vertical", command=self._tag_canvas.yview)
        self._tag_canvas.configure(yscrollcommand=cvsb.set)
        cvsb.pack(side="right", fill="y")
        self._tag_canvas.pack(fill="both", expand=True)
        self._tag_canvas.bind("<Configure>", lambda e: self._draw_tag_chart())
        self._tag_chart_data: list[tuple] = []

    def _fill_tags(self):
        if self.data[0] is None or self.data[1] is None:
            return
        a, b = self.data
        mode = self._tags_mode.get()

        if mode == "total":
            counts_a = a["tag_counts"]
            counts_b = b["tag_counts"]
            all_keys = sorted(set(counts_a) | set(counts_b))
            rows = [(k, counts_a.get(k, 0), counts_b.get(k, 0)) for k in all_keys]
        else:
            counts_a = a["tag_counts_by_level"]
            counts_b = b["tag_counts_by_level"]
            all_keys = sorted(set(counts_a) | set(counts_b))
            rows = [
                (f"L{lvl} {tag}", counts_a.get((lvl, tag), 0), counts_b.get((lvl, tag), 0))
                for (lvl, tag) in all_keys
            ]

        if self._tags_sort.get() == "tag_asc":
            rows.sort(key=lambda r: r[0])
        else:
            rows.sort(key=lambda r: -(r[1] + r[2]))

        for item in self.tree_tags.get_children():
            self.tree_tags.delete(item)

        for i, (tag, ca, cb) in enumerate(rows):
            diff = cb - ca
            diff_str = f"+{diff}" if diff > 0 else str(diff)
            row_tag = "odd" if i % 2 else "even"
            diff_color = "diff_plus" if diff > 0 else ("diff_minus" if diff < 0 else "")
            tags = (row_tag, diff_color) if diff_color else (row_tag,)
            self.tree_tags.insert("", "end", values=(tag, ca, cb, diff_str), tags=tags)

        self._tag_chart_data = rows
        self._draw_tag_chart()

    def _draw_tag_chart(self):
        if not self._tag_chart_data:
            return
        c = self._tag_canvas
        c.delete("all")
        W = c.winfo_width()
        if W < 50:
            return

        top = self._tag_chart_data[:20]
        margin_left  = 95
        margin_right = 55
        bar_h        = 13
        gap          = 4
        row_h        = bar_h * 2 + gap + 6
        margin_top   = 34

        max_val = max((max(ca, cb) for _, ca, cb in top), default=1) or 1
        bar_area = max(W - margin_left - margin_right, 1)
        total_h = margin_top + len(top) * row_h + 16
        c.configure(scrollregion=(0, 0, W, total_h))

        # Legende
        lx = margin_left
        c.create_rectangle(lx, 6, lx + 14, 18, fill="#c0392b", outline="")
        c.create_text(lx + 18, 12, text="Datei A", anchor="w", font=("TkDefaultFont", 8))
        c.create_rectangle(lx + 80, 6, lx + 94, 18, fill="#27ae60", outline="")
        c.create_text(lx + 98, 12, text="Datei B", anchor="w", font=("TkDefaultFont", 8))

        for i, (tag, ca, cb) in enumerate(top):
            y  = margin_top + i * row_h
            y2 = y + bar_h + gap
            # Tag-Label
            c.create_text(margin_left - 5, y + bar_h, text=tag,
                          anchor="e", font=("Courier New", 8))
            # Balken A
            wa = int(ca / max_val * bar_area)
            if wa > 0:
                c.create_rectangle(margin_left, y, margin_left + wa, y + bar_h,
                                   fill="#c0392b", outline="")
            c.create_text(margin_left + wa + 3, y + bar_h // 2,
                          text=str(ca), anchor="w", font=("TkDefaultFont", 8))
            # Balken B
            wb = int(cb / max_val * bar_area)
            if wb > 0:
                c.create_rectangle(margin_left, y2, margin_left + wb, y2 + bar_h,
                                   fill="#27ae60", outline="")
            c.create_text(margin_left + wb + 3, y2 + bar_h // 2,
                          text=str(cb), anchor="w", font=("TkDefaultFont", 8))

    def _build_plausibility_tab(self, parent):
        # Zusammenfassung
        self._plaus_summary = ttk.Label(
            parent, text="Noch kein Vergleich durchgeführt.", anchor="w", padding=(6, 4)
        )
        self._plaus_summary.pack(fill="x")

        # Filterleiste
        ctrl = ttk.Frame(parent)
        ctrl.pack(fill="x", padx=4, pady=(0, 2))
        ttk.Label(ctrl, text="Anzeigen:").pack(side="left")
        self._plaus_filter = tk.StringVar(value="alle")
        for val, lbl in [
            ("alle", "Alle"),
            ("A",    "Nur A"),
            ("B",    "Nur B"),
            ("P1", "P1"), ("P2", "P2"), ("P3", "P3"), ("P4", "P4"),
            ("P5", "P5"), ("P6", "P6"), ("P7", "P7"),
            ("P8", "P8"), ("P9", "P9"),
        ]:
            ttk.Radiobutton(
                ctrl, text=lbl, variable=self._plaus_filter,
                value=val, command=self._apply_plaus_filter,
            ).pack(side="left", padx=2)

        # Suchleiste
        search_bar = ttk.Frame(parent)
        search_bar.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Label(search_bar, text="Suche:").pack(side="left")
        self._plaus_search_var = tk.StringVar()
        self._plaus_search_var.trace_add("write", lambda *_: self._apply_plaus_filter())
        plaus_entry = ttk.Entry(search_bar, textvariable=self._plaus_search_var, width=40)
        plaus_entry.pack(side="left", padx=(4, 4))
        ttk.Button(
            search_bar, text="✕", width=2,
            command=lambda: self._plaus_search_var.set("")
        ).pack(side="left")

        # Legende Zeile 1: intra-Datei
        leg1 = ttk.Frame(parent)
        leg1.pack(fill="x", padx=4, pady=(0, 1))
        ttk.Label(leg1, text="Intra-Datei:",
                  font=("TkDefaultFont", 8, "bold"), foreground="#444").pack(side="left", padx=4)
        for code, desc in [
            ("P1", "FAMS→FAM fehlt"), ("P2", "FAMC→FAM fehlt"),
            ("P3", "FAMS≠Spouse"),    ("P4", "FAMC≠Kind"),
            ("P5", "HUSB/WIFE ohne FAMS"), ("P6", "CHIL ohne FAMC"),
            ("P7", "Xref auf nicht ex. INDI"), ("P8", "Kind-NL ≠ Vater-NL"),
        ]:
            ttk.Label(leg1, text=f"  {code}: {desc}", font=("TkDefaultFont", 8),
                      foreground="#444").pack(side="left", padx=3)
        # Legende Zeile 2: dateiübergreifend
        leg2 = ttk.Frame(parent)
        leg2.pack(fill="x", padx=4, pady=(0, 2))
        ttk.Label(leg2, text="Dateiübergreifend:",
                  font=("TkDefaultFont", 8, "bold"), foreground="#444").pack(side="left", padx=4)
        ttk.Label(leg2, text="  P9: Gleiche Eltern in A+B, Kind nur in einer Datei",
                  font=("TkDefaultFont", 8), foreground="#444").pack(side="left", padx=3)

        # Treeview
        cols = ("datei", "code", "indi", "fam", "name", "beschreibung")
        self.tree_plaus = ttk.Treeview(parent, columns=cols, show="headings")
        self.tree_plaus.heading("datei",        text="Datei ▲▼",
                                command=lambda: self._sort_plaus_col("datei"))
        self.tree_plaus.heading("code",         text="Code ▲▼",
                                command=lambda: self._sort_plaus_col("code"))
        self.tree_plaus.heading("indi",         text="Person-ID ▲▼",
                                command=lambda: self._sort_plaus_col("indi"))
        self.tree_plaus.heading("fam",          text="Fam-ID ▲▼",
                                command=lambda: self._sort_plaus_col("fam"))
        self.tree_plaus.heading("name",         text="Name ▲▼",
                                command=lambda: self._sort_plaus_col("name"))
        self.tree_plaus.heading("beschreibung", text="Beschreibung")
        self.tree_plaus.column("datei",        width=50,  anchor="center")
        self.tree_plaus.column("code",         width=55,  anchor="center")
        self.tree_plaus.column("indi",         width=115, anchor="w")
        self.tree_plaus.column("fam",          width=115, anchor="w")
        self.tree_plaus.column("name",         width=210, anchor="w")
        self.tree_plaus.column("beschreibung", width=580, anchor="w")

        vsb = ttk.Scrollbar(parent, orient="vertical",   command=self.tree_plaus.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal", command=self.tree_plaus.xview)
        self.tree_plaus.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        self._plaus_status_label = ttk.Label(parent, text="", anchor="w")
        self._plaus_status_label.pack(side="bottom", fill="x", padx=6, pady=(0, 2))
        self.tree_plaus.pack(fill="both", expand=True)
        self.tree_plaus.bind("<<TreeviewSelect>>", self._on_plaus_select)

        self.tree_plaus.tag_configure("A", background="#ffe0e0")
        self.tree_plaus.tag_configure("B", background="#d6f5d6")
        self._plaus_rows: list[tuple] = []

    def _fill_plausibility(self):
        self._plaus_rows = []
        for idx, label in [(0, "A"), (1, "B")]:
            d = self.data[idx]
            for issue in check_gedcom(d):
                name = _format_name_display(
                    d["indi"].get(issue["indi"], {}).get("name", "")
                )
                self._plaus_rows.append((
                    label, issue["code"], issue["indi"], issue["fam"],
                    name, issue["text"], label,
                ))
        # P9: dateiübergreifend
        for issue in check_gedcom_cross(self.data[0], self.data[1]):
            d_side = self.data[0] if issue["datei"] == "A" else self.data[1]
            name = _format_name_display(
                d_side["indi"].get(issue["indi"], {}).get("name", "")
            )
            self._plaus_rows.append((
                issue["datei"], issue["code"], issue["indi"], issue["fam"],
                name, issue["text"], issue["datei"],
            ))
        n_a = sum(1 for r in self._plaus_rows if r[0] == "A")
        n_b = sum(1 for r in self._plaus_rows if r[0] == "B")
        n9  = sum(1 for r in self._plaus_rows if r[1] == "P9")
        self._plaus_summary.config(
            text=(
                f"Datei A: {n_a} Befunde  |  Datei B: {n_b} Befunde  |  "
                f"Gesamt: {n_a + n_b}  (davon P9 dateiübergreifend: {n9})"
            )
        )
        self._apply_plaus_filter()

    def _sort_plaus_col(self, col: str):
        """Sortiert _plaus_rows nach der gewählten Spalte und aktualisiert die Anzeige."""
        if self._plaus_sort_col == col:
            self._plaus_sort_reverse = not self._plaus_sort_reverse
        else:
            self._plaus_sort_col = col
            self._plaus_sort_reverse = False
        # Tupel: datei=0, code=1, indi=2, fam=3, name=4, beschr=5, tag=6
        col_idx = {"datei": 0, "code": 1, "indi": 2, "fam": 3, "name": 4}[col]

        def _key(row):
            val = row[col_idx]
            if col in ("indi", "fam"):
                digits = "".join(c for c in val if c.isdigit())
                return int(digits) if digits else 0
            if col == "name":
                name_part = val.split("(")[0].strip()
                return _sort_key_name(name_part)
            return val.lower()

        self._plaus_rows.sort(key=_key, reverse=self._plaus_sort_reverse)
        self._apply_plaus_filter()

    def _apply_plaus_filter(self):
        for item in self.tree_plaus.get_children():
            self.tree_plaus.delete(item)
        flt = self._plaus_filter.get()
        needle = self._plaus_search_var.get().lower() if hasattr(self, "_plaus_search_var") else ""
        for datei, code, indi, fam, name, beschr, tag in self._plaus_rows:
            if flt == "alle" or flt == datei or flt == code:
                if needle:
                    haystack = " ".join([datei, code, indi, fam, name, beschr]).lower()
                    if needle not in haystack:
                        continue
                self.tree_plaus.insert(
                    "", "end",
                    values=(datei, code, indi, fam, name, beschr),
                    tags=(tag,),
                )
        total = len(self.tree_plaus.get_children())
        self._plaus_status_label.config(text=f"{total} Datensätze")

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
        self._fam_status_label = ttk.Label(parent, text="", anchor="w")
        self._fam_status_label.pack(side="bottom", fill="x", padx=6, pady=(0, 2))
        self.tree_fam.pack(fill="both", expand=True)

        self.tree_fam.tag_configure("only_a", background="#ffe0e0")
        self.tree_fam.tag_configure("only_b", background="#d6f5d6")
        self.tree_fam.bind("<<TreeviewSelect>>", self._on_row_select)

    # ------------------------------------------------------------------
    # GEDCOM-Dateiansicht
    # ------------------------------------------------------------------
    def _open_gedcom_viewer(self, idx: int):
        path_str = self.file_vars[idx].get().strip()
        if not path_str:
            self.status.config(text="Bitte zuerst eine Datei wählen.", foreground="orange")
            return
        path = Path(path_str)
        if not path.is_file():
            self.status.config(text=f"Datei nicht gefunden: {path_str}", foreground="red")
            return

        # Bestehendes Fenster in den Vordergrund holen
        win = self._gedcom_wins[idx]
        if win is not None and win.winfo_exists():
            win.lift()
            win.focus_force()
            return

        label = "A" if idx == 0 else "B"
        color = "#c0392b" if idx == 0 else "#27ae60"

        win = tk.Toplevel(self)
        self._gedcom_wins[idx] = win
        win.title(f"GEDCOM-Ansicht – Datei {label}: {path.name}")
        win.geometry("940x680")

        # Kopfzeile
        tk.Label(
            win, text=f"  Datei {label}: {path}  ",
            bg=color, fg="white",
            font=("TkDefaultFont", 9, "bold"), anchor="w", padx=4,
        ).pack(fill="x")

        # Suchleiste
        sf = ttk.Frame(win)
        sf.pack(fill="x", padx=6, pady=(4, 2))
        ttk.Label(sf, text="Suche:").pack(side="left")
        sv = tk.StringVar()
        search_entry = ttk.Entry(sf, textvariable=sv, width=36)
        search_entry.pack(side="left", padx=(4, 2))
        btn_clear  = ttk.Button(sf, text="✕", width=2)
        btn_prev   = ttk.Button(sf, text="◀", width=2)
        btn_next   = ttk.Button(sf, text="▶", width=2)
        btn_clear.pack(side="left")
        btn_prev.pack(side="left", padx=(6, 1))
        btn_next.pack(side="left", padx=(1, 6))
        match_lbl  = ttk.Label(sf, text="", width=20)
        match_lbl.pack(side="left")

        # Textfeld
        tf = ttk.Frame(win)
        tf.pack(fill="both", expand=True, padx=6, pady=(0, 4))
        txt = tk.Text(
            tf, wrap="none", font=("Courier New", 9),
            state="disabled", relief="flat",
        )
        vsb = ttk.Scrollbar(tf, orient="vertical",   command=txt.yview)
        hsb = ttk.Scrollbar(tf, orient="horizontal", command=txt.xview)
        txt.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side="right", fill="y")
        hsb.pack(side="bottom", fill="x")
        txt.pack(fill="both", expand=True)

        # Statuszeile des Viewers
        load_lbl = ttk.Label(win, text="Lädt…", anchor="w")
        load_lbl.pack(fill="x", padx=6, pady=(0, 2))

        txt.tag_configure("match_cur",   background="#f39c12", foreground="black")
        txt.tag_configure("match_other", background="#fef3cd")

        # ---- Suchlogik ----
        _matches: list[str] = []   # list of "line.col" index strings
        _cur: list[int] = [-1]

        def _clear_highlights():
            txt.tag_remove("match_cur",   "1.0", "end")
            txt.tag_remove("match_other", "1.0", "end")

        def _do_search(*_):
            _clear_highlights()
            _matches.clear()
            _cur[0] = -1
            needle = sv.get()
            if not needle or txt.index("end") == "1.0":
                match_lbl.config(text="")
                return
            start = "1.0"
            while True:
                pos = txt.search(needle, start, stopindex="end", nocase=True)
                if not pos:
                    break
                end_pos = f"{pos}+{len(needle)}c"
                _matches.append(pos)
                txt.tag_add("match_other", pos, end_pos)
                start = end_pos
            if _matches:
                _jump(0)
            else:
                match_lbl.config(text="Kein Treffer")

        def _jump(new_idx: int):
            if not _matches:
                return
            new_idx = new_idx % len(_matches)
            # Alten aktuellen Treffer zurückfärben
            if 0 <= _cur[0] < len(_matches):
                old = _matches[_cur[0]]
                needle = sv.get()
                txt.tag_remove("match_cur",   old, f"{old}+{len(needle)}c")
                txt.tag_add("match_other", old, f"{old}+{len(needle)}c")
            _cur[0] = new_idx
            pos = _matches[new_idx]
            needle = sv.get()
            txt.tag_remove("match_other", pos, f"{pos}+{len(needle)}c")
            txt.tag_add("match_cur",   pos, f"{pos}+{len(needle)}c")
            txt.see(pos)
            match_lbl.config(text=f"{new_idx + 1} von {len(_matches)}")

        def _search_next(*_): _jump(_cur[0] + 1)
        def _search_prev(*_): _jump(_cur[0] - 1)

        sv.trace_add("write", _do_search)
        search_entry.bind("<Return>",       _search_next)
        search_entry.bind("<Shift-Return>", _search_prev)
        btn_clear.config(command=lambda: sv.set(""))
        btn_next.config(command=_search_next)
        btn_prev.config(command=_search_prev)

        # ---- Chunked-Loading ----
        _CHUNK = 2000   # Zeilen pro Batch

        def _load():
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as fh:
                    all_lines = fh.readlines()
            except OSError as exc:
                win.after(0, lambda: load_lbl.config(text=f"Fehler: {exc}"))
                return
            total = len(all_lines)

            def _insert_chunk(offset: int):
                chunk = all_lines[offset: offset + _CHUNK]
                txt.config(state="normal")
                txt.insert("end", "".join(chunk))
                txt.config(state="disabled")
                done = min(offset + _CHUNK, total)
                if done < total:
                    load_lbl.config(text=f"Lädt… {done:,} / {total:,} Zeilen")
                    win.after(5, lambda: _insert_chunk(done))
                else:
                    load_lbl.config(text=f"{total:,} Zeilen  –  {path.name}")
                    win.after(50, _do_search)   # Suche neu auslösen falls schon Text im Feld

            win.after(0, lambda: _insert_chunk(0))

        import threading
        threading.Thread(target=_load, daemon=True).start()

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
        self._fill_tags()
        self._fill_plausibility()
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
        total = len(self.tree_fam.get_children())
        self._fam_status_label.config(text=f"{total} Datensätze")

    def _on_plaus_select(self, event=None):
        sel = self.tree_plaus.selection()
        total = len(self.tree_plaus.get_children())
        if sel:
            self._plaus_status_label.config(text=f"{len(sel)} von {total} gewählt")
        else:
            self._plaus_status_label.config(text=f"{total} Datensätze")

    def _on_row_select(self, event=None):
        sel = self.tree_fam.selection()
        total = len(self.tree_fam.get_children())
        if sel:
            self._fam_status_label.config(text=f"{len(sel)} von {total} gewählt")
        else:
            self._fam_status_label.config(text=f"{total} Datensätze")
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
