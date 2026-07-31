# Lightweight base — the Playwright browser image is no longer needed now that
# LinkedIn/Naukri/Instahyre/Hirist (the only sources that used a real browser) have been
# removed from the active pipeline. Everything left (Greenhouse/Lever API, Work at a
# Startup/SurelyRemote scraping, Hunter.io, Gmail SMTP) is plain HTTP.
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1
EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
