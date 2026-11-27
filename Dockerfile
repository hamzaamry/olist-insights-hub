# Dashboard image: app.py + the published results, nothing else (the notebooks run on your machine).
FROM python:3.14-slim

WORKDIR /app
COPY requirements-dashboard.txt .
RUN pip install --no-cache-dir -r requirements-dashboard.txt

COPY app.py load_results.py ./
COPY .streamlit/ .streamlit/
COPY dashboard_data/ dashboard_data/

ENV OLIST_CSV_DIR=/app/dashboard_data
EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.headless=true", "--server.address=0.0.0.0", "--server.port=8501"]
