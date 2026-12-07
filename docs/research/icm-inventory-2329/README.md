# ICM inventory — stage 0 of #2328 (#2329)

**Pinned `origin/main`: `412ae6b58e9096296af21f569ac9acaa8226a96a`.** Read-only study of the repository and installed consumers. Only the files in this report are new.

## Выжимка для Артёма

Опись охватывает **4 232 файла и 126 областей**, с последним изменением на линии `main` и входящими ссылками. Нашлись ссылки не только в документах: в тестах, хуках, картах владения, OpenCode, DSH и скриптах доски. У **426** файлов не найдено входящих ссылок в проверенном наборе; это не доказательство ненужности. **К удалению не предлагается ничего.** Два отчёта в `docs/research/` по-прежнему служат входами в рабочие сценарии.

Фактические числа обвязки отличаются от оценки в карточке: установленный OpenCode получает **23** инструмента `agrpilot`, сервер AGR Tools регистрирует **86** инструментов (OpenCode явно разрешает четыре), а `agr --help` показывает **34** строки, из них **29** разных доступных имён команд по справке. У OpenCode уже есть тонкие вызовы ядра для подготовки сцены и обмера FBX, но часть логики стен и приёмки фрагмента ещё живёт в обвязке. Переносить всё разом нельзя: одни и те же имена обслуживают разные договоры и клиентские разрешения.

Замер покрывает **10 сценариев и 169 узлов**, включая 80 веток с решением Артёма. У каждого из девяти готовых сценариев получается **4–5 чтений после `AGENTS.md`** до этапа при общепринятом холодном маршруте отчёта; замороженный NPM-lite доходит лишь до остановки. В **50 узлах** даже репозиторные материалы этапа превышают 8 000 токенов при чтении целых указанных файлов. В типовом `oks-vpm` до этапа — **9 741 токен и 4 чтения**; самый тяжёлый узел `validate` — **20 004 токена на этапе**. Это воспроизводимый замер контента репозитория, не расход модели: реальный сеанс дополнительно читает файлы объекта и может резать источники по страницам.

**Предлагаю согласовать один пилот:** `AGENTS.md` → индекс → договор конкретного этапа OKS VPM для типового этажа. В договоре: точные входы, что не читать, команда, выход и одна проверка либо остановка с картинкой. Источники правил, команды и текущие маршруты пока остаются на месте. Только после сравнения на одних входах решать, какие части OpenCode передать в существующее ядро, что оставить клиенту, и как повторить путь в DSH. На этом этапе требуется одобрение предложения, а не разрешение начать перенос.

## Report index

| Item | Artifact |
|---|---|
| Tree, role, change date, inbound witness | [Areas](areas.csv) · [one row for every tracked file](inventory.csv) |
| Consumers and evidence boundary | [Incoming references](references.csv) · [external source fingerprints](external-sources.csv) · [board cron consumers](cron-consumers.csv) |
| Operation, owner, overlap, OpenCode dispatch | [Operation map](operations.md) · [installed MCP catalog](mcp-catalog.csv) · [`agr` dispatch help](agr-cli.csv) |
| Every scenario, stage, stop, evidence and cost | [Routes and picture index](scenarios.md) · [per-cell summary](scenario-baseline.csv) · [all nodes](scenario-stages.csv) · [decision branches](decision-stops.csv) · [per-read measurements](read-ledger.csv) |
| Proposed agent path and migration map | [Proposal for approval](migration.md) |
| Pinned inputs, what the evidence means and replay instructions | [Method](method.md) |

The two large CSVs can be downloaded as raw files if GitHub suppresses its inline table preview. Filter `references.csv` by `target` to see the consumers of a path; filter by `consumer_kind` to separate tests, hooks, maps and outside consumers. Use the report to decide what to inspect, not as authority to remove an unreferenced file.
