# GEO/FBX Auto Import

![GEO/FBX Auto Import](cover.png)

Аддон Blender для импорта **геометрии Houdini** — `.bgeo`, упакованного `.bgeo.sc`, `.geo` — и **ASCII FBX** с автоопределением формата. Установленный Houdini не нужен.

*English documentation: [README.md](README.md)*

## Проблема

Houdini всё гоняет через BGEO — кэши симов, ассеты из других цехов, USD-пайплайны — а Blender не умеет читать ни один из этих форматов. И даже в 2026-м экспорт FBX из Houdini по умолчанию остаётся ASCII, от которого встроенный импортёр Blender отмахивается: «ASCII FBX files are not supported». Обычный обход — цепочка конвертаций (переэкспорт из Houdini, Autodesk FBX Converter…). Этот аддон читает все эти форматы напрямую, как есть.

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

**Houdini геометрия:** вершины, полигоны (closed/open), кривые — как рёбра, примитивы PolySoup, нормали (point и corner scope), UV (point и corner scope), vertex colors (Cd), detail-атрибуты, point-группы (→ vertex groups) и primitive-группы (→ слоты материалов). Большие меши (миллионы полигонов) собираются быстрым путём напрямую в буферы Blender.

**FBX ASCII:** меши с нормалями и UV, мультиматериалы (→ Principled BSDF), свет (Point / Sun / Spot / Area), камеры.

**Drag-and-drop:** перетащите любой поддерживаемый файл в 3D Viewport. Бинарный FBX продолжает работать — уходит во встроенный импортёр.

## Установка

Требуется Blender 4.2+ (для `.bgeo.sc` нужна Windows — используется bundled `libblosc2.dll`; остальные форматы работают везде)

1. Скачайте `fbx_ascii_import.zip` со страницы [последнего релиза](https://github.com/abyrvalg379/geo-fbx-auto-import/releases/latest)
2. Blender → Edit → Preferences → Add-ons → Install…
3. Включите **Import-Export: GEO/FBX Auto Import**

## Использование

- **File → Import → GEO/FBX Auto (.fbx .geo .bgeo .bgeo.sc)**
- или drag-and-drop в 3D Viewport

## Ограничения

- Без костей / скина / анимации — только меши, свет и камеры
- Форматы протестированы на выводе Houdini 20.0 и 20.5; ASCII FBX от 3ds Max
- Volume и packed-disk примитивы не импортируются; контейнеры внутри `.bgeo.sc` отличные от `scf1` не поддерживаются

## Лицензия

GPL-2.0-or-later — см. [LICENSE](LICENSE).

Автор: **Maksim Kovalev**
