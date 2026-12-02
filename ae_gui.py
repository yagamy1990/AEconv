# -*- coding: utf-8 -*-
"""Окно AEconv: анимированный GIF на фоне, «стеклянная» панель поверх.

Весь интерфейс рисуется на одном Canvas: фон и полупрозрачные плашки
собираются в Pillow (кадр GIF + слой оверлея), текст — элементами Canvas,
поэтому он лежит прямо на видео без серых прямоугольников.
"""
import ctypes
import os
import queue
import subprocess
import sys
import threading
import webbrowser
import tkinter as tk
import tkinter.font
from tkinter import filedialog

from PIL import Image, ImageDraw, ImageFilter, ImageTk

import ae_downgrade as core
import ae_i18n as i18n

# В собранном AEconv.exe данные лежат в sys._MEIPASS, при запуске .py — рядом.
HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
BG_GIF = os.path.join(HERE, "assets", "MVI_7567_square.gif")
APP_ICON = os.path.join(HERE, "assets", "AEconv.ico")
APP_NAME = "AEconv"

W = H = 600                 # логический размер окна (квадрат, как и видео)
ACCENT = (255, 122, 69)     # тёплый оранжевый — как свет из окна на видео
ACCENT_HOVER = (255, 146, 100)
WHITE = "#ffffff"
SOFT = "#d9d9de"
DIM = "#a9a9b3"
OK_C = "#7ee08a"
ERR_C = "#ff7272"

VERSIONS = [("22", "AE 2022"), ("23", "AE 2023"), ("24", "AE 2024 / 2025")]

PANEL_X0, PANEL_Y0, PANEL_X1 = 24, 196, 576
BTN_Y0, BTN_Y1 = 478, 522
TG_Y = 574

# Ссылка на Telegram под кнопками (иконка + текст). Пустая строка — строка скрыта.
TG_URL = "https://t.me/psyhhs"
TG_TEXT = "t.me/psyhhs"
ROW_Y0, ROW_H, ROWS = 236, 38, 6


# ----------------------------------------------------------- Windows ----
def _dpi_scale():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:
        return 1.0


def _dark_titlebar(root):
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        val = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)
    except Exception:
        pass


class _FileDrop:
    """Приём файлов, перетащенных в окно (WM_DROPFILES), без сторонних пакетов."""

    def __init__(self, root, sink):
        # Внутри оконной процедуры нельзя трогать tkinter (Tcl держит свою
        # блокировку) — только кладём пути в потокобезопасную очередь.
        self.sink = sink
        u32, sh = ctypes.windll.user32, ctypes.windll.shell32
        LRESULT, WPARAM, LPARAM = ctypes.c_ssize_t, ctypes.c_size_t, ctypes.c_ssize_t
        self.PROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_void_p, ctypes.c_uint, WPARAM, LPARAM)
        u32.SetWindowLongPtrW.restype = ctypes.c_void_p
        u32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        u32.CallWindowProcW.restype = LRESULT
        u32.CallWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, WPARAM, LPARAM]
        sh.DragQueryFileW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_uint]
        sh.DragFinish.argtypes = [ctypes.c_void_p]
        sh.DragAcceptFiles.argtypes = [ctypes.c_void_p, ctypes.c_bool]
        self.hwnd = u32.GetParent(root.winfo_id())
        sh.DragAcceptFiles(self.hwnd, True)

        def proc(hwnd, msg, wp, lp):
            if msg == 0x0233:  # WM_DROPFILES
                n = sh.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                paths = []
                for i in range(n):
                    buf = ctypes.create_unicode_buffer(sh.DragQueryFileW(wp, i, None, 0) + 1)
                    sh.DragQueryFileW(wp, i, buf, len(buf))
                    paths.append(buf.value)
                sh.DragFinish(wp)
                self.sink.put(("drop", paths))
                return 0
            return u32.CallWindowProcW(self.old, hwnd, msg, wp, lp)

        self.proc = self.PROC(proc)  # держим ссылку, иначе сборщик мусора уронит окно
        self.old = u32.SetWindowLongPtrW(self.hwnd, -4, self.proc)  # GWLP_WNDPROC


# ------------------------------------------------------------- window ---
class App:
    def __init__(self, initial):
        self.k = _dpi_scale()
        self.root = tk.Tk()
        try:  # своя иконка на панели задач, а не значок Python
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AEconv.App")
        except Exception:
            pass
        self.root.title(APP_NAME)
        if os.path.exists(APP_ICON):
            try:
                self.root.iconbitmap(default=APP_ICON)
            except Exception:
                pass
        self.root.resizable(False, False)
        self.root.configure(bg="#111")
        self.cv = tk.Canvas(self.root, width=self.p(W), height=self.p(H),
                            highlightthickness=0, bd=0, bg="#111")
        self.cv.pack()

        self.files = []          # [{path, ver, state, msg, out}]
        self.target = "22"
        self.hover = None
        self.scroll = 0
        self.busy = False
        self.lang = i18n.load_lang()
        self.status = self.default_status()
        self.q = queue.Queue()
        self.buttons = []        # (key, (x0,y0,x1,y1)) в логических координатах

        self._open_gif()
        self.bg_item = self.cv.create_image(0, 0, anchor="nw")
        self.overlay = None
        self.dirty = True
        self.redraw()
        self.cv.bind("<Motion>", self.on_move)
        self.cv.bind("<Leave>", lambda e: self.set_hover(None))
        self.cv.bind("<Button-1>", self.on_click)
        self.cv.bind("<MouseWheel>", self.on_wheel)

        self.root.update_idletasks()
        _dark_titlebar(self.root)
        try:
            self.drop = _FileDrop(self.root, self.q)
        except Exception:
            self.drop = None
        self.add_paths(initial)
        self.tick()
        self.poll()

    # --- helpers ---
    def p(self, v):
        return int(round(v * self.k))

    def font(self, size, bold=False, latin=False):
        if self.lang == "zh" and not latin:  # у Segoe UI нет иероглифов
            return ("Microsoft YaHei UI", -self.p(size), "bold" if bold else "normal")
        return ("Segoe UI Semibold" if bold else "Segoe UI", -self.p(size))

    def tr(self, key, **kw):
        return i18n.tr(self.lang, key, **kw)

    def err_text(self, e):
        code = getattr(e, "code", None)
        if code:
            return self.tr("err_" + code, **getattr(e, "info", {}))
        return str(e)

    # --- background video ---
    def _open_gif(self):
        self.gif = None
        self.frame_i = 0
        self.delay = 66
        if os.path.exists(BG_GIF):
            try:
                self.gif = Image.open(BG_GIF)
                self.nframes = getattr(self.gif, "n_frames", 1)
                self.delay = max(20, int(self.gif.info.get("duration", 66)))
            except Exception:
                self.gif = None

    def next_frame(self):
        size = (self.p(W), self.p(H))
        if self.gif is None:
            return Image.new("RGB", size, (28, 24, 30))
        self.gif.seek(self.frame_i)
        self.frame_i = (self.frame_i + 1) % self.nframes
        return self.gif.convert("RGB").resize(size, Image.BILINEAR)

    def tick(self):
        if self.dirty:
            self.overlay = self.build_overlay()
            self.dirty = False
        frame = self.next_frame()
        small = frame.resize((frame.width // 4, frame.height // 4), Image.BILINEAR)
        blur = small.filter(ImageFilter.GaussianBlur(1.6)).resize(frame.size, Image.BILINEAR)
        frame = Image.composite(blur, frame, self.glass_mask).convert("RGBA")
        frame.alpha_composite(self.overlay)
        self.photo = ImageTk.PhotoImage(frame)
        self.cv.itemconfig(self.bg_item, image=self.photo)
        self.root.after(self.delay, self.tick)

    # --- overlay (затемнение и стеклянные плашки) ---
    def build_overlay(self):
        ss = 2  # рисуем вдвое крупнее и уменьшаем — гладкие скругления
        k = self.k * ss
        S = lambda v: int(round(v * k))
        w, h = S(W), S(H)
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))

        grad = Image.new("L", (1, 256))
        for y in range(256):
            t = y / 255
            top = max(0.0, 1 - t / 0.33) ** 1.4 * 150
            bot = max(0.0, (t - 0.70) / 0.30) ** 1.3 * 185
            grad.putpixel((0, y), int(min(220, 10 + top + bot)))
        shade = Image.new("RGBA", (w, h), (8, 6, 12, 255))
        shade.putalpha(grad.resize((w, h)))
        ov.alpha_composite(shade)

        d = ImageDraw.Draw(ov)
        gm = Image.new("L", (w, h), 0)      # где размывать видео («стекло»)
        gd = ImageDraw.Draw(gm)

        def rr(box, r, fill, outline=None, glass=False):
            x0, y0, x1, y1 = box
            xy = (S(x0), S(y0), S(x1), S(y1))
            d.rounded_rectangle(xy, radius=S(r), fill=fill, outline=outline, width=max(1, S(1)))
            if glass:
                gd.rounded_rectangle(xy, radius=S(r), fill=255)

        # версии
        for key, (x0, y0, x1, y1) in self.buttons:
            if not key.startswith("ver:"):
                continue
            sel = key == "ver:" + self.target
            hov = key == self.hover
            if sel:
                rr((x0, y0, x1, y1), 19, (255, 255, 255, 235))
            else:
                rr((x0, y0, x1, y1), 19, (22, 20, 28, 95 if hov else 120),
                   (255, 255, 255, 110 if hov else 70), glass=True)

        # переключатель языка
        for key, (x0, y0, x1, y1) in self.buttons:
            if key == "langbar":
                rr((x0, y0, x1, y1), 15, (22, 20, 28, 120), (255, 255, 255, 70), glass=True)
            elif key.startswith("lang:"):
                if key == "lang:" + self.lang:
                    rr((x0 + 3, y0 + 3, x1 - 3, y1 - 3), 12, (255, 255, 255, 235))
                elif key == self.hover:
                    rr((x0 + 3, y0 + 3, x1 - 3, y1 - 3), 12, (255, 255, 255, 40))

        # стеклянная панель
        rr(self.panel(), 18, (16, 14, 20, 92), (255, 255, 255, 55), glass=True)
        d.line((S(PANEL_X0 + 18), S(ROW_Y0 - 6), S(PANEL_X1 - 18), S(ROW_Y0 - 6)),
               fill=(255, 255, 255, 30), width=max(1, S(1)))
        for i, f in enumerate(self.visible()):
            y = ROW_Y0 + i * ROW_H
            if self.hover == "row:%d" % (self.scroll + i):
                rr((36, y + 2, 564, y + ROW_H - 2), 10, (255, 255, 255, 22))
            rr((44, y + 9, 100, y + ROW_H - 9), 8, ACCENT + (205,))
        if len(self.files) > ROWS:  # полоса прокрутки
            track = ROWS * ROW_H
            th = max(24, track * ROWS / len(self.files))
            ty = ROW_Y0 + (track - th) * self.scroll / (len(self.files) - ROWS)
            rr((568, ty, 571, ty + th), 2, (255, 255, 255, 90))

        # кнопки внизу
        for key, box in self.buttons:
            if key in ("add", "clear"):
                hov = key == self.hover
                rr(box, 22, (22, 20, 28, 95 if hov else 120), (255, 255, 255, 120 if hov else 80),
                   glass=True)
            elif key == "go":
                c = ACCENT_HOVER if self.hover == "go" else ACCENT
                if self.busy or not self.files:
                    c = (150, 110, 95)
                rr(box, 22, c + (245,))
        if TG_URL:  # значок Telegram: голубой круг с бумажным самолётиком
            cx, cy, r = self.tg_x, TG_Y, 11
            d.ellipse((S(cx - r), S(cy - r), S(cx + r), S(cy + r)),
                      fill=(42, 171, 238, 255) if self.hover != "tg" else (74, 190, 250, 255))
            u = r / 12.0
            P2 = lambda pts: [(S(cx + (px - 12) * u), S(cy + (py - 12) * u)) for px, py in pts]
            d.polygon(P2([(5.3, 11.8), (17.6, 7.0), (15.7, 17.4), (11.8, 14.6),
                          (9.8, 16.5), (9.9, 13.4), (15.2, 8.7), (8.7, 12.9)]),
                      fill=(255, 255, 255, 255))
            d.polygon(P2([(9.9, 13.4), (9.8, 16.5), (11.8, 14.6)]), fill=(200, 225, 242, 255))
        size = (self.p(W), self.p(H))
        self.glass_mask = gm.resize(size, Image.LANCZOS)
        return ov.resize(size, Image.LANCZOS)

    # --- текст и разметка ---
    def visible(self):
        return self.files[self.scroll:self.scroll + ROWS]

    def redraw(self):
        cv, P = self.cv, self.p
        cv.delete("ui")
        self.buttons = []
        def t(x, y, s, shadow=True, **kw):
            if shadow:
                sh = dict(kw, fill="#000000")
                cv.create_text(P(x) + 1, P(y) + 1, text=s, tags="ui", **sh)
            return cv.create_text(P(x), P(y), text=s, tags="ui", **kw)

        t(32, 30, APP_NAME, anchor="nw", fill=WHITE, font=self.font(30, True, latin=True))
        t(34, 76, self.tr("subtitle"), anchor="nw", fill=SOFT, font=self.font(13))

        # RU · EN · 中文 — справа сверху
        widths = {"ru": 40, "en": 40, "zh": 48}
        x1 = 568
        x0 = x1 - sum(widths[c] for c, _ in i18n.LANGS)
        self.buttons.append(("langbar", (x0, 36, x1, 66)))
        lx = x0
        for code, label in i18n.LANGS:
            box = (lx, 36, lx + widths[code], 66)
            self.buttons.append(("lang:" + code, box))
            sel = code == self.lang
            fnt = (("Microsoft YaHei UI", -P(12), "bold") if code == "zh"
                   else self.font(12, True, latin=True))
            t((box[0] + box[2]) / 2, 51, label, fill="#16141a" if sel else WHITE,
              font=fnt, shadow=not sel)
            lx += widths[code]

        t(34, 116, self.tr("save_for"), anchor="nw", fill=DIM, font=self.font(11, True))
        x = 32
        for key, label in VERSIONS:
            w = 30 + len(label) * 8.2
            box = (x, 138, x + w, 176)
            self.buttons.append(("ver:" + key, box))
            sel = key == self.target
            t((box[0] + box[2]) / 2, 157, label, fill="#16141a" if sel else WHITE,
              font=self.font(13, True, latin=True), shadow=not sel)
            x += w + 10

        n = len(self.files)
        t(44, 214, self.tr("projects"), anchor="w", fill=WHITE, font=self.font(14, True))
        if n:
            done = sum(1 for f in self.files if f["state"] == "ok")
            t(556, 214, self.tr("done_of", done=done, n=n) if done else self.tr("count", n=n),
              anchor="e", fill=DIM, font=self.font(12))

        if not n:
            cy = (ROW_Y0 + self.panel()[3]) / 2 - 6
            t(W / 2, cy - 18, self.tr("drop"), fill=WHITE, font=self.font(15, True))
            t(W / 2, cy + 8, self.tr("or_add"), fill=SOFT, font=self.font(12))
        for i, f in enumerate(self.visible()):
            idx = self.scroll + i
            y = ROW_Y0 + i * ROW_H + ROW_H / 2
            t(72, y, f["ver"], fill=WHITE, font=self.font(11, True))
            name = os.path.basename(f["path"])
            if len(name) > 46:
                name = name[:28] + "…" + name[-16:]
            t(112, y, name, anchor="w", fill=WHITE, font=self.font(13, latin=True))
            st = f["state"]
            if st == "ok":
                mark, col = "✓  " + self.target_label(f), OK_C
            elif st == "err":
                mark, col = "✕  " + self.tr("error"), ERR_C
            elif st == "run":
                mark, col = "…", SOFT
            else:
                mark, col = "→  %s.x" % self.target, DIM
            t(512, y, mark, anchor="e", fill=col, font=self.font(12, True))
            self.buttons.append(("row:%d" % idx, (36, y - ROW_H / 2 + 2, 520, y + ROW_H / 2 - 2)))
            if not self.busy:
                t(540, y, "×", fill=DIM if self.hover != "del:%d" % idx else WHITE,
                  font=self.font(18))
                self.buttons.append(("del:%d" % idx, (526, y - 14, 556, y + 14)))

        for key, box, label in (("add", (24, BTN_Y0, 182, BTN_Y1), self.tr("add")),
                                ("clear", (192, BTN_Y0, 322, BTN_Y1), self.tr("clear")),
                                ("go", (346, BTN_Y0, 576, BTN_Y1),
                                 self.tr("converting") if self.busy else self.tr("convert"))):
            self.buttons.append((key, box))
            t((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, label,
              fill=WHITE, font=self.font(14, True))

        t(W / 2, 543, self.status, fill=SOFT, font=self.font(11), width=P(540),
          justify="center")

        if TG_URL:  # значок и ссылка по центру внизу
            f = self.font(13, True, latin=True)
            tw = tk.font.Font(font=f).measure(TG_TEXT) / self.k
            self.tg_x = W / 2 - (22 + 8 + tw) / 2 + 11
            col = "#8fd3ff" if self.hover == "tg" else WHITE
            t(self.tg_x + 19, TG_Y, TG_TEXT, anchor="w", fill=col, font=f)
            self.buttons.append(("tg", (self.tg_x - 13, TG_Y - 14, self.tg_x + 21 + tw, TG_Y + 14)))
        self.dirty = True

    def panel(self):
        """Панель по высоте списка — меньше закрывает видео."""
        n = min(len(self.files), ROWS)
        bottom = ROW_Y0 + n * ROW_H + 12 if n else ROW_Y0 + 82
        return (PANEL_X0, PANEL_Y0, PANEL_X1, bottom)

    def target_label(self, f):
        return "%s.x" % f.get("tgt", self.target)

    # --- события ---
    def hit(self, e):
        x, y = e.x / self.k, e.y / self.k
        for key, (x0, y0, x1, y1) in reversed(self.buttons):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key
        return None

    def set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self.cv.configure(cursor="hand2" if key and not key.startswith("row:")
                              and key != "langbar" else "")
            if key and key.startswith("row:"):
                f = self.files[int(key[4:])]
                if f["state"] == "err":
                    self.status = self.err_text(f["msg"])
                elif f["state"] == "ok":
                    self.status = self.tr("done_file", name=os.path.basename(f["out"]))
                else:
                    self.status = f["path"]
            elif not self.busy:
                self.status = self.default_status()
            self.redraw()

    def default_status(self):
        done = [f for f in self.files if f["state"] in ("ok", "err")]
        if done:
            ok = sum(1 for f in done if f["state"] == "ok")
            return self.tr("done_sum", ok=ok, n=len(done))
        return self.tr("hint", t=self.target)

    def on_move(self, e):
        self.set_hover(self.hit(e))

    def on_wheel(self, e):
        mx = max(0, len(self.files) - ROWS)
        s = min(mx, max(0, self.scroll - (1 if e.delta > 0 else -1)))
        if s != self.scroll:
            self.scroll = s
            self.redraw()

    def on_click(self, e):
        key = self.hit(e)
        if not key or (self.busy and key not in ("add",) and not key.startswith("row:")):
            return
        if key.startswith("lang:"):
            self.lang = key[5:]
            i18n.save_lang(self.lang)
            self.status = self.default_status()
        elif key == "langbar":
            return
        elif key.startswith("ver:"):
            self.target = key[4:]
            for f in self.files:
                if f["state"] != "run":
                    f["state"] = "new"
            self.status = self.default_status()
        elif key == "add":
            self.add_paths(filedialog.askopenfilenames(
                title=self.tr("dialog"), filetypes=[("After Effects", "*.aep")]))
        elif key == "clear":
            self.files, self.scroll = [], 0
            self.status = self.default_status()
        elif key == "go":
            self.start()
        elif key.startswith("del:"):
            del self.files[int(key[4:])]
            self.scroll = min(self.scroll, max(0, len(self.files) - ROWS))
        elif key == "tg":
            webbrowser.open(TG_URL)
        elif key.startswith("row:"):
            f = self.files[int(key[4:])]
            if f["state"] == "ok" and os.path.exists(f["out"]):
                subprocess.Popen('explorer /select,"%s"' % f["out"])
        self.redraw()

    # --- файлы и конвертация ---
    def add_paths(self, paths):
        have = {f["path"] for f in self.files}
        for p in paths or ():
            p = os.path.normpath(p)
            if os.path.isdir(p):
                more = [os.path.join(p, n) for n in sorted(os.listdir(p)) if n.lower().endswith(".aep")]
                self.add_paths(more)
                have = {f["path"] for f in self.files}
                continue
            if not p.lower().endswith(".aep") or p in have or not os.path.isfile(p):
                continue
            try:
                with open(p, "rb") as fh:
                    h = fh.read(40)
                ver = core.decode_version(h[36:40]) if h[24:28] == b"head" else "?"
            except Exception:
                ver = "?"
            self.files.append({"path": p, "ver": ver, "state": "new", "msg": "", "out": ""})
            have.add(p)
        self.scroll = max(0, len(self.files) - ROWS) if len(self.files) > ROWS else 0
        self.redraw()

    def start(self):
        todo = [f for f in self.files if f["state"] != "ok"]
        if not todo or self.busy:
            return
        self.busy = True
        tgt = self.target
        for f in todo:
            f["state"] = "run"
        self.status = self.tr("working", n=len(todo), t=tgt)

        def work():
            for f in todo:
                try:
                    dst = core.out_name(f["path"], tgt)
                    rep = core.convert(f["path"], dst, tgt)
                    self.q.put((f, "ok", "; ".join(rep), dst, tgt))
                except Exception as e:
                    self.q.put((f, "err", e, "", tgt))
            self.q.put(None)

        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        changed = False
        try:
            while True:
                item = self.q.get_nowait()
                changed = True
                if item is None:
                    self.busy = False
                    self.status = self.default_status()
                    continue
                if item[0] == "drop":
                    self.add_paths(item[1])
                    continue
                f, st, msg, out, tgt = item
                f.update(state=st, msg=msg, out=out, tgt=tgt)
        except queue.Empty:
            pass
        if changed:
            self.redraw()
        self.root.after(80, self.poll)

    def run(self):
        self.root.mainloop()


def main(initial=()):
    App(list(initial)).run()


if __name__ == "__main__":
    main(sys.argv[1:])
