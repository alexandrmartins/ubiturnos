FROM python:3.11-slim-bookworm

# Instala o Chromium e o respetivo Driver
RUN apt-get update && apt-get install -y \
    chromium \
    chromium-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Instala as dependências do Python
RUN pip install --no-cache-dir selenium requests

# Copia o script de monitorização
COPY monitor_ubi.py configuracao.py comandos.py ./

# O flag -u garante que os logs aparecem em tempo real no Docker
CMD ["python", "-u", "monitor_ubi.py"]
