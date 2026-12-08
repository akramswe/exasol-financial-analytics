FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY finance finance
COPY sql sql
RUN useradd --create-home app && chown -R app:app /app
USER app
ENTRYPOINT ["python", "-m", "finance"]
CMD ["--help"]
