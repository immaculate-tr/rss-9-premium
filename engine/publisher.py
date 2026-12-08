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
from html.entities import html5
from pathlib import Path
from urllib.parse import urlparse, urljoin, urlencode, quote

import feedparser
from bs4 import BeautifulSoup
from bs4.element import Tag

ROOT = Path(__file__).resolve().parents[1]

SETTINGS = json.loads(
    (ROOT / "config/settings.json").read_text(encoding="utf-8")
)

SOURCES = json.loads(
    (ROOT / "sources/sources.json").read_text(encoding="utf-8")
)["sources"]

OUTPUT = ROOT / SETTINGS["output_file"]

CONTENT_NS = "http://purl.org/rss/1.0/modules/content/"
MEDIA_NS = "http://search.yahoo.com/mrss/"

ET.register_namespace("content", CONTENT_NS)
ET.register_namespace("media", MEDIA_NS)

MAX_FEED_BYTES = 8_000_000
MIN_TEXT_LENGTH = 300

ALLOWED_IFRAME_HOSTS = (
    "youtube.com",
    "youtube-nocookie.com",
    "youtu.be",
    "player.vimeo.com",
    "vimeo.com",
    "instagram.com",
    "www.instagram.com",
    "facebook.com",
    "www.facebook.com",
    "web.facebook.com",
    "tiktok.com",
    "www.tiktok.com",
    "platform.twitter.com",
    "publish.twitter.com",
    "x.com",
    "www.x.com",
    "twitter.com",
    "www.twitter.com",
    "dailymotion.com",
    "www.dailymotion.com",
    "geo.dailymotion.com",
)


def log(*args):
    print(*args, flush=True)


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
    return (
        isinstance(value, str)
        and value.startswith(("https://", "http://"))
    )


def allowed_host(url):
    try:
        host = (urlparse(url).hostname or "").lower()
        return any(
            host == domain or host.endswith("." + domain)
            for domain in ALLOWED_IFRAME_HOSTS
        )
    except Exception:
        return False


def repair_xml_entities(data):
    """HTML entity isimlerini XML uyumlu sayısal entity'lere çevirir."""

    if isinstance(data, bytes):
        text = data.decode("utf-8", errors="replace")
    else:
        text = data

    xml_entities = {"amp", "lt", "gt", "apos", "quot"}

    def replace_entity(match):
        name = match.group(1)

        if name in xml_entities:
            return match.group(0)

        value = html5.get(name + ";")

        if value:
            return "".join(
                f"&#{ord(char)};" for char in value
            )

        return "&amp;" + name + ";"

    text = re.sub(
        r"&([A-Za-z][A-Za-z0-9]+);",
        replace_entity,
        text
    )

    return text.encode("utf-8")


def fetch_feed(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "RSS-9-Premium/1.0",
            "Accept": "application/rss+xml, application/xml, text/xml"
        }
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read(MAX_FEED_BYTES)

    repaired = repair_xml_entities(raw)
    return feedparser.parse(repaired)


def entry_content(entry):
    """Öncelik: RSS content:encoded, sonra diğer içerik alanları."""

    contents = entry.get("content", [])

    if contents:
        for content in contents:
            value = content.get("value", "")
            if value:
                return value

    return entry.get("summary", "") or ""


def social_embed_url(url):
    """Desteklenen sosyal medya bağlantılarını iframe adresine dönüştürür."""

    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path

        # YouTube
        if host in ("youtube.com", "www.youtube.com", "m.youtube.com"):
            video_id = ""

            if path == "/watch":
                from urllib.parse import parse_qs
                video_id = parse_qs(parsed.query).get("v", [""])[0]
            elif path.startswith(("/shorts/", "/embed/")):
                video_id = path.split("/")[2]

            if video_id:
                return (
                    "https://www.youtube-nocookie.com/embed/"
                    + quote(video_id)
                ), "video"

        if host in ("youtu.be", "www.youtu.be"):
            video_id = path.strip("/").split("/")[0]
            if video_id:
                return (
                    "https://www.youtube-nocookie.com/embed/"
                    + quote(video_id)
                ), "video"

        # Instagram post / reel / TV
        if host.endswith("instagram.com"):
            match = re.search(
                r"/(p|reel|tv)/([A-Za-z0-9_-]+)",
                path
            )
            if match:
                kind, code = match.groups()
                return (
                    f"https://www.instagram.com/{kind}/{code}/embed/",
                    "social"
                )

        # TikTok
        if host.endswith("tiktok.com"):
            match = re.search(r"/video/(\d+)", path)
            if match:
                return (
                    "https://www.tiktok.com/embed/v2/"
                    + match.group(1),
                    "social"
                )

        # X / Twitter
        if host.endswith(("x.com", "twitter.com")):
            match = re.search(r"/status/(\d+)", path)
            if match:
                return (
                    "https://platform.twitter.com/embed/Tweet.html?"
                    + urlencode({"id": match.group(1)}),
                    "social"
                )

        # Facebook post / video
        if host.endswith("facebook.com"):
            if (
                "/posts/" in path
                or "/videos/" in path
                or "/watch/" in path
                or "permalink.php" in path
            ):
                embed = (
                    "https://www.facebook.com/plugins/post.php?"
                    + urlencode({
                        "href": url,
                        "show_text": "true",
                        "width": "550"
                    })
                )
                return embed, "social"

    except Exception as exc:
        log("Embed adresi oluşturulamadı:", exc)

    return None, None


def make_iframe(url, kind="video"):
    if not valid_link(url) or not allowed_host(url):
        return None

    wrapper = BeautifulSoup(
        '<div class="rss9-embed"></div>',
        "html.parser"
    ).div

    iframe = BeautifulSoup("<iframe></iframe>", "html.parser").iframe

    iframe["src"] = url
    iframe["loading"] = "lazy"
    iframe["allowfullscreen"] = "allowfullscreen"
    iframe["referrerpolicy"] = "strict-origin-when-cross-origin"

    iframe["allow"] = (
        "accelerometer; autoplay; clipboard-write; "
        "encrypted-media; gyroscope; picture-in-picture; web-share"
    )

    if kind == "social":
        iframe["width"] = "550"
        iframe["height"] = "650"
        wrapper["style"] = (
            "display:block;width:100%;max-width:650px;"
            "margin:24px auto;text-align:center;"
        )
        iframe["style"] = (
            "display:block;width:100%;max-width:650px;"
            "height:650px;margin:0 auto;border:0;"
        )
    else:
        iframe["width"] = "800"
        iframe["height"] = "450"
        wrapper["style"] = (
            "display:block;width:100%;max-width:900px;"
            "margin:24px auto;text-align:center;"
        )
        iframe["style"] = (
            "display:block;width:100%;height:auto;"
            "max-width:900px;aspect-ratio:16/9;"
            "margin:0 auto;border:0;"
        )

    wrapper.append(iframe)
    return wrapper


def normalize_image(img, base_url):
    src = (
        img.get("src")
        or img.get("data-src")
        or img.get("data-original")
    )

    if not src:
        return False

    src = urljoin(base_url, src)

    if not valid_link(src):
        return False

    img.attrs = {
        "src": src,
        "loading": "lazy",
        "decoding": "async",
        "alt": img.get("alt", ""),
        "style": (
            "display:block;width:100%;height:auto;"
            "max-width:100%;object-fit:contain;margin:0 auto;"
        )
    }

    figure = img.find_parent("figure")

    if figure:
        figure["style"] = (
            "display:block;width:100%;max-width:100%;"
            "margin:24px auto;text-align:center;"
        )
    else:
        wrapper = BeautifulSoup(
            '<div class="rss9-image"></div>',
            "html.parser"
        ).div

        wrapper["style"] = (
            "display:block;width:100%;max-width:100%;"
            "margin:24px auto;text-align:center;"
        )

        img.wrap(wrapper)

    return True


def prepare_article(raw_html, base_url, entry):
    soup = BeautifulSoup(raw_html or "", "html.parser")

    # Aktif içerik ve tehlikeli etiketleri kaldır.
    for tag in soup.find_all([
        "script", "style", "noscript", "object",
        "embed", "form", "input", "button"
    ]):
        tag.decompose()

    # Görseller
    for img in soup.find_all("img"):
        normalize_image(img, base_url)

    # Var olan iframe'leri koru, yalnızca izinli platformları kabul et.
    for iframe in list(soup.find_all("iframe")):
        src = iframe.get("src", "")
        src = urljoin(base_url, src)

        if not valid_link(src) or not allowed_host(src):
            iframe.decompose()
            continue

        kind = (
            "social"
            if any(x in (urlparse(src).hostname or "")
                   for x in ("instagram", "facebook", "tiktok",
                             "twitter", "x.com"))
            else "video"
        )

        replacement = make_iframe(src, kind)

        if replacement:
            iframe.replace_with(replacement)
        else:
            iframe.decompose()

    # İçerikte doğrudan sosyal medya bağlantıları varsa gömme oluştur.
    for anchor in list(soup.find_all("a", href=True)):
        href = urljoin(base_url, anchor["href"])
        embed_url, kind = social_embed_url(href)

        if not embed_url:
            continue

        if anchor.find_parent("iframe"):
            continue

        replacement = make_iframe(embed_url, kind)

        if replacement:
            anchor.insert_after(replacement)

    # RSS media:content görselini de ekle.
    media_images = entry.get("media_content", [])

    for media in media_images:
        if media.get("medium") != "image" and not (
            media.get("type", "").startswith("image/")
        ):
            continue

        image_url = media.get("url", "")

        if not valid_link(image_url):
            continue

        if soup.find("img", src=image_url):
            continue

        figure = soup.new_tag("figure")
        figure["style"] = (
            "display:block;width:100%;max-width:100%;"
            "margin:24px auto;text-align:center;"
        )

        img = soup.new_tag("img", src=image_url)
        img["loading"] = "lazy"
        img["alt"] = entry.get("title", "")
        img["style"] = (
            "display:block;width:100%;height:auto;"
            "max-width:100%;object-fit:contain;margin:0 auto;"
        )

        figure.append(img)
        soup.insert(0, figure)

    # İçerik dışındaki RSS enclosure görselleri.
    for enclosure in entry.get("enclosures", []):
        href = enclosure.get("href", "")
        mime = enclosure.get("type", "")

        if mime.startswith("image/") and valid_link(href):
            if not soup.find("img", src=href):
                figure = soup.new_tag("figure")
                figure["style"] = (
                    "display:block;width:100%;margin:24px auto;"
                    "text-align:center;"
                )
                img = soup.new_tag("img", src=href)
                img["loading"] = "lazy"
                img["style"] = (
                    "display:block;width:100%;height:auto;"
                    "max-width:100%;margin:0 auto;"
                )
                figure.append(img)
                soup.insert(0, figure)

    # Metin ve biçimlendirme etiketlerini koru.
    allowed_tags = {
        "p", "br", "strong", "b", "em", "i", "u",
        "h2", "h3", "h4", "ul", "ol", "li",
        "blockquote", "a", "img", "figure",
        "figcaption", "div", "span", "iframe"
    }

    for tag in list(soup.find_all(True)):
        if tag.name not in allowed_tags:
            tag.unwrap()
            continue

        if tag.name == "a":
            href = tag.get("href", "")
            href = urljoin(base_url, href)

            if valid_link(href):
                tag.attrs = {
                    "href": href,
                    "target": "_blank",
                    "rel": "noopener noreferrer"
                }
            else:
                tag.attrs = {}

        elif tag.name in ("div", "figure"):
            style = tag.get("style", "")
            tag.attrs = {"style": style} if style else {}

        elif tag.name == "iframe":
            # iframe izin kontrolü yukarıda yapıldı.
            pass

        elif tag.name == "img":
            pass

        else:
            tag.attrs = {}

    return str(soup)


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

    try:
        root = ET.parse(OUTPUT).getroot()
    except ET.ParseError:
        log("UYARI: Eski RSS okunamadı; yeni RSS oluşturulacak.")
        return {}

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
            log("SKIP: Kaynak kapalı:", source["name"])
            continue

        if not source.get("headline_display_allowed"):
            log("SKIP: Başlık izni yok:", source["name"])
            continue

        if not source.get("redistribution_allowed"):
            log("SKIP: Yeniden yayın izni yok:", source["name"])
            continue

        if not source.get("full_text_allowed"):
            log("SKIP: Tam metin izni yok:", source["name"])
            continue

        try:
            parsed = fetch_feed(source["feed_url"])
        except Exception as exc:
            log("RSS alınamadı:", source["name"], str(exc))
            continue

        log(
            "Kaynak:", source["name"],
            "| Bulunan haber:", len(parsed.entries),
            "| XML uyarısı:", parsed.bozo
        )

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

            raw_content = entry_content(entry)

            if not raw_content:
                log("SKIP: İçerik alanı boş:", title)
                continue

            article_html = prepare_article(
                raw_content,
                link,
                entry
            )

            plain_text = clean_text(article_html)

            if len(plain_text) < MIN_TEXT_LENGTH:
                log("SKIP: Tam içerik yetersiz:", title)
                continue

            item = ET.Element("item")

            add_text(item, "title", title)
            add_text(item, "link", link)

            guid_el = add_text(item, "guid", guid)
            guid_el.set("isPermaLink", "false")

            summary = clean_text(entry.get("summary", ""))
            add_text(item, "description", summary[:1500])

            content = ET.SubElement(
                item,
                f"{{{CONTENT_NS}}}encoded"
            )
            content.text = article_html

            add_text(
                item,
                "category",
                source.get("category", "Dünya ve Gündem")
            )

            source_el = add_text(item, "source", source["name"])
            source_el.set("url", source["feed_url"])

            add_text(item, "pubDate", entry_date(entry))

            # Ana haber görselini RSS media:content alanında da yayınla.
            first_image = BeautifulSoup(
                article_html, "html.parser"
            ).find("img")

            if first_image and first_image.get("src"):
                media = ET.SubElement(
                    item,
                    f"{{{MEDIA_NS}}}content",
                    {
                        "url": first_image["src"],
                        "medium": "image"
                    }
                )

            new_items[guid] = item

            log(
                "TAM HABER ALINDI:",
                title,
                "| Metin karakteri:", len(plain_text),
                "| Görsel:", len(
                    BeautifulSoup(article_html, "html.parser").find_all("img")
                ),
                "| Iframe:", len(
                    BeautifulSoup(article_html, "html.parser").find_all("iframe")
                )
            )

            time.sleep(1)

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

    tree.write(
        tmp,
        encoding="utf-8",
        xml_declaration=True
    )

    ET.parse(tmp)
    tmp.replace(OUTPUT)

    log(
        "RSS TAMAMLANDI.",
        "Yeni kayıt:", len(new_items),
        "| Toplam:", len(ordered)
    )


if __name__ == "__main__":
    build()
