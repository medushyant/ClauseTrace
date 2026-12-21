FROM node:24-bookworm-slim AS ui
WORKDIR /build
COPY web/package*.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CLAUSE_DB=/data/clausetrace.sqlite3
WORKDIR /srv
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
 && useradd --system --uid 10001 reviewer \
 && mkdir /data && chown reviewer /data
COPY app/ app/
COPY examples/ examples/
COPY --from=ui /build/dist web/dist
USER reviewer
VOLUME ["/data"]
EXPOSE 8000
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
