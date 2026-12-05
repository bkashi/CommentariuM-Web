<p align="center">
  <img src="docs/banner.png" alt="CommentariuM — mathematical notebook for engineering calculations">
</p>

<p align="center">
  A mathematical notebook for engineering calculations that runs in your browser: live math, units,
  a symbolic solver, tables, plots and drawings on graph paper.<br>
  <b><a href="https://bkashi.github.io/CommentariuM-Web/">Open CommentariuM</a></b> — nothing to install.
</p>

---

CommentariuM is a worksheet in the spirit of SMath Studio and Mathcad. You type math in a 2D editor anywhere on
the page, and the whole sheet recalculates from top to bottom as you edit. Text, tables, plots, pictures and
drawings sit next to the calculations, so one sheet holds the full calculation note.

The calculations run in Python inside the browser (Pyodide). Your worksheets stay on your computer: nothing is sent
to a server.

<p align="center">
  <img src="docs/web-screenshot.png" width="760" alt="CommentariuM in the browser, showing the Feature Tour sample">
</p>

A three-minute video tour is in [`docs/CommentariuM Quick Tour.mp4`](docs/CommentariuM%20Quick%20Tour.mp4).

## Features

### Math
- 2D equation editor: fractions (`/`), powers (`^`), subscripts (`_`), roots (`\` or `sqrt`), brackets, Σ (`sum`) and ∫ (`int`).
- One `=` either defines (`a = 5`) or evaluates (`a =`). You can define functions: `f(x) = x^2 + a`.
- Greek letters by name followed by Space (`rho` → ρ, `Delta` → Δ).
- Long equations wrap onto more lines when they reach the edge of the page.
- Right-click an equation to set its decimal places or draw a frame around it (Box Equation).
- Paste math as plain text (`x^2/2`) with Ctrl+V; Ctrl+C copies a box as text.

### Units
- Type an apostrophe and a unit after a number: `5'kW`, `2.5'mm`, `20'°C`.
- Compound units stay together: `10'm/s`, `9.81'm/s^2`, `25'W/(m^2*K)` give the number times the unit fraction; after the `/`, every name
  in the bottom is a unit, no extra `'` needed.
- Results are shown in the best-matching unit (W, J, Pa, W/(m·K) …). Put a unit after the final `=` to choose it:
  `E = P*t = 'kWh`.
- Unit mismatches are reported on the sheet.

### Equations and the solver
- Write equations with `==`: `q == h*(T_s - T_a)`. Their `=` is bold orange, so they stand apart from
  definitions and results.
- Right-click → **Solve for** rearranges the equation symbolically (SymPy) and inserts the result.

### Tables, plots and figures
- Tables whose columns can be used in calculations (`mean(y_m)`). Click a cell to type; right-click for rows,
  columns and options. Paste data from a spreadsheet onto the page to make a table.
- Plots of functions and data from the sheet: log axes, axis titles, legend, colour / line / symbol per series,
  Zoom to data. Double-click a plot for its settings.
- Pictures pasted from the clipboard or inserted from a file, resized with their grips.
- Floating lines and arrows (Insert ▾) lie over the sheet to point at anything; drag their ends, right-click for
  colour, thickness and arrowhead.
- Drawings: lines, arrows, rectangles, ellipses, triangles, arcs, text, electrical symbols and pictures, with outline,
  fill and thickness. Drawings can be resized and cropped.
- Headings and figures are numbered automatically. The Contents pane (View ▾) lists the headings and figures; click one
  to jump to it.

### Engineering tools (Tools ▾)
| Tool | What it does |
|---|---|
| Curve Fit | Fits model coefficients to data vectors from the sheet, then inserts the coefficients, the fitted function and a plot. |
| Thermal Spreading | Lee–Song–Au spreading resistance of a heat source on a plate. |
| Thermal Contact | Contact conductance with the Cooper–Mikic–Yovanovich model plus the air gap. |

The theory behind the thermal tools is in [`docs/`](docs).

### Worksheet
- A4 pages on graph paper (the grid can be hidden), or one continuous page (View ▾).
- Separate dark / light switches for the paper and for the interface (both dark by default); printing is always
  on white paper.
- Math Symbols pane (View ▾) with structures, units, operators, functions and Greek letters.
- Select several objects with Shift-click or by dragging a box on empty paper; move, align, copy and paste them,
  also between browser tabs.
- Undo, zoom, and Print / save as PDF from the browser's print dialog.
- Worksheets are saved as `.json` files. In Chrome and Edge, Save writes back to the same file.
- The last worksheet is kept in the browser between visits.

## Quick start

1. Open <https://bkashi.github.io/CommentariuM-Web/>. The first visit downloads the calculation engine (about 10 MB);
   later visits are fast.
2. Click on the page and type `P = 2.5'kW`, then Enter.
3. Type `t = 90'min`, Enter, then `E = P*t = 'kWh`. The result appears as **3.75 kWh**.
4. Right-click an equation such as `q == h*(T_s - T_a)` and choose **Solve for → T_s**.
5. Use **Insert ▾** for text, tables, plots, drawings and pictures, and **Tools ▾** for the engineering calculators.
   **File ▾** has open, save and PDF; **View ▾** has zoom, grid, themes and the side panes.
6. Press **?** in the toolbar for the typing help, or open one of the samples (**File ▾ → Samples**).

## Keyboard shortcuts

| Keys | Action |
|---|---|
| Ctrl+Z | Undo |
| Ctrl+S / Ctrl+Shift+S | Save / Save As |
| Ctrl+O | Open |
| Ctrl+C / X / V / D | Copy / cut / paste / duplicate |
| Ctrl+A | Select all |
| Ctrl+B / Ctrl+U | Bold / underline in text boxes |
| Enter / Esc | Next line / finish editing |
| Arrow keys | Move the cursor, or the selected objects (Shift: larger steps) |
| Delete | Delete the selected objects |

## Example worksheets

Open them from **File ▾ → Samples**:
- `docs/Feature Tour.json`: a one-page tour of the main features.
- `docs/finned heat exchanger model.json`
- `docs/curve fitting to data.json`

## Running it locally

The site is static files only. To run your own copy, serve the project folder and open it:

```bash
python3 -m http.server 8000      # then open http://localhost:8000/
```

`index.html` is the app. It loads the calculation core from `CommentariuM.py` and the glue code from
`web/commentarium_web.py`.

## Desktop version

`CommentariuM.py` is also a desktop app (Python 3 + GTK 3), shown as "CommentariuM Desktop". It is no longer developed;
the browser version is the one to use.
