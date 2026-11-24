# AGENTS.md — правила для ИИ-агентов проекта «Эпсилон»

«Эпсилон» — веб-сервис, который за 10 минут находит билеты по матанализу, которые студент знает плохо.
Единственный источник требований — [docs/spec.md](docs/spec.md). Внешний вид — [docs/brandbook.md](docs/brandbook.md). Порядок работ и промпты — [docs/pipeline.md](docs/pipeline.md).

## Стек (не менять без решения команды)
- Python 3.12, FastAPI, Jinja2, стандартный `sqlite3` (без ORM), KaTeX с CDN.
- Тесты: pytest + `fastapi.testclient.TestClient`.
- Без JS-фреймворков и без сборки фронтенда. JS допускается только для автоотрисовки KaTeX и переключателя темы (небольшой inline-скрипт, без библиотек).

## Структура
```text
app/main.py          create_app(db_path), маршруты, middleware для cookie sid
app/db.py            схема, подключение, запросы, логика слабых билетов
app/templates/       base.html, index.html, test.html, results.html, ticket.html
app/static/style.css
data/matan.json      контент (формат описан в spec.md, раздел 4)
seed.py              загрузка и проверка контента
tests/               pytest, tests/fixtures/sample.json
docs/                спецификация, пайплайн, журнал ролей, ревью
```

## Команды
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # боевой набор: requirements.txt
python seed.py                 # создаёт app.db из data/matan.json
python seed.py --check data/matan.json
uvicorn app.main:app --reload  # http://127.0.0.1:8000
pytest -q
```

## Правила
- Код, имена файлов и функций на английском. Текст интерфейса на русском.
- Делать только то, что сказано в задаче и spec.md. Не добавлять функций «на будущее».
- Если в spec.md чего-то не хватает или оно противоречит задаче — **остановиться и написать вопрос**, не придумывать.
- Не менять тесты, чтобы они прошли. Если тест кажется неверным — остановиться и объяснить почему.
- Никакого `|safe` в шаблонах: LaTeX выводится с автоэкранированием, KaTeX рендерит текст на клиенте.
- Только параметризованные SQL-запросы.
- Файл не длиннее ~300 строк.
- По библиотекам (FastAPI, Starlette, Jinja2, KaTeX) сверяться с актуальной документацией через **Context7 MCP**, а не по памяти. Если у агента нет MCP-инструментов — опираться на выдержки, которые приложил оркестратор.
- В конце работы: `pytest -q` зелёный (кроме шагов, где сказано обратное).
- Субагенты не коммитят и не пишут в docs/agents-log.md: коммит (Conventional Commits) и журнал ведёт главная сессия-оркестратор (см. CLAUDE.md).

## Отчёт агента (≤ 15 строк)
1. Что сделано (файлы).
2. Результат `pytest -q` (последняя строка вывода).
3. Открытые вопросы / допущения.
