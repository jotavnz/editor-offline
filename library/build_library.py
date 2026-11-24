"""R7: builds %LOCALAPPDATA%/bmedit/library (outside git) and library/sounds.json + library/luts.json (in git).
Inputs are the zips downloaded to %TEMP%/bmedit-cuarentena/r7 (see sounds.json sources). Only audio / .cube / licence files are
extracted; names are flattened to [a-z0-9_.-]; nothing from the archives is executed. Categories come from file names and have
NOT been auditioned (reviewed=false). Run: python -I library/build_library.py"""
import hashlib, json, os, re, shutil, zipfile

TMP = os.path.join(os.environ["TEMP"], "bmedit-cuarentena", "r7")
LIB = os.path.join(os.environ["LOCALAPPDATA"], "bmedit", "library")
HERE = os.path.dirname(os.path.abspath(__file__))
OGA = "https://opengameart.org"
AGENCY = r"C:\Users\Job\Documents\Proyectos OnGoing\BarketingMedia\Agenc.IA - v1\.claude\skills\media-use\audio\assets\sfx"
BED = r"C:\Users\Job\Documents\Proyectos OnGoing\Oficina - IA - Cache Zimaxx\agenc-ia-main\marcas\cache\videos\261107-dime-quien-eres\work\assets\music\bed.wav"
AUDIO = (".ogg", ".wav", ".mp3")


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def slug(s):
    return re.sub(r"[^a-z0-9_.-]+", "_", s.lower()).strip("_")


def kenney_if(n):
    b = n.lower()
    if b.startswith(("confirmation", "bong", "glass")): return "ding"
    if b.startswith(("select", "pluck", "drop")): return "pop"
    if b.startswith(("click", "tick", "switch", "toggle")): return "click"
    if b.startswith("question"): return "notification"
    if b.startswith(("glitch", "scratch")): return "glitch"
    if b.startswith("error"): return "error"
    if b.startswith(("open", "close", "maximize", "minimize", "back", "scroll")): return "transition"


def kenney_sf(n):
    if n.lower().startswith(("impactmetal", "explosioncrunch", "lowfrequency")): return "impact"


def swish(n):
    return "swoosh"


def cc0sfx(n):
    b = n.lower()
    if b.startswith(("hit", "slam")): return "impact"
    if b.startswith("plop"): return "pop"
    if b.startswith(("bell", "gong")): return "ding"
    if b.startswith("switch"): return "click"


def owlish(n):
    low = n.lower()
    if low.startswith("impacts/"): return "impact"
    if low.startswith("ui/"): return "ui"
    if "mouse-clicks" in low or "finger-snap" in low: return "click"


SOURCES = [
    dict(key="kenney-interface-sounds", zip="kenney_interfaceSounds.zip", fn=kenney_if, author="Kenney (kenney.nl)",
         url=OGA + "/content/interface-sounds", dl=OGA + "/sites/default/files/kenney_interfaceSounds.zip", lic="CC0-1.0",
         note="Official Kenney account on OpenGameArt; kenney.nl itself returns 403 to scripted downloads. License.txt inside the zip: CC0."),
    dict(key="kenney-sci-fi-sounds", zip="sci-fi_sounds.zip", fn=kenney_sf, author="Kenney (kenney.nl)",
         url=OGA + "/content/sci-fi-sounds", dl=OGA + "/sites/default/files/sci-fi_sounds.zip", lic="CC0-1.0",
         note="Only impact-type files kept (explosions, metal impacts); lasers/engines not extracted."),
    dict(key="oga-swishes", zip="swishes.zip", fn=swish, author="OpenGameArt contributor (made for the FOSS RPG Summoning Wars)",
         url=OGA + "/content/swishes-sound-pack", dl=OGA + "/sites/default/files/swishes.zip", lic="CC0-1.0",
         note="13 swishes (4 light, 9 heavy); page lists single licence CC0. Uploader name not confirmed."),
    dict(key="oga-owlish-media", zip="Owlish%20Media%20Sound%20Effects.zip", fn=owlish, author="Owlish Media (owlstorm)",
         url=OGA + "/content/sound-effects-pack", dl=OGA + "/sites/default/files/Owlish%20Media%20Sound%20Effects.zip", lic="CC0-1.0",
         note="Only Impacts/, UI/ and click files kept. Page lists single licence CC0."),
    dict(key="oga-100-cc0-sfx", zip="100-CC0-SFX_0.zip", fn=cc0sfx, author="rubberduck",
         url=OGA + "/content/100-cc0-sfx", dl=OGA + "/sites/default/files/100-CC0-SFX_0.zip", lic="CC0-1.0",
         note="Page lists single licence CC0. Only hit/slam/plop/bell/gong/switch kept."),
]


def build_sounds():
    items, srcs = [], []
    for s in SOURCES:
        zp = os.path.join(TMP, "zips", s["zip"])
        out = os.path.join(LIB, "sounds", s["key"])
        os.makedirs(out, exist_ok=True)
        zf = zipfile.ZipFile(zp)
        n = 0
        for name in sorted(zf.namelist()):
            if "__MACOSX" in name or not name.lower().endswith(AUDIO):
                continue
            owl = s["key"] == "oga-owlish-media"
            cat = s["fn"](name if owl else os.path.basename(name))
            if not cat:
                continue
            fname = slug(name.replace("/", "_")) if owl else slug(os.path.basename(name))
            dest = os.path.join(out, fname)
            with zf.open(name) as r, open(dest, "wb") as w:
                shutil.copyfileobj(r, w)
            items.append(dict(id=f"{s['key']}/{os.path.splitext(fname)[0]}", file=f"sounds/{s['key']}/{fname}", category=cat,
                              source=s["key"], source_url=s["url"], author=s["author"], license=s["lic"],
                              license_status="verified", sha256=sha(dest), reviewed=False))
            n += 1
        for name in zf.namelist():
            if name.lower().endswith("license.txt"):
                with zf.open(name) as r, open(os.path.join(out, "License.txt"), "wb") as w:
                    shutil.copyfileobj(r, w)
        srcs.append(dict(key=s["key"], source_url=s["url"], download_url=s["dl"], zip_sha256=sha(zp), license=s["lic"],
                         author=s["author"], files_kept=n, note=s["note"]))
    # internal SFX (ADR-012): 19 Pixabay files, license declared, no per-file page yet
    man = json.load(open(os.path.join(AGENCY, "manifest.json"), encoding="utf8"))
    cmap = dict(chime="ding", ping="ding", sparkle="ding", pop="pop", click="click", error="error",
                notification="notification", riser="riser", typing="typing", whoosh="whoosh", impact="impact", glitch="glitch")
    out = os.path.join(LIB, "sounds", "internal-pixabay")
    os.makedirs(out, exist_ok=True)
    n = 0
    for k, v in man.items():
        base = k.split("-")[0]
        cat = "typing" if k == "key-press" else cmap.get(base, "ui")
        dest = os.path.join(out, v["file"])
        shutil.copyfile(os.path.join(AGENCY, v["file"]), dest)
        items.append(dict(id=f"internal-pixabay/{k}", file=f"sounds/internal-pixabay/{v['file']}", category=cat,
                          source="internal-pixabay",
                          source_url="https://pixabay.com/sound-effects/ (page of each file NOT identified)",
                          author="unknown (Pixabay)", license="Pixabay Content License (declared by CREDITS.md)",
                          license_status="declared", sha256=sha(dest), reviewed=False,
                          note="Internal use OK. Do not distribute standalone (Pixabay terms); verify page+author per file (ADR-012). Origin: video-production-skills (no licence file in that repo)."))
        n += 1
    srcs.append(dict(key="internal-pixabay", source_url="https://pixabay.com/service/license-summary/",
                     license="Pixabay Content License (declared)", files_kept=n,
                     note="19 SFX copied from the agency skill media-use; same bytes as the ones used in Cache (cmp 2026-11-23)."))
    out = os.path.join(LIB, "sounds", "internal-cc0")
    os.makedirs(out, exist_ok=True)
    dest = os.path.join(out, "bed.wav")
    shutil.copyfile(BED, dest)
    items.append(dict(id="internal-cc0/bed", file="sounds/internal-cc0/bed.wav", category="music_bed", source="internal-cc0",
                      source_url="(generated in-house with numpy, gen_bed.py)", author="Barketing Media / FCB office",
                      license="CC0-1.0", license_status="verified", sha256=sha(dest), reviewed=False,
                      note="96 BPM, ~91.5 s; LICENSE.txt in its origin folder says CC0 1.0."))
    srcs.append(dict(key="internal-cc0", license="CC0-1.0", files_kept=1, note="bed.wav generated by us; contains no client data."))
    return items, srcs


def build_luts():
    zp = os.path.join(TMP, "luts", "fl.zip")
    zf = zipfile.ZipFile(zp)
    out = os.path.join(LIB, "luts", "film-luts")
    os.makedirs(out, exist_ok=True)
    items = []
    for name in sorted(zf.namelist()):
        parts = name.split("/")
        if name.lower().endswith(".cube") and len(parts) >= 4 and parts[1] == "luts":
            sub = os.path.join(out, parts[2])
            os.makedirs(sub, exist_ok=True)
            dest = os.path.join(sub, slug(parts[-1]))
            with zf.open(name) as r, open(dest, "wb") as w:
                shutil.copyfileobj(r, w)
            items.append(dict(id=f"film-luts/{parts[2]}/{os.path.splitext(slug(parts[-1]))[0]}",
                              file=f"luts/film-luts/{parts[2]}/{slug(parts[-1])}", group=parts[2], source="film-luts",
                              sha256=sha(dest), license="MIT", license_status="declared-with-caveat", reviewed=False))
        elif name.endswith(("/LICENSE", "/README.md")):
            with zf.open(name) as r, open(os.path.join(out, parts[-1]), "wb") as w:
                shutil.copyfileobj(r, w)
    meta = dict(source="film-luts", source_url="https://github.com/YahiaAngelo/Film-Luts",
                commit="af957b631a304e6be94778b96cb3395de3438e9f", commit_date="2024-03-07", archive_sha256=sha(zp),
                license="MIT (Copyright 2024 Yahia)",
                caveat="README: the maintainer does not claim ownership of the LUTs, which come from the G'MIC film CLUT collection; originals may carry their authors' terms. Internal use only; keep LICENSE with the files.",
                files=len(items))
    return items, meta


if __name__ == "__main__":
    s_items, s_srcs = build_sounds()
    l_items, l_meta = build_luts()
    cats = {}
    for i in s_items:
        cats[i["category"]] = cats.get(i["category"], 0) + 1
    with open(os.path.join(HERE, "sounds.json"), "w", encoding="utf8") as f:
        json.dump(dict(version=1, generated="2026-11-24",
                       storage="%LOCALAPPDATA%/bmedit/library (outside git; files addressed by `file`)",
                       note="Categories derived from file names, not auditioned (reviewed=false). Freesound candidates are in freesound-candidates.md (account required).",
                       sources=s_srcs, counts_by_category=dict(sorted(cats.items())), items=s_items), f, indent=1, ensure_ascii=False)
    with open(os.path.join(HERE, "luts.json"), "w", encoding="utf8") as f:
        json.dump(dict(version=1, generated="2026-11-24", storage="%LOCALAPPDATA%/bmedit/library/luts", source=l_meta,
                       items=l_items), f, indent=1, ensure_ascii=False)
    print(dict(sorted(cats.items())), len(s_items), len(l_items))
