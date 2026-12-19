FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY .streamlit/ .streamlit/
COPY static/ static/
COPY app.py style.css smoke_test.py ./
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
