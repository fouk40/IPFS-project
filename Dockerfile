FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pytest.ini .
COPY ipfs_node ./ipfs_node
COPY uploader ./uploader
COPY tests ./tests

EXPOSE 8000

CMD ["uvicorn", "ipfs_node.main:app", "--host", "0.0.0.0", "--port", "8000"]
