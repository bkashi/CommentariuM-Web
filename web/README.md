# CommentariuM Web (first version)

The worksheet in the browser. The calculations run in Python inside the browser (Pyodide), using the same
calculation code as the desktop app (the marked core section of `CommentariuM.py`), so results are identical. Nothing is installed; no server-side code.

## Run it
From the project folder (the page loads `../CommentariuM.py`, so serve the whole folder):

    python3 -m http.server 8000

then open <http://localhost:8000/web/>. The first load downloads Python (~10 MB, cached afterwards);
the solver (sympy) loads in the background.

## What works
- Open / save `.json` worksheets (same format as the desktop app; in Chrome/Edge Save writes back to the file).
- Math typed directly on the sheet as 2D math, with the same keys as the desktop app (`/` fraction, `^` power,
  `_` subscript, `'` unit, Greek names + Space, Enter = next line), live results, unit conversion,
  `==` equations with right-click → Solve for. Ctrl+V pastes linear text like `x^2/2`; Ctrl+C copies a box as text.
- Text boxes are edited in place.
- Result precision: right-click a math box → Result decimal places (Auto = 6 significant digits, 0–10, Custom 0–15);
  applies to all selected math boxes. Box Equation draws a frame.
- Text, headings (auto-numbered), tables, pictures, links, arrows/lines.
- Plots: functions and data points from the sheet, log axes, axis titles with subscripts/Greek, legend,
  per-series colour/line/symbol, Zoom to data. Insert with the **Plot** button; double-click a plot for its settings.
- Pictures on the page: select one and drag its corner / right / bottom grip to resize (keeps proportions;
  Shift: free). Paste with Ctrl+V or use Img in the symbols pane.
- Sheet cursor like a text editor: Enter inserts a line (everything below moves down), Backspace / Delete remove an
  empty line; arrows move the cursor.
- Move (drag), delete, undo, zoom, Print / PDF (browser print dialog).
- Several objects: Shift-click, or drag a selection box on empty paper (selects everything it touches, live);
  move, delete, copy them together; Align Left / Align Right buttons (headings keep their indentation); arrow
  keys nudge the selection 10 px (Shift: 50 px).
- Copy / cut / paste / duplicate (Ctrl+C/X/V/D), also between tabs; pasting goes to the sheet cursor and makes
  room (or offset from the originals when something is selected); pasted pictures and text from other programs
  become pictures, math boxes or text boxes.
- Tables: **Table** button, or paste spreadsheet data on the page. Click a cell to edit it (Enter / Tab / arrows move,
  new rows appear at the end); right-click for rows / columns, rows shown with a scroll bar, caption, Table Options
  (name, caption, size). Ctrl+V of several cells in a cell fills the table from there.
- Math Symbols pane on the right (Σ in the toolbar): 2D structures, units, operators, functions, Greek, sets &
  logic — into the math box being typed (or the selected / a new one), or into the text box or table cell being typed.
- Contents pane on the left (☰ in the toolbar shows / hides it): Table of Contents with the numbered headings and
  List of Figures; click an entry to jump there.
- Text styles (Title, Subtitle, Heading 1–3, Normal) from the toolbar list or right-click; Bold / Underline
  (Ctrl+B / Ctrl+U).
- The last worksheet is kept in the browser between visits.

- Drawings: shown exactly as in the desktop app, and editable — **Drawing** button or double-click a drawing:
  lines/arrows, rectangles, ellipses, triangles, arcs, text, electrical symbols, pictures (from file, or Ctrl+V while the drawing is open or selected),
  outline/fill/thickness, select (also rubber-band, Shift-click), move, handles, R rotates, Ctrl+C/X/V/D/A,
  front/back, background. A selected drawing: corner grip resizes, edge bars crop. Captions via right-click.

- Tools ▾: Thermal Spreading (Lee–Song–Au) and Thermal Contact (CMY + air gap), calculated live as in the desktop
  dialogs; Insert into Sheet writes the results as values at the cursor; 📖 Theory opens the PDF from docs/.

Not yet: picking a picture's transparent colour (existing ones are shown), resizing plots with the mouse
(use Width/Height in the settings), the other tools (curve fit, digitizer, fluid properties, unit converter).

## Files
- `index.html` — page, canvas renderer (port of `MathRenderer`), 2D math editor (port of `MathBox` keys), files.
- `commentarium_web.py` — Python glue: holds the worksheet, evaluates it, linear-text ⇄ math tree.
