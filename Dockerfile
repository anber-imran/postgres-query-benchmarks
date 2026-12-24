FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "psycopg[binary]>=3.2,<4"
COPY benchmark.py .
ENTRYPOINT ["python","benchmark.py"]
