# Эпсилон

Веб-сервис, который за 10 минут находит билеты по матанализу, которые студент знает плохо.

Для кого: студенты 1–2 курса за 1–2 недели до экзамена по билетам. Курс разбит на темы, темы — на подтемы (билеты), у каждой подтемы есть вопросы. Студент выбирает тему и проходит проверку с вопросами по подтемам, затем видит процент по теме и по каждой подтеме, историю проверок и список слабых подтем. Слабую подтему открывает целиком: ответ с выделенными теоремами и определениями, разбор своих ошибок и карточки «Знаю» / «Не знаю». Регистрации нет: прогресс привязан к браузеру (cookie).

Название — отсылка к ε из определения предела: сервис ищет, где знаний «не хватает на эпсилон».

## Материалы для сдачи

- Сайт: [exam-epsilon.ru](https://exam-epsilon.ru/).
- Отчёт: [docs/report.pdf](docs/report.pdf) ([docx](docs/report.docx)).
- Презентация (5 минут): [docs/presentation.html](docs/presentation.html), открыть в браузере; F — полный экран, S — окно докладчика. Сценарий: [docs/presentation.md](docs/presentation.md).
- Свой скилл: [.claude/skills/ticket-digitizer/SKILL.md](.claude/skills/ticket-digitizer/SKILL.md).
- Подтверждение MCP: [docs/mcp-context7.png](docs/mcp-context7.png).
- Журнал агентных ролей: [docs/agents-log.md](docs/agents-log.md).
- Спецификация: [docs/spec.md](docs/spec.md); ревью: [docs/reviews/](docs/reviews/); ADR: [docs/adr/](docs/adr/); деплой: [docs/deploy.md](docs/deploy.md).
- Паспорт проекта: [project-plan.md](project-plan.md). Указатель по папке docs: [docs/README.md](docs/README.md).

## Скриншоты

| Главная | Результат темы | Подтема |
| --- | --- | --- |
| ![Главная](docs/screenshots/01-home.jpg) | ![Результат темы](docs/screenshots/02-results.jpg) | ![Подтема](docs/screenshots/03-ticket.jpg) |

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
| `make reseed` | пересоздать БД из `data/matan.json` и перезапустить |

## Деплой на сервер

Для одного VPS (Ubuntu, Docker) есть отдельный compose с Caddy: он сам включает HTTPS, если задан домен.

```bash
cp .env.example .env && make prod-up
```

Подробно (Docker, файрвол, обновление, бэкап): [docs/deploy.md](docs/deploy.md), решение: [ADR 0002](docs/adr/0002-deploy.md).

## Обновление контента

Если изменили `data/matan.json`, выполните `make reseed` (в Docker) или `python seed.py` (локально). Обе команды пересоздают БД и стирают прогресс: попытки и отметки карточек. Это сделано осознанно. Без `reseed` seed в контейнере запускается только при отсутствии БД.

## Тесты

```bash
pytest -q
```

Сейчас `63 passed`. Тесты проверяют критерии приёмки из [docs/spec.md](docs/spec.md) на фикстуре `tests/fixtures/sample.json`:

- `tests/test_acceptance.py` — AC-1…AC-13 (проверка по темам, результаты, карточки, ошибки);
- `tests/test_explanations.py` — AC-14…AC-18 (разбор ошибок);
- `tests/test_v22.py` — AC-19…AC-28 (структура ответа, сводка, навигация, история, favicon и печать, шаги «как это работает», короткие названия подтем);
- `tests/test_extra.py` — дополнительные проверки граничных случаев.

## Структура

```text
app/main.py          create_app(db_path), маршруты, middleware для cookie sid
app/db.py            схема, подключение, запросы, логика слабых подтем
app/results.py       проценты по темам и подтемам, история проверок
app/answer.py        разбор ответа на блоки (теорема, определение, доказательство)
app/templates/       base.html, index.html, test.html, results.html,
                     topic_results.html, ticket.html, error.html
app/static/          style.css (по брендбуку), home.css, print.css, favicon.svg
data/matan.json      контент: темы, подтемы, вопросы с разбором, карточки
seed.py              загрузка и проверка контента
tests/               pytest, tests/fixtures/sample.json
docs/                спецификация, брендбук, пайплайн, журнал ролей (указатель: docs/README.md)
project-plan.md      паспорт проекта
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
| W4 | code-reviewer (Opus) | ревью 1: [docs/reviews/review-1.md](docs/reviews/review-1.md) |
| W7 | tester | тесты spec v2, AC-1…AC-12 |
| W8 | python-developer, python-developer-lite | бэкенд v2 (проверка по темам, `app/results.py`), закреплённые версии; lite вернул `NOT LITE` и задачу взял стандартный агент |
| W9 | frontend-developer | интерфейс v2 по брендбуку |
| W10 | code-reviewer (Opus) | ревью 2: [docs/reviews/review-2.md](docs/reviews/review-2.md) |
| W11 | tester, python-developer, frontend-developer-lite | правки по ревью 2 (параллельно) |
| C1 | general-purpose ×7 | 91 вопрос по подтемам, слепая проверка |
| W12 | tester | тесты разбора ошибок, AC-14…AC-18 |
| C2 | general-purpose ×5 | 91 объяснение к вопросам и проверка |
| W13 | python-developer, frontend-developer-lite | разбор ошибок по кнопке: бэкенд и `<details>` (параллельно) |
| W14 | code-reviewer | ревью 3: [docs/reviews/review-3.md](docs/reviews/review-3.md) |
| W15 | tester | тесты v2.2, AC-19…AC-24 |
| C3 | general-purpose | подтема №20 по лекциям |
| W16 | python-developer, frontend-developer | v2.2: блоки ответа, сводка, навигация, история, favicon, печать |
| W17 | code-reviewer | ревью диффа v2.2, найден обрезанный viewBox истории |
| L1 | python-developer-lite | перенос разбора ответа в `app/answer.py` |
| C4 | general-purpose | снятие пометок «[?…]» в ответах по лекциям (26 из 27) |
| F4 | frontend-developer-lite | шаги «как это работает» на главной, AC-25 |
| C5, C6 | general-purpose | сверка формул с лекциями по всем подтемам, теорема о пределе монотонной функции в №10 |
| T4, C7, W18 | tester, general-purpose, python-developer, frontend-developer | короткие названия подтем (lite вернул `NOT LITE`, задачу взял стандартный агент) |

Разработчик не проверяет себя сам: приёмку делают тесты от отдельной роли и проверки оркестратора. Ревью делала другая модель (Opus), чем разработчики.

## Свой скилл

[.claude/skills/ticket-digitizer/SKILL.md](.claude/skills/ticket-digitizer/SKILL.md) — оцифровывает фото рукописного ответа на билет в запись для `data/matan.json`: `answer_tex` в LaTeX, вопросы с вариантами и карточки. На вход: путь к фото, номер билета, название и id раздела. Результат — 22 подтемы. №1–19, 21, 22 оцифрованы скиллом; №20 в конспекте пуст, поэтому написан по лекциям без скилла. В данных 5 тем, 101 вопрос (у каждого есть разбор ошибки) и 65 карточек. Неразборчивые места и правки собраны в [docs/content-review.md](docs/content-review.md).

## Сторонний MCP

Для сверки с актуальной документацией (FastAPI, Starlette, Jinja2, KaTeX, MDN) использовался Context7 MCP: `resolve-library-id` → `query-docs`. Выдержки прикладывались к брифам субагентов.

![Вызовы Context7 MCP](docs/mcp-context7.png)

В сессии Claude Code вызваны `resolve-library-id` (FastAPI → `/websites/fastapi_tiangolo`) и `query-docs` («Jinja2Templates TemplateResponse with request argument»); ответ сверен с вызовами `TemplateResponse(request=…, name=…, context=…)` в `app/main.py`.

## Результаты проверки с пользователями

Протокол и итог пробного использования: [docs/usability.md](docs/usability.md).

Интервью Р1: сосед по комнате, студент 1 курса. Затем опрошены пара одногруппников и пара студентов 3 курса: они описали то же. Проверяют себя на лёгких задачах и считают тему выученной, пробел обнаруживается на сложном задании, не видно, какие билеты слабые.

Пробное использование проведено до защиты: сервис попробовали те же 5 студентов (Р1, два одногруппника и два студента 3 курса). 4 из 5 согласились со списком слабых подтем (80 %); время прохождения отдельно не фиксировалось; серьёзных проблем участники не отметили. Целевая метрика: 4 из 5 укладываются в 10 минут и согласны со списком слабых подтем.

## Известные ограничения

- Контент сверен с лекциями агентами: все пометки «[?…]» сняты, пробелы конспекта (№7, 10, 17, 18, 19) дописаны по лекциям и стандартной теории. Человеком это не вычитано — список правок в [docs/content-review.md](docs/content-review.md).
- Название подтемы №20 — допущение: в конспекте стоит только «20.».
- На ширине телефона длинные формулы в доказательствах (например, №18) прокручиваются внутри блока ответа по горизонтали; сама страница вбок не прокручивается.
- В теме «Дифференцирование» 29 вопросов, в остальных 15–21: её проверка может занять больше 10 минут.
- За HTTPS-прокси проверка Origin требует доверия к `X-Forwarded-Proto`. В `docker-compose.prod.yml` это настроено (`FORWARDED_ALLOW_IPS`); при другом прокси без этого POST-запросы получат 403.
