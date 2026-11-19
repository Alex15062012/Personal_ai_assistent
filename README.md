# AI Assistant — Персональный универсальный AI-помощник

Персональный AI-ассистент с веб-интерфейсом, работающий через ProxyAPI на базе OpenAI-совместимых моделей. Поддержка документов (PDF, DOCX, Excel), изображений (Vision), генерации файлов и выполнения Python-кода.

## 🏗️ Архитектура

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────┐
│   Browser   │────▶│  FastAPI Backend │────▶│  ProxyAPI   │
│  (React)    │     │   (Python)       │     │  (LLM)      │
└─────────────┘     └────────┬─────────┘     └─────────────┘
                             │
                     ┌───────▼────────┐
                     │   PostgreSQL   │
                     │   + File Store │
                     └────────────────┘
```

**Стек:**
- **Frontend:** React 19 + TypeScript + Tailwind CSS + Vite
- **Backend:** Python 3.12 + FastAPI + SQLAlchemy 2.0
- **Database:** PostgreSQL 16
- **AI:** ProxyAPI (OpenAI-compatible)
- **File Processing:** pandas, python-docx, pdfplumber, pytesseract

## 📁 Структура проекта

```
ai-assistant/
├── backend/                    # Python FastAPI backend
│   ├── app/
│   │   ├── api/               # REST endpoints
│   │   ├── models/            # SQLAlchemy ORM models
│   │   ├── schemas/           # Pydantic validation schemas
│   │   ├── services/          # Business logic
│   │   │   ├── ai_provider.py          # ProxyAPI integration
│   │   │   ├── document_processor.py   # DOCX/TXT/RTF/MD
│   │   │   ├── spreadsheet_processor.py# Excel (XLSX/XLS/CSV)
│   │   │   ├── pdf_processor.py        # PDF + OCR
│   │   │   ├── vision_processor.py     # Image analysis
│   │   │   ├── python_executor.py      # Code sandbox
│   │   │   ├── tool_manager.py         # Function Calling tools
│   │   │   ├── file_manager.py         # File storage
│   │   │   ├── context_manager.py      # Context window management
│   │   │   └── file_export.py          # Document generation
│   │   ├── config.py          # Environment settings
│   │   ├── database.py        # Database connection
│   │   └── main.py            # Application entry point
│   ├── tests/                 # Unit tests
│   ├── alembic/              # Database migrations
│   └── pyproject.toml        # Python dependencies
│
├── frontend/                  # React frontend
│   ├── src/
│   │   ├── components/
│   │   │   ├── chat/          # ChatWindow, MessageList, MessageBubble, InputArea
│   │   │   └── sidebar/       # Sidebar, ChatHistory
│   │   ├── hooks/             # useSendMessage, useFileUpload
│   │   ├── stores/            # Zustand state management
│   │   ├── types/             # TypeScript interfaces
│   │   └── utils/             # API client, helpers
│   └── package.json
│
├── docker-compose.yml         # Full stack orchestration
└── README.md
```

## 🚀 Быстрый старт

### Требования

- **Python 3.12+**
- **Node.js 20+**
- **PostgreSQL 16+**
- **Docker & Docker Compose** (опционально, для контейнеризации)

### Вариант 1: Docker (рекомендуется)

```bash
# 1. Клонируйте репозиторий
cd ai-assistant

# 2. Настройте переменные окружения
cp backend/.env.example backend/.env
# Отредактируйте backend/.env — укажите PROXY_API_KEY

# 3. Запустите всё одной командой
docker-compose up --build
```

Приложение доступно по адресам:
- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:8000
- **API Docs:** http://localhost:8000/docs

### Вариант 2: Локальная установка

#### Backend

```bash
cd backend

# Создайте виртуальное окружение
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# Установите зависимости
pip install -e ".[dev]"

# Настройте переменные окружения
copy .env.example .env  # Windows
# cp .env.example .env  # Linux/Mac
# Отредактируйте .env

# Запустите PostgreSQL (если не установлен)
# docker run -d --name postgres -e POSTGRES_USER=aiuser \
#   -e POSTGRES_PASSWORD=aipassword -e POSTGRES_DB=ai_assistant \
#   -p 5432:5432 postgres:16-alpine

# Примените миграции
alembic upgrade head

# Запустите сервер
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend

```bash
cd frontend

# Установите зависимости
npm install

# Запустите dev-сервер
npm run dev
```

## ⚙️ Настройка

### ProxyAPI

1. Получите API-ключ на [ProxyAPI](https://proxyapi.ru)
2. Отредактируйте `backend/.env`:
   ```env
   PROXY_API_KEY=your_key_here
   PROXY_API_BASE_URL=https://api.proxyapi.ru/v1
   AI_MODEL=gpt-4o
   ```

### PostgreSQL

По умолчанию используется:
- **Host:** localhost
- **Port:** 5432
- **User:** aiuser
- **Password:** aipassword
- **Database:** ai_assistant

Измените в `backend/.env`:
```env
DATABASE_URL=postgresql+asyncpg://user:password@host:port/database
DATABASE_URL_SYNC=postgresql+psycopg2://user:password@host:port/database
```

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check |
| GET | `/api/conversations/` | List conversations |
| POST | `/api/conversations/` | Create conversation |
| PATCH | `/api/conversations/{id}` | Update conversation |
| DELETE | `/api/conversations/{id}` | Delete conversation |
| GET | `/api/messages/conversation/{id}` | Get message history |
| POST | `/api/messages/` | Create message |
| POST | `/api/files/upload/conversation/{id}` | Upload file |
| POST | `/api/chat/send` | Send message (non-streaming) |
| POST | `/api/chat/send/stream` | Send message (streaming) |
| GET | `/api/settings/` | Get settings |
| PATCH | `/api/settings/` | Update settings |

## 🔧 Возможности

### Обработка файлов
- **Excel (XLSX, XLS, CSV):** Анализ, поиск ошибок/дубликатов, сводные таблицы, генерация отчётов
- **Word (DOCX, DOC):** Извлечение текста, анализ структуры, генерация документов
- **PDF:** Извлечение текста, OCR для сканов, многостраничные документы
- **Изображения (PNG, JPG, WEBP):** Vision-анализ, распознавание текста, описание содержимого
- **Текст (TXT, RTF, MD):** Чтение и анализ

### Инструменты (Function Calling)
- `read_file` — чтение и извлечение текста из файлов
- `analyze_spreadsheet` — анализ Excel/CSV данных
- `execute_python` — выполнение кода в песочнице
- `generate_excel` — создание Excel-файлов
- `generate_docx` — создание Word-документов
- `analyze_image` — подготовка изображений для Vision

### Управление контекстом
- Потоковая генерация ответов (SSE)
- История диалогов с хранением в PostgreSQL
- Управление окном контекста
- Поддержка System Prompt

## 🧪 Тестирование

```bash
cd backend
pytest
pytest --cov=app --cov-report=html
```

## 📝 Лимиты и ограничения

| Параметр | Значение по умолчанию |
|----------|----------------------|
| Макс. размер файла | 50 МБ |
| Макс. токенов на запрос | 4096 |
| Макс. сообщений в контексте | 50 |
| Поддерживаемые форматы | PDF, DOCX, XLSX, PNG, JPG, CSV и др. |

## 🔒 Безопасность

- API-ключи хранятся только на сервере
- Валидация типов и размеров файлов
- Изолированная среда для выполнения кода
- CORS-конфигурация
- Защита от path traversal

## 📄 Лицензия

MIT
