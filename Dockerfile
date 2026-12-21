FROM node:25-bookworm-slim AS ui
WORKDIR /ui
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit --ignore-scripts
COPY index.html *.tsx *.ts *.css *.mjs tsconfig.json ./
COPY public/ public/
RUN npm run build

FROM python:3.13-slim-trixie AS runtime
WORKDIR /app
LABEL org.opencontainers.image.source="https://github.com/Hennes617/ionwhistle" \
      org.opencontainers.image.licenses="MIT"
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends librtlsdr0 ca-certificates \
    && rm -rf /var/lib/apt/lists/* && install -d -o 10001 -g 10001 -m 0700 /app/data
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt
RUN rm -rf /usr/local/lib/python3.13/ensurepip /usr/local/lib/python3.13/site-packages/pip /usr/local/lib/python3.13/site-packages/pip-*.dist-info /usr/local/bin/pip*
COPY app.py receiver.py simulator.py usb.py maintenance.py storage.py dsp.py LICENSE ./
COPY --from=ui /ui/dist dist
USER 10001:10001
EXPOSE 8080
VOLUME /app/data
HEALTHCHECK --interval=10s --timeout=6s --start-period=25s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health',timeout=4)"
CMD ["uvicorn","app:factory","--factory","--host","0.0.0.0","--port","8080","--no-access-log","--no-proxy-headers"]
