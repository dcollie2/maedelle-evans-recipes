#!/usr/bin/env python3
"""Builds the recipe site.

  python3 build.py            writes the site to docs/
  python3 build.py --preview  writes a one-page preview to preview/

Needs PyYAML and Pillow. Each recipe is one file in recipes/ and one photo in
photos/ with the same name. See README.md.
"""
import base64, html, io, json, re, shutil, sys, unicodedata
from pathlib import Path
import yaml
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
PREVIEW = "--preview" in sys.argv
OUT = ROOT / ("preview" if PREVIEW else "docs")
SITE = yaml.safe_load((ROOT / "site.yml").read_text("utf-8"))
BASE = (SITE.get("base_url") or "").rstrip("/")
FRACTIONS = {"1/2": "½", "1/3": "⅓", "2/3": "⅔", "1/4": "¼", "3/4": "¾", "1/8": "⅛"}
FONTS = "https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=Rokkitt:wght@600;700&display=swap"


def e(text):
    """Escape for HTML and show fractions as single characters."""
    text = re.sub(r"(?:(\d) )?\b(\d/\d)\b", lambda m: (m[1] or "") + FRACTIONS.get(m[2], m[2]) if m[2] in FRACTIONS else m[0], text)
    return html.escape(text)


def lines(block):
    return [l.strip() for l in (block or "").splitlines() if l.strip()]


def iso_time(text):
    h = re.search(r"(\d+)\s*h", text or "")
    m = re.search(r"(\d+)\s*m", text or "")
    return "PT" + (f"{h[1]}H" if h else "") + (f"{m[1]}M" if m else "") if h or m else None


def clean_photo(path):
    """Copy only the pixels, so location and camera details are left behind."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    out = Image.new("RGB", im.size)
    out.paste(im)
    return out


def stack(pics):
    """One tall picture from several pages, since Paprika's file takes one photo."""
    if len(pics) == 1:
        return pics[0]
    w = min(p.width for p in pics)
    pics = [p.resize((w, round(p.height * w / p.width)), Image.LANCZOS) for p in pics]
    out, y = Image.new("RGB", (w, sum(p.height for p in pics)), "white"), 0
    for p in pics:
        out.paste(p, (0, y))
        y += p.height
    return out


def jpeg(im, longest, quality=82):
    im = im.copy()
    im.thumbnail((longest, longest), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


MIX_TITLE = "Cake mix box sizes"
MIX_LABEL = "Added later. This isn't in her notebook."


def notes_text(r):
    """Her own note first, then the cake mix note, clearly labeled as added."""
    parts = lines(r.get("notes"))
    if r.get("cake_mix_note"):
        if parts:
            parts[0] = "Her note: " + parts[0]
        parts += [f"{MIX_TITLE} ({MIX_LABEL[0].lower()}{MIX_LABEL[1:].rstrip('.').replace('. T', '; t')})"]
        parts += [re.sub(r"^- ", "", l) for l in lines(SITE["cake_mix_note"])]
    return parts


def mix_html(r):
    if not r.get("cake_mix_note"):
        return ""
    out = ""
    for l in lines(SITE["cake_mix_note"]):
        if l.startswith("- "):
            name, _, rest = l[2:].partition(": ")
            out += f"<p><b>{e(name)}:</b> {e(rest)}</p>"
        else:
            out += f"<p>{e(l)}</p>"
    return f'<aside class="added"><h3>{MIX_TITLE}</h3><p class="lab">{html.escape(MIX_LABEL)}</p>{out}</aside>'


class Block(str):
    pass


class Inline(list):
    pass


yaml.SafeDumper.add_representer(Block, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", v, style="|"))
yaml.SafeDumper.add_representer(Inline, lambda d, v: d.represent_sequence("tag:yaml.org,2002:seq", v, flow_style=True))


def paprika(r, small=False):
    d = {"name": r["name"], "source": r["source"]}
    if BASE:
        d["source_url"] = f"{BASE}/{r['slug']}.html"
    if r.get("cook_time"):
        d["cook_time"] = r["cook_time"]
    d["categories"] = Inline(r["categories"])
    if r.get("servings"):
        d["servings"] = r["servings"]
    for k, v in (("ingredients", lines(r["ingredients"])), ("directions", lines(r["directions"])), ("notes", notes_text(r))):
        if v:
            d[k] = Block("\n".join(v) + "\n")
    d["photo"] = base64.b64encode(jpeg(stack(r["pics"]), (1400 if len(r["pics"]) == 1 else 1900) * (0.75 if small else 1), 74 if small else 82)).decode()
    return d


def dump(data):
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=10**9)


def json_ld(r):
    d = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": r["name"],
        "author": {"@type": "Person", "name": SITE["cook"]},
        "image": [f"{BASE or '.'}/photos/{p}.jpg" for p in r["photos"]],
        "recipeCategory": r["categories"][-1],
        "recipeIngredient": lines(r["ingredients"]),
        "recipeInstructions": [{"@type": "HowToStep", "text": s} for s in lines(r["directions"])],
    }
    if r.get("servings"):
        d["recipeYield"] = r["servings"]
    if notes_text(r):
        d["description"] = " ".join(notes_text(r))
    if iso_time(r.get("cook_time")):
        d["cookTime"] = iso_time(r["cook_time"])
    return json.dumps(d, ensure_ascii=False, indent=1).replace("<", "\\u003c")


def ingredients_html(r):
    out, items = [], []
    def flush():
        if items:
            out.append('<ul class="ing">' + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for l in lines(r["ingredients"]):
        if l.endswith(":"):
            flush()
            out.append(f"<h3>{e(l[:-1])}</h3>")
        else:
            items.append(l)
    flush()
    return "".join(out)


def recipe_body(r, up):
    slug = r["slug"]
    home = "#home" if PREVIEW else "./"
    save = (f'<a class="btn" href="{up}paprika/{slug}.yml" download>Save for Paprika</a>')
    facts = [f"Bakes for {e(r['cook_time'])}"] if r.get("cook_time") else []
    facts += [f"Makes {e(r['servings'])}"] if r.get("servings") else []
    time = f"<p>{', '.join(facts).replace(', Makes', ', makes')}</p>" if facts else ""
    hers = (f'<section class="hers"><h2>Her note</h2><p>{e(" ".join(lines(r["notes"])))}</p></section>' if r.get("notes") else "")
    pages = "".join(f'<a href="{up}photos/{p}.jpg"><img src="{up}photos/{p}.jpg" width="{w}" height="{h}" loading="lazy" '
                    f'alt="{html.escape(SITE["cook"])}\'s handwritten page for {html.escape(r["name"])}"></a>'
                    for p, (w, h) in zip(r["photos"], r["sizes"]))
    caption = "The page from her notebook." if len(r["photos"]) == 1 else "The pages from her notebook."
    if r["shared_with"]:
        caption += f" {'It also has' if len(r['photos']) == 1 else 'They also have'} her {' and '.join(e(n) for n in r['shared_with'])}."
    steps = "".join(f"<li>{e(s)}</li>" for s in lines(r["directions"]))
    return f"""<header class="top"><div class="wrap"><a class="back" href="{home}">All recipes</a>
<h1>{e(r['name'])}</h1><p>{e(r['source'])}</p>{time}
<div class="acts">{save}<button class="btn alt" type="button" onclick="print()">Print</button></div></div></header>
<main class="wrap"><div class="recipe"><section><h2>Ingredients</h2>{ingredients_html(r)}{mix_html(r)}</section>
<section><h2>Directions</h2><ol class="steps">{steps}</ol>{hers}</section></div></main>
<div class="page cloth">{pages}</div>
<p class="cap">{caption} Tap a photo to see it larger.</p>"""


def gid(cat):
    return "kind-" + re.sub(r"[^a-z]+", "-", cat.lower())


def family_html(up):
    items = ""
    for p in SITE.get("family_photos") or []:
        w, h = Image.open(ROOT / "photos/family" / p["file"]).size
        cap = f"<figcaption>{e(p['caption'])}</figcaption>" if p.get("caption") else ""
        src = f"{up}photos/{p['file']}"
        items += (f'<figure style="--r:{w / h:.3f}"><a href="{src}"><img src="{src}" width="{w}" height="{h}" '
                  f'alt="{html.escape(p["alt"])}"></a>{cap}</figure>')
    return f'<section class="family"><div class="row">{items}</div></section>' if items else ""


def home_body(recipes, up=""):
    cats = {}
    for r in recipes:
        cats.setdefault(r["categories"][-1], []).append(r)
    groups = ""
    colors = SITE.get("groups") or {}
    order = [c for c in colors if c in cats] + sorted(c for c in cats if c not in colors)
    jump = "".join(f'<a class="{colors.get(c, "pink")}" href="#{gid(c)}">{e(c)}</a>' for c in order)
    for cat in order:
        items = ""
        for r in cats[cat]:
            href = f"#{r['slug']}" if PREVIEW else f"{r['slug']}.html"
            strip = f'<img src="{up}photos/{r["slug"]}-title.jpg" width="750" height="150" alt="">' if r.get("title_crop") else ""
            time = f"<span>Bakes for {e(r['cook_time'])}</span>" if r.get("cook_time") else "<span>No baking</span>" if r.get("no_bake") else ""
            items += f'<li><a href="{href}">{strip}<strong>{e(r["name"])}</strong>{time}</a></li>'
        groups += f'<div class="tabs" id="{gid(cat)}"><h2 class="{colors.get(cat, "pink")}">{e(cat)}</h2></div><ul class="list">{items}</ul>'
    pic = next((r for r in recipes if r.get("cover")), recipes[0])["photos"][0]
    return f"""<header class="hero"><div class="wrap"><div class="say"><h1>{e(SITE['title'])}</h1><p>{e(SITE['intro'])}</p></div>
<div class="cloth"><img src="{up}photos/{pic}.jpg" alt="A page from {html.escape(SITE["cook"])}'s recipe notebook"></div></div></header>
<main>{family_html(up)}<div class="wrap"><nav class="jump" aria-label="Kinds of recipe">{jump}</nav>{groups}</div>
<section class="save"><div class="wrap"><h2>Keep them in your recipe app</h2><div class="cols">
<div><h3>Paprika</h3><p>Save the file below. On a phone or tablet, open Settings in Paprika, choose Import Recipes, and pick the file. It holds all {len(recipes)} recipes, photos included.</p>
<div class="acts"><a class="btn" href="{up}paprika/all-recipes.yml" download>Save all for Paprika</a></div></div>
<div><h3>Other apps</h3><p>Open the recipe you want and share or paste its address into your app. Each page is written in the standard format that many recipe apps read.</p></div>
</div></div></section></main>"""


def page(title, body, up, extra=""):
    robots = "" if SITE.get("search_engines") else '<meta name="robots" content="noindex">'
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>{robots}
<link rel="stylesheet" href="{FONTS}"><link rel="stylesheet" href="{up}style.css">{extra}</head><body>
{body}
<footer><div class="wrap">{e(SITE['title'])}</div></footer></body></html>
"""


def main():
    recipes = []
    for path in sorted((ROOT / "recipes").glob("*.yml")):
        r = yaml.safe_load(path.read_text("utf-8"))
        for need in ("name", "ingredients", "directions", "categories"):
            if not r.get(need):
                sys.exit(f"{path.name}: '{need}' is missing")
        r.setdefault("source", f"{SITE['cook']}'s handwritten recipe")
        r["slug"] = path.stem
        r["photos"] = r.get("photos") or [path.stem]
        for p in r["photos"]:
            if not (ROOT / "photos" / f"{p}.jpg").exists():
                sys.exit(f"{path.name}: no photo at photos/{p}.jpg")
        r["pics"] = [clean_photo(ROOT / "photos" / f"{p}.jpg") for p in r["photos"]]
        r["pages"] = [jpeg(im, 1400) for im in r["pics"]]
        r["sizes"] = [Image.open(io.BytesIO(p)).size for p in r["pages"]]
        recipes.append(r)
    recipes.sort(key=lambda r: unicodedata.normalize("NFKD", r["name"]))
    for r in recipes:
        r["shared_with"] = [o["name"] for o in recipes if o is not r and o["photos"][0] == r["photos"][0]]

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "photos").mkdir(parents=True)
    for p in SITE.get("family_photos") or []:
        (OUT / "photos" / p["file"]).write_bytes(jpeg(clean_photo(ROOT / "photos/family" / p["file"]), 1600, 88))
    if not PREVIEW:
        (OUT / "paprika").mkdir()
    shutil.copyfile(ROOT / "assets/style.css", OUT / "style.css")
    for r in recipes:
        for p, data in zip(r["photos"], r["pages"]):
            (OUT / "photos" / f"{p}.jpg").write_bytes(data)
        if r.get("title_crop"):
            x, y, w, h = r["title_crop"]
            (OUT / "photos" / f"{r['slug']}-title.jpg").write_bytes(jpeg(r["pics"][0].crop((x, y, x + w, y + h)), 900))
        if not PREVIEW:
            (OUT / "paprika" / f"{r['slug']}.yml").write_text(dump(paprika(r)), "utf-8")
    if not PREVIEW:
        (OUT / "paprika/all-recipes.yml").write_text(dump([paprika(r, small=True) for r in recipes]), "utf-8")

    if PREVIEW:
        views = f'<div id="v-home">{home_body(recipes)}</div>' + "".join(
            f'<div id="v-{r["slug"]}" hidden>{recipe_body(r, "")}</div>' for r in recipes)
        views = re.sub(r'<a class="btn" href="paprika/[^"]*" download>', '<a class="btn" aria-disabled="true">', views)
        views = re.sub(r'<a href="photos/[^"]*">(<img[^>]*>)</a>', r"<a>\1</a>", views).replace(" Tap a photo to see it larger.", "")
        views = views.replace('<button class="btn alt" type="button" onclick="print()">Print</button>', '<a class="btn alt" aria-disabled="true">Print</a>')
        note = '<div class="draft">Draft. The save and print buttons start working once the site is online.</div>'
        search = '<meta name="claude:search" content="A draft of a family recipe site: an index of handwritten cake recipes and a page for each with ingredients, directions and a photo of the notebook page.">'
        script = """<script>{const show=()=>{const v=document.getElementById('v-'+location.hash.slice(1))||document.getElementById('v-home');
document.querySelectorAll('[id^=v-]').forEach(d=>d.hidden=d!==v);const t=v.id=='v-home'&&document.getElementById(location.hash.slice(1));t?t.scrollIntoView():scrollTo(0,0)};addEventListener('hashchange',show);show()}</script>"""
        doc = page(SITE["title"], note + views, "").replace("</title>", "</title>" + search, 1).replace("</body>", script + "</body>")
        (OUT / "index.html").write_text(doc, "utf-8")
    else:
        (OUT / "index.html").write_text(page(SITE["title"], home_body(recipes), ""), "utf-8")
        for r in recipes:
            ld = f'\n<script type="application/ld+json">\n{json_ld(r)}\n</script>'
            (OUT / f"{r['slug']}.html").write_text(page(r["name"], recipe_body(r, ""), "", ld), "utf-8")
    print(f"{len(recipes)} recipes written to {OUT}")


main()
