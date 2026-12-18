# Запуск автосервиса на Windows, VPS и macOS

Приёмка, `ingest` и воркер работают на Windows. PostgreSQL, RabbitMQ, Go-реестр, оба процесса отчётности и сервис скачивания Excel работают на VPS. Go-панель запускается на Windows для локальной проверки или на Mac у Даниэля.

## 1. Службы на VPS

Открой SSH-сеанс под своей учётной записью. Ниже указан логин основного ноутбука.

```powershell
ssh -p 22022 kefir@178.253.45.31
```

Если PostgreSQL или RabbitMQ остановлены, запусти уже существующие контейнеры. Проверь, что оба имеют статус `healthy`, прежде чем запускать остальные службы.

```bash
docker start trrp-lab4-postgres-1 trrp-lab4-rabbitmq-1
docker inspect --format '{{.Name}} {{.State.Health.Status}}' trrp-lab4-postgres-1 trrp-lab4-rabbitmq-1
```

Из `~/lab4` на VPS запусти установленный отчётный Compose. Его сервис `registry` уже использует Go-реестр, а `report-files` выдаёт Excel с VPS.

```bash
cd "$HOME/lab4"
docker compose -f reports.compose.yaml up -d --no-build registry report-files report-service xlsx-writer
docker compose -f reports.compose.yaml ps
```

В `ps` должны быть четыре работающих контейнера. Настройки реестра хранятся в `~/lab4/run/reports/registry.json`, файлы Excel — в `~/lab4/output/reports/`.

## 2. Настройки на ноутбуках

Python и Go читают `.env` в корне своей копии `Project`. Для подключения через туннели используются следующие адреса.

```dotenv
LAB4_PG_HOST=127.0.0.1
LAB4_PG_PORT=15432
LAB4_PG_DBNAME=avtoservice-2
LAB4_AMQP_HOST=127.0.0.1
LAB4_AMQP_PORT=15673
LAB4_AMQP_VHOST=lab4
LAB4_REGISTRY_HOST=127.0.0.1
LAB4_REGISTRY_PORT=9000
LAB4_DASHBOARD_ADDR=127.0.0.1:8080
LAB4_REPORT_FILES_PORT=9001
LAB4_PG_DASHBOARD_USER=lab4_viewer
```

Роли и пароли хранятся в `.env` каждого ноутбука. Сам файл с паролями исключён из Git.

| Компонент | Настройки доступа |
| --- | --- |
| Воркер на Windows | `LAB4_PG_USER=postgres`, `LAB4_PG_PASSWORD` и `LAB4_AMQP_APP_PASSWORD` |
| `ingest` на Windows | `lab4_viewer` с паролем из `LAB4_PG_DASHBOARD_PASSWORD`, для RabbitMQ используется `LAB4_AMQP_APP_PASSWORD` |
| Go-панель на Windows и Mac | `LAB4_PG_DASHBOARD_USER=lab4_viewer`, `LAB4_PG_DASHBOARD_PASSWORD` и `LAB4_AMQP_DASHBOARD_PASSWORD` |

Для восстановления истории Excel у `lab4_viewer` на VPS уже выдан `SELECT` на `public.report_event_outbox`.

## 3. Запуск Windows

На Windows понадобятся существующее окружение `Project\.venv` и каталог `.local-go` для запуска Go-панели. Команды ниже выполняются в отдельных окнах PowerShell.

### Окно 1. SSH-туннель

Если в Windows ещё запущен локальный Go-реестр или старый туннель на портах `15432` и `15673`, сначала останови соответствующие процессы через `Ctrl+C`.

```powershell
ssh -N -o ExitOnForwardFailure=yes -p 22022 -L 127.0.0.1:15432:127.0.0.1:15432 -L 127.0.0.1:15673:127.0.0.1:15673 -L 127.0.0.1:9000:127.0.0.1:9000 -L 127.0.0.1:9001:127.0.0.1:9001 kefir@178.253.45.31
```

Оставь окно открытым. Через этот туннель проходят PostgreSQL, RabbitMQ, реестр и скачивание Excel.

### Окно 2. Python `ingest`

На основном компьютере запускай через локальный `start-ingest.cmd`. Он каждый раз загружает пароль `lab4_viewer` из `.env`.

```powershell
Set-Location 'C:\Ярослав\Пгниу\ТРРП\Lab\Project'
.\start-ingest.cmd
```

Если в копии проекта файла `start-ingest.cmd` ещё нет, используй прямой запуск.

```powershell
Set-Location 'C:\Ярослав\Пгниу\ТРРП\Lab\Project\python'
$env:LAB4_PG_USER = 'lab4_viewer'
$env:LAB4_PG_PASSWORD = & ..\.venv\Scripts\python.exe -c "from dotenv import dotenv_values; print(dotenv_values('../.env', interpolate=False)['LAB4_PG_DASHBOARD_PASSWORD'])"
& ..\.venv\Scripts\python.exe -m lab4.ingest --ingest-id ingest-1 --listen 127.0.0.1:50051
```

### Окно 3. Python-воркер

```powershell
Set-Location 'C:\Ярослав\Пгниу\ТРРП\Lab\Project\python'
& ..\.venv\Scripts\python.exe -m lab4.worker --worker-id worker-1
```

### Окно 4. Python-приёмка

```powershell
Set-Location 'C:\Ярослав\Пгниу\ТРРП\Lab\Project\python'
& ..\.venv\Scripts\python.exe -m lab4.client --port 8000 --branch-id 1
```

Открой [приёмку](http://127.0.0.1:8000). Справочник по умолчанию берётся из `Lab\3\data\avtoservice_unf.sqlite`.

### Окно 5. Go-панель для проверки на Windows

```powershell
Set-Location 'C:\Ярослав\Пгниу\ТРРП\Lab\Project\go'
$localGo = (Resolve-Path '..\.local-go').Path
$env:Path = "$localGo\go\bin;$env:Path"
$env:GOMODCACHE = "$localGo\mod"
$env:GOCACHE = "$localGo\cache"
$env:GOFLAGS = '-buildvcs=false'
go run ./cmd/dashboard
```

Открой [Go-панель](http://127.0.0.1:8080). Для совместного показа панель можно запустить только на Mac.

## 4. Go-панель на macOS

Даниэлю понадобится копия проекта с кнопкой «Скачать», Go 1.25 или новее, свой SSH-доступ к VPS и `.env` с настройками панели из шага 2.

В первом терминале открой туннель со своим SSH-логином вместо `SSH_USER`.

```bash
ssh -N -o ExitOnForwardFailure=yes -p 22022 -L 127.0.0.1:15432:127.0.0.1:15432 -L 127.0.0.1:15673:127.0.0.1:15673 -L 127.0.0.1:9000:127.0.0.1:9000 -L 127.0.0.1:9001:127.0.0.1:9001 SSH_USER@178.253.45.31
```

Во втором терминале открой каталог `go` своей копии `Project` и запусти панель.

```bash
go run ./cmd/dashboard
```

На Mac панель тоже открывается по [127.0.0.1:8080](http://127.0.0.1:8080).

## 5. Сквозная проверка

1. В «Состоянии системы» проверь, что `client-1`, `ingest-1`, `worker-1`, `report-service-1` и `xlsx-writer-1` доступны.
2. В приёмке создай заказ с двумя услугами. На панели должна появиться одна строка. Открой детали и проверь этапы «Принят», «В обработке» и «Сохранён».
3. Открой тот же заказ в приёмке и измени статус или количество услуги. На панели должна обновиться та же строка без перезагрузки.
4. Во вкладке «Отчёты» проверь историю, затем дождись нового отчёта. Текущий интервал — 60 секунд. Нажми «Скачать» и открой `.xlsx`. Заказы с одной датой группируются в одну строку, а их число указано в колонке «Количество заказов».

Для проверки API на Windows можно выполнить в отдельном окне PowerShell:

```powershell
(Invoke-RestMethod 'http://127.0.0.1:8080/api/system').nodes | Format-Table node_id, role, alive, enabled
$orderId = 1000001
Invoke-RestMethod "http://127.0.0.1:8000/api/orders/$orderId"
Invoke-RestMethod 'http://127.0.0.1:8080/api/orders' | Where-Object order_id -eq $orderId
```

Замени `$orderId` на номер проверяемого заказа.

## Управление реестром на VPS

Эти команды выполняются отдельно от обычного запуска. Например, чтобы увеличить интервал отчётов до пяти минут и затем вернуть минуту, используй из `~/lab4`:

```bash
cd "$HOME/lab4"
./bin/go-20261218165127-17e3f7d/registryctl -config ./run/reports/registry.json report_interval 300
# Вернуть исходный интервал после проверки
./bin/go-20261218165127-17e3f7d/registryctl -config ./run/reports/registry.json report_interval 60
```

Для диагностики служб на VPS:

```bash
cd "$HOME/lab4"
docker compose -f reports.compose.yaml logs --tail=50 registry report-files report-service xlsx-writer
```

Для остановки локального прогона нажми `Ctrl+C` в окнах приложений, затем останови SSH-туннель.
