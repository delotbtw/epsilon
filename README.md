# Эпсилон

Веб-сервис, который за 10 минут находит билеты по матанализу, которые студент знает плохо.

Для кого: студенты 1–2 курса за 1–2 недели до экзамена по билетам. Студент проходит короткий диагностический тест, видит проценты по разделам и список слабых билетов, повторяет их по ответу и карточкам и отмечает «Знаю» / «Не знаю». Регистрации нет: прогресс привязан к браузеру (cookie).

Название — отсылка к ε из определения предела: сервис ищет, где знаний «не хватает на эпсилон».

## Запуск с нуля

Нужен Python 3.12.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # боевой набор: requirements.txt
python seed.py
uvicorn app.main:app --reload
```

Приложение: http://127.0.0.1:8000

`python seed.py` создаёт `app.db` из `data/matan.json` и при каждом запуске пересоздаёт БД с нуля (отметки и попытки стираются). Проверка контента без записи в БД:

```bash
python seed.py --check data/matan.json
```

## Запуск через Docker

```bash
make up
```

Приложение: http://127.0.0.1:8000. БД лежит в volume `epsilon_data`, при повторном `make up` данные сохраняются.

| Команда | Что делает |
| --- | --- |
| `make up` | собрать образ и запустить в фоне |
| `make down` | остановить |
| `make logs` | логи |
| `make restart` | перезапустить |
| `make test` | тесты в контейнере |
| `make shell` | оболочка в контейнере |
| `make clean` | остановить и удалить volume с данными |

Если изменили `data/matan.json`, выполните `make clean`, затем `make up`: seed в контейнере запускается только при отсутствии БД.

## Тесты

```bash
pytest -q
```

Тесты `tests/test_acceptance.py` проверяют критерии AC-1…AC-8 из [docs/spec.md](docs/spec.md) на фикстуре `tests/fixtures/sample.json`.

## Структура

```text
app/main.py          create_app(db_path), маршруты, middleware для cookie sid
app/db.py            схема, подключение, запросы, логика слабых билетов
app/templates/       base.html, index.html, test.html, results.html, ticket.html
app/static/style.css стили по брендбуку
data/matan.json      контент: разделы, билеты, вопросы, карточки
seed.py              загрузка и проверка контента
tests/               pytest, tests/fixtures/sample.json
docs/                спецификация, брендбук, пайплайн, журнал ролей
.claude/skills/      свой скилл ticket-digitizer
Dockerfile, docker-compose.yml, Makefile
```

Стек: Python 3.12, FastAPI, Jinja2, стандартный `sqlite3`, KaTeX с CDN. Без JS-фреймворков и сборки фронтенда.

## Участники

Группа М8О-102БВ-26.

- Никита Рыжков — разработка приложения, загрузка данных и запуск, автотесты, README, скриншот MCP.
- Роман Тепляков — исследование, контент (оцифровка билетов через скилл, вопросы теста), презентация.

## Агентные роли

Разработка шла по [docs/pipeline.md](docs/pipeline.md): главная сессия Claude Code — оркестратор, она запускает субагентов, проверяет результат командами и коммитит. Полный журнал с входом, проверкой и итогом каждого шага — [docs/agents-log.md](docs/agents-log.md).

| Шаг | Роль | Что сделала |
| --- | --- | --- |
| W0 | python-developer | каркас, схема БД, `seed.py`, загрузка контента |
| W1 | tester | тесты AC-1…AC-8 (сначала красные) |
| W2 | python-developer | логика слабых билетов, маршруты, cookie `sid` |
| W3 | frontend-developer | шаблоны, стили, подключение KaTeX |
| Docker | devops | Dockerfile, docker-compose.yml, Makefile |
| W3b | frontend-developer | редизайн по [docs/brandbook.md](docs/brandbook.md) |
| S1, S2 | оркестратор | скилл `ticket-digitizer`, оцифровка 21 билета |

Разработчик не проверяет себя сам: приёмку делают тесты от отдельной роли и проверки оркестратора. Шаги ревью другой моделью (W4) и правок по ревью (W5) не выполнялись по решению команды.

## Свой скилл

[.claude/skills/ticket-digitizer/SKILL.md](.claude/skills/ticket-digitizer/SKILL.md) — оцифровывает фото рукописного ответа на билет в запись для `data/matan.json`: `answer_tex` в LaTeX, вопросы с вариантами и карточки. На вход: путь к фото, номер билета, название и id раздела. Результат — 21 билет (№1–19, 21, 22; №20 в конспекте пуст). Неразборчивые места собраны в [docs/content-review.md](docs/content-review.md), все помечены «не проверено».

## Сторонний MCP

Для сверки с актуальной документацией (FastAPI, Starlette, Jinja2, KaTeX, MDN) использовался Context7 MCP: `resolve-library-id` → `query-docs`. Выдержки прикладывались к брифам субагентов.

Скриншот вызова и результата: `docs/mcp-context7.png` (TODO: сделать и положить файл).

## Результаты проверки с пользователями

TODO: интервью и пробное использование ещё не проведены, заполнить по итогам.

## Известные ограничения

- Контент оцифрован с фото, формулы нужно сверить с оригиналом ([docs/content-review.md](docs/content-review.md)).
- В билетах №7, №10, №18, №19 нет части доказательств и определений.
- Тема ещё не согласована с преподавателем.
