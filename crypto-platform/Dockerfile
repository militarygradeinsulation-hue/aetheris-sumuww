FROM python:3.12-slim
WORKDIR /app
RUN useradd --system --uid 10001 --create-home observatory && mkdir -p /app/data && chown -R observatory:observatory /app
COPY --chown=observatory:observatory scanner.py store.py server.py ./
COPY --chown=observatory:observatory static/ static/
USER observatory
ENV HOST=0.0.0.0 PORT=8080 DB_PATH=/app/data/observatory.sqlite PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python","server.py"]
