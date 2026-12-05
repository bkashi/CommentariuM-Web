"""Browser glue for CommentariuM (runs under Pyodide).

Holds the worksheet as the same item dicts that are saved in .json files, evaluates it
with commentarium_core (the page cuts the calculation-core section out of CommentariuM.py
and saves it under that name) exactly like the desktop recalculate_worksheet, and hands the
page a JSON "view" to draw. All calls take and return plain JSON strings.
"""

import json
import math

from commentarium_core import *  # noqa: F401,F403


HEADING_STYLES = ("title", "subtitle", "heading1", "heading2", "heading3")
HEADING_LEVELS = {"heading1": 1, "heading2": 2, "heading3": 3}

_items = []        # worksheet items (dicts as in the file), each with a private "_id"
_roots = {}        # _id -> MathSeq for math items
_next_id = [1]
_last_env = {}
_doc_meta = {}
_editing = [0]     # id of the math box being typed in (evaluated with is_editing=True)


def _new_id():
    i = _next_id[0]
    _next_id[0] += 1
    return i


def _item_xy(it):
    if "x" in it:
        return float(it.get("x", 0)), float(it.get("y", 0))
    return min(float(it.get("x1", 0)), float(it.get("x2", 0))), min(float(it.get("y1", 0)), float(it.get("y2", 0)))


def _find(item_id):
    for it in _items:
        if it["_id"] == item_id:
            return it
    raise KeyError(item_id)


# ----------------------------------------------------------------------------
# Load / save
# ----------------------------------------------------------------------------

def new_sheet():
    _editing[0] = 0
    _items.clear()
    _roots.clear()
    _doc_meta.clear()
    _doc_meta.update({"version": 1, "num_pages": 1})
    return view()


def load_sheet(text):
    data = json.loads(text)
    _editing[0] = 0
    _items.clear()
    _roots.clear()
    _doc_meta.clear()
    _doc_meta.update({k: v for k, v in data.items() if k != "boxes"})
    for it in data.get("boxes", []):
        it = dict(it)
        it["_id"] = _new_id()
        if it.get("type") == "math":
            _roots[it["_id"]] = deserialize_math_seq(it.get("ast", []))
        _items.append(it)
    return view()


def save_sheet():
    boxes = []
    for it in sorted(_items, key=lambda i: (_item_xy(i)[1], _item_xy(i)[0])):
        d = {k: v for k, v in it.items() if not k.startswith("_")}
        if it.get("type") == "math":
            d["ast"] = serialize_math_seq(_roots[it["_id"]])
        boxes.append(d)
    out = dict(_doc_meta)
    out["boxes"] = boxes
    return json.dumps(out, indent=2, ensure_ascii=False)


# ----------------------------------------------------------------------------
# Evaluation (mirrors MathCanvas.recalculate_worksheet)
# ----------------------------------------------------------------------------

def _recalc():
    global _last_env
    env = sheet_base_env()
    order = lambda it: (int(_item_xy(it)[1]) // 20, _item_xy(it)[0])
    table_vecs = []
    for tb in sorted((i for i in _items if i.get("type") == "table"), key=order):
        st = sheet_table_from_cells(tb.get("name", "T"), tb.get("headers", []), tb.get("cells", []))
        env[st.name] = st
        for j, hdr in enumerate(st.headers):
            var = table_header_var_name(hdr)
            if var and var not in TABLE_SHEET_FUNCS and var != st.name:
                env[var] = st.column(j + 1)
                if var not in table_vecs:
                    table_vecs.append(var)
    env["_sheet_vectors"] = table_vecs
    fig = tbl = 0
    for it in sorted(_items, key=order):
        t = it.get("type")
        if t == "math":
            res, err = evaluate_box_ast(_roots[it["_id"]], env, is_editing=(it["_id"] == _editing[0]),
                                        decimals=it.get("decimals"))
            it["_result"], it["_error"] = res, bool(err)
        elif t in ("plot", "image", "drawing"):
            fig += 1
            it["_fig"] = fig
        elif t == "table":
            tbl += 1
            it["_fig"] = tbl
    counters = [0, 0, 0]
    heads = sorted((i for i in _items if i.get("type") == "text" and i.get("style") in HEADING_STYLES),
                   key=lambda i: (int(i.get("y", 0)) // 10, i.get("x", 0)))
    for h in heads:
        lvl = HEADING_LEVELS.get(h.get("style"))
        if lvl is None:
            continue
        counters[lvl - 1] += 1
        for k in range(lvl, 3):
            counters[k] = 0
        h["_number"] = ".".join(str(c) for c in counters[:lvl])
    _last_env = env


def _mark_units(nodes):
    """Add k=True/False to unit nodes (known unit or not) for colouring."""
    for n in nodes:
        if n.get("t") == "unit":
            n["k"] = bool(n.get("v")) and unit_is_known(n["v"])
        for key in ("num", "den", "exp", "sub", "rad", "deg", "in", "low", "up", "body", "var"):
            if isinstance(n.get(key), list):
                _mark_units(n[key])
    return nodes


def view():
    _recalc()
    out = []
    for it in _items:
        t = it.get("type")
        v = {"id": it["_id"], "type": t}
        if t == "math":
            root = _roots[it["_id"]]
            res = it.get("_result")
            v.update(x=it.get("x", 60), y=it.get("y", 60), ast=_mark_units(serialize_math_seq(root)),
                     result=res, error=it.get("_error", False), boxed=bool(it.get("boxed")), decimals=it.get("decimals"),
                     note=it.get("note", ""),
                     gap=(result_unit_split(root.items) if res is not None else None),
                     equation=is_equation_box(root))
        elif t == "text":
            v.update(x=it.get("x", 60), y=it.get("y", 60), style=it.get("style", "normal"), text=it.get("text", ""),
                     bold=bool(it.get("bold")), underline=bool(it.get("underline")), number=it.get("_number"))
        elif t == "table":
            v.update({k: it.get(k) for k in ("x", "y", "name", "title", "headers", "cells", "visible_rows", "row_offset")})
            v["fig"] = it.get("_fig")
            v["disp"], v["num"] = _table_display(it.get("cells") or [])
        elif t == "plot":
            v.update(_plot_view(it))
        elif t == "drawing":
            v.update({k: it.get(k, d) for k, d in DRAWING_DEFAULTS.items()})
            v.update(x=it.get("x", 187), y=it.get("y", 60), fig=it.get("_fig"))
        elif t in ("arrow", "line"):
            v.update({k: it.get(k) for k in ("x1", "y1", "x2", "y2", "color", "width")})
        else:
            v.update({k: it.get(k) for k in ("x", "y", "width", "height", "title", "url", "text", "png_b64", "transparent")})
            v["fig"] = it.get("_fig")
        out.append(v)
    meta = {"num_pages": int(_doc_meta.get("num_pages", 1) or 1)}
    return json.dumps({"items": out, "meta": meta}, ensure_ascii=False)


# ----------------------------------------------------------------------------
# Plots (same data and defaults as the desktop PlotBox; the page draws them)
# ----------------------------------------------------------------------------

PLOT_DEFAULTS = {
    "width": 460, "height": 275, "title": "Sine wave", "func_expr": "f; g", "discrete_data": "vx, vy",
    "symbol_style": "circle", "series_styles": {}, "connect_discrete": False,
    "x_min": -6.0, "x_max": 6.0, "y_min": -1.5, "y_max": 1.5, "x_scale": "linear", "y_scale": "linear",
    "show_grid": True, "show_legend": True, "x_title": "", "y_title": "",
}
PLOT_KEYS = tuple(PLOT_DEFAULTS)


def _plot_props(it):
    p = {k: it.get(k, d) for k, d in PLOT_DEFAULTS.items()}
    styles = {k: dict(v) for k, v in (p["series_styles"] or {}).items() if isinstance(v, dict)}
    for k, v in (it.get("series_symbols") or {}).items():  # older files: symbol only
        styles.setdefault(k, {}).setdefault("symbol", v)
    p["series_styles"] = styles
    return p


def _plot_view(it):
    p = _plot_props(it)
    log10c = lambda v, lo: math.log10(max(lo, v))
    tx_min = log10c(p["x_min"], 1e-12) if p["x_scale"] == "log" else p["x_min"]
    tx_max = log10c(p["x_max"], 1e-11) if p["x_scale"] == "log" else p["x_max"]
    ty_min = log10c(p["y_min"], 1e-12) if p["y_scale"] == "log" else p["y_min"]
    ty_max = log10c(p["y_max"], 1e-11) if p["y_scale"] == "log" else p["y_max"]
    if tx_max <= tx_min:
        tx_max = tx_min + 1.0
    if ty_max <= ty_min:
        ty_max = ty_min + 1.0
    funcs = [{"label": lbl, "pts": plot_function_samples(fn, p["x_scale"], p["y_scale"], tx_min, tx_max)}
             for lbl, fn in resolve_plot_functions(_last_env, p["func_expr"])]
    vecs = []
    for lbl, pts in resolve_plot_vectors(_last_env, p["discrete_data"]):
        tp = []
        for px, py in pts:
            if (p["x_scale"] == "log" and px <= 0) or (p["y_scale"] == "log" and py <= 0):
                continue
            tp.append([math.log10(px) if p["x_scale"] == "log" else px,
                       math.log10(py) if p["y_scale"] == "log" else py])
        vecs.append({"label": lbl, "pts": tp})
    title_ast = lambda t: _mark_units(serialize_math_seq(label_text_to_seq(t))) if (t or "").strip() else None
    p.update(x=it.get("x", 167), y=it.get("y", 60), fig=it.get("_fig"), funcs=funcs, vecs=vecs,
             range=[tx_min, tx_max, ty_min, ty_max],
             x_title_ast=title_ast(p["x_title"]), y_title_ast=title_ast(p["y_title"]))
    return p


def _clean_plot_props(props):
    out = {}
    for k, d in PLOT_DEFAULTS.items():
        if k not in props:
            continue
        v = props[k]
        try:
            if isinstance(d, bool):
                v = bool(v)
            elif isinstance(d, float):
                v = float(v)
            elif isinstance(d, int):
                v = max(120, min(760, int(float(v))))
            elif isinstance(d, dict):
                v = {str(a): {str(x): str(y) for x, y in b.items()} for a, b in dict(v).items() if isinstance(b, dict)}
            else:
                v = str(v)
        except (TypeError, ValueError):
            continue
        if k in ("x_scale", "y_scale") and v not in ("linear", "log"):
            continue
        out[k] = v
    return out


def _make_room(new_it, height):
    """Push items down when a new object is put on top of them (like the desktop)."""
    top = _item_xy(new_it)[1]
    bottom = top + height
    below = [o for o in _items if o is not new_it and _item_xy(o)[1] >= top]
    if any(_item_xy(o)[1] < bottom for o in below):
        shift = int(math.ceil((bottom - top + 10) / 10.0) * 10)
        for o in below:
            x0, y0 = _item_xy(o)
            move_item(o["_id"], x0, y0 + shift)


def insert_plot(y):
    """New plot (desktop defaults), centred on the page at y. Returns {view, id}."""
    item_id = _new_id()
    it = {"_id": item_id, "type": "plot", "x": (794 - PLOT_DEFAULTS["width"]) // 2,
          "y": int(round(y / 10.0) * 10)}
    it.update({k: (dict(v) if isinstance(v, dict) else v) for k, v in PLOT_DEFAULTS.items()})
    _items.append(it)
    _make_room(it, it["height"] + 30)
    return json.dumps({"view": json.loads(view()), "id": item_id})


def set_plot(item_id, props_json):
    it = _find(item_id)
    it.update(_clean_plot_props(json.loads(props_json)))
    it.pop("series_symbols", None)   # folded into series_styles by _plot_props
    return view()


def plot_zoom_extents(item_id, props_json="{}"):
    """Axis limits showing all the data, for the plot's settings (optionally as edited)."""
    p = _plot_props(_find(item_id))
    p.update(_clean_plot_props(json.loads(props_json)))
    ext = plot_data_extents(_last_env, p["func_expr"], p["discrete_data"], p["x_scale"], p["y_scale"],
                            p["x_min"], p["x_max"])
    return json.dumps({"extents": list(ext) if ext else None})


# ----------------------------------------------------------------------------
# Drawings (the page edits the shapes and sends them back)
# ----------------------------------------------------------------------------

DRAWING_DEFAULTS = {"width": 420, "height": 240, "title": "", "shapes": [], "background": True}


def insert_drawing(y):
    """New empty drawing (desktop defaults), centred on the page at y. Returns {view, id}."""
    item_id = _new_id()
    w = DRAWING_DEFAULTS["width"]
    it = {"_id": item_id, "type": "drawing", "x": (794 - (w + 8)) // 2, "y": int(round(y / 10.0) * 10),
          "width": w, "height": DRAWING_DEFAULTS["height"], "title": "", "shapes": [], "background": True}
    _items.append(it)
    _make_room(it, it["height"] + 40)
    return json.dumps({"view": json.loads(view()), "id": item_id})


def set_drawing(item_id, props_json):
    """Update a drawing: shapes, size, position, caption, background."""
    it = _find(item_id)
    props = json.loads(props_json)
    r1 = lambda v: round(float(v), 1)
    if "shapes" in props:
        shapes = []
        for sh in props["shapes"]:
            if isinstance(sh, dict) and isinstance(sh.get("type"), str):
                shapes.append({k: (r1(v) if k in ("x1", "y1", "x2", "y2", "width") else v) for k, v in sh.items()})
        it["shapes"] = shapes
    for k in ("width", "height", "x", "y"):
        if k in props:
            it[k] = max(0, int(round(float(props[k]))))
    if "title" in props:
        it["title"] = str(props["title"])
    if "background" in props:
        it["background"] = bool(props["background"])
    return view()


def insert_arrow(x, y, head=True):
    """Insert ▸ Line / Arrow: a 120-wide floating line (or arrow pointing right) at x, y, as the
    desktop's insert_arrow. It lies over the sheet, so nothing is pushed down. Returns {view, id}."""
    item_id = _new_id()
    x = max(10.0, min(794 - 140.0, float(x)))
    yc = float(y) + 10.0
    _items.append({"_id": item_id, "type": "arrow" if head else "line", "x1": round(x, 1), "y1": round(yc, 1),
                   "x2": round(x + 120, 1), "y2": round(yc, 1), "color": "auto", "width": 1.8})
    return json.dumps({"view": json.loads(view()), "id": item_id})


def set_arrow(item_id, props_json):
    """Update a floating line / arrow: end points, colour, thickness, arrowhead (type)."""
    it = _find(item_id)
    props = json.loads(props_json)
    for k in ("x1", "y1", "x2", "y2"):
        if k in props:
            it[k] = round(float(props[k]), 1)
    if "width" in props:
        it["width"] = max(0.5, min(10.0, float(props["width"])))
    if "color" in props:
        it["color"] = str(props["color"])
    if props.get("type") in ("arrow", "line"):
        it["type"] = props["type"]
    return view()


def set_math_props(ids_json, props_json):
    """Result decimal places (None = Auto, 0..15) and / or the equation frame of math boxes."""
    ids, props = set(json.loads(ids_json)), json.loads(props_json)
    for it in _items:
        if it["_id"] in ids and it.get("type") == "math":
            if "decimals" in props:
                d = props["decimals"]
                if d is None:
                    it.pop("decimals", None)
                else:
                    it["decimals"] = max(0, min(15, int(d)))
            if "boxed" in props:
                if props["boxed"]:
                    it["boxed"] = True
                else:
                    it.pop("boxed", None)
    return view()


def set_picture_size(item_id, w, h):
    """Displayed size of a picture on the page (the picture itself is kept as it is)."""
    it = _find(item_id)
    it["width"], it["height"] = max(36, int(round(w))), max(24, int(round(h)))
    return view()


def set_caption(item_id, title):
    """Caption of a figure (picture, drawing or plot)."""
    _find(item_id)["title"] = str(title)
    return view()


# ----------------------------------------------------------------------------
# Tables (the page edits the cells and sends them back)
# ----------------------------------------------------------------------------

def _table_display(cells):
    """Shown text of each cell (like TableBox._display_text) and whether it is a number."""
    disp, num = [], []
    for row in cells:
        drow, nrow = [], []
        for raw in row:
            raw = "" if raw is None else str(raw)
            val = parse_table_cell(raw)
            if isinstance(val, float):
                try:
                    float(raw.strip())
                    drow.append(raw.strip())
                except ValueError:
                    drow.append(format_number(val))   # e.g. 2*pi shows its value
                nrow.append(True)
            else:
                drow.append(raw)
                nrow.append(False)
        disp.append(drow)
        num.append(nrow)
    return disp, num


def _next_table_name():
    used = {it.get("name") for it in _items if it.get("type") == "table"}
    k = 1
    while f"T{k}" in used:
        k += 1
    return f"T{k}"


def insert_table(x, y, headers_json="null", cells_json="null"):
    """New table at (x, y) (desktop defaults: 3 columns c1..c3, 4 rows). Returns {view, id}."""
    headers = json.loads(headers_json) or ["c1", "c2", "c3"]
    cells = json.loads(cells_json) or [["" for _ in headers] for _ in range(4)]
    item_id = _new_id()
    it = {"_id": item_id, "type": "table", "x": max(10, min(794 - 120, int(round(x / 10.0) * 10))),
          "y": int(round(y / 10.0) * 10), "name": _next_table_name(), "title": "",
          "headers": [str(h) for h in headers],
          "cells": [[str(v) if v is not None else "" for v in (list(r) + [""] * len(headers))[:len(headers)]] for r in cells]}
    _items.append(it)
    _make_room(it, 24 * (len(it["cells"]) + 1) + 30)
    return json.dumps({"view": json.loads(view()), "id": item_id})


def set_table(item_id, props_json):
    """Update a table: headers, cells, name, title, visible_rows, row_offset. Returns the view,
    or {error} for a bad name."""
    it = _find(item_id)
    props = json.loads(props_json)
    if "name" in props:
        name = str(props["name"]).strip().replace(" ", "_")
        if not name.isidentifier():
            return json.dumps({"error": "The name must start with a letter and contain no symbols."})
        it["name"] = name
    if "headers" in props:
        it["headers"] = [str(h) for h in props["headers"]]
    if "cells" in props:
        n = len(it.get("headers", []))
        it["cells"] = [[str(v) if v is not None else "" for v in (list(r) + [""] * n)[:n]] for r in props["cells"]]
    if "title" in props:
        it["title"] = str(props["title"])
    if "visible_rows" in props:
        vr = max(0, int(props["visible_rows"]))
        if vr:
            it["visible_rows"] = vr
        else:
            it.pop("visible_rows", None)
            it.pop("row_offset", None)
    if "row_offset" in props and it.get("visible_rows"):
        it["row_offset"] = max(0, int(props["row_offset"]))
    return view()


def parse_table_text(text, require_numbers=True):
    """Tab / comma separated text -> {headers, rows}, or {} when it is not a table."""
    parsed = parse_tabular_text(text or "", require_numbers=bool(require_numbers))
    if not parsed:
        return "{}"
    headers, rows = parsed
    return json.dumps({"headers": headers, "rows": rows})


# ----------------------------------------------------------------------------
# Several objects at once: copy / paste, delete, move; text styles
# ----------------------------------------------------------------------------

def _item_out(it):
    d = {k: v for k, v in it.items() if not k.startswith("_")}
    if it.get("type") == "math":
        d["ast"] = serialize_math_seq(_roots[it["_id"]])
    return d


LINE_H = 20   # one "line" on the sheet = one minor grid step (as the desktop)


def insert_line(y):
    """Move every object whose top is at or below y down one line (Enter at the sheet cursor)."""
    movers = [it for it in _items if _item_xy(it)[1] >= y]
    for it in movers:
        x0, y0 = _item_xy(it)
        move_item(it["_id"], x0, y0 + LINE_H)
    return view()


def remove_line(top):
    """Remove the empty line [top, top + LINE_H) and pull everything below it up. Not possible
    when an object starts on that line. Returns {ok, view}."""
    if top < 0 or any(top <= _item_xy(it)[1] < top + LINE_H for it in _items):
        return json.dumps({"ok": False})
    for it in [it for it in _items if _item_xy(it)[1] >= top + LINE_H]:
        x0, y0 = _item_xy(it)
        move_item(it["_id"], x0, y0 - LINE_H)
    return json.dumps({"ok": True, "view": json.loads(view())})


def get_items(ids_json):
    """The objects with these ids as saved in a file (for the clipboard)."""
    ids = set(json.loads(ids_json))
    return json.dumps([_item_out(it) for it in _items if it["_id"] in ids], ensure_ascii=False)


def _shift_item(d, dx, dy):
    if d.get("type") in ("arrow", "line"):
        d["x1"] = d.get("x1", 0) + dx
        d["x2"] = d.get("x2", 0) + dx
        d["y1"] = d.get("y1", 0) + dy
        d["y2"] = d.get("y2", 0) + dy
    else:
        d["x"] = int(round(d.get("x", 0) + dx))
        d["y"] = int(round(d.get("y", 0) + dy))


def paste_items(items_json, dx, dy, room_top=-1, room_height=0):
    """Add copies of saved objects shifted by (dx, dy). With room_top >= 0, everything at or
    below room_top first moves down so the pasted group fits (like the desktop)."""
    items = json.loads(items_json)
    if room_top >= 0:
        movers = [o for o in _items if _item_xy(o)[1] >= room_top]
        bottom = room_top + room_height + 10
        if movers and min(_item_xy(o)[1] for o in movers) < bottom:
            shift = int(math.ceil((bottom - min(_item_xy(o)[1] for o in movers)) / 10.0) * 10)
            for o in movers:
                x0, y0 = _item_xy(o)
                move_item(o["_id"], x0, y0 + shift)
    names = {o.get("name") for o in _items if o.get("type") == "table"}
    new_ids = []
    for d in items:
        if not isinstance(d, dict) or not isinstance(d.get("type"), str):
            continue
        d = {k: v for k, v in d.items() if not k.startswith("_")}
        _shift_item(d, dx, dy)
        if d["type"] == "table" and (not d.get("name") or d.get("name") in names):
            k = 1
            while f"T{k}" in names:   # a table name must be unique: the copy gets the next free one
                k += 1
            d["name"] = f"T{k}"
        if d["type"] == "table":
            names.add(d["name"])
        d["_id"] = _new_id()
        if d["type"] == "math":
            _roots[d["_id"]] = deserialize_math_seq(d.get("ast", []))
        _items.append(d)
        new_ids.append(d["_id"])
    return json.dumps({"view": json.loads(view()), "ids": new_ids})


def delete_items(ids_json):
    ids = set(json.loads(ids_json))
    for i in list(ids):
        if _editing[0] == i:
            _editing[0] = 0
        _roots.pop(i, None)
    _items[:] = [it for it in _items if it["_id"] not in ids]
    return view()


def move_items(moves_json):
    """[[id, x, y], …]: move several objects (x, y = new top-left)."""
    for item_id, x, y in json.loads(moves_json):
        it = _find(item_id)
        if "x1" in it:
            x0, y0 = _item_xy(it)
            _shift_item(it, x - x0, y - y0)
        else:
            it["x"], it["y"] = int(x), int(y)
    return view()


def set_text_style(ids_json, style):
    """Text style of text boxes; headings snap to their fixed indentation (like the desktop)."""
    for it in _items:
        if it["_id"] in json.loads(ids_json) and it.get("type") == "text":
            it["style"] = style
            if style in HEADING_LEVELS:
                it["text"] = strip_manual_heading_number(it.get("text", ""))
            if style in HEADING_X:
                it["x"] = HEADING_X[style]
    return view()


def toggle_text_format(ids_json, attr):
    """Bold / underline on the text boxes: all on when any is off."""
    targets = [it for it in _items if it["_id"] in json.loads(ids_json) and it.get("type") == "text"]
    on = not all(it.get(attr) for it in targets)
    for it in targets:
        if on:
            it[attr] = True
        else:
            it.pop(attr, None)
    return view()


def insert_picture(png_b64, w, h, y):
    """A picture pasted onto the page: centred at y, at most the printable width."""
    f = min(1.0, 714.0 / max(1, w))
    iw, ih = max(1, int(round(w * f))), max(1, int(round(h * f)))
    item_id = _new_id()
    it = {"_id": item_id, "type": "image", "x": max(0, (794 - (iw + 8)) // 2), "y": int(round(y / 10.0) * 10),
          "width": iw, "height": ih, "title": "", "png_b64": png_b64}
    _items.append(it)
    _make_room(it, ih + 40)
    return json.dumps({"view": json.loads(view()), "id": item_id})


# ----------------------------------------------------------------------------
# Tools: Thermal Spreading and Thermal Contact (same formulas as the desktop dialogs)
# ----------------------------------------------------------------------------

LEN_UNITS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0}
AREA_UNITS = {"mm²": 1e-6, "cm²": 1e-4, "in²": 6.4516e-4}
FORCE_UNITS = {"N": 1.0, "lbf": 4.44822, "kgf": 9.80665}


def _tool_num(txt):
    """A number typed in a tool field (also 2*pi, 1e-3, 3,5); None when empty or invalid."""
    txt = str(txt or "").strip().replace("^", "**").replace("·", "*").replace("−", "-").replace(",", ".")
    if not txt:
        return None
    try:
        v = float(safe_eval(txt, {"__builtins__": {}}, {"pi": math.pi}))
        return v if math.isfinite(v) else None
    except Exception:
        return None


def _finite(d):
    return {k: (v if not isinstance(v, float) or math.isfinite(v) else None) for k, v in d.items()}


def tool_data():
    """Material and finish lists for the tool dialogs."""
    return json.dumps({
        "spread_materials": SPREAD_MATERIALS,
        "contact_materials": {k: {"name": d[0], "k": d[1], "H": d[2], "sigma": d[3], "m": d[4], "rgb": d[5]}
                              for k, d in CONTACT_MATERIALS.items()},
        "contact_finishes": {k: {"name": d[0], "fs": d[1], "fm": d[2]} for k, d in CONTACT_FINISHES.items()},
        "k_air": CONTACT_K_AIR,
    }, ensure_ascii=False)


def tool_spreading(fields_json):
    """Lee–Song–Au spreading resistance. Fields: sl, sw, pl, pw, t ([text, unit]), k, h, Q (text),
    hmode ('h' or 'R'). Returns {r} or {error}."""
    f = json.loads(fields_json)
    def si(key):
        txt, unit = (f.get(key) if isinstance(f.get(key), list) else [f.get(key), None])
        v = _tool_num(txt)
        return None if v is None else v * (LEN_UNITS.get(unit, 1.0) if unit else 1.0)
    vals = {k: si(k) for k in ("sl", "sw", "pl", "pw", "t", "k", "h", "Q")}
    by_r = f.get("hmode") == "R"
    if any(vals[k] is None for k in ("sl", "sw", "pl", "pw", "t", "k", "h")):
        return json.dumps({"error": "Fill in all sizes, k and " + ("R_hs" if by_r else "h") + "."})
    h = vals["h"]
    if by_r:
        h = 1.0 / (vals["h"] * vals["pl"] * vals["pw"]) if vals["h"] > 0 else -1
    try:
        r = lee_spreading(vals["sl"], vals["sw"], vals["pl"], vals["pw"], vals["t"], vals["k"], h, vals["Q"])
    except (ValueError, ZeroDivisionError, OverflowError) as exc:
        return json.dumps({"error": str(exc) or "Invalid input."})
    return json.dumps({"r": _finite(r)})


def tool_contact(fields_json):
    """CMY contact + Yovanovich air gap. Fields: mat1, mat2 (keys), sig1, sig2 (µm), m1, m2,
    area [text, unit], force [text, unit]. Returns {r} or {error}."""
    f = json.loads(fields_json)
    vals = []
    for i in (1, 2):
        md = CONTACT_MATERIALS.get(f.get(f"mat{i}"))
        sig, slope = _tool_num(f.get(f"sig{i}")), _tool_num(f.get(f"m{i}"))
        if md is None or sig is None or sig <= 0 or slope is None or slope <= 0:
            return json.dumps({"error": "σ and m must be positive numbers."})
        vals.append((md, sig, slope))
    area_txt, area_u = f.get("area", ["", "mm²"])
    force_txt, force_u = f.get("force", ["", "N"])
    A, F = _tool_num(area_txt), _tool_num(force_txt)
    if A is None or A <= 0 or F is None or F < 0:
        return json.dumps({"error": "Enter a positive area and a non-negative force."})
    (m1, s1, sl1), (m2, s2, sl2) = vals
    r = thermal_contact(m1[1], m1[2], s1 * 1e-6, sl1, m2[1], m2[2], s2 * 1e-6, sl2,
                        A * AREA_UNITS.get(area_u, 1e-6), F * FORCE_UNITS.get(force_u, 1.0))
    r["soft"] = m1[0] if m1[2] <= m2[2] else m2[0]
    return json.dumps({"r": _finite(r)}, ensure_ascii=False)


def insert_values(pairs_json, x, y):
    """Math boxes 'name = value' (5 significant digits, like the desktop tools) stacked from (x, y),
    pushing what is below down. Returns {view, ids}."""
    pairs = json.loads(pairs_json)
    top = int(round(y / 10.0) * 10)
    step = 40
    first = None
    ids = []
    for k, (name, val) in enumerate(pairs):
        nid = _new_id()
        it = {"_id": nid, "type": "math", "x": int(round(x / 10.0) * 10), "y": top + k * step}
        _roots[nid] = build_value_seq(name, float(f"{float(val):.5g}"))
        if first is None:
            first = it
        _items.append(it)
        ids.append(nid)
    if first is not None:   # make room below for the whole group
        new = set(ids)
        movers = [o for o in _items if o["_id"] not in new and _item_xy(o)[1] >= top]
        bottom = top + step * len(pairs)
        if movers and min(_item_xy(o)[1] for o in movers) < bottom:
            shift = int(math.ceil((bottom - min(_item_xy(o)[1] for o in movers)) / 10.0) * 10)
            for o in movers:
                x0, y0 = _item_xy(o)
                move_item(o["_id"], x0, y0 + shift)
    return json.dumps({"view": json.loads(view()), "ids": ids})


# ----------------------------------------------------------------------------
# Curve Fit (same logic as the desktop open_curve_fit / _insert_fit_results)
# ----------------------------------------------------------------------------

_fit = {"cands": [], "ids": [], "result": None}


def fit_setup():
    """Models on the sheet (math boxes with coefficients) and data vectors. Needs sympy."""
    _recalc()
    env = _last_env
    math_items = sorted((it for it in _items if it.get("type") == "math"),
                        key=lambda it: (int(_item_xy(it)[1]) // 20, _item_xy(it)[0]))
    cands = fit_model_candidates([_roots[it["_id"]] for it in math_items], env)
    id_of = {id(_roots[it["_id"]]): it["_id"] for it in math_items}
    _fit["cands"], _fit["result"] = cands, None
    _fit["ids"] = [id_of.get(id(c[1])) for c in cands]
    models = []
    for (label, root, out_name, expr, fn_args), item_id in zip(cands, _fit["ids"]):
        names = sorted((sym.name for sym in expr.free_symbols), key=lambda n: (n.lower(), n))
        xv = fn_args[0] if fn_args and fn_args[0] in names else ("x" if "x" in names else names[0])
        sheet = {}
        for n in names:   # coefficients that already have a number on the sheet
            v = env.get(n)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and not (n == "e" and v == math.e):
                sheet[n] = format_number(float(v))
        models.append({"label": label, "id": item_id, "names": names, "xvar": xv, "sheet": sheet,
                       "trig": bool(expr.has(__import__("sympy").sin) or expr.has(__import__("sympy").cos))})
    vecs = [[n, len(env[n])] for n in fit_data_vectors(env)]
    return json.dumps({"models": models, "vectors": vecs}, ensure_ascii=False)


def fit_run(req_json):
    """Fit. req: model (index), xvar, params [names], guesses [texts], xdata, ydata. Needs numpy + scipy."""
    req = json.loads(req_json)
    env = _last_env
    cand = _fit["cands"][int(req["model"])]
    params, guesses, fixed = [], [], {}
    for n, g in zip(req.get("params", []), req.get("guesses", [])):
        try:
            guesses.append(float(safe_eval(str(g).replace("^", "**"), {"__builtins__": {}}, {"pi": math.pi, "e": math.e})))
        except Exception:
            return json.dumps({"error": f"The start value of {n} is not a number."})
        params.append(n)
    for n in [sym.name for sym in cand[3].free_symbols]:
        if n not in params and n != req["xvar"] and isinstance(env.get(n), (int, float)):
            fixed[n] = float(env[n])
    try:
        res = run_curve_fit(cand[3], req["xvar"], params, guesses, fixed, env.get(req["xdata"]), env.get(req["ydata"]))
    except SolveError as exc:
        return json.dumps({"error": str(exc)})
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": f"The fit failed: {exc}"})
    res.update(model=int(req["model"]), xvar=req["xvar"], xdata=req["xdata"], ydata=req["ydata"])
    _fit["result"] = res
    fin = lambda v: v if isinstance(v, float) and math.isfinite(v) else None
    return json.dumps({"values": res["values"], "errors": {k: fin(v) for k, v in res["errors"].items()},
                       "r2": fin(res["r2"]), "rmse": fin(res["rmse"]), "n": res["n"], "improved": res["improved"]})


def fit_insert(want_fn, want_plot, below_y):
    """Write the fitted coefficients under the model box (pushing what is below down), optionally
    the fitted function and a plot of data + fit. Returns {view, ids}."""
    res = _fit["result"]
    if res is None:
        return json.dumps({"error": "Fit first."})
    label, root, out_name, expr, fn_args = _fit["cands"][res["model"]]
    model_id = _fit["ids"][res["model"]]
    model = next((it for it in _items if it["_id"] == model_id), None)
    x = model.get("x", 60) if model else 60
    seqs = [(build_value_seq(n, v), 40) for n, v in res["values"].items()]
    fit_name = None
    if want_fn or want_plot:
        fit_name = f"{out_name}_fit" if "_" not in out_name else f"{out_name}fit"
        taken, base, k = set(_last_env), fit_name, 2
        while fit_name in taken:
            fit_name = f"{base}{k}"
            k += 1
        seqs.append((build_function_seq(fit_name, [res["xvar"]], expr), 60))
    top = int(round((below_y + 10) / 10.0) * 10)
    plot_h = PLOT_DEFAULTS["height"] + 30 if (want_plot and fit_name) else 0
    total = sum(h for _s, h in seqs) + plot_h
    for o in [o for o in _items if _item_xy(o)[1] >= top]:   # make room
        x0, y0 = _item_xy(o)
        move_item(o["_id"], x0, y0 + total)
    ids, y = [], top
    for seq, h in seqs:
        nid = _new_id()
        _items.append({"_id": nid, "type": "math", "x": x, "y": y})
        _roots[nid] = seq
        ids.append(nid)
        y += h
    if plot_h:
        x0, x1 = res["x_range"]
        y0, y1 = res["y_range"]
        dx, dy = (x1 - x0) * 0.08 or 1.0, (y1 - y0) * 0.12 or 1.0
        nid = _new_id()
        it = {"_id": nid, "type": "plot", "x": (794 - PLOT_DEFAULTS["width"]) // 2, "y": y}
        it.update({k: (dict(v) if isinstance(v, dict) else v) for k, v in PLOT_DEFAULTS.items()})
        it.update(title=f"Curve fit of {res['ydata']} vs {res['xdata']}", func_expr=fit_name,
                  discrete_data=f"{res['xdata']}, {res['ydata']}", x_title=res["xdata"], y_title=res["ydata"],
                  x_min=float(f"{x0 - dx:.4g}"), x_max=float(f"{x1 + dx:.4g}"),
                  y_min=float(f"{y0 - dy:.4g}"), y_max=float(f"{y1 + dy:.4g}"))
        _items.append(it)
        ids.append(nid)
    return json.dumps({"view": json.loads(view()), "ids": ids})


# ----------------------------------------------------------------------------
# Linear text <-> math tree  (stand-in for the 2D editor in this first version)
#   P = 4'kW        t = Q/P = 'h      c_p = 4.18'kJ/('kg*'K)
#   x^2   sqrt(x)   (a+b)/c   x_{in}   rho  (Greek names)   q == h*A*(T_s - T_a)
# ----------------------------------------------------------------------------

class _ParseError(ValueError):
    pass


_UNIT_CHARS = set("°µμΩ%‰")


def _is_name_char(c):
    return c.isalnum() or c in _UNIT_CHARS


def text_to_nodes(text):
    s = text.strip()
    pos = [0]

    def peek(k=0):
        i = pos[0] + k
        return s[i] if i < len(s) else ""

    def skip_ws():
        while peek() and peek().isspace():
            pos[0] += 1

    def read_word():
        st = pos[0]
        while peek() and (peek().isalpha() or (pos[0] > st and peek().isdigit())):
            pos[0] += 1
        return s[st:pos[0]]

    def letters(word):
        """Characters of a name; Greek names become letters: rho, DeltaT, theta1."""
        if word in GREEK_AUTOCOMPLETE:
            word = GREEK_AUTOCOMPLETE[word]
        else:
            for g in sorted(GREEK_AUTOCOMPLETE, key=len, reverse=True):
                rest = word[len(g):]
                if word.startswith(g) and rest and (rest[0].isupper() or rest[0].isdigit()):
                    word = GREEK_AUTOCOMPLETE[g] + rest
                    break
        return [{"t": "char", "v": c} for c in split_letters(word)]

    def group():
        """Argument of ^ _ / : (…) or {…} (contents), else one operand."""
        skip_ws()
        if peek() in "({":
            close = ")" if peek() == "(" else "}"
            pos[0] += 1
            inner = seq(close)
            if peek() != close:
                raise _ParseError(f"missing '{close}'")
            pos[0] += 1
            return inner
        if peek() == "-":
            pos[0] += 1
            return [{"t": "char", "v": "-"}] + group()
        return operand()

    def operand():
        """One atom with any ^/_ right after it (no operators)."""
        skip_ws()
        c = peek()
        if not c:
            raise _ParseError("something is missing at the end")
        out = []
        if c.isdigit() or (c == "." and peek(1).isdigit()):
            while peek() and (peek().isdigit() or peek() == "."):
                out.append({"t": "char", "v": peek()})
                pos[0] += 1
        elif c == "'":
            pos[0] += 1
            st = pos[0]
            while peek() and _is_name_char(peek()):
                pos[0] += 1
            out.append({"t": "unit", "v": s[st:pos[0]]})
        elif c.isalpha():
            word = read_word()
            if word == "sqrt" and peek() == "(":
                out.append({"t": "sqrt", "rad": group(), "deg": None})
            else:
                out += letters(word)
                if peek() == "(":   # f(x), sin(x)
                    out.append({"t": "paren", "in": group()})
        elif c == "√":
            pos[0] += 1
            out.append({"t": "sqrt", "rad": group(), "deg": None})
        elif c == "(":
            pos[0] += 1
            inner = seq(")")
            if peek() != ")":
                raise _ParseError("missing ')'")
            pos[0] += 1
            out.append({"t": "paren", "in": inner})
        else:
            raise _ParseError(f"unexpected '{c}'")
        while peek() in ("_", "^") and peek():
            op = peek()
            pos[0] += 1
            if op == "_":
                skip_ws()
                if peek() in "({":
                    arg = group()
                else:
                    st = pos[0]
                    while peek() and peek().isalnum():
                        pos[0] += 1
                    arg = letters(s[st:pos[0]]) if s[st:pos[0]] else []
                    if not arg:
                        raise _ParseError("nothing after '_'")
                out.append({"t": "sub", "sub": arg})
            else:
                out.append({"t": "sup", "exp": group()})
        return out

    def unwrap(nodes):
        return nodes[0]["in"] if len(nodes) == 1 and nodes[0]["t"] == "paren" else nodes

    def seq(close=None):
        items = []
        last_operand = []   # nodes of the operand just read (for '/')
        while True:
            skip_ws()
            c = peek()
            if not c or (close and c == close):
                return items
            two = s[pos[0]:pos[0] + 2]
            if two in ("==", "<=", ">=", "!=", ":="):
                tok = {"<=": "≤", ">=": "≥", "!=": "≠", ":=": "="}.get(two, two)
                items.append({"t": "char", "v": tok})
                pos[0] += 2
                last_operand = []
            elif c in "+-=<>,≤≥≠[]":   # [ ] hold vectors: [1, 2, 3]
                items.append({"t": "char", "v": c})
                pos[0] += 1
                last_operand = []
            elif c in "*·":
                items.append({"t": "char", "v": "·"})
                pos[0] += 1
                last_operand = []
            elif c == "/":
                pos[0] += 1
                if not last_operand:
                    raise _ParseError("'/' needs something before it")
                del items[len(items) - len(last_operand):]
                den = unwrap(group())
                frac = {"t": "frac", "num": unwrap(last_operand), "den": den}
                items.append(frac)
                last_operand = [frac]
            else:
                # operands written next to each other (25'W, 4S, 2x) form one operand for '/'
                op = operand()
                items += op
                last_operand = last_operand + op

    nodes = seq()
    if pos[0] < len(s):
        raise _ParseError(f"unexpected '{s[pos[0]]}'")
    return nodes


def nodes_to_text(nodes):
    out = []
    for n in nodes:
        t = n.get("t")
        if t == "char":
            v = n["v"]
            if v in ("=", ":=", "==", "+", "-", "<", ">", "≤", "≥", "≠"):
                out.append(f" {'=' if v == ':=' else v} ")
            elif v in ("·", "*"):
                out.append("*")
            elif v == ",":
                out.append(", ")
            else:
                out.append(v)
        elif t == "unit":
            out.append("'" + n["v"])
        elif t == "frac":
            out.append(f"{_wrap(n['num'])}/{_wrap(n['den'])}")
        elif t == "sup":
            out.append("^" + _wrap(n["exp"]))
        elif t == "sub":
            txt = nodes_to_text(n["sub"])
            out.append("_" + (txt if txt.isalnum() else "{" + txt + "}"))
        elif t == "sqrt":
            out.append(f"sqrt({nodes_to_text(n['rad'])})")
        elif t == "paren":
            out.append(f"({nodes_to_text(n['in'])})")
        else:
            raise _ParseError("sums and integrals can't be edited as text yet")
    return "".join(out).strip()


def _wrap(nodes):
    """Text of a fraction part or exponent, in ( ) unless it is a single operand."""
    txt = nodes_to_text(nodes)
    simple = bool(nodes) and all(
        n.get("t") in ("unit", "sup", "sub", "paren", "sqrt")
        or (n.get("t") == "char" and (n["v"].isalnum() or n["v"] == "."))
        for n in nodes)
    return txt if simple else f"({txt})"


# ----------------------------------------------------------------------------
# 2D editor support (the page edits the math tree itself and sends it here)
# ----------------------------------------------------------------------------

def set_math_ast(item_id, ast_json, x=60, y=60):
    """Store the tree of the math box being edited (item_id 0 = new box at x, y) and
    re-evaluate the sheet. Returns {view, id}."""
    nodes = json.loads(ast_json)
    if not item_id:
        item_id = _new_id()
        _items.append({"_id": item_id, "type": "math", "x": int(x), "y": int(y)})
    _roots[item_id] = deserialize_math_seq(nodes)
    _editing[0] = item_id
    return json.dumps({"view": json.loads(view()), "id": item_id})


def finish_math_edit(item_id):
    """Typing in a box ended: evaluate it normally; an empty box is removed."""
    _editing[0] = 0
    if item_id and item_id in _roots and not _roots[item_id].items:
        return delete_item(item_id)
    return view()


def unit_info(name):
    """Spelling of a typed unit as stored (ohm -> Ω, degC -> °C) and whether it is known."""
    norm = normalize_unit_name(name) if name else name
    return json.dumps({"name": norm, "known": bool(norm) and unit_is_known(norm)})


def parse_text(text):
    """Linear text (pasted) -> math tree nodes, or {error}."""
    try:
        return json.dumps({"nodes": text_to_nodes(text)})
    except _ParseError as exc:
        return json.dumps({"error": str(exc)})


def math_text(item_id):
    try:
        return json.dumps({"text": nodes_to_text(serialize_math_seq(_roots[item_id]))})
    except _ParseError as exc:
        return json.dumps({"error": str(exc)})


def set_math(item_id, text, x=60, y=60):
    """Replace a math box's content (item_id 0 = new box at x, y). Returns {view, id} or {error}."""
    try:
        nodes = text_to_nodes(text)
    except _ParseError as exc:
        return json.dumps({"error": str(exc)})
    if not nodes:
        if item_id:
            delete_item(item_id)
        return json.dumps({"view": json.loads(view()), "id": 0})
    if not item_id:
        item_id = _new_id()
        _items.append({"_id": item_id, "type": "math", "x": int(x), "y": int(y)})
    _roots[item_id] = deserialize_math_seq(nodes)
    return json.dumps({"view": json.loads(view()), "id": item_id})


def set_text(item_id, text, style="normal", x=60, y=60):
    if not item_id:
        item_id = _new_id()
        x = HEADING_X.get(style, x) if style in HEADING_X else x
        _items.append({"_id": item_id, "type": "text", "x": int(x), "y": int(y), "style": style})
    it = _find(item_id)
    if not text.strip():
        delete_item(item_id)
        item_id = 0
    else:
        it["text"] = text
        it["style"] = style
    return json.dumps({"view": json.loads(view()), "id": item_id})


HEADING_X = {"title": 40, "subtitle": 40, "heading1": 40, "heading2": 60, "heading3": 80}


def move_item(item_id, x, y):
    it = _find(item_id)
    if "x1" in it:
        x0, y0 = _item_xy(it)
        dx, dy = x - x0, y - y0
        for k in ("x1", "x2"):
            it[k] = round(it[k] + dx, 1)
        for k in ("y1", "y2"):
            it[k] = round(it[k] + dy, 1)
    else:
        it["x"], it["y"] = int(x), int(y)
    return view()


def delete_item(item_id):
    if _editing[0] == item_id:
        _editing[0] = 0
    it = _find(item_id)
    _items.remove(it)
    _roots.pop(item_id, None)
    return view()


# ----------------------------------------------------------------------------
# Solver (needs sympy, loaded by the page on first use)
# ----------------------------------------------------------------------------

def unknowns(item_id):
    try:
        return json.dumps({"vars": equation_unknowns(_roots[item_id], _last_env)})
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


def solve(item_id, var, below_y):
    """Solve an equation box for var; put 'var = …' box(es) at below_y, pushing lower items down."""
    it = _find(item_id)
    try:
        sols, numeric = solve_equation(_roots[item_id], var, _last_env)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})
    if not sols:
        return json.dumps({"error": f"No solution for {var} was found."})
    names = [var] if len(sols) == 1 else [f"{var}_{i + 1}" for i in range(len(sols))]
    top = int(round((below_y + 10) / 10) * 10)
    step = 40
    shift = step * len(sols)
    for other in _items:
        if other is not it and _item_xy(other)[1] >= top:
            move_item(other["_id"], _item_xy(other)[0], _item_xy(other)[1] + shift)
    new_ids = []
    for k, (nm, sol) in enumerate(zip(names, sols)):
        seq = build_solution_seq(nm, sol)
        seq.append(CharNode("="))
        nid = _new_id()
        _items.append({"_id": nid, "type": "math", "x": it.get("x", 60), "y": top + k * step})
        _roots[nid] = seq
        new_ids.append(nid)
    _recalc()
    for nid in new_ids:   # show the value only when everything it needs is known above it
        n = _find(nid)
        if n.get("_error") or n.get("_result") in (None, "?"):
            _roots[nid].items.pop()
    msg = (f"{var} could not be rearranged symbolically, so it was solved numerically "
           "using the current values on the sheet.") if numeric else ""
    return json.dumps({"view": json.loads(view()), "ids": new_ids, "info": msg})
