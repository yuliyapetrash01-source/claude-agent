"""Сводка новостей Bloomberg за последние 24 часа на русском.

Источник: публичные RSS-ленты Bloomberg (заголовки и краткие описания).
Заметки пересказываются моделью Claude своими словами, с указанием ссылок.
"""
import datetime
import email.utils
import os
import urllib.request
import xml.etree.ElementTree as ET

FEEDS = {
    "Главное": "https://www.bloomberg.com/feeds/news.rss",
    "Рынки": "https://www.bloomberg.com/feeds/markets/news.rss",
    "Экономика": "https://www.bloomberg.com/feeds/economics/news.rss",
    "Бизнес": "https://www.bloomberg.com/feeds/business/news.rss",
    "Политика": "https://www.bloomberg.com/feeds/politics/news.rss",
    "Технологии": "https://www.bloomberg.com/feeds/technology/news.rss",
}
USER_AGENT = "Mozilla/5.0 (compatible; claude-agent/1.0)"
TIMEOUT = 15
MAX_ITEMS = int(os.getenv("NEWS_MAX_ITEMS", "40"))

SUMMARY_SYSTEM = (
    "Ты редактор новостной сводки. По списку заголовков и описаний Bloomberg "
    "составь сводку на русском языке, которую удобно читать в чате.\n"
    "Формат:\n"
    "- Без вступления. Сразу разделы с заголовками второго уровня, например "
    "«## Рынки», «## Экономика», «## Политика и регулирование», «## Технологии и бизнес». "
    "Выбирай только те разделы, по которым есть новости.\n"
    "- В каждом разделе 2–6 пунктов-маркеров. Пункт: одно-два предложения своими словами, "
    "что произошло и, если это следует из данных, почему важно. Ссылки внутри пунктов не ставь.\n"
    "- Объединяй близкие сюжеты в один пункт. Самое важное ставь первым.\n"
    "- В конце блок «Источники:» со списком ссылок в виде [краткое название по-русски](URL), "
    "по одной на сюжет, который вошёл в сводку.\n"
    "Не цитируй тексты дословно и не добавляй фактов, которых нет в данных. "
    "Названия компаний, тикеры и числа сохраняй точно."
)


def fetch_feed(url, timeout=TIMEOUT):
    """Скачивает RSS и возвращает его текст."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_feed(xml_text, category=""):
    """Разбирает RSS в список словарей: title, summary, link, published (UTC)."""
    items = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        summary = (item.findtext("description") or "").strip()
        pub = item.findtext("pubDate")
        if not title or not pub:
            continue
        try:
            published = email.utils.parsedate_to_datetime(pub)
        except (TypeError, ValueError):
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=datetime.timezone.utc)
        items.append(
            {
                "title": title,
                "summary": summary,
                "link": link,
                "published": published.astimezone(datetime.timezone.utc),
                "category": category,
            }
        )
    return items


def last_24h(items, now=None, hours=24):
    """Оставляет заметки не старше `hours` часов, новые сверху, без дублей."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    cutoff = now - datetime.timedelta(hours=hours)
    seen, result = set(), []
    for it in sorted(items, key=lambda x: x["published"], reverse=True):
        if it["published"] < cutoff or it["published"] > now + datetime.timedelta(minutes=5):
            continue
        key = it["link"] or it["title"]
        if key in seen:
            continue
        seen.add(key)
        result.append(it)
    return result


def collect(feeds=None, fetch=fetch_feed, now=None, limit=MAX_ITEMS):
    """Собирает свежие заметки со всех лент. Возвращает (items, errors)."""
    items, errors = [], []
    for category, url in (feeds or FEEDS).items():
        try:
            items += parse_feed(fetch(url), category)
        except Exception as e:  # сеть, XML и т.п.: одна лента не должна ронять остальные
            errors.append(f"{category}: {e}")
    return last_24h(items, now=now)[:limit], errors


def format_headlines(items):
    """Простой список заголовков без обращения к модели (на английском, как в источнике)."""
    return "\n".join(
        f"- [{i['published']:%d.%m %H:%M} UTC] {i['title']} ({i['category']})\n  {i['link']}"
        for i in items
    )


def build_prompt(items):
    lines = []
    for n, i in enumerate(items, 1):
        lines.append(
            f"{n}. [{i['category']}] {i['title']}\n"
            f"   {i['summary']}\n"
            f"   {i['link']}"
        )
    return "Новости Bloomberg за последние 24 часа:\n\n" + "\n".join(lines)


def summarize(client, items, model):
    """Просит Claude составить сводку на русском."""
    resp = client.messages.create(
        model=model,
        max_tokens=3000,
        system=SUMMARY_SYSTEM,
        messages=[{"role": "user", "content": build_prompt(items)}],
    )
    return "".join(b.text for b in resp.content if b.type == "text")


def news_digest(client, model, fetch=fetch_feed, now=None):
    """Полный цикл: лента → фильтр 24ч → сводка на русском."""
    items, errors = collect(fetch=fetch, now=now)
    if not items:
        msg = "За последние 24 часа новостей не найдено."
        if errors:
            msg += "\nОшибки загрузки: " + "; ".join(errors)
        return msg
    text = summarize(client, items, model)
    if errors:
        text += "\n\n(Не удалось загрузить: " + "; ".join(errors) + ")"
    return text + f"\n\nИсточник: Bloomberg RSS, материалов в сводке: {len(items)}."
