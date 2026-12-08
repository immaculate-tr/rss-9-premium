from __future__ import annotations

import calendar
import hashlib
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import feedparser

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT / "config/settings.json").read_text(encoding="utf-8"))
SOURCES = json.loads((ROOT / "sources/sources.json").read_text(encoding="utf-8"))["sources"]
OUTPUT = ROOT / SETTINGS["output_file"]


def clean_text(value: str) -> str:
    value = re.sub(r"<script\b[^>]*>.*?</script>", " ", value or "", flags=re.I | re.S)
    value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def valid_link(value: str) -> bool:
    return isinstance(value, str) and value.startswith(("https://", "http://"))


def load_existing():
    if not OUTPUT.exists():
        return {}
    try:
        root = ET.parse(OUTPUT).getroot()
        channel = root.find("channel")
        result = {}
        if channel is not None:
            for item in channel.findall("item"):
                guid = item.findtext("guid", "")
                if guid:
                    result[guid] = item
        return result
    except ET.ParseError as exc:
        raise RuntimeError("Mevcut rss.xml bozuk; mevcut yayın güvenlik için değiştirilmedi.") from exc


def add_text(parent, tag, value):
    element = ET.SubElement(parent, tag)
    element.text = value or ""
    return element


def entry_date(entry) -> str:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            return format_datetime(datetime.fromtimestamp(calendar.timegm(parsed), timezone.utc))
        except (OverflowError, OSError, TypeError, ValueError):
            pass
    return format_datetime(datetime.now(timezone.utc))


def build():
    existing = load_existing()
    new_items = {}

    for source in SOURCES:
        if not source.get("enabled"):
            print(f"SKIP {source.get('name', 'Kaynak')}: kaynak devre dışı.")
            continue
        if not source.get("headline_display_allowed"):
            print(f"SKIP {source['name']}: başlık/özet gösterim izni doğrulanmamış.")
            continue

        parsed = feedparser.parse(source["feed_url"])
        if parsed.bozo:
            print(f"WARN {source['name']}: RSS ayrıştırma uyarısı: {parsed.bozo_exception}")

        for entry in parsed.entries:
            title = clean_text(entry.get("title", ""))
            link = entry.get("link", "")
            if not title or not valid_link(link):
                continue

            # Yalnızca RSS açıklamasını kullan; haber sayfasını açıp tam metin çekme.
            summary_raw = entry.get("summary", "")
            summary = clean_text(summary_raw)[:SETTINGS["summary_max_chars"]].strip()
            if not summary:
                summary = "Haberin ayrıntıları için orijinal kaynak bağlantısını açın."

            guid = hashlib.sha256((source["name"] + "|" + link).encode("utf-8")).hexdigest()
            if guid in existing:
                continue

            item = ET.Element("item")
            add_text(item, "title", title)
            add_text(item, "link", link)
            guid_el = add_text(item, "guid", guid)
            guid_el.set("isPermaLink", "false")
            add_text(item, "description", summary)
            add_text(item, "category", source.get("category", "Dünya ve Gündem"))
            source_el = add_text(item, "source", source["name"])
            source_el.set("url", source["feed_url"])
            add_text(item, "pubDate", entry_date(entry))
            new_items[guid] = item

    merged = dict(existing)
    merged.update(new_items)
    ordered = list(merged.values())[-SETTINGS["max_items"]:]

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    add_text(channel, "title", SETTINGS["site_title"])
    add_text(channel, "link", SETTINGS["site_link"])
    add_text(channel, "description", SETTINGS["feed_description"])
    add_text(channel, "language", "tr-TR")

    for item in ordered:
        channel.append(item)

    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tmp = OUTPUT.with_suffix(".xml.tmp")
    tree.write(tmp, encoding="utf-8", xml_declaration=True)
    ET.parse(tmp)
    tmp.replace(OUTPUT)
    print(f"RSS üretildi. Yeni kayıt: {len(new_items)}; toplam: {len(ordered)}")


if __name__ == "__main__":
    build()
