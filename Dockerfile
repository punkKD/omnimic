FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OMNIMICS_DATA_DIR=/data \
    OMNIMICS_UPLOAD_DIR=/data/uploads

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /data/uploads

EXPOSE 5000
CMD ["python", "-u", "main.py"]
