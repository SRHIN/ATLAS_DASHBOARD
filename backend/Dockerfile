FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir flask numpy gunicorn
COPY . .
RUN python -m atlas.seed
EXPOSE 8000
CMD ["gunicorn", "-b", "0.0.0.0:8000", "atlas.api:app"]
