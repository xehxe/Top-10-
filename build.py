import io, json, os, re, time, datetime, pathlib, requests
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

KEY = os.environ["TMDB_API_KEY"].strip()
SITE = os.environ["SITE_URL"].rstrip("/")
OUT = pathlib.Path("public")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
STAMP = datetime.date.today().isoformat()

def api(path, **params):
    headers = {}
    if len(KEY) > 40:                      # long "Read Access Token"
        headers["Authorization"] = "Bearer " + KEY
    else:                                  # short "API Key"
        params["api_key"] = KEY
    for attempt in range(3):
        try:
            r = requests.get("https://api.themoviedb.org/3" + path, params=params, headers=headers, timeout=30)
        except requests.RequestException:
            r = None                       # don't print the URL: it can hold the key
        if r is not None and r.ok:
            return r.json()
        time.sleep(2 * (attempt + 1))
    raise SystemExit(f"TMDB request failed for {path} (status {getattr(r, 'status_code', 'none')})")

def image(path, size):
    if not path:
        return None
    r = requests.get(f"https://image.tmdb.org/t/p/{size}{path}", timeout=30)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGB")

def cover(img, w, h):
    s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s) + 1, round(img.height * s) + 1))
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))

def number(n, height):
    """Netflix-style numeral: black fill, light grey outline."""
    font = ImageFont.truetype(FONT, int(height * 1.35))
    stroke = max(4, height // 40)
    box = font.getbbox(str(n), stroke_width=stroke)
    layer = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(layer).text((-box[0], -box[1]), str(n), font=font, fill=(10, 10, 10, 255),
                               stroke_width=stroke, stroke_fill=(215, 215, 215, 255))
    return layer.resize((round(layer.width * height / layer.height), height))

def portrait(poster, rank):
    card = cover(poster, 600, 900)
    num = number(rank, 360)
    if num.width > 540:                    # keep "10" inside the card
        num = num.resize((540, num.height))
    card.paste(num, (12, 900 - num.height - 12), num)
    return card

def landscape(poster, backdrop, rank):
    if backdrop:
        card = ImageEnhance.Brightness(cover(backdrop, 1280, 720)).enhance(0.35)
    else:
        card = Image.new("RGB", (1280, 720), (12, 12, 12))
    art = cover(poster, 440, 660)
    card.paste(art, (790, 30))
    num = number(rank, 620)
    if num.width > 700:                    # "10" is wide
        num = num.resize((700, num.height))
    card.paste(num, (max(20, 820 - num.width), 80), num)
    return card

def main():
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    catalogs = []
    for line in open("lists.txt", encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, link = [p.strip() for p in line.split("|", 1)]
        list_id = re.search(r"(?:list/)?(\d+)", link).group(1)
        try:
            items = api(f"/list/{list_id}").get("items", [])
        except SystemExit as e:
            print(f"::warning::Skipped '{name}': {e}")
            continue
        metas = {"movie": [], "series": []}
        rank = 0
        for item in items:
            if rank == 10:
                break
            kind = item.get("media_type") or ("tv" if "name" in item else "movie")
            if not item.get("poster_path"):
                continue
            rank += 1
            stype = "series" if kind == "tv" else "movie"
            imdb = api(f"/{kind}/{item['id']}/external_ids").get("imdb_id")
            poster = image(item["poster_path"], "w780")
            backdrop = image(item.get("backdrop_path"), "w1280")
            base = f"{list_id}-{rank}"
            portrait(poster, rank).save(OUT / "img" / f"{base}-p.jpg", quality=88)
            landscape(poster, backdrop, rank).save(OUT / "img" / f"{base}-l.jpg", quality=88)
            meta = {
                "id": imdb or f"tmdb:{item['id']}",
                "type": stype,
                "name": item.get("name") or item.get("title"),
                "description": item.get("overview", ""),
                "poster": f"{SITE}/img/{base}-p.jpg?v={STAMP}",
                "landscapePoster": f"{SITE}/img/{base}-l.jpg?v={STAMP}",
            }
            if item.get("backdrop_path"):
                meta["background"] = "https://image.tmdb.org/t/p/w1280" + item["backdrop_path"]
            metas[stype].append(meta)
        if not rank:
            print(f"::warning::Skipped '{name}': no titles. Is the list public?")
            continue
        for stype, found in metas.items():
            if not found:
                continue
            cid = f"list{list_id}"
            label = name if not (metas["movie"] and metas["series"]) else f"{name} ({stype})"
            catalogs.append({"type": stype, "id": cid, "name": label})
            folder = OUT / "catalog" / stype
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{cid}.json").write_text(json.dumps({"metas": found}), encoding="utf-8")
    if not catalogs:
        raise SystemExit("lists.txt has no lists")
    manifest = {"id": "community.my.top10", "version": "1.0.0", "name": "My Top 10",
                "description": "Numbered Top 10 rows from my TMDB lists",
                "resources": ["catalog"], "types": ["movie", "series"], "catalogs": catalogs}
    (OUT / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    print("Built", len(catalogs), "row(s). Add-on link:", SITE + "/manifest.json")

if __name__ == "__main__":
    main()
