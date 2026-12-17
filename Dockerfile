FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg nodejs && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -U yt-dlp bgutil-ytdlp-pot-provider
COPY app.py /app.py
CMD ["python", "/app.py"]
