"""Простой CLI-агент на Claude: Messages API + цикл вызова инструментов."""
import argparse
import os
import sys

import news
from jokes import random_joke
from tools import TOOLS, run_tool

DEFAULT_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
MAX_STEPS = int(os.getenv("MAX_STEPS", "10"))
SYSTEM = (
    "Ты полезный агент. Используй инструменты, когда они нужны: "
    "для вычислений бери calculator, для времени get_time, "
    "для работы с файлами list_files и read_file. Отвечай кратко и по делу."
)

HELP = """Команды:
  /help    показать эту справку
  /tools   список инструментов агента
  /model   показать текущую модель (/model <имя> чтобы сменить)
  /joke    случайный анекдот
  /news    сводка новостей Bloomberg за 24 часа на русском
  /headlines  заголовки Bloomberg за 24 часа (без перевода, ключ API не нужен)
  /reset   очистить историю диалога
  /exit    выйти (также /quit или Ctrl+D)"""


def run_turn(client, messages, model=DEFAULT_MODEL, max_steps=MAX_STEPS, on_tool=None):
    """Один ход агента: крутит цикл, пока модель просит инструменты."""
    for _ in range(max_steps):
        resp = client.messages.create(
            model=model,
            max_tokens=2048,
            system=SYSTEM,
            tools=TOOLS,
            messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})

        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text")

        results = []
        for block in resp.content:
            if block.type == "tool_use":
                output = run_tool(block.name, block.input)
                if on_tool:
                    on_tool(block.name, block.input, output)
                results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": output}
                )
        messages.append({"role": "user", "content": results})

    return "[Достигнут лимит шагов, остановка]"


def print_tools():
    for t in TOOLS:
        print(f"- {t['name']}: {t['description']}")


def log_tool(name, args, output):
    short = output if len(output) < 80 else output[:77] + "..."
    print(f"  [tool] {name}({args}) -> {short}")


def chat(client, model):
    messages = []
    print(f"Агент готов (модель: {model}). Введите /help для списка команд.")
    while True:
        try:
            line = input("\nВы> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue

        if line.startswith("/"):
            cmd, _, arg = line.partition(" ")
            if cmd in ("/exit", "/quit"):
                break
            elif cmd == "/help":
                print(HELP)
            elif cmd == "/tools":
                print_tools()
            elif cmd == "/joke":
                print(random_joke())
            elif cmd == "/news":
                print("Загружаю новости Bloomberg...")
                try:
                    print(news.news_digest(client, model))
                except Exception as e:
                    print(f"Ошибка: {e}")
            elif cmd == "/headlines":
                items, errors = news.collect()
                print(news.format_headlines(items) or "Новостей за 24 часа не найдено.")
                if errors:
                    print("Ошибки загрузки: " + "; ".join(errors))
            elif cmd == "/reset":
                messages = []
                print("История очищена.")
            elif cmd == "/model":
                if arg.strip():
                    model = arg.strip()
                print(f"Модель: {model}")
            else:
                print("Неизвестная команда. /help для справки.")
            continue

        messages.append({"role": "user", "content": line})
        try:
            answer = run_turn(client, messages, model=model, on_tool=log_tool)
        except Exception as e:  # сетевые ошибки, неверный ключ и т.п.
            messages.pop()
            print(f"Ошибка API: {e}")
            continue
        print(f"\nАгент> {answer}")


def main():
    parser = argparse.ArgumentParser(description="Простой агент на Claude")
    parser.add_argument("--once", metavar="PROMPT", help="выполнить один запрос и выйти")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="модель Claude")
    parser.add_argument("--list-tools", action="store_true", help="показать инструменты и выйти")
    parser.add_argument("--joke", action="store_true", help="вывести случайный анекдот и выйти")
    parser.add_argument("--news", action="store_true", help="сводка новостей Bloomberg за 24 часа на русском")
    parser.add_argument("--headlines", action="store_true", help="заголовки Bloomberg за 24 часа (без ключа API)")
    args = parser.parse_args()

    if args.headlines:
        items, errors = news.collect()
        print(news.format_headlines(items) or "Новостей за 24 часа не найдено.")
        if errors:
            print("Ошибки загрузки: " + "; ".join(errors), file=sys.stderr)
        return 0

    if args.joke:
        print(random_joke())
        return 0

    if args.list_tools:
        print_tools()
        return 0

    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Нужна переменная окружения ANTHROPIC_API_KEY (см. .env.example)", file=sys.stderr)
        return 1

    import anthropic  # импорт здесь, чтобы --list-tools работал без установки SDK

    client = anthropic.Anthropic()

    if args.news:
        print(news.news_digest(client, args.model))
        return 0

    if args.once:
        print(run_turn(client, [{"role": "user", "content": args.once}], model=args.model, on_tool=log_tool))
        return 0

    chat(client, args.model)
    return 0


if __name__ == "__main__":
    sys.exit(main())
