FROM python:3.11-slim

WORKDIR /app

# Install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY efergy_reader.py .
COPY efergy_mqtt.py .
COPY entrypoint.sh .

RUN chmod +x entrypoint.sh

# Run the bridge
ENTRYPOINT ["/app/entrypoint.sh"]
