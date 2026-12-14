# Empty, Short, Stub & TODO Files Report

Generato il: **2026-12-03 08:52:00 UTC**

## Riepilogo
- File vuoti: **11**
- File < 10 righe: **5**
- File solo `pass`: **0**
- File con TODO/FIXME: **1**

## Dettaglio

- `Artifacts/Code` — `EMPTY` (0 B, 0 righe)
- `Artifacts/DOCX` — `EMPTY` (0 B, 0 righe)
- `Artifacts/PDF` — `EMPTY` (0 B, 0 righe)
- `Artifacts/PPTX` — `EMPTY` (0 B, 0 righe)
- `Artifacts/ZIP` — `EMPTY` (0 B, 0 righe)
- `Projects/AI-LAB` — `EMPTY` (0 B, 0 righe)
- `Projects/Custom` — `EMPTY` (0 B, 0 righe)
- `Projects/Node41` — `EMPTY` (0 B, 0 righe)
- `Projects/Node56` — `EMPTY` (0 B, 0 righe)
- `__init__.py` — `<10_LINES` (233 B, 8 righe)
- `core/event_bus.py` — `<10_LINES` (251 B, 8 righe)
- `core/paths.py` — `<10_LINES` (285 B, 9 righe)
- `models/__init__.py` — `<10_LINES` (214 B, 6 righe)
- `storage/__init__.py` — `<10_LINES` (417 B, 8 righe)
- `tools/repository_audit.py` — `TODO/FIXME(5)` (29574 B, 783 righe)
  - Riga 62: `TODO_REGEX = re.compile(r"\b(TODO|FIXME)\b", re.IGNORECASE)`
  - Riga 100: `"""Rappresenta un file vuoto, corto (< 10 righe), solo `pass` o con TODO/FIXME."""`
  - Riga 519: `"# Empty, Short, Stub & TODO Files Report",`
  - Riga 527: `f"- File con TODO/FIXME: **{sum(1 for f in empty_findings if f.todo_markers)}**",`
  - Riga 544: `tags.append(f"TODO/FIXME({len(item.todo_markers)})")`
- `ui/__init__.py` — `EMPTY` (0 B, 0 righe)
- `widgets/__init__.py` — `EMPTY` (0 B, 0 righe)
