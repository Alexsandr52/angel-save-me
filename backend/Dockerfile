FROM python:3.12-slim
WORKDIR /srv
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY app ./app
# сервер работает без root (entrypoint чинит права тома и сбрасывает привилегии)
RUN useradd --system --uid 10001 --user-group --no-create-home angel && mkdir -p /data && chown angel:angel /data
COPY entrypoint.sh /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]
ENV DB_PATH=/data/angel.db
VOLUME /data
EXPOSE 8000
# Caddy в соседнем контейнере: доверяем его X-Forwarded-For (порт 8000 наружу не публикуется),
# иначе все клиенты видны с адреса Caddy и лимит SSE «на IP» становится общим
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
