# Деплой на один VPS

Схема: Caddy (порты 80/443) проксирует запросы в контейнер `app`. Приложение наружу не опубликовано. БД лежит в volume `epsilon_data`.

## Требования
- VPS: 1 CPU, 1 ГБ RAM, Ubuntu 22.04 или 24.04.
- Открытые порты 80 и 443.
- Домен (необязательно): A-запись на IP сервера. Без домена сайт работает по `http://IP`.

## 1. Установка Docker
```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
```
Перезайдите по SSH, чтобы группа применилась. Проверка: `docker compose version`.

## 2. Код на сервере
Вариант А: репозиторий на GitHub.
```bash
git clone <URL репозитория> ~/epsilon
```
Вариант Б: с ноутбука через rsync. Удалённого репозитория пока нет, поэтому это основной путь.
```bash
rsync -av --exclude .venv --exclude .git ./ user@host:~/epsilon
```
На сервере нужен `make`: `sudo apt install -y make`.

## 3. Настройка
```bash
cd ~/epsilon
cp .env.example .env
nano .env
```
- `DOMAIN` пустой: сайт по HTTP на порту 80, по IP.
- `DOMAIN=example.ru`: Caddy сам выпустит сертификат Let's Encrypt и включит HTTPS.
- `EPSILON_BOOKS_URL` необязательна. Файл `.env` в git не попадает.

## 4. Запуск
```bash
make prod-up
```
Первый запуск собирает образ и создаёт БД из `data/matan.json`.

## 5. Проверка
```bash
docker compose -f docker-compose.prod.yml ps
curl -I http://localhost/
```
Статус `app` должен быть `healthy`. Откройте `http://IP` или `https://домен` в браузере и пройдите проверку.

## 6. Файрвол
```bash
sudo ufw allow 22,80,443/tcp
sudo ufw allow 443/udp
sudo ufw enable
```
Порт 22 откройте до `enable`, иначе потеряете SSH.

## 7. Обновление
```bash
make prod-update
```
Команда делает `git pull --ff-only` (если есть `.git`) и пересобирает контейнеры. Для rsync-варианта сначала повторите rsync. БД в volume сохраняется.

## 8. Обновление контента
После правки `data/matan.json`:
```bash
make prod-reseed
```
Это пересоздаёт БД и стирает прогресс: попытки и отметки карточек. Сделайте бэкап заранее.

## 9. Бэкап
```bash
make prod-backup
```
Копия БД попадает в `backups/app-ГГГГММДД-ЧЧММ.db`. Заберите её с сервера:
```bash
scp user@host:~/epsilon/backups/app-*.db .
```
Восстановление: `docker compose -f docker-compose.prod.yml cp backups/файл.db app:/data/app.db`, затем `docker compose -f docker-compose.prod.yml restart app`.

## 10. Логи и остановка
```bash
make prod-logs
make prod-down
```
`prod-down` не удаляет данные. Volume удаляется только командой `docker compose -f docker-compose.prod.yml down -v`.

## Если что-то не работает
- **403 на POST-запросы.** Приложение сверяет Origin со схемой и хостом запроса. Схему оно берёт из `X-Forwarded-Proto`. В prod-compose задано `FORWARDED_ALLOW_IPS=*`, Caddy заголовок добавляет. Если ставите свой прокси, он должен передавать `X-Forwarded-Proto` и `Host`.
- **Сертификат не выпускается.** Проверьте, что A-запись домена указывает на IP сервера, порты 80 и 443 открыты (в файрволе и у хостера), `DOMAIN` написан без `http://`. Смотрите `docker compose -f docker-compose.prod.yml logs caddy`.
- **Порт 80 занят.** Остановите nginx или apache на сервере: `sudo systemctl disable --now nginx`.
- **`app` не становится healthy.** Смотрите `docker compose -f docker-compose.prod.yml logs app`.
