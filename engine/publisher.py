from __future__ import annotations
import json, re, html, hashlib
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
import feedparser
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT / "config/settings.json").read_text(encoding="utf-8"))
SOURCES = json.loads((ROOT / "sources/sources.json").read_text(encoding="utf-8"))["sources"]
OUTPUT = ROOT / SETTINGS["output_file"]

def words(value: str) -> int:
    return len(re.findall(r"\b[\w’'-]+\b", re.sub(r"<[^>]+>", " ", value or ""), flags=re.UNICODE))

def clean_text(value: str) -> str:
    value = re.sub(r"<script\b[^>]*>.*?</script>", " ", value or "", flags=re.I | re.S)
    value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()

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
    except ET.ParseError:
        raise RuntimeError("Mevcut rss.xml bozuk; mevcut yayın güvenlik için değiştirilmedi.")

def cdata_text(parent, tag, value):
    el = ET.SubElement(parent, tag)
    el.text = value or ""
    return el

def build():
    existing = load_existing()
    new_items = {}
    for source in SOURCES:
        if not source.get("enabled"):
            continue
        if SETTINGS["require_explicit_redistribution_permission"] and not source.get("redistribution_allowed"):
            print(f"SKIP {source['name']}: yeniden yayınlama izni doğrulanmamış.")
            continue
        if SETTINGS["require_full_text_permission"] and not source.get("full_text_allowed"):
            print(f"SKIP {source['name']}: tam metin izni doğrulanmamış.")
            continue

        parsed = feedparser.parse(source["feed_url"])
        if parsed.bozo:
            print(f"WARN {source['name']}: feed parse uyarısı: {parsed.bozo_exception}")
        for entry in parsed.entries:
            title = clean_text(entry.get("title", ""))
            link = entry.get("link", "")
            # Yalnızca kaynak açıkça tam içerik sağlıyorsa kabul edilir.
            content = ""
            for block in entry.get("content", []):
                if block.get("value"):
                    content = block["value"]
                    break
            if not content:
                content = entry.get("summary", "")
            plain = clean_text(content)
            if words(plain) < SETTINGS["minimum_words"]:
                continue
            if not title or not link:
                continue

            # Makale metnini yeniden yazma/çoğaltma yoktur; izinli tam metin olduğu gibi korunur.
            meta = plain[:SETTINGS["maximum_meta_chars"]].rsplit(" ", 1)[0]
            guid = hashlib.sha256((source["name"] + "|" + link).encode()).hexdigest()
            if guid in existing:
                continue
            item = ET.Element("item")
            cdata_text(item, "title", title)
            cdata_text(item, "link", link)
            cdata_text(item, "guid", guid)
            cdata_text(item, "description", meta)
            cdata_text(item, "{http://purl.org/rss/1.0/modules/content/}encoded", content)
            cdata_text(item, "category", source["name"])
            cdata_text(item, "pubDate", format_datetime(datetime.now(timezone.utc)))
            new_items[guid] = item

    # RSS XML, içerik:encoded namespace ile yazılır.
    rss = ET.Element("rss", {"version": "2.0", "xmlns:content": "http://purl.org/rss/1.0/modules/content/"})
    channel = ET.SubElement(rss, "channel")
    cdata_text(channel, "title", SETTINGS["site_title"])
    cdata_text(channel, "link", SETTINGS["site_link"])
    cdata_text(channel, "description", SETTINGS["feed_description"])

    merged = dict(existing)
    merged.update(new_items)
    ordered = list(merged.values())[-SETTINGS["max_items"]:]
    for item in ordered:
        channel.append(item)

    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tmp = OUTPUT.with_suffix(".xml.tmp")
    tree.write(tmp, encoding="utf-8", xml_declaration=True)
    ET.parse(tmp)  # XML doğrulama
    tmp.replace(OUTPUT)
    print(f"RSS üretildi. Yeni kayıt: {len(new_items)}; toplam: {len(ordered)}")

if __name__ == "__main__":
    build()
