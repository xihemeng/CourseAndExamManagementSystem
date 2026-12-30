FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt
ARG RAG_RETRIEVER=none
COPY requirements-rag.txt ./
RUN if [ "$RAG_RETRIEVER" = "bge" ]; then \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.6.0 && \
    pip install --no-cache-dir -r requirements-rag.txt; fi
ENV HF_HOME=/tmp/hf TRANSFORMERS_OFFLINE=1
COPY alembic.ini ./
COPY alembic/ alembic/
COPY app/ app/
COPY scripts/ scripts/
USER 1000:1000
CMD ["python", "-m", "scripts.start"]
