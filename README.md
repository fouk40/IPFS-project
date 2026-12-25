# IPFS-project

Упрощённое IPFS-хранилище на Python (FastAPI) с двумя узлами и сервисом `uploader`.

Узлы разбивают файлы на чанки по 32 КБ, адресуют блоки и JSON-манифесты по SHA-256 и синхронизируются по HTTP с использованием переменной `IPFS_PEER`. Сервис `uploader` генерирует PNG-изображение с помощью библиотеки Pillow и загружает его на первый узел.

## Запуск

Из корневого каталога проекта (при запущенном Docker):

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

1. Открыть http://localhost:8001/docs и загрузить файл запросом `PUT /files`. В ответе со статусом `201` будет возвращён `cid`.
2. Вызвать `GET /manifests/{cid}` — сервер вернёт JSON с размером файла и списком CID чанков.
3. Открыть http://localhost:8002/docs и скачать файл запросом `GET /files/{cid}`.
4. Открыть http://localhost:8003/docs и вызвать `POST /generate`. Сервис создаст PNG-изображение и загрузит его на первый узел; по полученному `cid` изображение можно скачать с любого узла.

## Тесты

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

Для запуска на хосте требуются запущенный Docker и установленный пакет `httpx` (`pip install httpx` или `pip install -r requirements.txt`). Если контейнеры ещё не запущены, скрипт запустит их самостоятельно:

```bash
python tests/integration_replication.py
```

или с помощью `pytest`:

```bash
pytest tests/integration_replication.py
```

Скрипт загружает файл на `ipfs-node-1`, останавливает контейнер командой `docker stop`, скачивает файл с `ipfs-node-2`, сравнивает полученное содержимое с исходным и повторно запускает `ipfs-node-1`.
