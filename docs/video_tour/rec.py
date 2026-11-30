"""Recording framework: runs CommentariuM offscreen, drives it, renders frames with a
pointer, captions, menus and dialogs, and encodes an MP4 with GStreamer."""
import importlib.util, sys, time, math, os, re, shutil, subprocess, tempfile, wave, array
sys.argv = ["x"]
spec = importlib.util.spec_from_file_location("cm", "/home/bk/CommentariuM/CommentariuM.py")
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)
import gi
gi.require_version("Gst", "1.0")
from gi.repository import Gtk, Gdk, GLib, Gst, Pango, PangoCairo, GdkPixbuf
import cairo

Gst.init(None)
W, H, FPS = 1600, 900, 15
SHOW_CAPTIONS = os.environ.get("TOUR_CAPTIONS") == "1"   # captions still drive the narration

# never touch the user's recent files / settings
cm.MainWindow._add_recent_file = lambda *a, **k: None
for _n in ("_save_recent_files", "_save_settings"):
    if hasattr(cm.MainWindow, _n):
        setattr(cm.MainWindow, _n, lambda *a, **k: None)


def pump(t=0.0):
    end = time.time() + t
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if time.time() >= end:
            break
        time.sleep(0.005)


def ease(t):
    return t * t * (3 - 2 * t)


# Narration: Piper (neural, natural-sounding) when installed, else espeak-ng (robotic).
#   Piper:  python3 -m venv ~/.local/share/commentarium-tts/venv
#           ~/.local/share/commentarium-tts/venv/bin/pip install piper-tts
#           plus a voice model (.onnx + .onnx.json) in ~/.local/share/commentarium-tts/
TTS_DIR = os.path.expanduser("~/.local/share/commentarium-tts")
PIPER = os.path.join(TTS_DIR, "venv", "bin", "piper")
PIPER_VOICE = os.environ.get("TOUR_VOICE", "en_US-ryan-high")
PIPER_MODEL = os.path.join(TTS_DIR, PIPER_VOICE + ".onnx")
PIPER_ARGS = ["--length_scale", "1.08", "--sentence_silence", "0.25"]   # slightly unhurried
ESPEAK_ARGS = ["-v", "en-us+m3", "-s", "150", "-p", "42", "-g", "4"]
if os.path.exists(PIPER) and os.path.exists(PIPER_MODEL):
    VOICE = "piper"
elif shutil.which("espeak-ng"):
    VOICE = "espeak-ng"
else:
    VOICE = None
VOICE_GAP = 0.35                            # seconds of quiet after each sentence


def speakable(text):
    """A caption turned into something espeak reads well (when no spoken text is given)."""
    t = re.sub(r"<[^>]+>", "", text)
    for a, b in (("→", " "), ("▸", " "), ("—", ", "), ("…", ""), ("Ctrl+", "Control "),
                 ("CommentariuM", "Commentarium"), ("e.g.", "for example")):
        t = t.replace(a, b)
    return " ".join(t.split())


class Recorder:
    def __init__(self, out_path):
        self.out_path = out_path
        self.video_path = out_path + ".video.mp4" if VOICE else out_path
        self.voice_dir = tempfile.mkdtemp(prefix="tour_voice_")
        self.voice_clips = []        # (start frame, wav path)
        self.speech_until = 0        # frame where the current sentence ends
        self.spoken = {}             # caption start -> spoken text (set by the script)
        self.mw = cm.MainWindow()
        self.root = self.mw.get_child()
        self.mw.remove(self.root)
        self.off = Gtk.OffscreenWindow()
        self.off.add(self.root)
        self.off.set_size_request(W, H)
        self.off.show_all()
        self.canvas = self.mw.canvas
        self.px, self.py = W * 0.55, H * 0.5
        self.caption = None
        self.chapter = None
        self.menus = []          # [(menu, x, y)] fake popup menus being shown
        self.hl = None           # highlighted menu item
        self.dialog = None       # (offscreen window, title, x, y)
        self.ripple = None
        self.card = None         # full-screen title card painter
        self.nframes = 0
        self._patch()
        pump(0.8)
        self.pipeline = Gst.parse_launch(
            f"appsrc name=src is-live=false format=time "
            f"caps=video/x-raw,format=BGRA,width={W},height={H},framerate={FPS}/1 ! "
            f"videoconvert ! video/x-raw,format=I420 ! "
            f"x264enc speed-preset=medium bitrate=2500 key-int-max=150 ! "
            f"video/x-h264,profile=high ! mp4mux faststart=true ! filesink location=\"{self.video_path}\"")
        self.src = self.pipeline.get_by_name("src")
        self.pipeline.set_state(Gst.State.PLAYING)

    # ---- patches: menus and dialogs never reach the real screen --------------------
    def _patch(self):
        rec = self

        def popup_any(menu, *a, **k):
            rec.pending_menu = menu
        Gtk.Menu.popup_at_pointer = popup_any
        Gtk.Menu.popup_at_rect = popup_any
        Gtk.Menu.popup_at_widget = popup_any
        self.pending_menu = None

        orig_show_all = Gtk.Widget.show_all

        def show_all(w):
            if isinstance(w, Gtk.Dialog):
                ch = w.get_child()
                if ch is not None:
                    orig_show_all(ch)
                return
            orig_show_all(w)
        Gtk.Widget.show_all = show_all
        Gtk.Dialog.show_all = show_all
        Gtk.Window.present = lambda w: None
        self.dialog_scripts = []

        def fake_run(dlg):
            child = dlg.get_child()
            dlg.remove(child)
            ow = Gtk.OffscreenWindow()
            dw, dh = dlg.get_default_size()
            ow.add(child)
            if dw > 0:
                ow.set_size_request(dw, -1)
            orig_show_all(ow)
            pump(0.3)
            aw, ah = ow.get_allocated_width(), ow.get_allocated_height()
            x = int((W - aw) / 2)
            y = int(max(40, (H - ah - 30) / 2 + 15))
            rec.dialog = (ow, dlg.get_title() or "", x, y, child)
            def unexpected(d):
                texts = []

                def walk(w):
                    if isinstance(w, Gtk.Label):
                        texts.append(w.get_text())
                    if isinstance(w, Gtk.Container):
                        for ch in w.get_children():
                            walk(ch)
                walk(child)
                print("UNEXPECTED DIALOG:", d.get_title(), texts)
                return Gtk.ResponseType.CANCEL
            script = rec.dialog_scripts.pop(0) if rec.dialog_scripts else unexpected
            resp = script(dlg)
            rec.dialog = None
            ow.remove(child)
            dlg.add(child)
            return resp
        Gtk.Dialog.run = fake_run

    # ---- geometry helpers ---------------------------------------------------------
    def widget_xy(self, widget, x=0, y=0):
        """Frame coordinates of point (x, y) of a widget (main window or the open dialog)."""
        if self.dialog is not None and widget.is_ancestor(self.dialog[4]) or (self.dialog and widget is self.dialog[4]):
            ow, _t, dx, dy, child = self.dialog
            r = widget.translate_coordinates(child, x, y)
            return (dx + r[0], dy + 28 + r[1]) if r else (dx, dy)
        r = widget.translate_coordinates(self.root, x, y)
        return (r[0], r[1]) if r else (0, 0)

    def box_xy(self, box, lx=0, ly=0):
        z = self.canvas.zoom
        return self.widget_xy(box, lx * z, ly * z)

    def sheet_xy(self, lx, ly):
        z = self.canvas.zoom
        return self.widget_xy(self.canvas.event_box, lx * z, ly * z)

    # ---- frames ------------------------------------------------------------------
    def render(self):
        pump()
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        cr = cairo.Context(surf)
        if self.card is not None:
            self.card(cr)
        else:
            pb = self.off.get_pixbuf()
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
            if self.dialog is not None:
                self._draw_dialog(cr)
            for i, (menu, mx, my) in enumerate(self.menus):
                self._draw_menu(cr, i, menu, mx, my)
            if self.chapter:
                self._draw_chapter(cr)
            self._draw_ripple(cr)
            self._draw_pointer(cr)
        if self.caption and SHOW_CAPTIONS:
            self._draw_caption(cr)
        surf.flush()
        return surf

    def frame(self, n=1):
        data = None
        for _ in range(n):
            if data is None or self.ripple:   # a fading click ripple needs fresh frames
                data = bytes(self.render().get_data())
            buf = Gst.Buffer.new_wrapped(data)
            buf.pts = self.nframes * Gst.SECOND // FPS
            buf.duration = Gst.SECOND // FPS
            self.src.emit("push-buffer", buf)
            self.nframes += 1
            if self.ripple:
                self.ripple[2] += 1
                if self.ripple[2] > 8:
                    self.ripple = None
        self.last_data = data

    def hold(self, sec):
        self.frame(max(1, int(round(sec * FPS))))

    def finish(self):
        self.wait_speech()
        self.src.emit("end-of-stream")
        bus = self.pipeline.get_bus()
        bus.timed_pop_filtered(Gst.CLOCK_TIME_NONE, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        self.pipeline.set_state(Gst.State.NULL)
        print("frames", self.nframes, "seconds", self.nframes / FPS)
        if VOICE and self.voice_clips:
            self._mux_voice()
        shutil.rmtree(self.voice_dir, ignore_errors=True)

    # ---- narration ---------------------------------------------------------------
    def speak(self, text):
        """Start a spoken sentence now (after the previous one has finished)."""
        self.wait_speech()
        if not VOICE or not text:
            return
        path = os.path.join(self.voice_dir, "v%03d.wav" % len(self.voice_clips))
        if VOICE == "piper":
            subprocess.run([PIPER, "--model", PIPER_MODEL, *PIPER_ARGS, "--output_file", path],
                           input=text.encode("utf-8"), check=True, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        else:
            subprocess.run([shutil.which("espeak-ng"), *ESPEAK_ARGS, "-w", path, text], check=True)
        with wave.open(path) as w:
            dur = w.getnframes() / float(w.getframerate())
        self.voice_clips.append((self.nframes, path))
        self.speech_until = self.nframes + int(math.ceil((dur + VOICE_GAP) * FPS))

    def wait_speech(self):
        if self.nframes < self.speech_until:
            self.frame(self.speech_until - self.nframes)

    def _mux_voice(self):
        rate = None
        mix = None
        for start, path in self.voice_clips:
            with wave.open(path) as w:
                if rate is None:
                    rate = w.getframerate()
                    total = int(self.nframes / FPS * rate)   # exactly as long as the video
                    mix = array.array("h", bytes(2 * total))
                clip = array.array("h", w.readframes(w.getnframes()))
            off = int(start / FPS * rate)
            n = max(0, min(len(clip), total - off))
            mix[off:off + n] = clip[:n]
        peak = max(1, max(abs(v) for v in mix))
        gain = min(4.0, 0.89 * 32767 / peak)          # peak at about -1 dBFS
        if abs(gain - 1.0) > 0.01:
            mix = array.array("h", (int(v * gain) for v in mix))
        wav_path = os.path.join(self.voice_dir, "voice.wav")
        with wave.open(wav_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(mix.tobytes())
        pipe = Gst.parse_launch(
            f"mp4mux name=mux faststart=true ! filesink location=\"{self.out_path}\" "
            f"filesrc location=\"{self.video_path}\" ! qtdemux ! h264parse ! queue ! mux. "
            f"filesrc location=\"{wav_path}\" ! wavparse ! audioconvert ! audioresample ! "
            f"audio/x-raw,rate=44100,channels=1 ! voaacenc bitrate=128000 ! queue ! mux.")
        pipe.set_state(Gst.State.PLAYING)
        msg = pipe.get_bus().timed_pop_filtered(Gst.CLOCK_TIME_NONE, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        pipe.set_state(Gst.State.NULL)
        if msg.type == Gst.MessageType.ERROR:
            raise RuntimeError(msg.parse_error())
        os.remove(self.video_path)
        print("voice track:", len(self.voice_clips), "sentences, engine:", VOICE)

    # ---- pointer -----------------------------------------------------------------
    def move(self, x, y, sec=0.6):
        x0, y0 = self.px, self.py
        n = max(1, int(sec * FPS))
        for i in range(1, n + 1):
            t = ease(i / n)
            self.px, self.py = x0 + (x - x0) * t, y0 + (y - y0) * t
            self.frame()

    def click(self, x=None, y=None, sec=0.6, right=False):
        if x is not None:
            self.move(x, y, sec)
        self.ripple = [self.px, self.py, 0, right]
        self.frame(2)

    def _draw_pointer(self, cr):
        x, y = self.px, self.py
        cr.save()
        cr.translate(x, y)
        cr.move_to(0, 0); cr.line_to(0, 22); cr.line_to(5.5, 17); cr.line_to(9.5, 26)
        cr.line_to(13, 24.5); cr.line_to(9, 16); cr.line_to(16, 16); cr.close_path()
        cr.set_source_rgb(1, 1, 1); cr.fill_preserve()
        cr.set_source_rgb(0, 0, 0); cr.set_line_width(1.3); cr.stroke()
        cr.restore()

    def _draw_ripple(self, cr):
        if not self.ripple:
            return
        x, y, k, right = self.ripple
        r = 8 + k * 3.5
        a = max(0.0, 0.6 - k * 0.07)
        cr.save()
        cr.new_path()
        cr.arc(x, y, r, 0, 2 * math.pi)
        if right:
            cr.set_source_rgba(0.95, 0.55, 0.1, a)
        else:
            cr.set_source_rgba(0.15, 0.5, 0.95, a)
        cr.set_line_width(3)
        cr.stroke()
        cr.restore()

    # ---- caption / chapter -------------------------------------------------------
    def say(self, text, sec=None, voice=None):
        """Show a caption and speak it; `voice` overrides the spoken words (None: looked up
        in self.spoken by the caption's start, else the caption cleaned up)."""
        self.wait_speech()
        self.caption = text
        if voice is None:
            voice = next((v for k, v in self.spoken.items() if text.startswith(k)), None)
        self.speak(speakable(text) if voice is None else voice)
        if sec:
            self.hold(sec)

    def _layout(self, cr, text, font, width=None, markup=False):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription.from_string(font))
        if width:
            lay.set_width(int(width * Pango.SCALE))
            lay.set_wrap(Pango.WrapMode.WORD)
            lay.set_alignment(Pango.Alignment.CENTER)
        if markup:
            lay.set_markup(text, -1)
        else:
            lay.set_text(text, -1)
        return lay

    def _draw_caption(self, cr):
        lay = self._layout(cr, self.caption, "Ubuntu 21", width=1150, markup=True)
        _i, lg = lay.get_pixel_extents()
        bw, bh = 1150 + 40, lg.height + 26
        x, y = (W - bw) / 2, H - bh - 26
        cr.save()
        self._rrect(cr, x, y, bw, bh, 14)
        cr.set_source_rgba(0.08, 0.10, 0.14, 0.86)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x + 20, y + 13)
        PangoCairo.show_layout(cr, lay)
        cr.restore()

    def _draw_chapter(self, cr):
        lay = self._layout(cr, self.chapter, "Ubuntu Bold 17")
        _i, lg = lay.get_pixel_extents()
        x, y = W - lg.width - 40 - 370, 14
        cr.save()
        self._rrect(cr, x, y, lg.width + 28, lg.height + 14, 10)
        cr.set_source_rgba(0.80, 0.25, 0.20, 0.92)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x + 14, y + 7)
        PangoCairo.show_layout(cr, lay)
        cr.restore()

    @staticmethod
    def _rrect(cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
        cr.close_path()

    # ---- fake menus --------------------------------------------------------------
    MENU_ITEM_H = 30
    MENU_SEP_H = 9

    def _menu_rows(self, menu):
        rows = []
        for ch in menu.get_children():
            if not ch.get_visible():
                continue
            if isinstance(ch, Gtk.SeparatorMenuItem):
                rows.append((ch, None, False, False))
                continue
            lbl = ch.get_child()
            text, markup = (ch.get_label() or ""), False
            if isinstance(lbl, Gtk.Label):
                text, markup = lbl.get_label(), lbl.get_use_markup()
            if isinstance(ch, Gtk.CheckMenuItem) and ch.get_active():
                text = ("✓ " if not markup else "✓ ") + text
            rows.append((ch, text, markup, ch.get_submenu() is not None))
        return rows

    def _menu_geom(self, cr, menu, mx, my):
        rows = self._menu_rows(menu)
        width = 160
        for _ch, text, markup, sub in rows:
            if text is None:
                continue
            lay = self._layout(cr, text, "Ubuntu 13", markup=markup)
            width = max(width, lay.get_pixel_extents()[1].width + 60)
        geo, y = [], my + 6
        for ch, text, markup, sub in rows:
            h = self.MENU_SEP_H if text is None else self.MENU_ITEM_H
            geo.append((ch, text, markup, sub, y, h))
            y += h
        return geo, width, y + 6 - my

    def _draw_menu(self, cr, idx, menu, mx, my):
        geo, mw_, mh = self._menu_geom(cr, menu, mx, my)
        cr.save()
        cr.rectangle(mx + 4, my + 5, mw_, mh)
        cr.set_source_rgba(0, 0, 0, 0.25)
        cr.fill()
        cr.rectangle(mx, my, mw_, mh)
        cr.set_source_rgb(0.98, 0.98, 0.98)
        cr.fill_preserve()
        cr.set_source_rgb(0.72, 0.72, 0.72)
        cr.set_line_width(1)
        cr.stroke()
        for ch, text, markup, sub, y, h in geo:
            if text is None:
                cr.move_to(mx + 8, y + h / 2.0)
                cr.line_to(mx + mw_ - 8, y + h / 2.0)
                cr.set_source_rgb(0.85, 0.85, 0.85)
                cr.stroke()
                continue
            if ch is self.hl:
                cr.rectangle(mx + 1, y, mw_ - 2, h)
                cr.set_source_rgb(0.21, 0.52, 0.89)
                cr.fill()
            lay = self._layout(cr, text, "Ubuntu 13", markup=markup)
            if ch is self.hl:
                cr.set_source_rgb(1, 1, 1)
            elif not ch.get_sensitive():
                cr.set_source_rgb(0.6, 0.6, 0.6)
            else:
                cr.set_source_rgb(0.12, 0.12, 0.12)
            cr.move_to(mx + 16, y + (h - lay.get_pixel_extents()[1].height) / 2.0)
            PangoCairo.show_layout(cr, lay)
            if sub:
                cr.move_to(mx + mw_ - 22, y + 5)
                PangoCairo.show_layout(cr, self._layout(cr, "▸", "Ubuntu 13"))
        cr.restore()

    def _item_center(self, menu, mx, my, label_start):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4)
        cr = cairo.Context(surf)
        geo, mw_, _mh = self._menu_geom(cr, menu, mx, my)
        for ch, text, markup, sub, y, h in geo:
            plain = Pango.parse_markup(text, -1, "\0")[2] if (text and markup) else text
            norm = lambda t: "".join(t.split()).lstrip("✓")
            if plain and norm(label_start) in norm(plain):
                return ch, mx + 60, y + h / 2.0, mw_
        raise KeyError(label_start)

    def open_menu(self, menu, x, y):
        self.menus.append((menu, x, y))
        self.frame(3)

    def pick(self, *path, sec=0.5, activate=True):
        """Move through the open menu (and submenus) to the item whose label starts with
        path[-1], then activate it."""
        level = len(self.menus) - 1
        for i, label in enumerate(path):
            menu, mx, my = self.menus[level]
            ch, cx, cy, mw_ = self._item_center(menu, mx, my, label)
            self.move(cx, cy, sec)
            self.hl = ch
            self.frame(4)
            if ch.get_submenu() is not None and i < len(path) - 1:
                self.menus.append((ch.get_submenu(), mx + mw_ - 4, cy - 18))
                level += 1
                self.frame(3)
        self.ripple = [self.px, self.py, 0, False]
        self.frame(2)
        keep = list(self.menus)   # the menus must stay alive until the item has run
        self.menus = []
        self.hl = None
        if activate:
            ch.activate()
        pump(0.05)
        del keep

    def show_pending_menu(self, x=None, y=None):
        menu = self.pending_menu
        self.pending_menu = None
        self.open_menu(menu, self.px + 4 if x is None else x, self.py + 4 if y is None else y)
        return menu

    # ---- fake dialog frame ---------------------------------------------------------
    def _draw_dialog(self, cr):
        ow, title, x, y, child = self.dialog
        pb = ow.get_pixbuf()
        w, h = pb.get_width(), pb.get_height()
        if h + 28 > H - 20:   # taller than the frame: show it scaled down
            f = (H - 20) / float(h + 28)
            pb = pb.scale_simple(int(w * f), int(h * f), GdkPixbuf.InterpType.BILINEAR)
            w, h = pb.get_width(), pb.get_height()
            x, y = int((W - w) / 2), 10
        cr.save()
        cr.rectangle(0, 0, W, H)
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.fill()
        cr.rectangle(x + 6, y + 8, w, h + 28)
        cr.set_source_rgba(0, 0, 0, 0.3)
        cr.fill()
        cr.rectangle(x, y, w, 28)
        cr.set_source_rgb(0.18, 0.19, 0.21)
        cr.fill()
        lay = self._layout(cr, title, "Ubuntu Bold 12")
        cr.set_source_rgb(0.95, 0.95, 0.95)
        cr.move_to(x + (w - lay.get_pixel_extents()[1].width) / 2.0, y + 5)
        PangoCairo.show_layout(cr, lay)
        Gdk.cairo_set_source_pixbuf(cr, pb, x, y + 28)
        cr.paint()
        cr.restore()

    # ---- keyboard ----------------------------------------------------------------
    SHIFT_CHARS = set('~!@#$%^&*()_+{}|:"<>?')

    def key(self, name_or_char, ctrl=False, frames=2):
        if len(name_or_char) == 1:
            ch = name_or_char
            keyval = Gdk.unicode_to_keyval(ord(ch))
            shift = ch.isupper() or ch in self.SHIFT_CHARS
        else:
            keyval = Gdk.keyval_from_name(name_or_char)
            shift = False
        state = 0
        if ctrl:
            state |= Gdk.ModifierType.CONTROL_MASK
        if shift:
            self._send(Gdk.KEY_Shift_L, 0, modifier=True)
            state |= Gdk.ModifierType.SHIFT_MASK
        self._send(keyval, state)
        if frames:
            self.frame(frames)

    def _send(self, keyval, state, modifier=False):
        ev = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
        ev.keyval = keyval
        ev.state = state
        ev.is_modifier = 1 if modifier else 0
        self._ev_keep = ev
        if self.dialog is not None:
            self.dialog[0].propagate_key_event(ev)
            return
        if self.mw.do_key_press_event(ev.key):
            return
        for b in self.canvas.boxes:
            if getattr(b, "editing", False):
                b.on_key_press(b, ev)
                return

    def type(self, text, frames=2):
        for ch in text:
            if ch == "\n":
                self.key("Return", frames=frames)
            elif ch == " ":
                self.key("space", frames=frames)
            else:
                self.key(ch, frames=frames)

    def type_entry(self, entry, text, frames=2, clear=True):
        if clear:
            entry.set_text("")
        for ch in text:
            entry.set_text(entry.get_text() + ch)
            self.frame(frames)


def mouse_event(kind, x, y, button=1, state=0, double=False):
    t = {"press": Gdk.EventType.BUTTON_PRESS, "release": Gdk.EventType.BUTTON_RELEASE,
         "motion": Gdk.EventType.MOTION_NOTIFY}[kind]
    if double:
        t = Gdk.EventType._2BUTTON_PRESS
    e = Gdk.Event.new(t)
    ev = e.motion if kind == "motion" else e.button
    if kind != "motion":
        ev.button = button
    ev.x, ev.y = float(x), float(y)
    ev.x_root, ev.y_root = float(x), float(y)
    ev.state = state
    mouse_event.keep = e
    return ev


def _scroller(rec):
    w = rec.canvas.event_box
    while w is not None and not isinstance(w, Gtk.ScrolledWindow):
        w = w.get_parent()
    return w


def scroll_to(rec, y_logical, sec=0.8, top_margin=40):
    """Smoothly scroll the sheet so logical y is near the top of the view."""
    sw = _scroller(rec)
    adj = sw.get_vadjustment()
    z = rec.canvas.zoom
    ex, ey = rec.canvas.event_box.translate_coordinates(rec.canvas.fixed.get_parent() or rec.canvas.event_box, 0, 0) or (0, 0)
    target = max(adj.get_lower(), min(adj.get_upper() - adj.get_page_size(), y_logical * z - top_margin))
    v0 = adj.get_value()
    n = max(1, int(sec * FPS))
    for i in range(1, n + 1):
        adj.set_value(v0 + (target - v0) * ease(i / n))
        rec.frame()


def title_card(rec, title, subtitle, sec, logo=True, voice=None):
    logo_pb = cm.render_commentarium_logo_pixbuf(150) if logo else None

    def paint(cr):
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, 0.10, 0.13, 0.19)
        g.add_color_stop_rgb(1, 0.05, 0.06, 0.09)
        cr.set_source(g)
        cr.paint()
        y = 250
        if logo_pb is not None:
            Gdk.cairo_set_source_pixbuf(cr, logo_pb, (W - logo_pb.get_width()) / 2, 170)
            cr.paint()
            y = 360
        lay = rec._layout(cr, title, "Ubuntu Bold 46")
        cr.set_source_rgb(1, 1, 1)
        cr.move_to((W - lay.get_pixel_extents()[1].width) / 2, y)
        PangoCairo.show_layout(cr, lay)
        lay2 = rec._layout(cr, subtitle, "Ubuntu 22", width=1100, markup=True)
        cr.set_source_rgb(0.75, 0.80, 0.88)
        cr.move_to((W - 1100) / 2, y + 90)
        PangoCairo.show_layout(cr, lay2)
    rec.wait_speech()
    rec.card = paint
    cap, rec.caption = rec.caption, None
    if voice:
        rec.speak(voice)
    rec.hold(sec)
    rec.wait_speech()
    rec.card = None
    rec.caption = cap


BANNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "banner.png")


def banner_card(rec, sec, subtitle=None, voice=None):
    """Full-frame card with the CommentariuM banner (docs/banner.png)."""
    pb = GdkPixbuf.Pixbuf.new_from_file(BANNER)
    bw = W - 120
    bh = int(pb.get_height() * bw / pb.get_width())
    pb = pb.scale_simple(bw, bh, GdkPixbuf.InterpType.HYPER)
    px = pb.get_pixels()
    bg = tuple(px[i] / 255.0 for i in range(3))          # the banner's own corner colour
    top = (H - bh) // 2 - (30 if subtitle else 0)

    def paint(cr):
        cr.set_source_rgb(*bg)
        cr.paint()
        Gdk.cairo_set_source_pixbuf(cr, pb, (W - bw) // 2, top)
        cr.paint()
        if subtitle:
            lay = rec._layout(cr, subtitle, "Ubuntu Light 30")
            cr.set_source_rgb(0.75, 0.82, 0.90)
            cr.move_to((W - lay.get_pixel_extents()[1].width) / 2, top + bh + 40)
            PangoCairo.show_layout(cr, lay)
    rec.wait_speech()
    rec.card = paint
    cap, rec.caption = rec.caption, None
    if voice:
        rec.speak(voice)
    rec.hold(sec)
    rec.wait_speech()
    rec.card = None
    rec.caption = cap
