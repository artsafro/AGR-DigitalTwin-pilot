# Политика мёржа (кратко для Артёма)

Один файл правил: `docs/agents/MERGE_POLICY.yaml` (#2038). Классификатор `tools/merge_policy.py` только читает
GitHub и пишет журнал; права мёржа у него нет. Режим сейчас — **наблюдение**: журнал
`C:/x/merge-policy-observe/decisions.jsonl` показывает, куда попал бы каждый открытый PR; ничего не вливается.

## Три корзины

| Корзина | Что | Основание |
|---|---|---|
| `auto` — вливается само после CLEAN-ревью на текущем коммите | исправление красного main (ветка `fix/red-main-*`, одно, правило 74); очередь гигиены (`kpi/hygiene_autoqueue.json`); только research/experiments/decisions/measurements; малый PR (≤ 200 строк, без защищённых путей, без вашего решения в карточке) | ваши слова ниже |
| `artem` — только по вашему слову («Мерджи #N») | меняет сданную модель / геометрию / текстуры / принятые файлы / библиотеку, а также код, который их строит (все `.py` в `jobs/`, хуки задач, `passport.json`, текстуры, `src/dt_ai/{geometry,materials,parts,placement,cad}`, `tools/{export,blender,max,materials,ground,flora,windows,library,review}`, `src/dt_ai/publish`); меняет порядок работы агентов (хуки, скелеты, правила ревью, AGENTS.md, `docs/agents/`, маршруты); изменение процесса (инструкция, навык, инструмент, память, архитектура) без сравнения с базовой линией на тренажёре [D432] — малый PR в `tools/`, `src/`, `scripts/`, `adapters/` идёт сюда без действительной [квитанции D432](#d432-receipt) (`unmeasured_process_change`); хуки (`.claude/hooks`, `tools/hooks`, `tools/git-hooks`) и сам классификатор с его правилами (`tools/merge_policy.py`, `MERGE_POLICY.yaml`) — даже в очереди гигиены; в карточке было ваше решение; рабочий код больше 200 строк — даже в очереди гигиены; всё, что не покрыто согласием | D234, D432, правило 75 |
| `never` — автоматика не вливает никогда | `.github/`, `data/`, `standards/`, `benchmark/` | матрица прав (WORKFLOW), список PROTECTED в agr_automerge |

Правила проверяются сверху вниз, первое совпадение решает (порядок — в YAML). Важно: исправление
красного main (`fix/red-main-*`, правило 74) стоит выше всех правил `artem` — такой PR идёт в `auto`,
даже если правит хуки или `.py` задачи (обязательное условие — он один и ревью CLEAN). Кроме путей есть
текстовые классификаторы («меняет сданную модель», «меняет, как работают агенты»): они цитируют
найденную фразу и пропускают фразы с отрицанием («No accepted file changed»).

## D432 receipt

- `Trainer A/B: path/to/ab.json` — путь к машинному отчёту `agr trainer ab`, относительно корня
  репозитория или полный путь внутри репозитория / `G:/Мой диск/AGR-evidence`. Нужен читаемый
  `trainer-ab/1` с двумя оценёнными прогонами и итогом `fixed` или `unchanged`. Команда, ссылка,
  произвольный ID, отсутствующий отчёт, `inconclusive` и `regressed` не снимают правило.
  **PR binding (#2155, #2159):** Each changed PR path covered by the rule must be in `edit.files` and have
  an `edit.new_sha256` entry matching the exact regular-file blob bytes at GitHub's `headRefOid` (not local
  checkout bytes). Use Git blob bytes when preparing the NEW variant: a line-ending or filter conversion
  also changes the hash. Trainer checks that both applied overlays match the preflight inventory.
  The report's `origin_main` must be an ancestor of the PR base (`baseRefOid`, or local `origin/<base>` if
  omitted), with a nonnegative gap of at most 30 days between their Git committer timestamps. This is a
  base-drift limit, not wall-clock expiry. A report without hashes, a covered deletion without a matching
  blob, or missing local Git objects does not exempt the PR; the classifier does not fetch them.
- `Regression test only (bug fix): tests/test_example.py::test_regression` — для очевидного исправления:
  полный pytest node ID, без команды или пояснения после него. Классификатор проверяет формат, не
  собирает тесты с ветки PR; RED и GREEN остаются отдельными доказательствами автора.
- Метка начинает строку заголовка или описания PR. Допустимы список, отдельная ячейка таблицы,
  выделение метки жирным и обратные кавычки вокруг значения. Квитанция снимает только
  `unmeasured_process_change`: остальные правила и условия мёржа остаются в силе.

## Условия для ЛЮБОГО мёржа
main зелёный (нет `STOP_AUTOMERGE`; кроме самого исправления красного main) · база = main (PR поверх
другой ветки — отказ с названием базы) · не черновик · MERGEABLE · последний вердикт ревьюера
(`## Review rN ...: CLEAN at <sha>`, P1/P2/P3 = 0/..) на текущем коммите; комментарии автора вердиктом не считаются ·
ревьюер-профиль ≠ автор-профиль; если автор или ревьюер не назван — отказ.

## Ваши согласия (дословно)
- 2026-11-14: «автомердж тоже норм» — малые чистые PR (≤ 200 строк).
- 2026-11-25: «Принимаю» — очередь гигиены вливается после чистого ревью, по одному, с полным прогоном; рабочий код и
  всё, что меняет модели, — вручную (правило 75).
- 2026-11-09 (D234): «Мерджи #N» — одноразовое разрешение на конкретный PR; так вливается код и модели.
- Правило 74 (2026-11-25) и правило 2026-10-15 для research-документов записаны текстом правил; ваших дословных слов
  к ним в файлах нет — в YAML это помечено.

## Команды
```
uv run python tools/merge_policy.py classify --pr 2033        # корзина + причины + невыполненные условия
uv run python tools/merge_policy.py observe                   # журнал по всем открытым PR
uv run python tools/merge_policy.py backtest --limit 10       # сверка с тем, как PR влились на деле
```
Включить реальный автомёрж по этой политике можно только вашим словом (вне #2038).
Заметка «что изменил / зачем / как откатить» для автоматических пушей: `docs/agents/STEWARD_NOTE.md`.
