# GEO/FBX Auto Import

![GEO/FBX Auto Import](cover.png)

Аддон Blender для импорта **ASCII FBX** (формат по умолчанию в экспорте Houdini) и **геометрии Houdini** (`.geo`, `.bgeo`, `.bgeo.sc`) с автоопределением формата.

*English documentation: [README.md](README.md)*

## Проблема

Houdini по умолчанию экспортирует FBX в ASCII — а встроенный импортёр Blender отвечает «ASCII FBX files are not supported». Обычный обход — отдельный шаг конвертации (Autodesk FBX Converter, переэкспорт). Аддон читает ASCII FBX прямо в Blender. Бинарные `.bgeo` и упакованные `.bgeo.sc` тоже парсятся нативно — установленный Houdini не нужен.

## Возможности

**Автоопределение формата** — просто перетащите файл, формат определяется по содержимому:

| Формат | Импорт |
|---|---|
| Houdini BGEO (бинарный, `.bgeo`) | свой парсер (токен-поток NSJb) |
| Houdini упакованный BGEO (`.bgeo.sc`) | свой парсер (blosc2 + NSJb, через bundled libblosc2.dll) |
| Houdini GEO (`.geo`): современный JSON и легаси PGEOMETRY | свой парсер |
| Гzip-обёртки (`.geo.gz`, `.bgeo.gz`) | распаковываются автоматически |
| FBX ASCII (Houdini, 3ds Max) | свой парсер |
| FBX binary | встроенный импортёр Blender |

**FBX ASCII:** меши с нормалями и UV, мультиматериалы (→ Principled BSDF), свет (Point / Sun / Spot / Area), камеры.

**Houdini геометрия:** вершины, полигоны (closed/open), кривые — как рёбра, примитивы PolySoup, нормали (point и corner scope), UV (point и corner scope), vertex colors (Cd), detail-атрибуты, point-группы (→ vertex groups) и primitive-группы (→ слоты материалов). Большие меши (миллионы полигонов) собираются быстрым путём напрямую в буферы Blender.

**Drag-and-drop:** перетащите `.fbx`, `.geo` или `.bgeo` в 3D Viewport. Бинарный FBX продолжает работать — уходит во встроенный импортёр.

## Установка

Требуется Blender 4.2+

1. Скачайте `fbx_ascii_import.zip` со страницы [последнего релиза](https://github.com/abyrvalg379/fbx-ascii-import/releases/latest)
2. Blender → Edit → Preferences → Add-ons → Install…
3. Включите **Import-Export: GEO/FBX Auto Import**

## Использование

- **File → Import → GEO/FBX Auto (.fbx .geo .bgeo)**
- или drag-and-drop в 3D Viewport

## Ограничения

- Без костей / скина / анимации — только меши, свет и камеры
- Протестированные диалекты ASCII: Houdini 20.x, 3ds Max
- Геометрия протестирована на Houdini 20.0 / 20.5 (`.bgeo` NSJb, упакованный `.bgeo.sc`, современный `.geo`)
- Volume и packed-disk примитивы не импортируются; контейнеры внутри `.bgeo.sc` отличные от `scf1` не поддерживаются
- Для `.bgeo.sc` нужна Windows (bundled `libblosc2.dll`; `.geo` / `.bgeo` работают везде)

## Лицензия

GPL-2.0-or-later — см. [LICENSE](LICENSE).

Автор: **Maksim Kovalev**
