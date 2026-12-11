FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=3001
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pipeline/ pipeline/
COPY src/validation/taxonomy/skills-taxonomy.json src/validation/taxonomy/
EXPOSE 3001
CMD ["python", "-m", "pipeline"]
