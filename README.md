# IFC Loss 0.1.0

Find handover regressions in two local IFC STEP exports. A missing property that used to exist (lost) deserves a different investigation from a long-standing gap (persistent). No network calls during analysis. Reports contain model data. Keep them private.

## Quick start / Быстрый старт

Python 3.11–3.13, from the extracted directory / из распакованной папки.
Install with internet access / для установки нужен интернет.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m unittest -v
ifc-loss examples/before.ifc examples/after.ifc --require Pset_WallCommon.FireRating --out review
```

On Windows PowerShell replace the second command with
`.venv\Scripts\Activate.ps1`. В PowerShell используйте эту команду вместо второй.

Open review/report.html. The sample intentionally exits 1 with a rename and two lost fields (material and fire rating). CSV and JSON sit alongside HTML. Use a fresh directory per run. Repeat --require for each exact, case-sensitive Pset.Key. Rules apply to every IfcElement, including openings. Use homogeneous exports for class-specific checks.

* Compares GlobalId, class, Name, Description, Tag, material assignment and requested scalar properties including type inheritance via IfcOpenShell. Missing means absent, null or blank as returned by the reader. Zero and false count as present. Collections and reader exceptions can produce unknown. Ambiguous GUIDs are flagged with STEP numbers and skipped.
* New IDs mean addition/removal. No geometry, unit conversion, material layer comparison or schema validation. Material assignment alone passes. Invalid exports, repeated property names and unsupported IFC encodings may cause incorrect findings. Use trusted IFC files. Samples are synthetic IFC4 fragments.
* Exit 0 means no errors or unknowns, 1 errors, 2 usage or IO failure, 3 unresolved checks without errors. Empty scope fails. Values are JSON-formatted text for scalars. CSV prefixes potentially active cells with an apostrophe.
* For broader comparisons see [IfcDiff](https://docs.ifcopenshell.org/ifcdiff.html). For IDS rules see [IfcTester](https://docs.ifcopenshell.org/ifctester.html).
* Contributions welcome. Include a minimal synthetic example, expected result and regression test. Never attach production data.

## Русский

Сравните старую и новую выгрузку IFC локально. Откройте review/report.html, рядом лежат CSV и JSON. Пример специально возвращает код 1. Стена переименована и потеряла материал и огнестойкость. Для следующего запуска задайте новую папку. Повторяйте --require для каждого свойства с точным регистром. Требования относятся ко всем IfcElement, включая проёмы. Для правил по отдельному классу используйте однородные выгрузки.

Сопоставление по GlobalId. Проверяются класс, имя, описание, марка Tag, назначение материала и указанные простые свойства с наследованием от типа. Дубли GUID исключаются из сопоставления с указанием номеров STEP. Смена GUID выглядит как удаление и добавление. lost означает потерю, persistent — пропуск в обеих версиях, missing on addition — пропуск у нового элемента. Пустая строка считается пропуском, ноль и false допустимы. unknown означает, что прочитать или сравнить значение не удалось.

Коды выхода — 0 без ошибок и неопределённости, 1 ошибки, 2 проблема запуска или файлов, 3 неопределённость без ошибок. Пустая выборка в любой версии даёт ошибку. Проверка не охватывает геометрию, состав слоёв, единицы и соответствие схеме. Достаточно назначения материала. Повторяющиеся имена свойств и некорректный IFC могут исказить результат. Примеры — синтетические фрагменты IFC4. Используйте доверенные файлы. Анализ работает без сети. Отчёты содержат данные модели. Для сообщений об ошибках приложите только синтетический пример и ожидаемый результат.


![Synthetic report / Пример отчёта](report-preview.png)

## Release gate / Проверка перед выдачей

After installation / после установки:

```sh
ifc-loss examples/before.ifc examples/after.ifc --rules examples/rules.json --out gate
ifc-loss examples/after.ifc examples/after.ifc --exceptions examples/exceptions.json --out accepted
```

The first command fails with two losses on one changed wall. The second passes with one reviewed exception. Default policy requires Material on all elements. --rules replaces it with a JSON object mapping IFC classes to lists of mandatory fields. Subclasses inherit all matching rules. --require always adds global checks. Review the JSON summary and rows, including old and new values. Changes count unique matched elements with known differences in tracked fields. Added and removed IDs are informational. Ambiguous IDs are counted separately.

Only persistent gaps can be waived by exact GUID, field and finding with a nonempty reason. Keep exceptions scoped to one project and review them with each release. An unused waiver or rule without targets warns. PASS (0) permits delivery, WARN (3) requires review, FAIL (1) blocks delivery. Invalid configuration or input (2) stops execution. See .github/workflows/test.yml for CI. For the tested Linux Python 3.12 runtime, replace the install step with python -m pip install -c constraints-linux312.txt .

Первая команда блокирует выдачу из-за двух потерь у одной стены. Вторая проходит с одним согласованным исключением. По умолчанию материал обязателен для всех элементов. Файл --rules заменяет это правило списками обязательных полей для классов и их подклассов. Правила суммируются. --require добавляет общие требования. В сводке changed каждый изменённый элемент учтён один раз по известным различиям выбранных полей. Добавления и удаления справочные. Неоднозначные GUID учитываются отдельно.

В --exceptions допускаются только старые пропуски persistent с точным GUID, полем и обоснованием. Храните исключения отдельно по проектам и пересматривайте при выдаче. Неиспользованное исключение или правило без объектов дают WARN. PASS разрешает выдачу, WARN требует проверки, FAIL блокирует выдачу. Пример CI находится в .github/workflows/test.yml.

## Roadmap / Планы

1. Test type overrides and duplicate property names with synthetic fixtures. Проверить наследование и одноимённые свойства.
2. Pilot BCF export after round-trip checks with independent viewers. Экспорт BCF после проверки импорта в независимых просмотрщиках.
3. Benchmark large openly licensed exports and publish reproducible timings. Замерить скорость на больших открытых моделях.
## Licensing / Лицензии

MIT covers this original project only. Dependencies are installed separately.
MIT относится только к этому проекту. Зависимости устанавливаются отдельно.
Runtime metadata checked on Linux, Python 3.12 (other resolutions may vary):

- ifcopenshell 0.8.4.post1 LGPL-3.0-or-later
- isodate 0.7.2 BSD three-clause, lark 1.3.1 MIT
- numpy 2.6.0 BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0
- python-dateutil 4.0.0 and shapely 2.2.0 BSD-3-Clause
- typing_extensions 4.16.0 PSF-2.0, tzdata 2026.6 Apache-2.0

Build with setuptools (MIT). CI uses GitHub checkout and setup-python (MIT).
Refer to installed distributions for bundled component notices.
