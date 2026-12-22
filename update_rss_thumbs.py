import base64
import html as htmllib
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from io import BytesIO
from PIL import Image


def clean_text(s):
    if not s:
        return ""
    s = htmllib.unescape(s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def fetch_thumb_b64(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://blog.naver.com/",
    }
    req = urllib.request.Request(url, headers=headers)
    data = urllib.request.urlopen(req, timeout=12).read()
    im = Image.open(BytesIO(data)).convert("RGB")
    im.thumbnail((420, 315), Image.LANCZOS)
    buf = BytesIO()
    im.save(buf, format="JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def main():
    req = urllib.request.Request(
        "https://rss.blog.naver.com/nuricare11.xml",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    xml_bytes = urllib.request.urlopen(req, timeout=12).read()
    root = ET.fromstring(xml_bytes)
    items = root.findall("./channel/item")[:6]

    rows_html = []
    for idx, it in enumerate(items, 1):
        title = clean_text(it.findtext("title"))
        link = (it.findtext("link") or "").strip()
        desc_raw = it.findtext("description") or ""
        desc = clean_text(desc_raw)
        if len(desc) > 95:
            desc = desc[:95].rstrip() + "…"
        pub_raw = (it.findtext("pubDate") or "").strip()
        try:
            date_str = parsedate_to_datetime(pub_raw).strftime("%Y.%m.%d")
        except Exception:
            date_str = pub_raw[:10]

        thumb_tag = ""
        # 1) Try og:image from mobile blog page first (cleanest representative photo!)
        try:
            mlink = link.replace("https://blog.naver.com/", "https://m.blog.naver.com/")
            mr = urllib.request.Request(mlink, headers={"User-Agent": "Mozilla/5.0"})
            mhtml = urllib.request.urlopen(mr, timeout=12).read().decode("utf-8", "ignore")
            og = re.search(r'property="og:image"\s+content="([^"]+)"', mhtml)
            if not og:
                og = re.search(r'content="([^"]+)"\s+property="og:image"', mhtml)
            if og:
                og_url = htmllib.unescape(og.group(1))
                b64 = fetch_thumb_b64(og_url)
                thumb_tag = f'<img src="{b64}" alt="{htmllib.escape(title)}" class="log-thumb">'
                print(f"{idx}. OK og:image ({len(b64)//1024}KB) - {title[:26]}")
        except Exception as e:
            print(f"{idx}. og:image fail ({e}) - {title[:26]}")

        # 2) Fallback: first image URL inside RSS description
        if not thumb_tag:
            m = re.search(r'https?://[^\s"\'<>]+(?:\.jpg|\.jpeg|\.png|\.webp)[^\s"\'<>]*', htmllib.unescape(desc_raw), re.I)
            if m:
                try:
                    b64 = fetch_thumb_b64(m.group(0))
                    thumb_tag = f'<img src="{b64}" alt="{htmllib.escape(title)}" class="log-thumb">'
                    print(f"{idx}. OK rss img ({len(b64)//1024}KB) - {title[:26]}")
                except Exception as e:
                    print(f"{idx}. rss img fail ({e})")

        if not thumb_tag:
            thumb_tag = '<div class="log-thumb log-thumb-empty">N</div>'

        rows_html.append(
            f"""        <a href="{link}" target="_blank" class="log-row">
          {thumb_tag}
          <div>
            <div class="log-date">{date_str}</div>
            <div class="log-title">{htmllib.escape(title)}</div>
            <div class="log-desc">{htmllib.escape(desc)}</div>
          </div>
          <div class="log-arrow">보기 →</div>
        </a>"""
        )

    target = "index.html"
    with open(target, "r", encoding="utf-8") as f:
        page = f.read()

    old_css_start = page.find("    .log-list {")
    old_css_end = page.find("  </style>", old_css_start)
    new_css = """    .log-list { border-top: 1px solid var(--ink); }
    .log-row {
      display: grid; grid-template-columns: 132px 1fr 64px;
      gap: 18px; padding: 18px 0;
      border-bottom: 1px solid var(--rule);
      align-items: center;
      transition: background 0.15s ease;
    }
    .log-row:hover { background: var(--surface); padding-left: 8px; padding-right: 8px; }
    .log-thumb {
      width: 132px; height: 92px; object-fit: cover;
      border: 1px solid var(--rule); background: #e8e3da;
    }
    .log-thumb-empty {
      display: flex; align-items: center; justify-content: center;
      font-family: "Noto Serif KR", serif; color: var(--muted); font-weight: 700;
    }
    .log-date { font-size: 11.5px; color: var(--muted); font-variant-numeric: tabular-nums; margin-bottom: 3px; }
    .log-title { font-size: 15.5px; font-weight: 700; color: var(--ink); letter-spacing: -0.015em; line-height: 1.35; }
    .log-desc { font-size: 13px; color: var(--ink-soft); margin-top: 4px; line-height: 1.5; }
    .log-arrow { text-align: right; font-size: 12.5px; color: var(--accent); font-weight: 700; white-space: nowrap; }
    @media (max-width: 820px) {
      .log-row { grid-template-columns: 96px 1fr; gap: 14px; }
      .log-thumb { width: 96px; height: 72px; }
      .log-arrow { display: none; }
    }
"""
    page = page[:old_css_start] + new_css + page[old_css_end:]

    list_start = page.find('<div class="log-list" id="rss-logs">')
    list_end = page.find('</div>\n      <p class="ledger-foot">* 중복 문서 방지', list_start)
    new_list = '<div class="log-list" id="rss-logs">\n' + "\n".join(rows_html) + "\n      "
    page = page[:list_start] + new_list + page[list_end:]

    with open(target, "w", encoding="utf-8") as f:
        f.write(page)

    print("DONE! Updated", target, "size:", os.path.getsize(target), "bytes")


if __name__ == "__main__":
    main()
