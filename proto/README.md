# gRPC-контракт ЛР4

[`avtoservice.proto`](avtoservice.proto) сохраняет типы и номера полей `OrderRow` и `ServiceItem` из ЛР3. Поле `send_id` с номером 15 связывает отправку с `RowAck`. Клиент создаёт новый `send_id` для каждой новой отправки и сохраняет его при повторе той же отправки.

`order_version` с номером 16 начинается с `1` и увеличивается на единицу при новой правке. Повторная отправка сохраняет исходные `send_id` и `order_version`. Ранее сохранённые заказы получают версию `0` при обновлении схемы.

`OrderIngest.SubmitOrders` — двунаправленный поток. `ingest` возвращает `RowAck` со статусом `ACCEPTED` после подтверждения публикации брокером. Ответ содержит `order_id`, `send_id`, `status` и `ingest_id`. Запись заказа в PostgreSQL подтверждается событием `ORDER_STORED`.

`OrderIngest.GetOrder` возвращает сохранённый `OrderRow` по `order_id`, включая версию и услуги. `ingest` читает данные из PostgreSQL. Если заказ отсутствует, сервер возвращает `NOT_FOUND`. Ошибка подключения к PostgreSQL возвращается как `UNAVAILABLE`.

Для повторной генерации Python-модулей выполни в корне `Project` с активированным виртуальным окружением:

```sh
python -m pip install grpcio-tools==1.85.1
python -m grpc_tools.protoc -Ilab4/grpc_api=proto --python_out=python --grpc_python_out=python proto/avtoservice.proto
```

Команда обновляет `avtoservice_pb2.py` и `avtoservice_pb2_grpc.py` в `python/lab4/grpc_api/`. Виртуальный путь `lab4/grpc_api` задаёт импорт сгенерированных модулей внутри пакета `lab4`.
