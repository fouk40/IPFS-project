# IPFS-project
---

Упрощённое IPFS-хранилище на Python (FastAPI) с двумя узлами и сервисом `uploader`.

Ноды режут файлы на чанки по 32 КБ, адресуют блоки и JSON-манифесты по SHA-256 и синхронизируются по HTTP через переменную `IPFS_PEER`. Сервис `uploader` генерирует PNG-изображение через Pillow и загружает его на первую ноду.

## Запуск
---

Из корня проекта (при запущенном Docker):

```bash
docker compose up --build -d --wait
```

После запуска доступна Swagger-документация для сервисов:

- `ipfs-node-1`: http://localhost:8001/docs
- `ipfs-node-2`: http://localhost:8002/docs
- `uploader`: http://localhost:8003/docs

Остановка (данные в томах `ipfs_node_1_data` и `ipfs_node_2_data` сохраняются):

```bash
docker compose down
```

Остановка с очисткой данных:

```bash
docker compose down -v
```

## Проверка через Swagger
---

1. Открыть http://localhost:8001/docs и загрузить файл через `PUT /files`. В ответе `201` вернётся `cid`.
2. Вызвать `GET /manifests/{cid}` — вернётся JSON с размером файла и списком CID чанков.
3. Открыть http://localhost:8002/docs и скачать файл через `GET /files/{cid}`.
4. Открыть http://localhost:8003/docs и вызвать `POST /generate`. Сервис создаст PNG и загрузит его на первую ноду; по возвращённому `cid` картинку можно скачать с любой ноды.

## Тесты
---

### Юнит-тесты

Внутри контейнера (без установки Python на хост):

```bash
docker compose run --rm ipfs-node-1 pytest
```

Или локально:

```bash
pip install -r requirements.txt
pytest
```

### Интеграционный тест репликации

Для запуска на хосте нужны запущенный Docker и установленный `httpx` (`pip install httpx` или `pip install -r requirements.txt`). Если контейнеры ещё не подняты, скрипт запустит их сам:

```bash
python tests/integration_replication.py
```

или через `pytest`:

```bash
pytest tests/integration_replication.py
```

Скрипт загружает файл на `ipfs-node-1`, останавливает её через `docker stop`, скачивает файл с `ipfs-node-2`, сверяет байты с оригиналом и запускает первую ноду обратно.