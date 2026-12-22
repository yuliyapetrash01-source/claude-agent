import os
import tempfile
import unittest
from types import SimpleNamespace

os.environ["AGENT_WORKDIR"] = tempfile.mkdtemp()

import jokes  # noqa: E402
import tools  # noqa: E402
from agent import run_turn  # noqa: E402


class ToolTests(unittest.TestCase):
    def test_calculator(self):
        self.assertEqual(tools.calculator("(2+3)*4"), "20")
        self.assertEqual(tools.calculator("2**10"), "1024")

    def test_calculator_errors(self):
        self.assertIn("деление на ноль", tools.calculator("1/0"))
        self.assertIn("Ошибка", tools.calculator("__import__('os')"))
        self.assertIn("Ошибка", tools.calculator("9**9999"))

    def test_files_and_sandbox(self):
        (tools.ROOT / "a.txt").write_text("привет", encoding="utf-8")
        self.assertIn("a.txt", tools.list_files("."))
        self.assertEqual(tools.read_file("a.txt"), "привет")
        self.assertIn("вне рабочей папки", tools.read_file("../../etc/passwd"))

    def test_get_time(self):
        self.assertIn("T", tools.get_time())

    def test_unknown_tool(self):
        self.assertIn("неизвестный", tools.run_tool("nope", {}))


class JokeTests(unittest.TestCase):
    def test_jokes_not_empty_and_unique(self):
        self.assertGreater(len(jokes.JOKES), 0)
        self.assertEqual(len(jokes.JOKES), len(set(jokes.JOKES)))

    def test_random_joke(self):
        for _ in range(20):
            self.assertIn(jokes.random_joke(), jokes.JOKES)


class FakeClient:
    """Имитирует API: сначала просит инструмент, потом отвечает текстом."""

    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            block = SimpleNamespace(type="tool_use", id="t1", name="calculator", input={"expression": "6*7"})
            return SimpleNamespace(content=[block], stop_reason="tool_use")
        text = SimpleNamespace(type="text", text="Ответ: 42")
        return SimpleNamespace(content=[text], stop_reason="end_turn")


class LoopTests(unittest.TestCase):
    def test_tool_loop(self):
        client = FakeClient()
        messages = [{"role": "user", "content": "6*7?"}]
        answer = run_turn(client, messages)
        self.assertEqual(answer, "Ответ: 42")
        self.assertEqual(client.calls, 2)
        tool_result = messages[2]["content"][0]
        self.assertEqual(tool_result["content"], "42")


if __name__ == "__main__":
    unittest.main()
