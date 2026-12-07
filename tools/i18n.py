#!/usr/bin/env python3
"""Versiones traducidas de la web.

Lee las páginas en inglés que genera build.py, extrae sus textos y escribe una
copia por idioma en /<idioma>/ con los textos de tools/i18n/<idioma>.txt.

  python3 tools/i18n.py --extract   escribe tools/i18n/en.txt (id, texto)
  python3 tools/i18n.py             añade el selector de idioma y genera /es, /pt, /nl, /el y /bg

Formato de los ficheros: una línea por texto, "id<TAB>texto", en HTML (las
etiquetas en línea como <a> o <strong> se mantienen). Las líneas que empiezan
por # son comentarios. Un texto sin traducción se queda en inglés.
Lo marcado con translate="no" (títulos y resúmenes de los episodios, que se
escuchan en inglés) no se traduce.
"""
import hashlib
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "tools", "i18n")

LANGS = [("en", "English"), ("es", "Español"), ("pt", "Português"), ("nl", "Nederlands"),
         ("el", "Ελληνικά"), ("bg", "Български")]
LOCALE = {"en": "en_GB", "es": "es_ES", "pt": "pt_PT", "nl": "nl_NL", "el": "el_GR", "bg": "bg_BG"}
NUM = {"en": "en-GB", "es": "es-ES", "pt": "pt-PT", "nl": "nl-NL", "el": "el-GR", "bg": "bg-BG"}
PAGES = ["index.html", "about.html", "human-library.html", "podcast.html",
         "bulgaria.html", "spain.html", "netherlands.html", "greece.html", "portugal.html"]
SLUGS = {"", "about", "human-library", "podcast", "bulgaria", "spain", "netherlands", "greece", "portugal"}

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
INLINE = {"a", "b", "strong", "em", "i", "span", "small", "br", "time", "abbr", "code", "mark", "sup", "sub", "u", "s"}
SKIP = {"script", "style", "svg", "noscript"}
ATTRS = ("alt", "title", "aria-label", "placeholder", "data-title", "data-text")
META = {"description", "og:title", "og:description", "og:image:alt", "twitter:title",
        "twitter:description", "twitter:image:alt"}

# Textos que solo aparecen dentro de los scripts
JS = ["Your email app should open with the message ready. If it does not, write to info@xeracion.org.",
      "Message from the Eurolibrary website", "Copied", "Play here", "Close player", "Pause", "Play",
      "Seek", "Playback speed", "The audio could not be loaded. Open the episode on Spotify instead.",
      "Showing ", " of ", " episodes", "Spotify player", "Copy review", "Step ", "Just right.", "Start",
      "One minute left.", "Time is up. Thank the book and return it to the shelf.",
      "A little short. Aim for at least 50 words.", "A bit long. Trim it to 150 words or fewer.",
      "Play the film "]

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_L = {
    "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro",
    "nl": "januari februari maart april mei juni juli augustus september oktober november december",
    "el": "Ιανουαρίου Φεβρουαρίου Μαρτίου Απριλίου Μαΐου Ιουνίου Ιουλίου Αυγούστου Σεπτεμβρίου Οκτωβρίου Νοεμβρίου Δεκεμβρίου",
    "bg": "януари февруари март април май юни юли август септември октомври ноември декември",
}
EP = {"en": "Ep.", "es": "Ep.", "pt": "Ep.", "nl": "Afl.", "el": "Επ.", "bg": "Еп."}


def sid(text):
    return hashlib.sha1(text.encode("utf8")).hexdigest()[:10]


def norm(text):
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- árbol mínimo

class Node:
    def __init__(self, tag, attrs, raw):
        self.tag, self.attrs, self.raw, self.kids, self.closed, self.dirty = tag, attrs, raw, [], False, False

    def get(self, k):
        for a, v in self.attrs:
            if a == k:
                return v
        return None

    def set(self, k, v):
        self.attrs = [(a, v if a == k else w) for a, w in self.attrs]
        self.dirty = True

    def start(self):
        if not self.dirty:
            return self.raw
        out = "<" + self.tag
        for a, v in self.attrs:
            out += f" {a}" if v is None else f' {a}="{v}"'
        return out + ">"

    def inner(self):
        return "".join(k.html() for k in self.kids)

    def html(self):
        if self.tag in VOID:
            return self.start()
        return self.start() + self.inner() + (f"</{self.tag}>" if self.closed else "")


class Raw:
    def __init__(self, text):
        self.text = text

    def html(self):
        return self.text


class Text(Raw):
    pass


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.root = Node("#root", [], "")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        # los valores quedan tal cual vienen del HTML (con entidades) para no tocarlos
        raw = self.get_starttag_text()
        vals = dict(re.findall(r'([\w:-]+)="([^"]*)"', raw))
        attrs = [(a, vals.get(a, v)) for a, v in attrs]
        n = Node(tag, attrs, raw)
        self.stack[-1].kids.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(Raw(self.get_starttag_text()))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack[i].closed = True
                del self.stack[i:]
                return

    def handle_data(self, d):
        self.stack[-1].kids.append(Text(d))

    def handle_entityref(self, name):
        self.stack[-1].kids.append(Text(f"&{name};"))

    def handle_charref(self, name):
        self.stack[-1].kids.append(Text(f"&#{name};"))

    def handle_comment(self, d):
        self.stack[-1].kids.append(Raw(f"<!--{d}-->"))

    def handle_decl(self, d):
        self.stack[-1].kids.append(Raw(f"<!{d}>"))


def parse(doc):
    t = Tree()
    t.feed(doc)
    t.close()
    # une los trozos de texto contiguos (las entidades llegan separadas)
    def merge(n):
        out = []
        for k in n.kids:
            if isinstance(k, Text) and out and isinstance(out[-1], Text):
                out[-1] = Text(out[-1].text + k.text)
            else:
                out.append(k)
            if isinstance(k, Node):
                merge(k)
        n.kids = out
    merge(t.root)
    return t.root


def has_words(s):
    return re.search(r"[A-Za-zÀ-ÿ]{2,}", re.sub(r"&[#\w]+;", " ", s)) is not None


def inline_only(n):
    for k in n.kids:
        if isinstance(k, Node):
            if k.tag not in INLINE or k.get("translate") == "no" or not inline_only(k):
                return False
        elif isinstance(k, Raw) and not isinstance(k, Text):
            return False
    return True


def walk(n, fn):
    """Llama a fn(texto) en cada texto traducible y lo sustituye por lo que devuelva."""
    if n.tag in SKIP or n.get("translate") == "no":
        return
    for a in ATTRS:
        v = n.get(a)
        if v and has_words(v):
            n.set(a, fn(v))
    if n.tag == "meta" and (n.get("name") in META or n.get("property") in META):
        n.set("content", fn(n.get("content")))
    direct = any(isinstance(k, Text) and k.text.strip() for k in n.kids)
    child = any(isinstance(k, Node) for k in n.kids)
    if direct and child and n.tag != "#root" and inline_only(n):
        whole = n.inner()
        if has_words(whole):
            lead = whole[:len(whole) - len(whole.lstrip())]
            tail = whole[len(whole.rstrip()):]
            n.kids = [Text(lead + fn(norm(whole)) + tail)]
            return
    for k in n.kids:
        if isinstance(k, Text):
            if k.text.strip() and has_words(k.text):
                t = k.text
                lead = t[:len(t) - len(t.lstrip())]
                tail = t[len(t.rstrip()):]
                k.text = lead + fn(norm(t)) + tail
        elif isinstance(k, Node):
            walk(k, fn)


# ---------------------------------------------------------------- extracción

def extract():
    seen, lines = set(), []
    for f in PAGES:
        root = parse(open(os.path.join(ROOT, f), encoding="utf8").read())
        page = []

        def grab(t):
            if t not in seen:
                seen.add(t)
                page.append(f"{sid(t)}\t{t}")
            return t
        walk(root, grab)
        lines.append(f"# {f}")
        lines += page
    lines.append("# scripts")
    for t in JS:
        if t not in seen:
            seen.add(t)
            lines.append(f"{sid(t)}\t{t}")
    os.makedirs(DIR, exist_ok=True)
    with open(os.path.join(DIR, "en.txt"), "w", encoding="utf8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"escrito tools/i18n/en.txt: {len(seen)} textos")


def load(lang):
    return load_from(os.path.join(DIR, f"{lang}.txt"))


def load_from(path):
    out = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf8"):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            if "\t" not in line:
                # un id solo significa traducción vacía (los editores quitan el tabulador final)
                if re.fullmatch(r"[0-9a-f]{10}", line.strip()):
                    out[line.strip()] = ""
                continue
            k, v = line.split("\t", 1)
            out[k] = v
    return out


# ---------------------------------------------------------------- selector y enlaces

GLOBE = ('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7" '
         'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/>'
         '<path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z"/></svg>')

LABEL = {"en": "Language", "es": "Idioma", "pt": "Idioma", "nl": "Taal", "el": "Γλώσσα", "bg": "Език"}


def page_path(f):
    slug = "" if f == "index.html" else f[:-5]
    return slug


def url_for(lang, slug):
    if lang == "en":
        return "/" + slug
    return f"/{lang}" + (f"/{slug}" if slug else "")


def selector(lang, slug):
    cur = ' aria-current="true"'
    items = "".join(
        f'<a href="{url_for(code, slug)}" hreflang="{code}" lang="{code}"'
        f'{cur if code == lang else ""}><span>{name}</span><small>{code.upper()}</small></a>'
        for code, name in LANGS)
    return (f'<li class="lang" translate="no"><button class="lang-btn" type="button" aria-expanded="false" aria-controls="lang-menu" '
            f'aria-label="{LABEL[lang]}: {dict(LANGS)[lang]}">{GLOBE}<span>{lang.upper()}</span></button>'
            f'<div class="lang-menu" id="lang-menu" role="group" aria-label="{LABEL[lang]}">{items}</div></li>')


def head_links(doc, lang, slug):
    m = re.search(r'<link rel="canonical" href="(https?://[^/"]+)', doc)
    site = m.group(1) if m else ""
    alts = "".join(f'<link rel="alternate" hreflang="{code}" href="{site}{url_for(code, slug)}">\n'
                   for code, _ in LANGS)
    alts += f'<link rel="alternate" hreflang="x-default" href="{site}{url_for("en", slug)}">\n'
    doc = re.sub(r'<link rel="alternate" hreflang="[^"]*" href="[^"]*">\n', "", doc)
    doc = doc.replace('<link rel="icon"', alts + '<link rel="icon"', 1)
    if lang != "en":
        canon = f"{site}{url_for(lang, slug)}"
        doc = re.sub(r'(<link rel="canonical" href=")[^"]*"', rf'\g<1>{canon}"', doc)
        doc = re.sub(r'(<meta property="og:url" content=")[^"]*"', rf'\g<1>{canon}"', doc)
        doc = doc.replace('<meta property="og:locale" content="en_GB">',
                          f'<meta property="og:locale" content="{LOCALE[lang]}">')
    return doc


def relink(doc, lang):
    """Rutas de las páginas traducidas: recursos absolutos y enlaces internos dentro del idioma."""
    doc = re.sub(r'(href|src)="(?!https?:|/|#|mailto:|tel:|data:|javascript:)([^"]+)"', r'\1="/\2"', doc)

    def page(m):
        attr, slug, frag = m.group(1), m.group(2), m.group(3) or ""
        if slug not in SLUGS:
            return m.group(0)
        return f'{attr}="{url_for(lang, slug)}{frag}"'
    # los enlaces del selector llevan hreflang y no se tocan
    parts = re.split(r'(<div class="lang-menu".*?</div>)', doc, flags=re.S)
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(r'(href)="/([a-z-]*)(#[^"]*)?"', page, parts[i])
    return "".join(parts)


def js_strings(doc, tr):
    def fix(m):
        s = m.group(0)
        for en in sorted(JS, key=len, reverse=True):
            t = tr.get(sid(en))
            if t is None:
                continue
            # los editores suelen quitar los espacios de los bordes: se copian del inglés
            t = en[:len(en) - len(en.lstrip())] + t.strip() + en[len(en.rstrip()):]
            js = t.replace("\\", "\\\\").replace("'", "\\'")
            s = s.replace(f"'{en}'", f"'{js}'").replace(f'aria-label="{en}"', f'aria-label="{t}"')
            s = s.replace(f">{en}<", f">{js}<")
        return s
    return re.sub(r"<script>.*?</script>", fix, doc, flags=re.S)


def dates(doc, lang):
    if lang == "en":
        return doc
    names = MONTHS_L[lang].split()

    def ep(m):
        no = f'<span class="ep-no">{EP[lang]} {m.group(1)}</span>' if m.group(1) else ""
        return f'<p class="ep-meta" translate="no">{no}{m.group(2)} {names[MONTHS.index(m.group(3))]} {m.group(4)}'
    return re.sub(r'<p class="ep-meta" translate="no">(?:<span class="ep-no">Ep\. (\d+)</span>)?(\d{1,2}) (\w+) (\d{4})',
                  ep, doc)


def translate(doc, lang, tr):
    root = parse(doc)
    missing = set()

    def fn(t):
        v = tr.get(sid(t))
        if v is None:
            missing.add(t)
            return t
        return v
    walk(root, fn)
    out = root.inner()
    out = out.replace('<html lang="en">', f'<html lang="{lang}">', 1)
    if lang in ("el", "bg"):
        # DM Serif Display no tiene griego ni cirílico: Noto Serif Display pone esas letras
        out = out.replace('<!--I18N-FONT-->', "", 1)
        out = re.sub(r'(<link href="https://fonts\.googleapis\.com/css2\?family=DM\+Serif\+Display[^>]*>)',
                     r'\1\n<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+Display:wght@600&display=swap" rel="stylesheet">'
                     "\n<style>:root{--font-display:'DM Serif Display','Noto Serif Display',Georgia,serif}</style>", out, count=1)
    out = js_strings(out, tr)
    out = out.replace("toLocaleString('en-GB')", f"toLocaleString('{NUM[lang]}')")
    return dates(out, lang), missing


def main():
    if "--extract" in sys.argv:
        extract()
        return
    report = {}
    for f in PAGES + ["404.html"]:
        path = os.path.join(ROOT, f)
        doc = open(path, encoding="utf8").read()
        slug = page_path(f)
        en = doc.replace("<!--LANG-->", selector("en", "" if f == "404.html" else slug))
        en = re.sub(r'<li class="lang"[^>]*>.*?</div></li>', lambda m: selector("en", "" if f == "404.html" else slug), en, flags=re.S)
        if f != "404.html":
            en = head_links(en, "en", slug)
        with open(path, "w", encoding="utf8") as fh:
            fh.write(en)
    for lang, _ in LANGS[1:]:
        tr = load(lang)
        miss = set()
        os.makedirs(os.path.join(ROOT, lang), exist_ok=True)
        for f in PAGES:
            slug = page_path(f)
            doc = open(os.path.join(ROOT, f), encoding="utf8").read()
            doc = re.sub(r'<li class="lang"[^>]*>.*?</div></li>', lambda m: selector(lang, slug), doc, flags=re.S)
            doc, m = translate(doc, lang, tr)
            miss |= m
            doc = head_links(doc, lang, slug)
            doc = relink(doc, lang)
            # el manual, la lista y la portada en PDF, en el idioma de la página si existen
            for en_name, tr_name in (("eurolibrary-human-library-handbook.pdf", f"eurolibrary-human-library-handbook-{lang}.pdf"),
                                     ("eurolibrary-human-library-checklist.pdf", f"eurolibrary-human-library-checklist-{lang}.pdf"),
                                     ("handbook-cover.jpg", f"handbook-cover-{lang}.jpg")):
                if os.path.exists(os.path.join(ROOT, "assets", "downloads", tr_name)):
                    doc = doc.replace(f"/assets/downloads/{en_name}", f"/assets/downloads/{tr_name}")
            with open(os.path.join(ROOT, lang, f), "w", encoding="utf8") as fh:
                fh.write(doc)
        report[lang] = len(miss)
    print("i18n: textos sin traducir por idioma:", report)


if __name__ == "__main__":
    main()
