import html
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CHANNEL = "UCxmt6W8gunI5-lXygennFHw"
NAMESPACES = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}

def latest_videos():
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + CHANNEL
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "KKM-website-feed/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                root = ET.fromstring(response.read())
            videos = []
            for entry in root.findall("a:entry", NAMESPACES):
                video_id = entry.findtext("yt:videoId", namespaces=NAMESPACES)
                title = entry.findtext("a:title", namespaces=NAMESPACES)
                published = entry.findtext("a:published", namespaces=NAMESPACES)
                if video_id and re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) and title and published:
                    videos.append({"id": video_id, "title": title, "published": published})
            videos.sort(key=lambda video: video["published"], reverse=True)
            if len(videos) < 4:
                raise ValueError("YouTube returned fewer than four videos")
            return videos[:4]
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))

def update():
    videos = latest_videos()
    featured = videos[0]
    escape = lambda text: html.escape(text, quote=True)
    rows = []
    for number, video in enumerate(videos[1:], 1):
        rows.append(f'''      <article><a href="https://www.youtube.com/watch?v={video['id']}" data-video="{video['id']}">
        <span>{number:02}</span><div><p class="meta">YouTube video</p><h4>{escape(video['title'])}</h4></div><b aria-hidden="true">→</b>
      </a></article>''')
    content = f'''  <div class="feature-grid">
    <article class="feature-video">
      <a class="media-placeholder" href="https://www.youtube.com/watch?v={featured['id']}" data-video="{featured['id']}" data-title="{escape(featured['title'])}" aria-label="Play {escape(featured['title'])}">
        <img class="featured-thumbnail" src="https://i.ytimg.com/vi/{featured['id']}/hqdefault.jpg" alt="" width="480" height="360">
        <span class="play" aria-hidden="true">▶</span><span class="stamp">LATEST VIDEO</span>
      </a>
      <div class="feature-caption"><p class="meta">YouTube video</p><h3>{escape(featured['title'])}</h3></div>
    </article>
    <div class="teaching-list">
{chr(10).join(rows)}
      <a class="text-link" href="https://www.youtube.com/@KellyKMinistry">View all teachings →</a>
    </div>
  </div>
'''
    path = Path("index.html")
    original = path.read_text()
    section = original.index('<section class="section dark" id="watch">')
    start = original.index('  <div class="feature-grid">', section)
    end = original.index("</section>", start)
    updated = original[:start] + content + original[end:]
    if updated != original:
        path.write_text(updated)
    print(json.dumps(videos, indent=2))

if __name__ == "__main__":
    update()
