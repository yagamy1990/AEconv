<p align="center">
  <img src="assets/AEconv.png" width="112" alt="AEconv">
</p>

<h1 align="center">AEconv</h1>

<p align="center">
  Пересохранение проектов <b>After Effects</b> из новых версий в старые — без After Effects.<br>
  Проект из AE 2026 → откроется в AE 2022, 2023 или 2024/2025.<br>
  <sub>Save After Effects projects for older versions · 将 After Effects 项目另存为旧版本</sub>
</p>

<p align="center">
  <a href="../../releases/latest"><b>⬇ Скачать для Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://t.me/psyhhs">Telegram</a>
</p>

<p align="center">
  <img src="docs/screenshot.png" width="480" alt="Окно AEconv">
</p>

Интерфейс на трёх языках — **русский, English, 中文** (переключатель справа вверху).

<p align="center">
  <img src="docs/screenshot_en.png" width="300" alt="AEconv — English">
  &nbsp;
  <img src="docs/screenshot_zh.png" width="300" alt="AEconv — 中文">
</p>

## Зачем

After Effects умеет «Сохранить копию как…» только на одну-две версии назад, а
открыть проект из более новой версии старый AE не может совсем. AEconv делает
это сам: разбирает файл `.aep` и повторяет те изменения, которые After Effects
вносит при сохранении копии для старой версии.

## Как пользоваться

1. Скачайте архив со страницы [Releases](../../releases/latest) и распакуйте.
2. Запустите `AEconv.exe` (Python и After Effects не нужны).
3. Перетащите в окно файлы `.aep` или целую папку, выберите версию и нажмите
   **«Конвертировать»**.

Исходный проект не меняется — рядом появляется `имя (AE 22.x).aep`.

> Если Windows пишет «Система Windows защитила ваш компьютер» — нажмите
> «Подробнее» → «Выполнить в любом случае». У программы нет цифровой подписи.

## Что поддерживается

| Откуда | Куда |
| --- | --- |
| After Effects 2023, 2024, 2025, 2026 (23.x–26.x) | 22.x (AE 2022), 23.x (AE 2023), 24.x (AE 2024 и 2025) |

Что меняется в проекте:

- версия в заголовке файла;
- цветовые профили OCIO (2025/2026) → ICC: Rec.709 Gamma 2.4 или sRGB;
- для футажа «как рабочее пространство» прописывается Rec.709, как это делает AE;
- для 22.x/23.x убираются настройки HDR и свойство *Shadow Color*;
- для 22.x запись слоя приводится к старому размеру (164 → 160 байт)
  и убирается поток *Source Alternate*.

Как и при сохранении из самого After Effects, функции, которых нет в старой
версии (новые эффекты, OCIO-цвет футажа), там будут недоступны или заменены.

## Проверка

- Проекты 23.0–26.0, сконвертированные в 22.x, открываются и рендерятся в
  After Effects 2022 (22.6); кадр из проекта 26.0 совпадает с рендером
  оригинала в AE 2026.
- Файлы 22.x, 23.x и 24.x по структуре совпадают с копиями, которые After
  Effects сохраняет сам (для 24.x — без отличий).
- Варианты 23.x и 24.x в самих AE 2023/2024 не открывались.

## Командная строка

```
python ae_downgrade.py проект.aep [ещё.aep ...] --to 22
```

## Сборка из исходников

Нужны Python 3.11+, [Pillow](https://pypi.org/project/pillow/) и
[PyInstaller](https://pypi.org/project/pyinstaller/).

```
python AEconv.pyw        # запустить окно из исходников
build_exe.bat            # собрать app\AEconv\AEconv.exe
```

| Файл | Что это |
| --- | --- |
| `ae_downgrade.py` | конвертер: разбор RIFX/`.aep` и правила понижения |
| `ae_gui.py` | окно программы (Tkinter + Pillow) |
| `ae_i18n.py` | строки интерфейса: русский, английский, китайский |
| `AEconv.pyw` | точка входа |
| `profiles/` | ICC-профили в формате After Effects 22–24 |
| `assets/` | иконка и фоновое видео |
| `tools/make_icon.py` | рисует иконку |

## Лицензия

[MIT](LICENSE). After Effects — товарный знак Adobe; проект с Adobe не связан.
