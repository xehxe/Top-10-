import io, json, os, re, time, hashlib, pathlib, requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter

KEY = os.environ["TMDB_API_KEY"].strip()
SITE = os.environ["SITE_URL"].rstrip("/")
OUT = pathlib.Path("public")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# Row names that start with these get that service's outline colour and badge.
SERVICES = {   # name: (outline colour, TMDB provider ids)
    "netflix":    ((229, 9, 20),    [8]),
    "apple tv":   ((225, 225, 230), [350]),
    "hulu":       ((28, 231, 131),  [15]),
    "prime":      ((0, 168, 225),   [9, 119]),
    "disney":     ((40, 120, 255),  [337]),
    "hbo":        ((153, 70, 255),  [1899, 384]),
    "paramount":  ((0, 100, 255),   [2303, 2616, 531]),
    "peacock":    ((250, 200, 20),  [386, 387]),
    "starz":      ((0, 200, 180),   [43]),
    "amc":        ((255, 130, 0),   [526]),
}
DEFAULT_COLOUR = (215, 215, 215)
LOGOS = {
    "netflix": "https://github.com/bramst0ne/prism-wallpapers/blob/main/collections/networks/213-netflix/logos/color/213_color_1.png?raw=true",
    "apple tv": "https://github.com/bramst0ne/prism-wallpapers/blob/main/collections/networks/2552-apple-tv/logos/color/2552_color_1.png?raw=true",
    "hulu": "https://github.com/bramst0ne/prism-wallpapers/blob/main/collections/networks/453-hulu/logos/color/453_color_1.png?raw=true",
    "prime": "https://imkaptain.github.io/nuvio-assets/assets/images/f9b1d40a.webp",
    "disney": "https://github.com/bramst0ne/prism-wallpapers/blob/main/collections/networks/2739-disney/logos/color/2739_color_4.png?raw=true",
    "hbo": "https://imkaptain.github.io/nuvio-assets/assets/images/6e4c10d3.webp",
    "paramount": "https://github.com/bramst0ne/prism-wallpapers/blob/main/collections/networks/4330-paramount/logos/color/4330_color_2.png?raw=true",
    "peacock": "https://github.com/bramst0ne/prism-wallpapers/blob/main/collections/networks/3353-peacock/logos/color/3353_color_1.png?raw=true",
    "starz": "https://imkaptain.github.io/nuvio-assets/assets/images/262762fd.webp",
    "amc": "https://raw.githubusercontent.com/ImKaptain/nuvio-assets/main/collections/providers/526-amc/logos/color/4661_amc_1.png"
}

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

def service(name):
    for key, value in SERVICES.items():
        if name.lower().startswith(key):
            return value
    return DEFAULT_COLOUR, []

def badge_for(name):
    """Transparent logo: your own logos/<service>.png first, else the collection's."""
    key = next((k for k in SERVICES if name.lower().startswith(k)), None)
    if not key:
        return None
    try:
        own = pathlib.Path("logos") / (key.replace(" ", "") + ".png")
        if own.exists():
            img = Image.open(own)
        else:
            r = requests.get(LOGOS[key], timeout=30)
            r.raise_for_status()
            img = Image.open(io.BytesIO(r.content))
        img = img.convert("RGBA")
        return img.crop(img.getchannel("A").getbbox())   # trim empty edges
    except (OSError, requests.RequestException) as e:
        print(f"::warning::No logo for '{name}': {e}")
        return None

def number(n, height, colour):
    """Black numeral with an outline in the service colour and a soft shadow."""
    font = ImageFont.truetype(FONT, int(height * 1.35))
    stroke = max(6, height // 18)
    pad = stroke * 2
    box = font.getbbox(str(n), stroke_width=stroke)
    size = (box[2] - box[0] + pad * 2, box[3] - box[1] + pad * 2)
    at = (pad - box[0], pad - box[1])
    shadow = Image.new("RGBA", size)
    ImageDraw.Draw(shadow).text(at, str(n), font=font, fill=(0, 0, 0, 230),
                                stroke_width=stroke * 2, stroke_fill=(0, 0, 0, 230))
    layer = shadow.filter(ImageFilter.GaussianBlur(stroke))
    ImageDraw.Draw(layer).text(at, str(n), font=font, fill=(8, 8, 8, 255),
                               stroke_width=stroke, stroke_fill=colour + (255,))
    layer = layer.crop(layer.getbbox())
    return layer.resize((round(layer.width * height / layer.height), height))

def decorate(card, rank, colour, badge, size, margin):
    """Badge in the top left corner, rank in the top right corner."""
    if badge:
        k = min(size * 2.3 / badge.width, size / badge.height)
        icon = badge.resize((max(1, round(badge.width * k)), max(1, round(badge.height * k))), Image.LANCZOS)
        pad = 24
        shadow = Image.new("RGBA", (icon.width + pad * 2, icon.height + pad * 2))
        shadow.paste((0, 0, 0, 255), (pad, pad), icon.getchannel("A"))
        shadow = shadow.filter(ImageFilter.GaussianBlur(8))
        card.paste(shadow, (margin - pad, margin - pad), shadow)
        card.paste(icon, (margin, margin), icon)
    num = number(rank, int(size * 1.7), colour)
    card.paste(num, (card.width - num.width - margin // 2, margin // 2), num)
    return card

def portrait(poster, rank, colour, badge):
    return decorate(cover(poster, 600, 900), rank, colour, badge, 110, 28)

def landscape(poster, backdrop, logo, rank, colour, badge):
    card = cover(backdrop or poster, 1280, 720)
    if logo:                               # title art, bottom left
        shade = Image.linear_gradient("L").resize((1280, 360)).point(lambda v: v * 3 // 4)
        card.paste((0, 0, 0), (0, 360, 1280, 720), shade)
        s = min(520 / logo.width, 200 / logo.height)
        logo = logo.resize((max(1, round(logo.width * s)), max(1, round(logo.height * s))))
        card.paste(logo, (44, 720 - logo.height - 40), logo)
    return decorate(card, rank, colour, badge, 130, 36)

def title_logo(kind, tmdb_id):
    try:
        logos = api(f"/{kind}/{tmdb_id}/images", include_image_language="en,null").get("logos", [])
        path = next(l["file_path"] for l in logos if l["file_path"].endswith(".png"))
        r = requests.get("https://image.tmdb.org/t/p/w500" + path, timeout=30)
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGBA")
    except (StopIteration, SystemExit, OSError, requests.RequestException):
        return None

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
        colour, _ = service(name)
        badge = badge_for(name)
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
            portrait(poster, rank, colour, badge).save(OUT / "img" / f"{base}-p.jpg", quality=90)
            logo = title_logo(kind, item["id"]) if backdrop else None
            landscape(poster, backdrop, logo, rank, colour, badge).save(OUT / "img" / f"{base}-l.jpg", quality=90)
            stamps = [hashlib.md5((OUT / "img" / f"{base}-{x}.jpg").read_bytes()).hexdigest()[:8] for x in "pl"]
            meta = {
                "id": imdb or f"tmdb:{item['id']}",
                "type": stype,
                "name": item.get("name") or item.get("title"),
                "description": item.get("overview", ""),
                "poster": f"{SITE}/img/{base}-p.jpg?v={stamps[0]}",
                "landscapePoster": f"{SITE}/img/{base}-l.jpg?v={stamps[1]}",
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
