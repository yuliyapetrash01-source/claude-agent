import datetime
import os
import tempfile
import unittest
from types import SimpleNamespace

os.environ["AGENT_WORKDIR"] = tempfile.mkdtemp()

import jokes  # noqa: E402
import news  # noqa: E402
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


SAMPLE_RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>Bloomberg</title>
<item><title>Fed holds rates steady</title><link>https://example.com/a</link>
<description>The Federal Reserve kept rates unchanged.</description>
<pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate></item>
<item><title>Oil falls</title><link>https://example.com/b</link>
<description>Crude drops.</description>
<pubDate>Mon, 21 Dec 2026 02:00:00 GMT</pubDate></item>
<item><title>Old story</title><link>https://example.com/c</link>
<description>Too old.</description>
<pubDate>Fri, 18 Dec 2026 12:00:00 GMT</pubDate></item>
<item><title>Fed holds rates steady</title><link>https://example.com/a</link>
<description>Duplicate.</description>
<pubDate>Mon, 21 Dec 2026 12:00:00 GMT</pubDate></item>
<item><title>No date</title><link>https://example.com/d</link></item>
</channel></rss>"""

NOW = datetime.datetime(2026, 12, 21, 18, 0, tzinfo=datetime.timezone.utc)


class NewsTests(unittest.TestCase):
    def test_parse(self):
        items = news.parse_feed(SAMPLE_RSS, "Рынки")
        self.assertEqual(len(items), 4)  # заметка без даты пропущена
        self.assertEqual(items[0]["category"], "Рынки")

    def test_last_24h_filters_and_dedups(self):
        items = news.last_24h(news.parse_feed(SAMPLE_RSS), now=NOW)
        titles = [i["title"] for i in items]
        self.assertEqual(titles, ["Fed holds rates steady", "Oil falls"])

    def test_collect_survives_broken_feed(self):
        def fetch(url):
            if "markets" in url:
                return SAMPLE_RSS
            raise OSError("нет сети")

        items, errors = news.collect(fetch=fetch, now=NOW)
        self.assertEqual(len(items), 2)
        self.assertEqual(len(errors), len(news.FEEDS) - 1)

    def test_digest_uses_model_and_prompt(self):
        captured = {}

        class C:
            messages = None

            def create(self, **kw):
                captured.update(kw)
                text = SimpleNamespace(type="text", text="Сводка: ФРС сохранила ставку.")
                return SimpleNamespace(content=[text], stop_reason="end_turn")

        client = C()
        client.messages = client
        out = news.news_digest(client, "m", fetch=lambda u: SAMPLE_RSS, now=NOW)
        self.assertIn("ФРС", out)
        self.assertIn("Fed holds rates steady", captured["messages"][0]["content"])
        self.assertNotIn("Old story", captured["messages"][0]["content"])
        self.assertIn("русском", captured["system"])
        self.assertIn("разделы", captured["system"])
        self.assertIn("Источники", captured["system"])

    def test_digest_empty(self):
        out = news.news_digest(None, "m", fetch=lambda u: "<rss><channel/></rss>", now=NOW)
        self.assertIn("не найдено", out)

    def test_headlines_format(self):
        items = news.last_24h(news.parse_feed(SAMPLE_RSS), now=NOW)
        self.assertIn("Oil falls", news.format_headlines(items))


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
