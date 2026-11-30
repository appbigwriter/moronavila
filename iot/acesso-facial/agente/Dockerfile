FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agente ./agente
ENV DADOS_DIR=/dados PYTHONUNBUFFERED=1
VOLUME /dados
CMD ["python", "-m", "agente.main"]
