FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY tests/ tests/
COPY data/ data/
COPY expected/ expected/

# Default command: run the full ETL pipeline on the sample data.
# Output goes to /app/output, which should be mounted from the host.
CMD ["python", "src/etl.py"]
