FROM python:3.12-slim

WORKDIR /app

COPY console/requirements.txt ./console/requirements.txt
RUN pip install --no-cache-dir -r console/requirements.txt

COPY console ./console
COPY scripts/orphans.py ./scripts/orphans.py
RUN touch ./scripts/__init__.py && useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "console.main:app", "--host", "0.0.0.0", "--port", "8000"]
