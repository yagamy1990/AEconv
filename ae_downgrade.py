# -*- coding: utf-8 -*-
"""
AEconv — пересохранение проектов After Effects (.aep) из новых версий в старые
без запуска After Effects.

Файл .aep — это RIFX-контейнер (big-endian RIFF). Конвертер разбирает его в дерево
чанков, повторяет те изменения, которые сам After Effects делает в «Save a Copy As
xx.x», и собирает файл обратно. Правила выведены из сравнения проектов, которые
After Effects сам пересохранил из 26.x в 24.x и из 24.x в 22.x.

Запуск:
    python ae_downgrade.py                      — окно с кнопками
    python ae_downgrade.py файл.aep [...] --to 22 — из командной строки

Цели: 24.x (подходит и для AE 2025), 23.x, 22.x. Оригинал не меняется — рядом
создаётся «имя (AE 22.x).aep».
"""
import base64
import json
import os
import sys

# ---------------------------------------------------------------- версии ----
# head: 4 байта «формата файла» + 4 байта версии программы. Значения взяты из
# файлов, которые After Effects сам сохранил как «копию xx.x».
TARGETS = {
    "24": {"fmt": "005f0006", "ver": "0f030641", "title": "After Effects 2024 (24.x)"},
    "23": {"fmt": "005e0009", "ver": "0b3b0637", "title": "After Effects 2023 (23.x)"},
    "22": {"fmt": "005d002b", "ver": "0b33063b", "title": "After Effects 2022 (22.x)"},
}
FMT_BYTE = {"22": 0x5D, "23": 0x5E, "24": 0x5F}


def decode_version(b4):
    """4 байта версии из svap/head -> '26.0'."""
    v = int.from_bytes(b4, "big")
    bits = format(v, "032b")
    major = int(bits[1:6], 2) * 8 + int(bits[10:13], 2)
    minor = int(bits[13:17], 2)
    return "%d.%d" % (major, minor)


# ICC-профили в том виде, в каком их пишет After Effects 22–24 (JSON + base64 ICC).
# Ими заменяются OCIO-профили 2025/2026 (их старые версии не понимают).
_ICC_DIR = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))),
                        "profiles")


def _load_profile(name):
    with open(os.path.join(_ICC_DIR, name), "rb") as f:
        return f.read()


class ConvertError(ValueError):
    """Ошибка конвертации с кодом — окно переводит её на выбранный язык."""

    def __init__(self, code, text, **info):
        super().__init__(text)
        self.code = code
        self.info = info


# --------------------------------------------------------------- RIFX ------
class Chunk:
    __slots__ = ("cid", "data", "children", "ltype")

    def __init__(self, cid, data=b"", children=None, ltype=None):
        self.cid = cid          # b'xxxx'
        self.data = data        # для обычных чанков (и сырых LIST btdk)
        self.children = children  # для LIST
        self.ltype = ltype      # тип LIST

    def is_list(self, ltype=None):
        return self.children is not None and (ltype is None or self.ltype == ltype)

    def __repr__(self):
        if self.children is not None:
            return "LIST:%s(%d)" % (self.ltype.decode("latin1"), len(self.children))
        return "%s(%d)" % (self.cid.decode("latin1"), len(self.data))


def parse(buf, off, end):
    out = []
    while off + 8 <= end:
        cid = buf[off:off + 4]
        size = int.from_bytes(buf[off + 4:off + 8], "big")
        body = off + 8
        if body + size > end:
            raise ConvertError("corrupt", "Повреждённый чанк %r по смещению %d" % (cid, off))
        if cid == b"LIST":
            lt = buf[body:body + 4]
            if lt == b"btdk":  # бинарный блок — не разбираем
                out.append(Chunk(cid, buf[body:body + size]))
            else:
                out.append(Chunk(cid, children=parse(buf, body + 4, body + size), ltype=lt))
        else:
            out.append(Chunk(cid, buf[body:body + size]))
        off = body + size + (size & 1)
    return out


def serialize(chunks, parts):
    for c in chunks:
        if c.children is not None:
            sub = []
            serialize(c.children, sub)
            body = c.ltype + b"".join(sub)
        else:
            body = c.data
        parts.append(c.cid + len(body).to_bytes(4, "big") + body)
        if len(body) & 1:
            parts.append(b"\0")


def load(path):
    with open(path, "rb") as f:
        buf = f.read()
    if buf[:4] != b"RIFX" or buf[8:12] != b"Egg!":
        raise ConvertError("not_aep", "Это не проект After Effects (.aep)")
    size = int.from_bytes(buf[4:8], "big")
    root = parse(buf, 12, 8 + size)
    trailer = buf[8 + size:]  # XMP-метаданные после RIFX
    return root, trailer


def save(path, root, trailer):
    parts = []
    serialize(root, parts)
    body = b"Egg!" + b"".join(parts)
    with open(path, "wb") as f:
        f.write(b"RIFX" + len(body).to_bytes(4, "big") + body + trailer)


def walk(chunks):
    """Все LIST-узлы дерева (включая вложенные)."""
    stack = [chunks]
    while stack:
        lst = stack.pop()
        for c in lst:
            if c.children is not None:
                yield c
                stack.append(c.children)


# ------------------------------------------------------------- правила -----
def _json(data):
    try:
        return json.loads(data.decode("utf-8"))
    except Exception:
        return None


def fix_color_profiles(root, report, tfmt):
    """Цветовые настройки футажа в виде, понятном 24.x и ниже.

    Повторяет то, что делает сам AE при «Save a Copy As»:
    * OCIO-профили 2025+ заменяются на ICC (Rec.709 Gamma 2.4 или sRGB);
    * футажу «как рабочее пространство» (dcui) прописывается Rec.709 Gamma 2.4;
      в 24.x флаг dcui убирается, в 22–23 он остаётся, а сбрасывается ipws.
    """
    rec709 = _load_profile("rec709_gamma24.json")
    srgb = _load_profile("srgb_iec61966.json")
    n_ocio = n_ws = 0
    for lst in walk(root):
        if lst.ltype != b"CLRS":
            continue
        ch = lst.children
        names = []
        ocio = False
        for c in ch:
            if c.cid == b"Utf8" and c.data[:1] == b"{":
                j = _json(c.data)
                if not j:
                    continue
                if j.get("baseProfileType") not in (None, 2):
                    ocio = True
                name = (j.get("baseColorProfile") or {}).get("colorProfileName")
                if name:
                    names.append(name)
        ids = [c.cid for c in ch]
        ocsp_empty = any(c.cid == b"ocsp" and i + 1 < len(ch) and ch[i + 1].cid == b"Utf8"
                         and not ch[i + 1].data for i, c in enumerate(ch))
        ws = b"dcui" in ids and ocsp_empty and not ocio
        if not (ocio or ws):
            continue
        prof = srgb if any("srgb" in s.lower() for s in names) else rec709
        icc = base64.b64decode(json.loads(prof)["baseColorProfile"]["colorProfileData"])
        new = []
        i = 0
        while i < len(ch):
            c = ch[i]
            nxt = ch[i + 1] if i + 1 < len(ch) else None
            if c.cid == b"mcsp" and nxt is not None and nxt.cid == b"Utf8":
                i += 2  # профиль медиа — убираем
                continue
            if c.cid == b"Mcsp" and nxt is not None and nxt.cid == b"Utf8":
                new += [c, Chunk(b"Utf8", b"")]
                i += 2
                continue
            if c.cid == b"ocsp" and nxt is not None and nxt.cid == b"Utf8":
                new += [c, Chunk(b"Utf8", prof)]
                i += 2
                continue
            if c.cid == b"apid":
                c = Chunk(b"apid", icc[84:100])
            elif ws and c.cid == b"dcui" and tfmt >= 0x5F:
                i += 1
                continue
            elif ws and c.cid == b"ipws" and tfmt <= 0x5E:
                c = Chunk(b"ipws", b"\0")
            new.append(c)
            i += 1
        lst.children = new
        if ocio:
            n_ocio += 1
        else:
            n_ws += 1
    if n_ocio:
        report.append("цветовых профилей OCIO заменено на ICC: %d" % n_ocio)
    if n_ws:
        report.append("футажу «рабочее пространство» задан Rec.709: %d" % n_ws)


def drop_props(root, matchnames, report, label):
    """Удалить свойства слоя по matchName (tdmn + следующий за ним поток)."""
    n = 0
    for lst in walk(root):
        if lst.ltype != b"tdgp":
            continue
        ch = lst.children
        new = []
        i = 0
        while i < len(ch):
            c = ch[i]
            if c.cid == b"tdmn" and c.data.split(b"\0")[0] in matchnames:
                i += 2
                n += 1
                continue
            new.append(c)
            i += 1
        lst.children = new
    if n:
        report.append("%s: %d" % (label, n))


def drop_pair(root, ltypes, cid, report, label):
    """Удалить чанк cid вместе со следующим за ним Utf8 внутри LIST указанных типов."""
    n = 0
    for lst in walk(root):
        if lst.ltype not in ltypes:
            continue
        ch = lst.children
        new = []
        i = 0
        while i < len(ch):
            if ch[i].cid == cid:
                i += 1
                if i < len(ch) and ch[i].cid == b"Utf8":
                    i += 1
                n += 1
                continue
            new.append(ch[i])
            i += 1
        lst.children = new
    if n:
        report.append("%s: %d" % (label, n))


def drop_source_alternate_stream(root, report):
    """В 22.x у «ADBE Layer Source Alternate» есть только blsv/blsi, без потока tdbs."""
    n = 0
    for lst in walk(root):
        if lst.ltype != b"tdgp":
            continue
        ch = lst.children
        for i, c in enumerate(ch):
            if c.cid == b"tdmn" and c.data.split(b"\0")[0] == b"ADBE Layer Source Alternate":
                j = i + 1
                while j < len(ch) and ch[j].cid in (b"blsv", b"blsi"):
                    j += 1
                if j < len(ch) and ch[j].is_list(b"tdbs"):
                    del ch[j]
                    n += 1
    if n:
        report.append("убрано потоков Source Alternate: %d" % n)


def truncate_chunks(root, cid, size, report, label):
    n = 0
    for lst in walk(root):
        for c in lst.children:
            if c.cid == cid and c.children is None and len(c.data) > size:
                c.data = c.data[:size]
                n += 1
    if n:
        report.append("%s: %d" % (label, n))


def set_version(root, tgt):
    fmt = bytes.fromhex(TARGETS[tgt]["fmt"])
    ver = bytes.fromhex(TARGETS[tgt]["ver"])
    for c in root:
        if c.cid == b"head":
            c.data = fmt + ver + c.data[8:]
        elif c.cid == b"svap":
            c.data = ver + c.data[4:]


def file_version(root):
    for c in root:
        if c.cid == b"head":
            return c.data[1], decode_version(c.data[4:8])
    raise ConvertError("corrupt", "В файле нет заголовка head")


def convert(src, dst, tgt):
    root, trailer = load(src)
    fmt, ver = file_version(root)
    if fmt <= FMT_BYTE[tgt]:
        raise ConvertError("already", "Проект уже версии %s — понижать до %s.x не нужно" % (ver, tgt),
                           ver=ver, tgt=tgt)
    report = ["исходная версия: %s" % ver]
    t = FMT_BYTE[tgt]
    if t <= 0x5F:  # 24.x и ниже не знают OCIO-профилей
        fix_color_profiles(root, report, t)
    if t <= 0x5E:  # hdrm (HDR) и цвет тени появились в 24.x
        drop_pair(root, (b"CLRS", b"LOm "), b"hdrm", report, "убрано настроек HDR")
        drop_props(root, {b"ADBE Shadow Color"}, report, "убрано свойств «цвет тени»")
    if t <= 0x5D:  # в 23.0 запись слоя выросла со 160 до 164 байт
        truncate_chunks(root, b"ldta", 160, report, "записей слоёв приведено к 22.x")
        drop_source_alternate_stream(root, report)
    set_version(root, tgt)
    save(dst, root, trailer)
    return report


def out_name(src, tgt):
    base, ext = os.path.splitext(src)
    p = "%s (AE %s.x)%s" % (base, tgt, ext)
    k = 2
    while os.path.exists(p):
        p = "%s (AE %s.x) %d%s" % (base, tgt, k, ext)
        k += 1
    return p


# ------------------------------------------------------------------ GUI ----
def gui():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ae_gui
    ae_gui.main([p for p in sys.argv[1:]])


def cli(args):
    tgt = "22"
    if "--to" in args:
        i = args.index("--to")
        tgt = args[i + 1].split(".")[0]
        del args[i:i + 2]
    if tgt not in TARGETS:
        sys.exit("Версия должна быть одной из: " + ", ".join(sorted(TARGETS)))
    code = 0
    for p in args:
        dst = out_name(p, tgt)
        try:
            rep = convert(p, dst, tgt)
            print("OK   %s -> %s\n     %s" % (p, dst, "; ".join(rep)))
        except Exception as e:
            print("FAIL %s: %s" % (p, e))
            code = 1
    sys.exit(code)


if __name__ == "__main__":
    if "--to" in sys.argv:
        cli(sys.argv[1:])
    else:
        gui()
