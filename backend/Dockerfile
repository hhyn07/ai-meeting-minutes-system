FROM python:3.11-slim

# ffmpeg：驗證音檔、轉成 16 kHz 單聲道 mp3 並切段後送給 Gemini
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV DATA_DIR=/data \
    PYTHONUNBUFFERED=1
EXPOSE 8000

# 轉寫鎖與排隊限制都是程序內的狀態，因此只能跑單一 worker
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
