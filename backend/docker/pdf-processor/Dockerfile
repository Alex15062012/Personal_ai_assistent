# PDF Processor Docker Image with Tesseract OCR
# Includes Tesseract with Russian and English language packs
FROM python:3.12-slim

# Install Tesseract OCR with language packs
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-rus \
    tesseract-ocr-eng \
    libgl1-mesa-glx \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && tesseract --list-langs

# Install Python OCR dependencies
RUN pip install --no-cache-dir \
    pytesseract>=0.3.10 \
    Pillow>=10.0.0 \
    pdfplumber>=0.11.0 \
    pymupdf>=1.24.0

WORKDIR /app
