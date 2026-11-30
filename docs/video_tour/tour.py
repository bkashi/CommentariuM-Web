"""CommentariuM quick-tour video.

Render:  python3 tour.py "<output>.mp4"   (about 2 minutes; nothing appears on screen)
"""
import os
import sys
OUT = sys.argv[1] if len(sys.argv) > 1 else "tour.mp4"   # read before rec resets sys.argv
from rec import *
import math, cairo

r = Recorder(OUT)
# What the narrator says for each caption (keyed by how the caption starts)
r.spoken = {
    "A worksheet is a stack": "A worksheet is a stack of A4 pages. On the left are the menus and the table of "
                              "contents. On the right, math symbols and units.",
    "Start with a title": "Start with a title. Click the text box, and type.",
    "Click anywhere on the page": "Click anywhere on the page, and type. An equals sign defines a variable, "
                                  "and an apostrophe starts a unit.",
    "Press Enter for the next": "Press Enter for the next line. Greek letters are typed by name, so r, h, o "
                                "becomes rho. A slash makes a fraction, and an underscore a subscript.",
    "End with": "End with an equals sign to see the result. Write a unit after it, to show the result in that unit.",
    "Everything recalculates": "Everything recalculates live. Units are checked and converted for you.",
    "Change an input": "Change an input, and every result below it updates.",
    "Write an equation with": "For an equation, use a double equals sign. Then right click it, and choose "
                              "Solve for.",
    "The rearranged equation": "The rearranged equation is placed below it. Symbolic when possible, numeric "
                               "otherwise. Substitute replaces a variable, using another equation.",
    "Define a function": "Define a function, such as f of x. Then choose Insert, Plot.",
    "Double-click the plot": "Double click the plot for its options: functions, data, limits, scales, and "
                             "axis titles.",
    "Axis titles are typeset": "Axis titles are typeset as math, with subscripts, superscripts and Greek "
                               "letters, and a live preview.",
    "Plots can show": "Plots can show several functions and data series, on linear or logarithmic axes.",
    "Insert ▸ Drawing": "Insert, Drawing, gives a sketch area with lines, arrows, shapes, text, and "
                        "electrical symbols.",
    "Pick a tool": "Pick a tool from the strip under the drawing, and drag on the canvas.",
    "Text, colours": "Add text, colours, fills and line thicknesses. Pictures can be pasted in too.",
        "Got a graph only": "Got a graph only as a picture? Paste it onto the sheet, and open the Plot Digitizer.",
    "Calibrate the axes": "Calibrate the axes. Click two points on each axis, and type their values.",
    "Then click along": "Then click along the curve.",
    "Insert into Sheet adds the points": "Insert into Sheet adds the points as a table.",
    "To fit a curve": "To fit a curve, write the model on the sheet, with the coefficients as plain letters.",
    "Curve Fit finds": "Curve Fit finds the coefficients. A rough start value helps with a nonlinear model.",
    "Press Fit, and the": "Press Fit, and the coefficients appear, with the quality of the fit.",
    "The fitted function goes": "The fitted function goes on the sheet, and the plot shows the digitized "
                                "points, together with the fitted curve.",
    "<b>Thermal calculators</b>": "There are thermal calculators. One for the spreading resistance of a heat "
                                  "source on a plate,",
    "… and contact": "and one for the contact resistance of two rough surfaces, clamped together.",
    "<b>Fluid Properties</b>": "Fluid Properties, and a Unit Converter, insert values with units into the sheet.",
    "Headings are numbered": "Headings are numbered automatically, and they build the table of contents.",
    "The table of contents and": "The table of contents and the list of figures update by themselves. "
                                 "Click an entry, to jump there.",
    "Save worksheets": "Save your worksheet with Control S, and export all pages to a PDF with Control E. "
                       "Control C and Control V copy objects, and Control Z undoes.",
}
r.mw.recent_files = []            # keep your own file names out of the video
r.mw._rebuild_recent_files_submenu()


def snap(name):
    if os.environ.get("TOUR_SNAPS"):   # stills for checking the video
        r.render().write_to_png(f"snap_{name}.png")

c = r.canvas
c.set_zoom(1.0)
pump(0.3)


def find_entries(root):
    out = []

    def walk(w):
        if isinstance(w, Gtk.Entry):
            out.append(w)
        if isinstance(w, Gtk.Container):
            for ch in w.get_children():
                walk(ch)
    walk(root)
    return out


def find_button(root, label_part):
    hits = []

    def walk(w):
        lbl = (w.get_label() or "").replace("gtk-", "").replace("_", "").lower() if isinstance(w, Gtk.Button) else ""
        if isinstance(w, Gtk.Button) and label_part.lower() in lbl:
            hits.append(w)
        if isinstance(w, Gtk.Container):
            for ch in w.get_children():
                walk(ch)
    walk(root)
    exact = [h for h in hits if (h.get_label() or "").replace("gtk-", "").replace("_", "").lower() == label_part.lower()]
    return (exact or hits)[0]


def wcenter(w):
    a = w.get_allocation()
    return r.widget_xy(w, a.width / 2.0, a.height / 2.0)


def open_menu_button(label):
    mb = find_button(r.root, label)
    x, y = wcenter(mb)
    r.click(x, y, sec=0.6)
    a = mb.get_allocation()
    bx, by = r.widget_xy(mb, 0, a.height)
    r.open_menu(mb.get_popup(), bx, by + 2)


def math_box_at(lx, ly, text, frames=2):
    """Click the page at (lx, ly) and type a math box there."""
    x, y = r.sheet_xy(lx, ly)
    r.click(x + 4, y + 4, sec=0.5)
    for b in c.boxes:
        if getattr(b, "editing", False):
            b.stop_editing()
    c.select_box(None)
    c.set_sheet_cursor(lx, ly)
    r.frame(2)
    r.type(text, frames=frames)


def finish_typing():
    r.key("Escape", frames=0)
    for b in c.boxes:
        if getattr(b, "editing", False):
            b.stop_editing()
    c.select_box(None)
    c.recalculate_worksheet()
    r.frame(1)


def below(boxes, gap=30):
    return int(math.ceil((max(b.y + b.logical_h for b in boxes) + gap) / 10.0) * 10)


def last_math(pred=lambda b: True):
    ms = [b for b in c.boxes if isinstance(b, cm.MathBox) and not b.is_empty() and pred(b)]
    return ms[-1]


def drag_in_drawing(db, x1, y1, x2, y2, sec=0.8, shift=False):
    """Drag from drawing point (x1, y1) to (x2, y2) with the current tool."""
    z = c.zoom
    P = db.PAD
    wx = lambda ax: (P + ax) * z
    fx, fy = r.box_xy(db, P + x1, P + y1)
    r.move(fx, fy, 0.5)
    db.on_button_press(db, mouse_event("press", wx(x1), wx(y1)))
    r.ripple = [r.px, r.py, 0, False]
    n = max(2, int(sec * FPS))
    for i in range(1, n + 1):
        t = ease(i / n)
        ax, ay = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        db.on_motion_notify(db, mouse_event("motion", wx(ax), wx(ay), state=Gdk.ModifierType.BUTTON1_MASK))
        r.px, r.py = r.box_xy(db, P + ax, P + ay)
        r.frame()
    db.on_button_release(db, mouse_event("release", wx(x2), wx(y2)))
    r.frame(3)


def strip_pick(db, key, *path):
    """Click a drop-down button of the drawing's tool strip and pick from its list."""
    z = c.zoom
    for k, _lbl, (bx, by, bw, bh) in db._strip_buttons:
        if k == key:
            break
    cx, cy = r.box_xy(db, bx + bw / 2, by + bh / 2)
    r.click(cx, cy, sec=0.5)
    db.on_button_press(db, mouse_event("press", (bx + bw / 2) * z, (by + bh / 2) * z))
    db.on_button_release(db, mouse_event("release", (bx + bw / 2) * z, (by + bh / 2) * z))
    mx, my = r.box_xy(db, bx, by + bh)
    r.show_pending_menu(mx, my + 2)
    r.pick(*path)
    r.frame(3)


# =====================================================================================
# 0. Title
# =====================================================================================
banner_card(r, 3.0, subtitle="Quick Tour",
            voice="Welcome to Commentarium, for engineering calculations on A4 pages. "
                  "Here is a quick tour of the main tools.")

# =====================================================================================
# 1. The worksheet
# =====================================================================================
c.new_worksheet()
pump(0.2)
r.px, r.py = 900, 450
r.chapter = "The worksheet"
r.say("A worksheet is a stack of A4 pages. The left pane has the menus and the table of contents; "
      "the right pane has math symbols and units.")
r.hold(3.5)
tb = c.boxes[0]
r.move(*r.box_xy(tb, 200, 40), sec=0.6)
r.say("Start with a title: click a text box and type.")
for _ in range(len(tb.text)):
    r.key("BackSpace", frames=1)
r.type("Water Heater Sizing", frames=2)
r.hold(0.8)
tb.stop_editing()
c.select_box(None)

# =====================================================================================
# 2. Math with units
# =====================================================================================
r.chapter = "Math & units"
r.say("Click anywhere on the page and type. <b>=</b> defines a variable; a quote <b>'</b> starts a unit.")
math_box_at(60, 140, "V=200'L")
r.hold(0.6)
r.say("Press Enter for the next line. Greek letters by name: <b>rho</b> → ρ. "
      "<b>/</b> makes a fraction, <b>_</b> a subscript.")
r.type("\nrho=1000'kg/'m^3", frames=2)
r.type("\nc_p", frames=2)
r.type("=4.19'kJ/('kg*'K)", frames=2)
r.type("\nDelta T=45'K", frames=2)
r.type("\nP=3'kW", frames=2)
r.hold(0.5)
r.say("End with <b>=</b> to see the result. Write a unit after it to show the result in that unit.")
r.type("\nQ=V*rho*c_p", frames=2)
r.type("*Delta T='kWh", frames=2)
r.hold(1.0)
r.type("\nt=Q/P", frames=2)
r.type("='h", frames=2)
finish_typing()
snap("s2_math")
r.say("Everything recalculates live: units are checked and converted for you.", 3.5)

# change a value: everything updates
vb = [b for b in c.boxes if isinstance(b, cm.MathBox) and cm.seq_to_plain_text(b.root).startswith("P")][0]
r.say("Change an input and every result below updates.")
x, y = r.box_xy(vb, vb.logical_w - 6, vb.logical_h / 2)
r.click(x, y, sec=0.6)
c.select_box(vb)
vb.start_editing()
vb.cursor_seq = vb.root
unit_i = next(i for i, n in enumerate(vb.root.items) if isinstance(n, cm.UnitNode))
vb.cursor_idx = unit_i
r.frame(4)
r.key("BackSpace", frames=4)
r.type("4", frames=4)
finish_typing()
snap("s2b_changed")
r.hold(2.5)

# =====================================================================================
# 3. Equation solving
# =====================================================================================
r.chapter = "Equation solving"
r.say("Write an equation with <b>==</b>, then right-click it → <b>Solve for</b>.")
y_eq = below([b for b in c.boxes if isinstance(b, cm.MathBox) and not b.is_empty()], 40)
math_box_at(60, y_eq, "q==h*A*(T_s", frames=2)
r.type("-T_a", frames=2)
finish_typing()
r.hold(0.6)
qb = last_math(lambda b: b.y >= y_eq)
x, y = r.box_xy(qb, qb.logical_w * 0.5, qb.logical_h * 0.5)
r.move(x, y, 0.6)
r.ripple = [r.px, r.py, 0, True]
qb.on_button_press(qb, mouse_event("press", qb.logical_w * 0.5 * c.zoom, qb.logical_h * 0.5 * c.zoom, button=3))
r.show_pending_menu()
r.pick("Solve for", "Ts", sec=0.5)
pump(0.3)
r.hold(0.6)
snap("s3_solve")
r.say("The rearranged equation is placed below — symbolic when possible, numeric otherwise. "
      "<b>Substitute</b> replaces a variable using another equation.", 4.5)

# =====================================================================================
# 4. Functions and plots
# =====================================================================================
r.chapter = "Plots"
y_f = below([b for b in c.boxes if isinstance(b, cm.MathBox) and not b.is_empty()], 40)
scroll_to(r, y_f - 260, sec=1.0)
r.say("Define a function, e.g. <b>f(x) = …</b> — then Insert ▸ Plot.")
math_box_at(60, y_f, "f(x)=sin(x)*exp(-x/8", frames=2)
r.type(")", frames=2)
finish_typing()
r.hold(0.5)
c.select_box(None)
fb = last_math()
c.set_sheet_cursor(60, below([fb], 20))
open_menu_button("Insert")
r.pick("Plot")
pb = [b for b in c.boxes if isinstance(b, cm.PlotBox)][-1]
c.select_box(None)
r.hold(1.0)
scroll_to(r, pb.y - 120, sec=0.8)
r.say("Double-click the plot for its options: functions, data, limits, scales and axis titles.")


def plot_dialog(dlg):
    root = r.dialog[4]
    ents = find_entries(root)
    by_text = {e.get_text(): e for e in ents}
    by_ph = {e.get_placeholder_text(): e for e in ents if e.get_placeholder_text()}
    r.frame(8)

    def set_entry(e, text):
        x, y = wcenter(e)
        r.click(x, y, sec=0.45)
        r.type_entry(e, text, frames=1)
    set_entry(by_text["Sine wave"], "Damped oscillation")
    set_entry(by_text["f; g"], "f")
    set_entry(by_text["-6.0"], "0")
    set_entry(by_text["6.0"], "30")
    set_entry(by_text["-1.5"], "-1")
    set_entry(by_text["1.5"], "1")
    r.say("Axis titles are typeset as math: <b>_</b> subscript, <b>^</b> superscript, Greek by name "
          "— with a live preview.")
    set_entry(by_ph["e.g. Time t [s]"], "Time t [s]")
    set_entry(by_ph["e.g. ΔT_{in} [°C]"], "Displacement x_1 [mm]")
    r.hold(1.5)
    btn = find_button(root, "Apply")
    r.click(*wcenter(btn), sec=0.5)
    return Gtk.ResponseType.OK


r.dialog_scripts.append(plot_dialog)
x, y = r.box_xy(pb, 230, 140)
r.click(x, y, sec=0.6)
r.frame(2)
pb.open_config_dialog()
c.select_box(None)
pump(0.2)
snap("s4_plot")
r.say("Plots can show several functions and data series, on linear or log axes.", 3.0)

# =====================================================================================
# 5. Drawings
# =====================================================================================
r.chapter = "Drawings"
c.set_sheet_cursor(60, below([pb], 30))
scroll_to(r, below([pb], 30) - 60, sec=1.0)
r.say("Insert ▸ Drawing gives a sketch area with lines, arrows, shapes, text and electrical symbols.")
open_menu_button("Insert")
r.pick("Drawing")
db = [b for b in c.boxes if isinstance(b, cm.DrawingBox)][-1]
scroll_to(r, db.y - 60, sec=0.5)
r.frame(6)
strip_pick(db, "dd:shape", "Rectangle")
drag_in_drawing(db, 40, 40, 170, 200)
strip_pick(db, "dd:fill", "Blue")
strip_pick(db, "dd:fill", "Light")
r.say("Pick a tool from the strip under the drawing and drag on the canvas.")
strip_pick(db, "dd:shape", "Resistor")
drag_in_drawing(db, 230, 120, 330, 120)
strip_pick(db, "dd:line", "Line")
drag_in_drawing(db, 170, 120, 230, 120, sec=0.5)
strip_pick(db, "dd:line", "Arrow")
drag_in_drawing(db, 360, 60, 285, 105, sec=0.6)


def text_dialog(dlg):
    ent = find_entries(r.dialog[4])[0]
    r.frame(4)
    r.type_entry(ent, "Tank 200 L", frames=2)
    r.hold(0.5)
    return Gtk.ResponseType.OK


r.say("Text, colours, fills, thicknesses — and pictures can be pasted in too.")
strip_pick(db, "dd:shape", "Text")
r.dialog_scripts.append(text_dialog)
z = c.zoom
tx, ty = 62, 112
r.move(*r.box_xy(db, db.PAD + tx, db.PAD + ty), 0.5)
r.ripple = [r.px, r.py, 0, False]
db.on_button_press(db, mouse_event("press", (db.PAD + tx) * z, (db.PAD + ty) * z))
db.on_button_release(db, mouse_event("release", (db.PAD + tx) * z, (db.PAD + ty) * z))
pump(0.3)
r.frame(4)
r.move(r.px + 260, r.py + 120, 0.6)   # out of the way of the new text
snap("s5_drawing_edit")
db.stop_editing()
c.select_box(None)
r.hold(2.0)
snap("s5_drawing")

# =====================================================================================
# 6. Digitize a graph, fit a model to the points; quick mentions of the other tools
# =====================================================================================
r.chapter = "Digitize & fit"
# a picture of the plot above, as if it came from a datasheet or a paper
surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(pb.logical_w), int(pb.logical_h))
pcr = cairo.Context(surf)
pcr.set_source_rgb(1, 1, 1)
pcr.paint()
pb.draw_content(pcr, cm.THEMES["print"], for_export=True)
plot_pic = Gdk.pixbuf_get_from_surface(surf, 0, 0, surf.get_width(), surf.get_height())

# where data values sit in that picture (PlotBox layout with both axis titles)
PAD_L, PAD_R, PAD_T, PAD_B = 52.0 + 18.0, 18.0, 24.0, 54.0 + 18.0
P_W = pb.plot_w - PAD_L - PAD_R
P_H = pb.plot_h - PAD_T - PAD_B


def pic_x(x):
    return PAD_L + (x - pb.x_min) / (pb.x_max - pb.x_min) * P_W


def pic_y(y):
    return PAD_T + (pb.y_max - y) / (pb.y_max - pb.y_min) * P_H


y_t = below([db], 40)
scroll_to(r, y_t - 60, sec=0.8)
r.say("Got a graph only as a picture? Paste it onto the sheet.")
pic_box = c.create_image_box(plot_pic, x=60, y=y_t, width=380)
c.select_box(pic_box)
r.move(*r.box_xy(pic_box, 190, 110), 0.6)
r.hold(1.0)
c.set_sheet_cursor(60, below([pic_box], 30))


def digitizer_script(dlg):
    area = dlg.area
    r.frame(6)

    def click_img(ix, iy, sec=0.45):
        ex, ey = ix * dlg.view_zoom, iy * dlg.view_zoom
        r.click(*r.widget_xy(area, ex, ey), sec=sec)
        dlg._on_press(area, mouse_event("press", ex, ey))
        dlg._on_release(area, mouse_event("release", ex, ey))
        r.frame(1)

    r.say("Calibrate the axes: click two points on each axis, and type their values.")
    cal = {"X1": (pic_x(0), pic_y(-1)), "X2": (pic_x(30), pic_y(-1)),
           "Y1": (pic_x(0), pic_y(-1)), "Y2": (pic_x(0), pic_y(1))}
    vals = {"X1": "0", "X2": "30", "Y1": "-1", "Y2": "1"}
    for k in dlg.CAL_KEYS:
        dlg._set_mode(k)
        click_img(*cal[k])
        ent = dlg.cal_val[k]
        r.move(*wcenter(ent), 0.35)
        r.type_entry(ent, vals[k], frames=2)
    dlg._set_mode("points")
    r.say("Then click along the curve.")
    for x in (0.6, 1.6, 3.2, 4.7, 6.3, 7.9, 9.4, 11.0, 12.6, 14.1, 15.7, 17.3, 19.0, 22.0, 25.0, 28.5):
        click_img(pic_x(x), pic_y(math.sin(x) * math.exp(-x / 8)), sec=0.3)
    snap("s6_digitized")
    dlg.want_plot.set_active(False)
    r.say("Insert into Sheet adds the points as a table.")
    btn = find_button(r.dialog[4], "Insert into Sheet")
    r.click(*wcenter(btn), sec=0.5)
    return dlg.RESP_INSERT


r.dialog_scripts.append(digitizer_script)
open_menu_button("Tools")
r.pick("Plot Digitizer")
pump(0.2)
c.select_box(None)
tbl = [b for b in c.boxes if isinstance(b, cm.TableBox)][-1]
scroll_to(r, tbl.y - 80, sec=0.8)
r.hold(1.0)

r.say("To fit a curve, write the model on the sheet, with the coefficients as plain letters.")
math_box_at(320, tbl.y, "y=a*sin(b*x)*exp(-x/c", frames=2)
r.type(")", frames=2)
finish_typing()
model_box = last_math()
r.hold(0.8)


def fit_script(dlg):
    root = r.dialog[4]
    combos = []

    def walk(w):
        if isinstance(w, Gtk.ComboBoxText):
            combos.append(w)
        if isinstance(w, Gtk.Container):
            for ch in w.get_children():
                walk(ch)
    walk(root)
    for model in combos:
        m = model.get_model()
        items = [m[i][0] for i in range(len(m))]
        if any("=" in t for t in items):
            for i, t in enumerate(items):
                if t.replace(" ", "").startswith("y=a"):
                    model.set_active(i)
                    break
    r.frame(8)
    r.say("Curve Fit finds the coefficients. A rough start value helps a nonlinear model.")
    starts = sorted((e for e in find_entries(root) if e.get_text() == "1"),
                    key=lambda e: e.translate_coordinates(root, 0, 0)[1])
    if len(starts) == 3:
        r.click(*wcenter(starts[2]), sec=0.5)
        r.type_entry(starts[2], "5", frames=3)
    fit = find_button(root, "Fit")
    r.click(*wcenter(fit), sec=0.5)

    def results(dlg2):
        r.frame(4)
        snap("s6_fit_results")
        r.say("Press Fit, and the coefficients appear, with the quality of the fit.")
        r.hold(1.0)
        ins = find_button(root, "Insert into Sheet")
        r.click(*wcenter(ins), sec=0.5)
        return dlg.get_response_for_widget(ins)
    r.dialog_scripts.insert(0, results)
    return dlg.get_response_for_widget(fit)


r.dialog_scripts.append(fit_script)
open_menu_button("Tools")
r.pick("Curve Fit")
pump(0.3)
c.select_box(None)
c.recalculate_worksheet()
fit_plot = [b for b in c.boxes if isinstance(b, cm.PlotBox)][-1]
# keep the new plot clear of the (long) data table on the left
c.move_box(fit_plot, min(c.A4_WIDTH - fit_plot.logical_w - 20, tbl.x + tbl.logical_w + 30), fit_plot.y)
pump(0.1)
scroll_to(r, fit_plot.y - 230, sec=1.2)
r.say("The fitted function goes on the sheet, and the plot shows the digitized points with the fitted curve.")
snap("s6_fit_plot")
r.hold(3.0)


def show_tool(caption, sec):
    def script(dlg):
        r.say(caption)
        snap("s6_" + caption[3:12].replace(" ", "_"))
        r.hold(sec)
        return Gtk.ResponseType.CANCEL
    return script


r.chapter = "More tools"
tools = [
    ("Thermal Spreading", "<b>Thermal calculators</b>: spreading resistance of a heat source on a plate …", 3.0),
    ("Thermal Contact", "… and contact resistance of two rough surfaces clamped together.", 3.0),
    ("Fluid Properties", "<b>Fluid Properties</b> and a <b>Unit Converter</b> insert values with units into the sheet.", 3.0),
]
for label, cap, sec in tools:
    r.dialog_scripts.append(show_tool(cap, sec))
    open_menu_button("Tools")
    r.pick(label)
    pump(0.2)
    c.select_box(None)
    r.frame(2)

# =====================================================================================
# 6b. Automatic table of contents and list of figures
# =====================================================================================
r.chapter = "Contents & figures"
toc = r.mw.toc_pane


def add_heading(y, text):
    x0, y0 = r.sheet_xy(60, y)
    r.click(x0 + 4, y0 + 4, sec=0.5)
    c.select_box(None)
    c.set_sheet_cursor(60, y)
    r.frame(2)
    open_menu_button("Insert")
    r.pick("Heading 1")
    r.frame(3)
    r.type(text, frames=2)
    for b in c.boxes:
        if getattr(b, "editing", False):
            b.stop_editing()
    c.select_box(None)
    c.notify_toc_changed()
    pump(0.2)
    r.frame(4)


scroll_to(r, 0, sec=1.0)
r.say("Headings are numbered automatically, and build the table of contents.")
add_heading(130, "Heater energy")
fb_now = [b for b in c.boxes if isinstance(b, cm.MathBox) and cm.seq_to_plain_text(b.root).startswith("f(x)")][0]
scroll_to(r, fb_now.y - 300, sec=1.0)
add_heading(fb_now.y, "Plots and curve fitting")
r.hold(0.8)


def click_row(listbox, index):
    rows = [w for w in listbox.get_children() if isinstance(w, Gtk.ListBoxRow)]
    row = rows[index]
    a = row.get_allocation()
    r.click(*r.widget_xy(row, min(120, a.width / 2), a.height / 2), sec=0.6)
    listbox.emit("row-activated", row)
    pump(0.2)
    r.frame(3)


r.say("The table of contents and the list of figures update by themselves. Click an entry to jump there.")
rows = [w for w in toc.listbox.get_children() if isinstance(w, Gtk.ListBoxRow)]
click_row(toc.listbox, len(rows) - 1)
snap("s6b_toc")
r.hold(1.5)
frows = [w for w in toc.fig_listbox.get_children() if isinstance(w, Gtk.ListBoxRow)]
click_row(toc.fig_listbox, len(frows) - 1)
snap("s6b_figs")
r.hold(1.5)
click_row(toc.fig_listbox, 1)
r.hold(1.5)

# =====================================================================================
# 7. Wrap-up
# =====================================================================================
r.chapter = "Save & share"
scroll_to(r, 0, sec=1.0)
r.say("Save worksheets with Ctrl+S, export all pages to a vector PDF with Ctrl+E. "
      "Ctrl+C / Ctrl+V copy objects; Ctrl+Z undoes.")
open_menu_button("File")
snap("s7_file")
r.hold(3.5)
r.menus = []
r.frame(2)
r.hold(1.0)
r.chapter = None
r.caption = None
banner_card(r, 3.0, voice="That's the quick tour of Commentarium. Thanks for watching.")
r.finish()
