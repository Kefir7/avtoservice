# VPS для ЛР4 — настройка и доступ

Обновлено 7 декабря 2026 г.

## SSH

- VPS — `178.253.45.31`, пользователь `kefir`, порт `22022`.
- Вход с Windows по ключу `id_ed25519` проверен. Публичная часть добавлена в `/home/kefir/.ssh/authorized_keys`. Команда `whoami` в новой SSH-сессии вернула `kefir`.

- Пользователь: daniel
- Пароль Даниэль: trrp1234

```powershell
ssh -F none -i "$env:USERPROFILE\.ssh\id_ed25519" -o IdentitiesOnly=yes -o PreferredAuthentications=publickey -p 22022 kefir@178.253.45.31 whoami
```

## PostgreSQL на VPS

| Подключение | Контейнер | Хост и порт на VPS | База |
| --- | --- | --- | --- |
| Исходная база | `pg` | `127.0.0.1:5432` | `avtoservice-2` |
| Копия для ЛР4 | `trrp-lab4-postgres-1` | `127.0.0.1:15432` | `avtoservice-2` |

- Для копии развёрнут отдельный Compose-проект `trrp-lab4` в `/home/kefir/lab4`. Данные находятся в томе `trrp-lab4_postgres_data`.
- Из исходной `avtoservice-2` перенесены схема и данные. После восстановления сверено содержимое всех восьми таблиц, в том числе 12 заказов и 16 строк услуг по заказам.
- Состояние при записи заметки — `pg` остановлен, `trrp-lab4-postgres-1` работает.
- Копия соответствует исходной схеме на момент переноса с одним изменением для ЛР4. 7 декабря 2026 г. в `public.orders` добавлено поле `reported_at` типа `TIMESTAMPTZ` без значения по умолчанию. После миграции сохранены все 12 заказов, у каждого `reported_at` равен `NULL`.

## Учётные данные копии

| Пользователь  | Назначение                              | Пароль                                             |
| ------------- | --------------------------------------- | -------------------------------------------------- |
| `postgres`    | Администрирование отдельного экземпляра | `440e87200970ace76a63686da8b027cf38cfb75c3695d4cb` |
| `lab4_viewer` | Просмотр таблиц через IDE               | `891031dd30e72d10b1b506859e7d7c98805efbc2e48afc35` |

Источник паролей на сервере — `/home/kefir/lab4/.env`. Переменные `LAB4_CLONE_ADMIN_PASSWORD` и `LAB4_CLONE_VIEWER_PASSWORD`.

## Как открыть обе базы в IDE

Сохрани старое подключение `VPS avtoservice-2`. Создай его дубликат с именем `VPS avtoservice-2 — ЛР4`. На вкладке SSH/SSL используй существующую SSH-конфигурацию `kefir@178.253.45.31:22022`. На вкладке General задай `127.0.0.1`, порт `15432`, базу `avtoservice-2`, способ входа **User & Password** и пользователя `lab4_viewer`. Затем нажми **Test Connection**.

## RabbitMQ для ЛР4

7 декабря 2026 г. в Compose-проект `trrp-lab4` добавлен RabbitMQ 4.2. Контейнер `trrp-lab4-rabbitmq-1` хранит данные в томе `trrp-lab4_rabbitmq_data`. PostgreSQL остался в работе во время развёртывания.

| Параметр | Значение |
| --- | --- |
| AMQP на VPS | `127.0.0.1:15673` |
| Виртуальный хост | `lab4` |
| Очередь заказов | `orders`, сохраняется при перезапуске |
| Обменник событий | `events`, `fanout`, сохраняется при перезапуске |
| Python | `lab4_app` |
| Go-панель | `lab4_dashboard` |

Пароли хранятся на VPS в `/home/kefir/lab4/.env.rabbitmq` в переменных `LAB4_AMQP_APP_PASSWORD` и `LAB4_AMQP_DASHBOARD_PASSWORD`.

Панель создаёт эксклюзивную очередь `dashboard.<уникальный суффикс>` и подписывает её на `events`. Проверено по SSH-туннелю, что панель получает событие от Python и что RabbitMQ отклоняет её запрос на чтение `orders`.

Для локального запуска AMQP-клиента открой туннель и укажи в клиенте `127.0.0.1:15673`.

```powershell
ssh -N -L 127.0.0.1:15673:127.0.0.1:15673 -p 22022 kefir@178.253.45.31
```

Остановить или запустить брокер можно из `~/lab4` с помощью `docker compose stop rabbitmq` и `docker compose start rabbitmq`.

### Просмотр RabbitMQ с Windows
**Проброс порта**
ssh -N -p 22022 -L 15672:172.18.0.3:15672 kefir@178.253.45.31  
login trrp
password kefir
## Управление с VPS

Проверка состояния контейнеров.

```bash
docker ps -a
```

Остановка и запуск старого PostgreSQL.

```bash
docker stop --time 60 pg
docker start pg
```

Управление копией ЛР4 из её папки.

```bash
cd ~/lab4
docker compose ps
docker compose stop postgres
docker compose start postgres
```

Связанный документ — [[План реализации — Python и Go]].
