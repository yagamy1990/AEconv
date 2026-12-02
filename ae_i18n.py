# -*- coding: utf-8 -*-
"""Строки интерфейса AEconv: русский, английский, китайский (упрощённый)."""
import ctypes
import json
import os

LANGS = [("ru", "RU"), ("en", "EN"), ("zh", "中文")]

STRINGS = {
    "subtitle": {
        "ru": "Пересохранение проектов After Effects в старые версии",
        "en": "Save After Effects projects for older versions",
        "zh": "将 After Effects 项目另存为旧版本",
    },
    "save_for": {"ru": "СОХРАНИТЬ ДЛЯ", "en": "SAVE FOR", "zh": "保存为"},
    "projects": {"ru": "Проекты", "en": "Projects", "zh": "项目"},
    "count": {"ru": "{n} шт.", "en": "{n} files", "zh": "{n} 个文件"},
    "done_of": {"ru": "{done} из {n} готово", "en": "{done} of {n} done", "zh": "已完成 {done}/{n}"},
    "drop": {
        "ru": "Перетащите сюда файлы .aep",
        "en": "Drop .aep files here",
        "zh": "将 .aep 文件拖到这里",
    },
    "or_add": {
        "ru": "или нажмите «Добавить»",
        "en": "or click “Add”",
        "zh": "或点击“添加”",
    },
    "error": {"ru": "ошибка", "en": "error", "zh": "错误"},
    "add": {"ru": "＋  Добавить", "en": "＋  Add", "zh": "＋  添加"},
    "clear": {"ru": "Очистить", "en": "Clear", "zh": "清空"},
    "convert": {"ru": "Конвертировать", "en": "Convert", "zh": "转换"},
    "converting": {"ru": "Конвертирую…", "en": "Converting…", "zh": "正在转换…"},
    "hint": {
        "ru": "Оригиналы не меняются: рядом появится «имя (AE {t}.x).aep»",
        "en": "Originals stay untouched: “name (AE {t}.x).aep” is saved next to them",
        "zh": "原文件不会改动，旁边会生成“名称 (AE {t}.x).aep”",
    },
    "working": {
        "ru": "Конвертирую файлов: {n} → {t}.x…",
        "en": "Converting {n} file(s) to {t}.x…",
        "zh": "正在将 {n} 个文件转换为 {t}.x…",
    },
    "done_file": {
        "ru": "Готово: {name}  —  щёлкните, чтобы показать в папке",
        "en": "Done: {name}  —  click to show in folder",
        "zh": "完成：{name}  —  点击在文件夹中显示",
    },
    "done_sum": {
        "ru": "Готово: {ok} из {n}. Наведите на строку — подробности.",
        "en": "Done: {ok} of {n}. Hover over a row for details.",
        "zh": "完成 {ok}/{n}。将鼠标悬停在某一行上查看详情。",
    },
    "dialog": {
        "ru": "Проекты After Effects",
        "en": "After Effects projects",
        "zh": "After Effects 项目",
    },
    # ошибки конвертера (коды из ae_downgrade.ConvertError)
    "err_not_aep": {
        "ru": "Это не проект After Effects (.aep)",
        "en": "This is not an After Effects project (.aep)",
        "zh": "这不是 After Effects 项目 (.aep)",
    },
    "err_already": {
        "ru": "Проект уже версии {ver} — понижать до {tgt}.x не нужно",
        "en": "The project is already version {ver}, no need to convert it to {tgt}.x",
        "zh": "项目已是 {ver} 版本，无需转换为 {tgt}.x",
    },
    "err_corrupt": {
        "ru": "Файл повреждён или это не проект After Effects",
        "en": "The file is damaged or is not an After Effects project",
        "zh": "文件已损坏或不是 After Effects 项目",
    },
}


def tr(lang, key, **kw):
    s = STRINGS[key].get(lang) or STRINGS[key]["en"]
    return s.format(**kw) if kw else s


def _settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AEconv", "settings.json")


def system_lang():
    try:
        lid = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x19: "ru", 0x04: "zh"}.get(lid, "en")
    except Exception:
        return "en"


def load_lang():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            lang = json.load(f).get("lang")
        if lang in dict(LANGS):
            return lang
    except Exception:
        pass
    return system_lang()


def save_lang(lang):
    try:
        p = _settings_path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"lang": lang}, f)
    except Exception:
        pass
