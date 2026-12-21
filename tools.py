"""Инструменты агента: описания (TOOLS) и их реализация (run_tool)."""
import ast
import datetime
import operator
import os
import pathlib

ROOT = pathlib.Path(os.getenv("AGENT_WORKDIR", ".")).resolve()
MAX_READ_CHARS = 20_000

TOOLS = [
    {
        "name": "get_time",
        "description": "Возвращает текущие дату и время (UTC) в формате ISO 8601.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "calculator",
        "description": (
            "Вычисляет арифметическое выражение: + - * / ** % и скобки. "
            "Используй для любых точных вычислений."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"expression": {"type": "string", "description": "Например: (2+3)*4/5"}},
            "required": ["expression"],
        },
    },
    {
        "name": "list_files",
        "description": "Показывает файлы и папки в директории внутри рабочей папки агента.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Относительный путь, по умолчанию '.'"}},
        },
    },
    {
        "name": "read_file",
        "description": "Читает текстовый файл из рабочей папки агента (до 20 000 символов).",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Относительный путь к файлу"}},
            "required": ["path"],
        },
    },
]

_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Слишком большая степень")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("Недопустимое выражение")


def calculator(expression: str) -> str:
    try:
        return str(_eval(ast.parse(expression, mode="eval")))
    except ZeroDivisionError:
        return "Ошибка: деление на ноль"
    except (ValueError, SyntaxError) as e:
        return f"Ошибка: {e}"


def _safe_path(rel: str) -> pathlib.Path:
    """Разрешает путь только внутри ROOT (защита от выхода за пределы папки)."""
    p = (ROOT / rel).resolve()
    if p != ROOT and ROOT not in p.parents:
        raise ValueError("Путь вне рабочей папки")
    return p


def list_files(path: str = ".") -> str:
    try:
        p = _safe_path(path)
        if not p.is_dir():
            return "Ошибка: это не папка"
        items = sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name))
        return "\n".join(f"{i.name}/" if i.is_dir() else i.name for i in items) or "(пусто)"
    except (ValueError, OSError) as e:
        return f"Ошибка: {e}"


def read_file(path: str) -> str:
    try:
        p = _safe_path(path)
        if not p.is_file():
            return "Ошибка: файл не найден"
        text = p.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_READ_CHARS:
            return text[:MAX_READ_CHARS] + "\n...[обрезано]"
        return text
    except (ValueError, OSError) as e:
        return f"Ошибка: {e}"


def get_time() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def run_tool(name: str, args: dict) -> str:
    """Диспетчер: вызывает инструмент по имени."""
    if name == "get_time":
        return get_time()
    if name == "calculator":
        return calculator(args.get("expression", ""))
    if name == "list_files":
        return list_files(args.get("path", "."))
    if name == "read_file":
        return read_file(args.get("path", ""))
    return f"Ошибка: неизвестный инструмент {name}"
