FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ayni ./ayni
COPY scripts ./scripts
ENV AYNI_DATABASE=/data/ayni.db PORT=8000
VOLUME /data
EXPOSE 8000
CMD ["python", "-m", "ayni"]
