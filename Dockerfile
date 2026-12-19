FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN mkdir /app/data && chown 10001:10001 /app/data
COPY antispam/ ./antispam/
COPY examples/reviews.jsonl examples/profiles.jsonl ./examples/
USER 10001:10001
CMD ["python", "-m", "antispam"]
