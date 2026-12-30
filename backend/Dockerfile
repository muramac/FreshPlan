FROM python:3.12-slim AS api
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py *.txt *.json ./
CMD ["uvicorn","main:app","--host","0.0.0.0","--port","8000"]
FROM api AS worker
RUN pip install --no-cache-dir playwright==1.56.0 && playwright install --with-deps chromium
CMD ["python","worker.py"]
