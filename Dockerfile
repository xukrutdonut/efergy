FROM python:3.12-slim-bookworm

RUN pip install --no-cache-dir pyserial

WORKDIR /app
COPY efergy_e2_ha.py .

ENTRYPOINT ["python3", "/app/efergy_e2_ha.py"]