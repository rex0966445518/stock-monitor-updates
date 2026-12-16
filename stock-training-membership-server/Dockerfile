FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/* && useradd -u 10001 -m training && mkdir -p /data && chown training:training /data
WORKDIR /app
COPY server.py test_server.py boot.py ranked_ingest.py ranked_chart.js monk_robot.webp monk_trade_loop.webp /app/
RUN python -m unittest -v test_server
ENV TRAINING_DB=/data/training.sqlite3 TRAINING_BIND=0.0.0.0 PYTHONUNBUFFERED=1 PORT=8080
EXPOSE 8080
CMD ["python","boot.py"]
