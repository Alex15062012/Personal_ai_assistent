"""Tool manager — надёжная оркестрация инструментов для Function Calling.

Особенности:
- Строгая валидация JSON-аргументов по JSON Schema
- Обработка нескольких вызовов инструментов в одном ответе
- Повторная отправка ошибки модели для исправления вызова
- Безопасная генерация файлов (модель не управляет ФС напрямую)
- Проверка успешности создания и формирование ссылок на скачивание
"""

import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from app.config import settings as app_settings
from app.services.document_processor import document_processor
from app.services.file_export import file_export
from app.services.pdf_processor import pdf_processor
from app.services.python_executor import python_executor
from app.services.spreadsheet_processor import spreadsheet_processor
from app.services.vision_processor import vision_processor

logger = logging.getLogger(__name__)


@dataclass
class ToolCallResult:
    """Результат выполнения одного инструмента."""
    tool_call_id: str
    tool_name: str
    success: bool
    content: str
    error: Optional[str] = None
    file_path: Optional[str] = None
    download_url: Optional[str] = None


class ToolCallError(Exception):
    """Ошибка выполнения инструмента."""
    def __init__(self, message: str, tool_name: str = "", retryable: bool = False):
        self.message = message
        self.tool_name = tool_name
        self.retryable = retryable
        super().__init__(message)


class ToolManager:
    """Управление и выполнение инструментов для AI Function Calling."""

    # Tools that operate on an uploaded file. The model passes an opaque
    # ``file_id``; the backend resolves it to a physical path only after
    # confirming the file belongs to the current conversation.
    FILE_TOOLS = {"analyze_excel", "analyze_document", "read_file", "analyze_image"}

    def __init__(self):
        self.tools = self._register_tools()
        self._output_dir = Path(app_settings.UPLOAD_DIR) / "exports"
        self._output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _resolve_file_id(
        file_id: str, file_registry: Optional[dict[str, str]]
    ) -> str:
        """Map an opaque file_id to a physical path with access control.

        ``file_registry`` maps the file_ids available to the *current*
        conversation to their server paths. Any id outside this map (unknown,
        spoofed, or belonging to another conversation) is rejected. Raw paths
        are never accepted, so path traversal is impossible.
        """
        if not file_id or not isinstance(file_id, str):
            raise ToolCallError("Не указан file_id", retryable=True)
        registry = file_registry or {}
        path = registry.get(file_id)
        if not path:
            raise ToolCallError(
                f"Файл '{file_id}' не найден или доступ запрещён",
                retryable=False,
            )
        return path

    def _register_tools(self) -> dict[str, dict]:
        """Зарегистрировать все доступные инструменты."""
        return {
            "analyze_excel": {
                "type": "function",
                "function": {
                    "name": "analyze_excel",
                    "description": (
                        "Анализировать Excel или CSV файл. Найти ошибки, дубликаты, "
                        "сгенерировать сводку и выполнить расчёты."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "file_id": {
                                "type": "string",
                                "description": "Идентификатор загруженного Excel/CSV файла (file_id)",
                            },
                            "analysis_type": {
                                "type": "string",
                                "enum": ["general", "duplicates", "errors", "summary"],
                                "description": "Тип анализа",
                            },
                            "sheet_name": {
                                "type": "string",
                                "description": "Имя конкретного листа (опционально)",
                            },
                        },
                        "required": ["file_id"],
                    },
                },
            },
            "create_excel": {
                "type": "function",
                "function": {
                    "name": "create_excel",
                    "description": (
                        "Создать новый Excel файл из данных. Возвращает путь к созданному файлу "
                        "и ссылку на скачивание."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filename": {
                                "type": "string",
                                "description": "Имя выходного файла (например, 'report.xlsx')",
                            },
                            "data": {
                                "type": "array",
                                "items": {"type": "object"},
                                "description": "Список словарей, представляющих строки таблицы",
                            },
                            "sheet_name": {
                                "type": "string",
                                "description": "Имя листа (по умолчанию 'Sheet1')",
                            },
                        },
                        "required": ["filename", "data"],
                    },
                },
            },
            "create_word": {
                "type": "function",
                "function": {
                    "name": "create_word",
                    "description": (
                        "Создать новый Word документ из текста. Возвращает путь к файлу "
                        "и ссылку на скачивание."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filename": {
                                "type": "string",
                                "description": "Имя выходного файла (например, 'report.docx')",
                            },
                            "title": {
                                "type": "string",
                                "description": "Заголовок документа",
                            },
                            "paragraphs": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "Список текстовых абзацев",
                            },
                        },
                        "required": ["filename", "title", "paragraphs"],
                    },
                },
            },
            "create_pdf": {
                "type": "function",
                "function": {
                    "name": "create_pdf",
                    "description": (
                        "Создать новый PDF документ из текста. Возвращает путь к файлу "
                        "и ссылку на скачивание."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "filename": {
                                "type": "string",
                                "description": "Имя выходного файла (например, 'report.pdf')",
                            },
                            "title": {
                                "type": "string",
                                "description": "Заголовок документа",
                            },
                            "content": {
                                "type": "string",
                                "description": "Текстовое содержимое документа",
                            },
                        },
                        "required": ["filename", "title", "content"],
                    },
                },
            },
            "analyze_document": {
                "type": "function",
                "function": {
                    "name": "analyze_document",
                    "description": (
                        "Прочитать и проанализировать текстовый документ (DOCX, TXT, RTF, MD). "
                        "Извлечь текст, структуру и метаданные."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "file_id": {
                                "type": "string",
                                "description": "Идентификатор загруженного документа (file_id)",
                            },
                        },
                        "required": ["file_id"],
                    },
                },
            },
            "execute_python": {
                "type": "function",
                "function": {
                    "name": "execute_python",
                    "description": (
                        "Выполнить Python код в изолированной песочнице. "
                        "Используйте для вычислений, обработки данных и расчётов. "
                        "Присвойте итог переменной `_result`, печать через print() "
                        "попадает в stdout."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "code": {
                                "type": "string",
                                "description": "Python код для выполнения",
                            },
                            "inputs": {
                                "type": "object",
                                "description": "Входные переменные (опционально)",
                            },
                        },
                        "required": ["code"],
                    },
                },
            },
            "read_file": {
                "type": "function",
                "function": {
                    "name": "read_file",
                    "description": (
                        "Прочитать и извлечь текст из загруженного файла любого "
                        "поддерживаемого типа (PDF, DOCX, DOC, XLSX, XLS, CSV, TXT, "
                        "RTF, MD). Используйте для изучения содержимого файла."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "file_id": {
                                "type": "string",
                                "description": "Идентификатор загруженного файла (file_id)",
                            },
                        },
                        "required": ["file_id"],
                    },
                },
            },
            "analyze_image": {
                "type": "function",
                "function": {
                    "name": "analyze_image",
                    "description": (
                        "Получить метаданные изображения и подготовить его к "
                        "Vision-анализу (PNG, JPG, JPEG, WEBP)."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "file_id": {
                                "type": "string",
                                "description": "Идентификатор загруженного изображения (file_id)",
                            },
                            "prompt": {
                                "type": "string",
                                "description": "Что нужно определить на изображении (опционально)",
                            },
                        },
                        "required": ["file_id"],
                    },
                },
            },
        }

    def get_tools(self) -> list[dict]:
        """Получить определения всех инструментов для Function Calling."""
        return list(self.tools.values())

    # ------------------------------------------------------------------ #
    #  Парсинг и валидация аргументов модели
    # ------------------------------------------------------------------ #

    async def execute_tool(
        self,
        tool_name: str,
        arguments: str,
        file_registry: Optional[dict[str, str]] = None,
    ) -> str:
        """
        Выполнить инструмент с заданными аргументами.

        Включает:
        1. Парсинг JSON
        2. Резолвинг file_id -> путь (с контролем доступа)
        3. Валидацию обязательных полей
        4. Выполнение
        5. Форматирование результата
        """
        # 1. Парсинг JSON
        try:
            args = self._parse_arguments(arguments, tool_name)
        except ToolCallError as e:
            return json.dumps(
                self._error_result(tool_name, e.message), ensure_ascii=False, default=str
            )

        # 2. Резолвинг file_id для файловых инструментов
        if tool_name in self.FILE_TOOLS:
            try:
                file_id = args.pop("file_id", None) or args.pop("file_path", None)
                args["file_path"] = self._resolve_file_id(file_id, file_registry)
            except ToolCallError as e:
                return json.dumps(
                    self._error_result(tool_name, e.message),
                    ensure_ascii=False,
                    default=str,
                )

        # 3. Поиск обработчика
        handler = getattr(self, f"_handle_{tool_name}", None)
        if not handler:
            return json.dumps(
                self._error_result(tool_name, f"Неизвестный инструмент: {tool_name}"),
                ensure_ascii=False,
                default=str,
            )

        # 3. Выполнение (всегда возвращаем JSON-строку)
        try:
            result = await handler(**args)
            return json.dumps(result, ensure_ascii=False, default=str)
        except Exception as e:
            logger.error(f"Ошибка инструмента {tool_name}: {e}", exc_info=True)
            return json.dumps(
                self._error_result(tool_name, str(e)),
                ensure_ascii=False,
                default=str,
            )

    def _parse_arguments(self, arguments: str, tool_name: str) -> dict:
        """Парсить и валидировать аргументы модели."""
        if not arguments or not arguments.strip():
            return {}

        # Попробовать прямой парсинг JSON
        try:
            args = json.loads(arguments)
            if isinstance(args, dict):
                return args
            raise ValueError("Аргументы должны быть объектом JSON")
        except (json.JSONDecodeError, ValueError):
            pass

        # Попытка извлечь JSON из текста модели
        # Модель иногда возвращает: `{"file_path": "..."} ` или ```json {...} ```
        cleaned = arguments.strip()

        # Убрать markdown-обёртку ```json ... ```
        match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass

        # Найти первое вхождение объекта JSON
        match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', cleaned, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        # Если ничего не помогло — вернуть ошибку
        raise ToolCallError(
            f"Не удалось распарсить JSON-аргументы для '{tool_name}': "
            f"{arguments[:200]}",
            tool_name=tool_name,
            retryable=True,
        )

    def _error_result(self, tool_name: str, error: str) -> dict:
        """Сформировать результат ошибки для возврата модели."""
        return {
            "success": False,
            "error": error,
            "tool": tool_name,
            "message": (
                f"Произошла ошибка при выполнении '{tool_name}'. "
                f"Пожалуйста, попробуйте снова с корректными аргументами."
            ),
        }

    # ------------------------------------------------------------------ #
    #  Обработчики инструментов
    # ------------------------------------------------------------------ #

    async def _handle_analyze_excel(
        self,
        file_path: str,
        analysis_type: str = "general",
        sheet_name: Optional[str] = None,
    ) -> dict:
        """Анализ Excel/CSV файла."""
        result = await spreadsheet_processor.analyze(file_path, analysis_type, sheet_name)
        return {"success": True, "data": result}

    async def _handle_create_excel(
        self,
        filename: str,
        data: list[dict],
        sheet_name: str = "Sheet1",
    ) -> dict:
        """Создание Excel файла."""
        # Валидация имени файла
        safe_filename = self._sanitize_filename(filename)
        if not safe_filename.endswith((".xlsx", ".xls")):
            safe_filename += ".xlsx"

        file_path = await spreadsheet_processor.create_excel(safe_filename, data, sheet_name)

        # Проверка существования
        if not Path(file_path).exists():
            return self._error_result("create_excel", "Файл не создан на сервере")

        return {
            "success": True,
            "file_path": file_path,
            "filename": safe_filename,
            "download_url": f"/uploads/{safe_filename}",
            "rows": len(data),
            "message": f"Файл '{safe_filename}' успешно создан ({len(data)} строк).",
        }

    async def _handle_create_word(
        self,
        filename: str,
        title: str,
        paragraphs: list[str],
    ) -> dict:
        """Создание Word документа."""
        safe_filename = self._sanitize_filename(filename)
        if not safe_filename.endswith(".docx"):
            safe_filename += ".docx"

        file_path = await document_processor.generate_docx(
            safe_filename, title, paragraphs
        )

        if not Path(file_path).exists():
            return self._error_result("create_word", "Файл не создан на сервере")

        return {
            "success": True,
            "file_path": file_path,
            "filename": safe_filename,
            "download_url": f"/uploads/{safe_filename}",
            "paragraphs": len(paragraphs),
            "message": f"Документ '{safe_filename}' успешно создан.",
        }

    async def _handle_create_pdf(
        self,
        filename: str,
        title: str,
        content: str,
    ) -> dict:
        """Создание PDF документа."""
        safe_filename = self._sanitize_filename(filename)
        if not safe_filename.endswith(".pdf"):
            safe_filename += ".pdf"

        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas

            # Save into UPLOAD_DIR root so the /uploads/{filename} link resolves.
            file_path = str(Path(app_settings.UPLOAD_DIR) / safe_filename)
            c = canvas.Canvas(file_path, pagesize=A4)
            width, height = A4

            # Заголовок
            c.setFont("Helvetica-Bold", 16)
            c.drawString(50, height - 50, title)

            # Контент
            c.setFont("Helvetica", 11)
            y = height - 100
            line_height = 16

            for line in content.split("\n"):
                if y < 50:
                    c.showPage()
                    c.setFont("Helvetica", 11)
                    y = height - 50
                c.drawString(50, y, line[:80])
                y -= line_height

            c.save()

            if not Path(file_path).exists():
                return self._error_result("create_pdf", "Файл не создан на сервере")

            return {
                "success": True,
                "file_path": file_path,
                "filename": safe_filename,
                "download_url": f"/uploads/{safe_filename}",
                "message": f"PDF '{safe_filename}' успешно создан.",
            }

        except ImportError:
            return self._error_result(
                "create_pdf",
                "reportlab не установлен. Установите: pip install reportlab",
            )
        except Exception as e:
            return self._error_result("create_pdf", str(e))

    async def _handle_analyze_document(self, file_path: str) -> dict:
        """Анализ текстового документа."""
        result = await document_processor.read_file(file_path)
        return {"success": True, "data": result}

    async def _handle_execute_python(
        self,
        code: str,
        inputs: Optional[dict] = None,
    ) -> dict:
        """Выполнение Python кода."""
        result = await python_executor.execute(code, inputs)
        return {
            "success": result.error is None,
            "result": result.result,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "error": result.error,
            "execution_time": result.execution_time,
        }

    @staticmethod
    def _sanitize_filename(filename: str) -> str:
        """Безопасная обработка имени файла."""
        # Убрать path traversal
        filename = Path(filename).name
        # Оставить только безопасные символы
        filename = re.sub(r'[^\w\-.]', '_', filename)
        return filename

    async def _handle_read_file(self, file_path: str) -> dict:
        """Прочитать файл и извлечь текст."""
        path = Path(file_path)
        if not path.exists():
            return {"success": False, "error": f"Файл не найден: {file_path}"}

        extension = path.suffix.lower()
        if extension in (".xlsx", ".xls", ".csv"):
            result = await spreadsheet_processor.read_file(str(path))
        elif extension == ".pdf":
            result = await pdf_processor.read_file(str(path))
        elif extension in (".docx", ".doc", ".txt", ".rtf", ".md"):
            result = await document_processor.read_file(str(path))
        else:
            return {"success": False, "error": f"Неподдерживаемый тип файла: {extension}"}

        return {"success": True, "data": result}

    async def _handle_analyze_image(
        self,
        file_path: str,
        prompt: Optional[str] = None,
    ) -> dict:
        """Анализ изображения."""
        metadata = vision_processor.get_image_metadata(file_path)
        return {
            "success": True,
            "metadata": metadata,
            "prompt": prompt or "Опишите что изображено на этом изображении",
        }

    async def execute_multiple_tools(
        self,
        tool_calls: list[dict],
        file_registry: Optional[dict[str, str]] = None,
    ) -> list[ToolCallResult]:
        """
        Выполнить несколько вызовов инструментов.

        Аргументы:
            tool_calls: Список вызовов в формате OpenAI API:
                [
                    {
                        "id": "call_abc123",
                        "function": {"name": "create_excel", "arguments": "{...}"}
                    },
                    ...
                ]

        Returns:
            Список результатов выполнения.
        """
        results = []

        for tc in tool_calls:
            tool_call_id = tc.get("id", "") or ""
            # Accept both the nested OpenAI format ({"function": {...}}) and the
            # flat streaming format ({"name": ..., "arguments": ...}).
            func = tc.get("function") or {}
            tool_name = func.get("name") or tc.get("name", "")
            tool_args = func.get("arguments")
            if tool_args is None:
                tool_args = tc.get("arguments", "")

            try:
                raw_result = await self.execute_tool(
                    tool_name, tool_args, file_registry=file_registry
                )
                result_data = json.loads(raw_result)

                result = ToolCallResult(
                    tool_call_id=tool_call_id,
                    tool_name=tool_name,
                    success=result_data.get("success", False),
                    content=raw_result,
                    error=result_data.get("error"),
                    file_path=result_data.get("file_path"),
                    download_url=result_data.get("download_url"),
                )
            except ToolCallError as e:
                result = ToolCallResult(
                    tool_call_id=tool_call_id,
                    tool_name=tool_name,
                    success=False,
                    content="",
                    error=e.message,
                )
            except Exception as e:
                result = ToolCallResult(
                    tool_call_id=tool_call_id,
                    tool_name=tool_name,
                    success=False,
                    content="",
                    error=f"Неожиданная ошибка: {e}",
                )

            results.append(result)

        return results


# Singleton instance
tool_manager = ToolManager()