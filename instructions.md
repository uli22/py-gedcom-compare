# GEDCOM Compare – Projektbeschreibung & Erweiterungshinweise

## Ziel
Vergleich zweier GEDCOM-Dateien (z. B. Export aus TNG und Original-Standesamtsdatei) in einer
übersichtlichen Tkinter-Oberfläche.

## Technologie-Stack
- **Python ≥ 3.13**
- **uv** als Paket- und Projektmanager (`uv run main.py` zum Starten)
- **Tkinter** (Standardbibliothek) für die GUI
- Keine externen Abhängigkeiten für den aktuellen Stand

## Projektstruktur
```
PY-gedcom_compare/
├── main.py            # Haupt-Applikation (GUI + Parser)
├── pyproject.toml     # uv-Projektkonfiguration
├── instructions.md    # Diese Datei
├── README.md
└── input/             # GEDCOM-Eingabedateien (*.ged)
```

## Aktueller Funktionsumfang (v0.4)
- Zwei GEDCOM-Dateien über Datei-Dialog laden (Startvz. automatisch `./input`)
- Tab **Übersicht**: Dateiname, Personen, Familien, Quellen nebeneinander
- Tab **Tag-Statistik**: Häufigkeitsauszählung aller GEDCOM-Tags (Tabelle + Balkendiagramm)
  - Modus „Nur Tag": levelunabhängige Gesamtzählung
  - Modus „Level + Tag": aufgeteilt nach GEDCOM-Level (L0 INDI, L1 BIRT, L2 DATE, …)
  - Differenz-Spalte farbkodiert (grün/rot), sortierbar nach Tag oder Häufigkeit
  - Canvas-Balkendiagramm Top-20, kein externer Dependency-Bedarf
- Tab **Familienvergleich**:
  - Zusammenfassung: Anzahl identischer, nur-in-A, nur-in-B Familien
  - Liste aller abweichenden Familien mit ID, Vater, Mutter, Kinder
  - Farbkodierung: Rot = nur in A, Grün = nur in B
  - Filterleiste: Alle / Nur in A / Nur in B
  - Vergleich basiert auf normalisierten Namen (Groß/Klein, Schrägstriche, Leerzeichen)

## Geplante Erweiterungen
Folgende Aspekte sollen schrittweise ergänzt werden:

### Statistik / Zählung
- [ ] Anzahl Ereignisse (BIRT, DEAT, MARR, …) je Datei
- [ ] Anzahl Orte / eindeutige Ortsnamen (`PLAC`)
- [ ] Anzahl Medien-Objekte (`OBJE`)
- [ ] Anzahl Notizen (`NOTE`)

### Inhaltlicher Vergleich
- [x] Familien-Vergleich anhand Vater/Mutter/Kinder-Namen (identisch / nur in A / nur in B)
- [ ] Personen mit gleicher `_UID` oder gleichem Namen vergleichen
- [ ] Abweichungen in Geburts-/Sterbedaten anzeigen
- [ ] Personen nur in Datei A / nur in Datei B auflisten
- [ ] Familien-Diff (unterschiedliche Kinder, fehlende Elternteile)

### Quellenanalyse
- [ ] Quell-Titel und Zitationen gegenüberstellen
- [ ] Nicht verknüpfte Quellen identifizieren

### Export
- [ ] Unterschiede als CSV oder HTML exportieren
- [ ] Bericht als PDF ausgeben

### UI / UX
- [ ] Detailansicht: Klick auf eine Zeile öffnet Personen-Liste
- [ ] Fortschrittsanzeige beim Laden großer Dateien (Threading)
- [ ] Einstellungen persistieren (zuletzt verwendete Pfade)

## Starten
```powershell
uv run main.py
```

## Hinweise zum GEDCOM-Parser
Die aktuelle `parse_gedcom()`-Funktion liest zeilenweise und zählt Level-0-Tags.
Für komplexere Vergleiche empfiehlt sich eine hierarchische Struktur:
alle Level-0-Blöcke als `dict` je XRef-ID speichern.
