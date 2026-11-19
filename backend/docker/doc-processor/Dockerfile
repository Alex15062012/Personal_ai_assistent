# Document Processor Docker Image with LibreOffice
# Supports DOC -> DOCX/PDF conversion
FROM python:3.12-slim

# Install LibreOffice and dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-core \
    libreoffice-writer \
    fonts-liberation \
    fonts-dejavu-core \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
RUN pip install --no-cache-dir \
    python-docx>=1.1.0 \
    pdfplumber>=0.11.0 \
    pymupdf>=1.24.0

WORKDIR /app
