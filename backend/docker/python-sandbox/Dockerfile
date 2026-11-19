# Python Executor Sandbox Image
# Isolated environment for executing untrusted Python code
FROM python:3.12-slim

# Security: create non-root user
RUN groupadd -r sandbox && useradd -r -g sandbox -m sandbox

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install data science libraries
RUN pip install --no-cache-dir \
    pandas>=2.2.0 \
    numpy>=1.26.0 \
    openpyxl>=3.1.0 \
    matplotlib>=3.8.0 \
    scipy>=1.12.0 \
    scikit-learn>=1.4.0 \
    Pillow>=10.0.0

# Set working directory
WORKDIR /home/sandbox

# Switch to non-root user
USER sandbox

# Default command (can be overridden)
CMD ["python", "--version"]
