# Журнал агентных ролей

Каждый шаг пайплайна ([pipeline.md](pipeline.md)) добавляет одну строку. Отсюда берётся таблица для README и слайд про ИИ.

| Дата | Шаг | Роль | Модель | Получил на вход | Сделал (результат) | Кто проверил и как | Итог |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-11-24 | W0 | python-developer | Sonnet 5.5 | AGENTS.md, spec разд. 3, 4, 7; выдержки Context7 (FastAPI, KaTeX) | Каркас: app/db.py, seed.py, app/main.py + шаблоны, sample.json, демо-контент data/matan.json | Оркестратор: seed.py --check (обе фикстуры) OK, seed.py загрузил 2/3/6/5, GET / и /static/style.css → 200; pytest — тестов ещё нет | Принято с первого раза |
