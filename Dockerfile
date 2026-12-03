FROM python:3.12.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY data/sample_bonds.json ./data/sample_bonds.json
COPY tests ./tests
COPY benchmarks ./benchmarks

CMD ["python", "-m", "src.cli", "run", "--input", "data/sample_bonds.json", "--output", "output/report.json"]
