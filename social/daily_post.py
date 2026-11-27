#!/usr/bin/env python3
"""Daily Instagram post pipeline for Laureate Construction LLC.

  python social/daily_post.py generate   # caption + image -> social/out/, status "pending"
  python social/daily_post.py publish    # publish pending post via Instagram Graph API

Env vars:
  ANTHROPIC_API_KEY   required for generate
  IG_USER_ID, IG_ACCESS_TOKEN   required for publish (otherwise dry run)
  PUBLIC_BASE_URL     public URL prefix where repo files are served,
                      e.g. https://raw.githubusercontent.com/<owner>/<repo>/<branch>
  REQUIRE_APPROVAL=1  generate only; publish skips unless the entry is approved
  DRY_RUN=1           never call Instagram
"""
import base64, datetime, json, os, sys, textwrap, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).parent
BRAND = json.loads((ROOT / "brand.json").read_text())
HISTORY = ROOT / "history.json"
PHOTOS = ROOT / "photos"
OUT = ROOT / "out"
MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
SIZE = (1080, 1350)  # Instagram 4:5 portrait
GRAPH = "https://graph.facebook.com/v21.0"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def save_history(h):
    HISTORY.write_text(json.dumps(h, indent=2, ensure_ascii=False) + "\n")


def http(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def next_photo(history):
    used = {e.get("photo") for e in history}
    for p in sorted(PHOTOS.glob("*")):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and p.name not in used:
            return p
    return None


def ask_claude(pillar, recent, photo):
    content = []
    if photo:
        img = Image.open(photo).convert("RGB")
        img.thumbnail((1024, 1024))
        tmp = OUT / "_preview.jpg"
        img.save(tmp, quality=80)
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                        "data": base64.b64encode(tmp.read_bytes()).decode()}})
        tmp.unlink()
    prompt = f"""You write Instagram posts for {BRAND['name']}, a {BRAND['location']} remodeling contractor
({', '.join(BRAND['services'])}). Voice: {BRAND['voice']}

Today's content pillar: {pillar}
{'A real project photo is attached: describe only what is visibly in it.' if photo else 'No photo: this post is a graphic text card.'}
Recent captions (do not repeat topics or phrasing):
{chr(10).join('- ' + r for r in recent) or '- none yet'}

Return ONLY JSON with keys:
  headline: max 7 words, shown on the graphic
  points: list of 3 short lines (max 9 words each) for the graphic card
  caption: 60-120 words, hook in first line, ends with this call to action: "{BRAND['cta']}"
  hashtags: 6-10 relevant hashtags (strings starting with #)
  alt_text: one sentence describing the image"""
    content.append({"type": "text", "text": prompt})
    body = json.dumps({"model": MODEL, "max_tokens": 1200,
                       "messages": [{"role": "user", "content": content}]}).encode()
    res = http("https://api.anthropic.com/v1/messages", body, {
        "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        "anthropic-version": "2023-06-01", "content-type": "application/json"})
    text = res["content"][0]["text"].strip()
    text = text[text.find("{"): text.rfind("}") + 1]
    return json.loads(text)


def render_photo(src, dest, headline):
    img = ImageOps.fit(ImageOps.exif_transpose(Image.open(src)).convert("RGB"), SIZE, Image.LANCZOS)
    img.save(dest, "JPEG", quality=92)


def render_card(dest, headline, points):
    c = BRAND["colors"]
    img = Image.new("RGB", SIZE, c["soft"])
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, SIZE[0], 24], fill=c["accent"])
    logo = ROOT.parent / "assets" / "logo.webp"
    y = 90
    if logo.exists():
        lg = Image.open(logo).convert("RGBA")
        lg.thumbnail((360, 160))
        img.paste(lg, (80, y), lg)
    y = 330
    big, small = ImageFont.truetype(FONT_B, 76), ImageFont.truetype(FONT_R, 44)
    for line in textwrap.wrap(headline, 18):
        d.text((80, y), line, font=big, fill=c["ink"])
        y += 98
    d.rectangle([80, y + 10, 260, y + 16], fill=c["accent"])
    y += 70
    for p in points:
        lines = textwrap.wrap(p, 30)
        d.ellipse([80, y + 16, 98, y + 34], fill=c["accent"])
        for ln in lines:
            d.text((120, y), ln, font=small, fill=c["ink"])
            y += 60
        y += 28
    d.text((80, SIZE[1] - 110), f"{BRAND['name']}  |  {BRAND['location']}", font=ImageFont.truetype(FONT_R, 30), fill=c["accent"])
    img.save(dest, "JPEG", quality=92)


def generate():
    OUT.mkdir(exist_ok=True)
    history = load_history()
    today = datetime.date.today().isoformat()
    if any(e["date"] == today for e in history):
        print("Already generated today."); return
    pillar = BRAND["pillars"][len(history) % len(BRAND["pillars"])]
    photo = next_photo(history)
    post = ask_claude(pillar, [e["caption"][:80] for e in history[-8:]], photo)
    dest = OUT / f"{today}.jpg"
    if photo:
        render_photo(photo, dest, post["headline"])
    else:
        render_card(dest, post["headline"], post["points"])
    tags = list(dict.fromkeys(BRAND["base_hashtags"][:4] + post["hashtags"]))[:15]
    caption = post["caption"].strip() + "\n\n" + " ".join(tags)
    history.append({"date": today, "pillar": pillar, "photo": photo.name if photo else None,
                    "image": f"social/out/{today}.jpg", "caption": caption,
                    "alt_text": post["alt_text"], "status": "pending",
                    "approved": os.environ.get("REQUIRE_APPROVAL") != "1"})
    save_history(history)
    print(f"Generated {dest}\n\n{caption}")


def publish():
    history = load_history()
    entry = next((e for e in reversed(history) if e["status"] == "pending"), None)
    if not entry:
        print("Nothing pending."); return
    if not entry.get("approved"):
        print("Pending post awaits approval (set \"approved\": true in social/history.json)."); return
    uid, token = os.environ.get("IG_USER_ID"), os.environ.get("IG_ACCESS_TOKEN")
    base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    if os.environ.get("DRY_RUN") == "1" or not (uid and token and base):
        print("DRY RUN - would publish:\n", entry["image"], "\n", entry["caption"])
        entry["status"] = "dry_run"; save_history(history); return
    form = lambda **kw: urllib.parse.urlencode({**kw, "access_token": token}).encode()
    c = http(f"{GRAPH}/{uid}/media", form(image_url=f"{base}/{entry['image']}", caption=entry["caption"],
                                          alt_text=entry["alt_text"]))
    p = http(f"{GRAPH}/{uid}/media_publish", form(creation_id=c["id"]))
    entry["status"], entry["instagram_media_id"] = "published", p["id"]
    save_history(history)
    print("Published", p["id"])


if __name__ == "__main__":
    {"generate": generate, "publish": publish}[sys.argv[1] if len(sys.argv) > 1 else ""]()
