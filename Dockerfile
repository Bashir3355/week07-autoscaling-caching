FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --no-create-home app
COPY app.py .
USER app
EXPOSE 8000
CMD ["python", "-u", "app.py"]
