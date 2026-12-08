
from __future__ import annotations

import calendar
import hashlib
import html
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

import feedparser
import trafilatura

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads(
    (ROOT / "config/settings.json").read_text(encoding="utf-8")
)
SOURCES = json.loads(
    (ROOT / "sources/sources.json").read_text(encoding="utf-8")
)["sources"]

OUTPUT = ROOT / SETTINGS["output_file"]
CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"
ET.register_namespace("content", CONTENT_NS)


def clean_text(value):
    value = re.sub(
        r"<script\b[^>]*>.*?</script>",
        " ", value or "", flags=re.I | re.S
    )
    value = re.sub(
        r"<style\b[^>]*>.*?</style>",
        " ", value, flags=re.I | re.S
    )
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(
        r"\s+", " ", html.unescape(value)
    ).strip()


def valid_link(value):
    return isinstance(value, str) and value.startswith(
        ("https://", "http://")
    )


def fetch_full_text(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "RSS-9-Premium/1.0 (authorized RSS publisher)",
            "Accept": "text/html,application/xhtml+xml"
        }
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        if response.status != 200:
            return ""

        page = response.read(5_000_000)
        encoding = response.headers.get_content_charset() or "utf-8"
        document = page.decode(encoding, errors="replace")

    extracted = trafilatura.extract(
        document,
        output_format="txt",
        include_comments=False,
        include_tables=True,
        favor_precision=True
    )

    return clean_text(extracted or "")


def entry_date(entry):
    parsed = (
        entry.get("published_parsed")
        or entry.get("updated_parsed")
    )

    if parsed:
        try:
            return format_datetime(
                datetime.fromtimestamp(
                    calendar.timegm(parsed), timezone.utc
                )
            )
        except (OverflowError, OSError, TypeError, ValueError):
            pass

    return format_datetime(datetime.now(timezone.utc))


def load_existing():
    if not OUTPUT.exists():
        return {}

    root = ET.parse(OUTPUT).getroot()
    channel = root.find("channel")
    result = {}

    if channel is not None:
        for item in channel.findall("item"):
            guid = item.findtext("guid", "")
            if guid:
                result[guid] = item

    return result


def add_text(parent, tag, value):
    element = ET.SubElement(parent, tag)
    element.text = value or ""
    return element


def build():
    existing = load_existing()
    new_items = {}

    for source in SOURCES:
        if not source.get("enabled"):
            print("SKIP: Kaynak devre dışı:", source["name"])
            continue

        if not source.get("headline_display_allowed"):
            print("SKIP: Başlık gösterim izni yok:", source["name"])
            continue

        if not source.get("redistribution_allowed"):
            print("SKIP: Yeniden yayınlama izni yok:", source["name"])
            continue

        if not source.get("full_text_allowed"):
            print("SKIP: Tam metin izni yok:", source["name"])
            continue

        parsed = feedparser.parse(source["feed_url"])

        if parsed.bozo:
            print("RSS uyarısı:", parsed.bozo_exception)

        for entry in parsed.entries:
            title = clean_text(entry.get("title", ""))
            link = entry.get("link", "")

            if not title or not valid_link(link):
                continue

            guid = hashlib.sha256(
                (source["name"] + "|" + link).encode("utf-8")
            ).hexdigest()

            if guid in existing:
                continue

            try:
                full_text = fetch_full_text(link)
            except Exception as exc:
                print("Haber alınamadı:", link, str(exc))
                continue

            if len(full_text) < 500:
                print("SKIP: Tam metin çıkarılamadı:", title)
                continue

            item = ET.Element("item")

            add_text(item, "title", title)
            add_text(item, "link", link)

            guid_el = add_text(item, "guid", guid)
            guid_el.set("isPermaLink", "false")

            summary = clean_text(entry.get("summary", ""))
            add_text(item, "description", summary[:1000])

            content = ET.SubElement(
                item,
                f"{{{CONTENT_NS}}}encoded"
            )
            content.text = full_text

            add_text(
                item,
                "category",
                source.get("category", "Dünya ve Gündem")
            )

            source_el = add_text(item, "source", source["name"])
            source_el.set("url", source["feed_url"])

            add_text(item, "pubDate", entry_date(entry))

            new_items[guid] = item
            print("TAM METİN ALINDI:", title)

            time.sleep(2)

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

    print(
        f"RSS tamamlandı. Yeni kayıt: {len(new_items)}; "
        f"toplam: {len(ordered)}"
    )


if __name__ == "__main__":
    build()
