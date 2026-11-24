# Журнал агентных ролей

Каждый шаг пайплайна ([pipeline.md](pipeline.md)) добавляет одну строку. Отсюда берётся таблица для README и слайд про ИИ.

| Дата | Шаг | Роль | Модель | Получил на вход | Сделал (результат) | Кто проверил и как | Итог |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-24 | W0 | python-developer | Sonnet 5.5 | AGENTS.md, spec разд. 3, 4, 7; выдержки Context7 (FastAPI, KaTeX) | Каркас: app/db.py, seed.py, app/main.py + шаблоны, sample.json, демо-контент data/matan.json | Оркестратор: seed.py --check (обе фикстуры) OK, seed.py загрузил 2/3/6/5, GET / и /static/style.css → 200; pytest — тестов ещё нет | Принято с первого раза |
| 2026-11-24 | W1 | tester | Sonnet 5.5 | AGENTS.md, spec разд. 2, 5, 6, 7; интерфейсы seed.py и create_app | tests/conftest.py, tests/test_acceptance.py: тесты AC-1…AC-8 | Оркестратор: pytest -q → 6 failed, 2 passed (AC-1, AC-8 зелёные; AC-2…AC-7 красные из-за 404 и отсутствия cookie sid); seed.py --check OK | Принято с первого раза |
| 2026-11-24 | W2 | python-developer | Sonnet 5.5 | AGENTS.md, spec целиком, app/, tests/; выдержки Context7 (FastAPI: middleware, set_cookie, RedirectResponse 303, TemplateResponse, Form) | app/db.py (session, save_attempt, latest_attempt, section_scores, weak_tickets, get_ticket, set_card_mark), app/main.py (middleware sid, /test, /results, /tickets, /cards, /reset), шаблоны test/results/ticket | Оркестратор: pytest -q → 8 passed; seed.py --check обе фикстуры OK; tests/ не изменены; без `\|safe`; файлы < 300 строк | Принято с первого раза |
