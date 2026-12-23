#!/usr/bin/env python3
"""Publicador automatico diario do blog juridico de Marina Claudino Alcantara (OAB/RO 11.938).

Usa exclusivamente a biblioteca padrao do Python 3 (zero dependencias externas).
Se GEMINI_API_KEY nao estiver configurada ou ocorrer erro de rede/limite, registra
o motivo e encerra com codigo 0 para nao quebrar o site nem o deploy no Netlify.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOG_DIR = ROOT / "blog"
POSTS_JSON = BLOG_DIR / "posts.json"
BLOG_INDEX = BLOG_DIR / "index.html"
SITEMAP_XML = ROOT / "sitemap.xml"
LINKEDIN_FILE = ROOT / "linkedin" / "ultimo-post.txt"

DOMAIN = "https://marinaclaudinoadv.com.br"
WA_NUMBER = "556999217591"
WA_DISPLAY = "(69) 9921-7591"
EMAIL = "marinaclaudinoadv@gmail.com"
OAB = "OAB/RO 11.938"
AUTHOR_FULL = "Marina Claudino Alcantara"
MODEL_NAME = "gemini-2.5-flash"

# Fontes RSS oficiais/confiaveis com fallbacks via Google News RSS (pt-BR)
RSS_FEEDS = [
    ("ConJur", "https://www.conjur.com.br/rss.xml"),
    ("Agencia Brasil Justica", "https://agenciabrasil.ebc.com.br/rss/justica/feed.xml"),
    (
        "Google News TST",
        "https://news.google.com/rss/search?q=TST+direito+do+trabalho&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
    (
        "Google News STF Trabalhista",
        "https://news.google.com/rss/search?q=STF+STJ+previdenciario+INSS+trabalhista&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
    (
        "Google News TRT 14",
        "https://news.google.com/rss/search?q=TRT+14+Rondonia+trabalhista&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
]

MONTHS_PT = {
    1: "janeiro",
    2: "fevereiro",
    3: "março",
    4: "abril",
    5: "maio",
    6: "junho",
    7: "julho",
    8: "agosto",
    9: "setembro",
    10: "outubro",
    11: "novembro",
    12: "dezembro",
}

TOPIC_KEYWORDS = (
    "trabalh",
    "tst",
    "trt",
    "clt",
    "gestante",
    "insalubr",
    "periculos",
    "acidente de trabalho",
    "rescis",
    "hora extra",
    "escala 5x2",
    "ec 141",
    "inss",
    "aposentad",
    "previd",
    "bpc",
    "loas",
    "cnis",
    "fgts",
    "stf",
    "stj",
    "indeniza",
    "consumidor",
    "contrato",
)

SVG_MENU = (
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/>'
    '<line x1="4" x2="20" y1="18" y2="18"/></svg>'
)
SVG_ARROW = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>'
)
SVG_ARROW_LEFT = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/></svg>'
)
SVG_CALENDAR = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<rect width="18" height="18" x="3" y="4" rx="2"/><line x1="16" x2="16" y1="2" y2="6"/>'
    '<line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y1="10" y2="10"/></svg>'
)
SVG_WA = (
    '<svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor">'
    '<path d="M20.52 3.48A11.86 11.86 0 0 0 12.06 0C5.5 0 .16 5.34.16 11.9c0 2.1.55 4.15 1.59 '
    '5.95L0 24l6.33-1.66a11.88 11.88 0 0 0 5.73 1.46h.01c6.56 0 11.9-5.34 11.9-11.9 '
    '0-3.18-1.24-6.17-3.45-8.42ZM12.07 21.8h-.01a9.9 9.9 0 0 1-5.04-1.38l-.36-.21-3.75.98 '
    '1-3.66-.24-.37a9.87 9.87 0 0 1-1.51-5.26c0-5.46 4.44-9.9 9.91-9.9 2.65 0 5.13 1.03 7 '
    '2.9a9.84 9.84 0 0 1 2.9 7c0 5.46-4.44 9.9-9.9 9.9Zm5.43-7.42c-.3-.15-1.76-.87-2.03-.97'
    '-.27-.1-.47-.15-.67.15-.2.3-.77.97-.94 1.17-.17.2-.35.22-.65.07-.3-.15-1.25-.46-2.38-1.47'
    '-.88-.78-1.47-1.75-1.65-2.05-.17-.3-.02-.46.13-.61.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5'
    '.1-.2.05-.37-.02-.52-.08-.15-.67-1.62-.92-2.22-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07'
    '-.8.37-.27.3-1.04 1.02-1.04 2.48 0 1.46 1.07 2.88 1.22 3.08.15.2 2.1 3.21 5.09 4.5.71.31 '
    '1.27.49 1.7.63.71.22 1.36.19 1.87.12.57-.09 1.76-.72 2.01-1.42.25-.7.25-1.3.17-1.42'
    '-.07-.12-.27-.2-.57-.35Z"/></svg>'
)


def log(msg: str) -> None:
    print(f"[auto_blog] {msg}", flush=True)


def sanitize_no_dashes(text: str) -> str:
    """Remove travessoes (em-dash/en-dash) e espacos extras."""
    cleaned = text.replace("\u2014", ", ").replace("\u2013", " a ")
    cleaned = re.sub(r"\s+,\s+", ", ", cleaned)
    cleaned = re.sub(r",\s*,", ",", cleaned)
    return cleaned.strip()


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFD", text.lower())
    ascii_str = norm.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_str).strip("-")
    return slug[:72].rstrip("-") or f"artigo-{dt.date.today().isoformat()}"


def format_date_br(date_iso: str) -> str:
    try:
        d = dt.date.fromisoformat(date_iso)
    except ValueError:
        d = dt.date.today()
    return f"{d.day:02d} de {MONTHS_PT[d.month]} de {d.year}"


def load_posts_data() -> dict:
    if POSTS_JSON.exists():
        return json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    return {
        "site": DOMAIN,
        "author": f"{AUTHOR_FULL} ({OAB})",
        "updated_at": dt.date.today().isoformat(),
        "posts": [],
    }


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_rss_items() -> list[dict]:
    items: list[dict] = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; MarinaClaudinoBlogBot/1.0)"}
    for source_name, url in RSS_FEEDS:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw_xml = resp.read()
            root = ET.fromstring(raw_xml)
            count = 0
            for item in root.findall(".//item"):
                title = strip_html(item.findtext("title") or "")
                link = (item.findtext("link") or "").strip()
                desc = strip_html(item.findtext("description") or "")
                if len(title) < 20 or not link:
                    continue
                items.append(
                    {
                        "source": source_name,
                        "title": sanitize_no_dashes(title),
                        "url": link,
                        "snippet": sanitize_no_dashes(desc)[:800],
                    }
                )
                count += 1
                if count >= 15:
                    break
            log(f"Feed '{source_name}': {count} itens lidos.")
        except Exception as exc:
            log(f"Aviso ao ler feed '{source_name}': {exc}")
    return items


def pick_candidate(items: list[dict], existing_posts: list[dict]) -> dict | None:
    used_urls = {p.get("source_url", "") for p in existing_posts if p.get("source_url")}
    used_slugs = {p.get("slug", "") for p in existing_posts}
    used_titles = {p.get("title", "").lower() for p in existing_posts}

    relevant = []
    fallback = []
    for item in items:
        if item["url"] in used_urls:
            continue
        if item["title"].lower() in used_titles:
            continue
        if slugify(item["title"]) in used_slugs:
            continue
        blob = (item["title"] + " " + item["snippet"]).lower()
        if any(kw in blob for kw in TOPIC_KEYWORDS):
            relevant.append(item)
        else:
            fallback.append(item)

    if relevant:
        return relevant[0]
    if fallback:
        return fallback[0]
    return None


def call_gemini(api_key: str, candidate: dict) -> dict:
    system_prompt = (
        f"Voce e {AUTHOR_FULL} ({OAB}), advogada com atuacao em Direito do Trabalho, "
        "Direito Previdenciario (INSS) e Direito Civil, com sede em Vilhena/RO e "
        "atendimento 100% online em todo o Brasil. Escreva um artigo juridico informativo, "
        "sobrio e didatico, estritamente compativel com o Provimento 205/2021 da OAB: "
        "sem promessas de resultado, sem sensacionalismo, sem linguagem apelativa. "
        "REGRAS OBRIGATORIAS: nao use travessoes (nem — nem –), nao use colchetes como "
        "placeholders, nao use emojis, use portugues brasileiro impecavel com acentuacao "
        "correta e responda SOMENTE com um objeto JSON valido."
    )
    user_prompt = (
        "Com base na noticia abaixo, redija um artigo original e informativo explicando "
        "o que aconteceu e o que muda na pratica para trabalhadores, empresas ou cidadaos.\n\n"
        f"FONTE: {candidate['source']}\n"
        f"TITULO ORIGINAL: {candidate['title']}\n"
        f"RESUMO: {candidate['snippet']}\n\n"
        "Retorne apenas JSON valido com exatamente estas chaves:\n"
        "{\n"
        '  "title": "Titulo claro e informativo de 50 a 75 caracteres",\n'
        '  "slug": "slug-amigavel-sem-acentos",\n'
        '  "category": "Direito do Trabalho | Direito Previdenciário | Direito Civil",\n'
        '  "excerpt": "Resumo de 140 a 200 caracteres",\n'
        '  "meta_title": "Titulo SEO de ate 65 caracteres | Marina Claudino",\n'
        '  "meta_description": "Meta description de 140 a 160 caracteres",\n'
        '  "keywords": ["palavra 1", "palavra 2", "palavra 3", "advogada trabalhista Vilhena"],\n'
        '  "read_time": "5 min de leitura",\n'
        '  "body_html": "Conteudo apenas com tags HTML <p>, <h2>, <h3>, <ul>, <li>, <strong> e <div class=\\"article-callout\\"><p>...</p></div> (minimo 450 palavras)",\n'
        '  "linkedin_caption": "Legenda pronta para LinkedIn (4 a 6 linhas, tom sobrio e educativo, sem travessoes, sem emojis excessivos, sem promessa de resultado)"\n'
        "}"
    )

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{MODEL_NAME}:generateContent?key={urllib.parse.quote(api_key)}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    parsed = json.loads(text)

    if not parsed.get("title") or not parsed.get("body_html"):
        raise ValueError("Resposta do Gemini sem campos obrigatorios (title/body_html).")

    # Higienizacao final de travessoes
    for key in ("title", "category", "excerpt", "meta_title", "meta_description", "read_time", "body_html", "linkedin_caption"):
        if isinstance(parsed.get(key), str):
            parsed[key] = sanitize_no_dashes(parsed[key])

    if not isinstance(parsed.get("keywords"), list):
        parsed["keywords"] = ["Direito do Trabalho", "Vilhena RO", "advogada online"]
    else:
        parsed["keywords"] = [sanitize_no_dashes(str(k)) for k in parsed["keywords"] if str(k).strip()]

    parsed["slug"] = slugify(parsed.get("slug") or parsed["title"])
    return parsed


def render_footer() -> str:
    return f"""  <footer class="site-footer">
    <div class="pattern-grid" aria-hidden="true"></div>
    <div class="container">
      <div class="footer-grid">
        <div>
          <div class="footer-brand">Marina <span class="text-gold">Claudino</span></div>
          <p class="footer-desc">
            {AUTHOR_FULL}: advocacia trabalhista, previdenciária e cível. Atendimento presencial em Vilhena/RO e 100% online em todo o Brasil.
          </p>
          <div class="text-gold" style="font-size:0.875rem;">{OAB}</div>
        </div>
        <div>
          <div class="footer-heading">Navegação</div>
          <ul class="footer-list">
            <li><a href="../#sobre">Sobre</a></li>
            <li><a href="../#areas">Áreas</a></li>
            <li><a href="../#empresas">Empresas</a></li>
            <li><a href="./">Blog</a></li>
            <li><a href="../#faq">FAQ</a></li>
            <li><a href="../#contato">Contato</a></li>
          </ul>
        </div>
        <div>
          <div class="footer-heading">Contato</div>
          <ul class="footer-list">
            <li><a href="https://wa.me/{WA_NUMBER}" target="_blank" rel="noopener noreferrer">{WA_DISPLAY}</a></li>
            <li><a href="mailto:{EMAIL}">{EMAIL}</a></li>
            <li>Vilhena/RO, Cone Sul e Brasil</li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <div>© <span id="footer-year">2026</span> {AUTHOR_FULL}. Todos os direitos reservados.</div>
        <div>Conteúdo informativo nos termos do Provimento 205/2021 da OAB. Não configura consultoria jurídica individualizada.</div>
      </div>
    </div>
  </footer>
  <a
    href="https://wa.me/{WA_NUMBER}?text=Ol%C3%A1%20Marina%2C%20gostaria%20de%20uma%20consulta."
    target="_blank"
    rel="noopener noreferrer"
    aria-label="Falar no WhatsApp"
    class="wa-float"
  >
    <span class="wa-ping" aria-hidden="true"></span>
    {SVG_WA}
  </a>"""


def render_article_html(article: dict, date_iso: str, date_br: str, source_name: str, source_url: str) -> str:
    art_json_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": article["title"],
        "description": article["meta_description"],
        "datePublished": date_iso,
        "dateModified": date_iso,
        "mainEntityOfPage": {"@type": "WebPage", "@id": f"{DOMAIN}/blog/{article['slug']}.html"},
        "image": f"{DOMAIN}/assets/marina-real.jpg",
        "author": {
            "@type": "Person",
            "name": AUTHOR_FULL,
            "jobTitle": "Advogada em Direito do Trabalho, Previdenciário e Civil",
            "identifier": OAB,
            "url": f"{DOMAIN}/",
        },
        "publisher": {
            "@type": "Organization",
            "name": f"{AUTHOR_FULL} Advocacia",
            "url": f"{DOMAIN}/",
        },
        "keywords": ", ".join(article["keywords"]),
    }

    safe_title = html.escape(article["title"])
    safe_meta_title = html.escape(article["meta_title"])
    safe_meta_desc = html.escape(article["meta_description"])
    safe_keywords = html.escape(", ".join(article["keywords"]))
    safe_cat = html.escape(article["category"])
    safe_excerpt = html.escape(article["excerpt"])
    safe_read_time = html.escape(article.get("read_time") or "5 min de leitura")
    safe_source_name = html.escape(source_name)
    safe_source_url = html.escape(source_url)

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{safe_meta_title}</title>
  <meta name="description" content="{safe_meta_desc}" />
  <meta name="keywords" content="{safe_keywords}" />
  <meta name="author" content="{AUTHOR_FULL}, {OAB}" />
  <meta name="robots" content="index, follow" />
  <link rel="canonical" href="{DOMAIN}/blog/{article['slug']}.html" />
  <meta property="og:locale" content="pt_BR" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{safe_meta_title}" />
  <meta property="og:description" content="{safe_meta_desc}" />
  <meta property="og:url" content="{DOMAIN}/blog/{article['slug']}.html" />
  <meta property="og:image" content="{DOMAIN}/assets/marina-real.jpg" />
  <meta property="article:published_time" content="{date_iso}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{safe_meta_title}" />
  <meta name="twitter:description" content="{safe_meta_desc}" />
  <meta name="twitter:image" content="{DOMAIN}/assets/marina-real.jpg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link rel="stylesheet" href="../styles.css" />
  <script type="application/ld+json">
{json.dumps(art_json_ld, ensure_ascii=False, indent=2)}
  </script>
</head>
<body>
  <header id="site-header" class="site-header solid">
    <div class="container header-inner">
      <a href="../" class="brand">Marina <span class="text-gold">Claudino</span></a>
      <nav class="desktop-nav" aria-label="Navegação principal">
        <a href="../#sobre" class="nav-link">Sobre</a>
        <a href="../#areas" class="nav-link">Áreas</a>
        <a href="../#empresas" class="nav-link">Empresas</a>
        <a href="./" class="nav-link active">Blog</a>
        <a href="../#faq" class="nav-link">FAQ</a>
        <a href="../#contato" class="nav-link">Contato</a>
        <a href="../#contato" class="btn-gold-sm">Fale Comigo</a>
      </nav>
      <button id="menu-toggle" class="menu-toggle" aria-label="Abrir menu" aria-expanded="false">
        {SVG_MENU}
      </button>
    </div>
    <div id="mobile-menu" class="mobile-menu">
      <a href="../#sobre" class="m-link">Sobre</a>
      <a href="../#areas" class="m-link">Áreas</a>
      <a href="../#empresas" class="m-link">Empresas</a>
      <a href="./" class="m-link">Blog</a>
      <a href="../#faq" class="m-link">FAQ</a>
      <a href="../#contato" class="m-link">Contato</a>
      <a href="../#contato" class="btn-gold-sm">Fale Comigo</a>
    </div>
  </header>

  <main class="article-main bg-white-warm">
    <article class="article-container">
      <nav class="breadcrumb" aria-label="Trilha de navegação">
        <a href="../">Início</a>
        <span aria-hidden="true">/</span>
        <a href="./">Blog</a>
        <span aria-hidden="true">/</span>
        <span>{safe_cat}</span>
      </nav>

      <a href="./" class="back-link">{SVG_ARROW_LEFT} Voltar para todos os artigos</a>

      <div class="article-meta">
        <span class="blog-tag">{safe_cat}</span>
        <span class="blog-date">{SVG_CALENDAR} {date_br}</span>
        <span>{safe_read_time}</span>
      </div>

      <h1 class="article-title">{safe_title}</h1>
      <p class="article-lead">{safe_excerpt}</p>

      <div class="article-body">
{article['body_html'].strip()}
      </div>

      <div class="article-author-box">
        <h3>Sobre a autora: {AUTHOR_FULL} ({OAB})</h3>
        <p>
          Advogada com atuação desde fevereiro de 2022 em Direito do Trabalho, Previdenciário (INSS) e Civil.
          Bacharel em Direito pela AVEC (Vilhena/RO) e pós-graduada em Direito e Processo do Trabalho pela PUC-RS.
          Atendimento presencial em Vilhena e Cone Sul de Rondônia (TRT-14) e 100% online em todo o Brasil.
        </p>
        <div>
          <a href="../#contato" class="btn-primary-gold" style="padding:0.75rem 1.5rem; font-size:0.9375rem;">
            Falar com o escritório {SVG_ARROW}
          </a>
        </div>
      </div>

      <p class="article-disclaimer">
        Aviso legal: este artigo tem finalidade exclusivamente informativa e educativa, nos termos do
        Provimento 205/2021 da OAB. Conteúdo elaborado a partir de referência pública de notícia jurídica
        ({safe_source_name}: <a href="{safe_source_url}" target="_blank" rel="noopener noreferrer">ver fonte</a>).
        Não substitui consulta jurídica individualizada e não representa promessa ou garantia de resultado.
      </p>
    </article>
  </main>

{render_footer()}
  <script src="../script.js"></script>
</body>
</html>
"""


def update_blog_index(posts: list[dict]) -> None:
    if not BLOG_INDEX.exists():
        log("blog/index.html nao encontrado; pulando atualizacao de cards.")
        return
    content = BLOG_INDEX.read_text(encoding="utf-8")
    start_marker = "<!-- BLOG_CARDS_START -->"
    end_marker = "<!-- BLOG_CARDS_END -->"
    if start_marker not in content or end_marker not in content:
        log("Marcadores de cards nao encontrados em blog/index.html; pulando.")
        return

    cards = []
    for p in posts:
        cards.append(
            f"""          <a href="./{p['slug']}.html" class="blog-card reveal">
            <div class="blog-card-top">
              <span class="blog-tag">{html.escape(p['category'])}</span>
              <span class="blog-date">{SVG_CALENDAR} {html.escape(p['dateDisplay'])}</span>
            </div>
            <h2>{html.escape(p['title'])}</h2>
            <p>{html.escape(p['excerpt'])}</p>
            <span class="card-link">Ler artigo {SVG_ARROW}</span>
          </a>"""
        )

    before = content.split(start_marker, 1)[0]
    after = content.split(end_marker, 1)[1]
    updated = f"{before}{start_marker}\n" + "\n".join(cards) + f"\n{end_marker}{after}"
    BLOG_INDEX.write_text(updated, encoding="utf-8")


def update_sitemap(new_url: str, date_iso: str) -> None:
    if not SITEMAP_XML.exists():
        return
    xml_text = SITEMAP_XML.read_text(encoding="utf-8")
    if new_url in xml_text:
        return
    entry = f"""  <url>
    <loc>{new_url}</loc>
    <lastmod>{date_iso}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>
</urlset>"""
    xml_text = xml_text.replace("</urlset>", entry, 1)
    SITEMAP_XML.write_text(xml_text, encoding="utf-8")


def write_linkedin_caption(article: dict, article_url: str) -> None:
    LINKEDIN_FILE.parent.mkdir(parents=True, exist_ok=True)
    caption = sanitize_no_dashes(
        article.get("linkedin_caption")
        or (
            f"{article['title']}\n\n"
            f"{article['excerpt']}\n\n"
            "Entenda o tema de forma clara e informativa no blog do escritório:"
        )
    )
    output = (
        f"{caption}\n\n"
        f"Leia o artigo completo: {article_url}\n\n"
        f"Conteúdo informativo nos termos do Provimento 205/2021 da OAB.\n"
        f"{AUTHOR_FULL} | {OAB}\n"
        "#DireitoDoTrabalho #DireitoPrevidenciario #Vilhena #Rondonia #DireitosTrabalhistas\n"
    )
    LINKEDIN_FILE.write_text(output, encoding="utf-8")


def main() -> int:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        log("GEMINI_API_KEY nao configurada. Nada foi alterado (site mantido intacto).")
        return 0

    data = load_posts_data()
    posts = data.get("posts", [])

    items = fetch_rss_items()
    if not items:
        log("Nenhuma noticia obtida nos feeds RSS hoje. Nada foi alterado.")
        return 0

    candidate = pick_candidate(items, posts)
    if not candidate:
        log("Todas as noticias atuais ja foram publicadas. Nada novo hoje.")
        return 0

    log(f"Noticia selecionada ({candidate['source']}): {candidate['title']}")

    try:
        article = call_gemini(api_key, candidate)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")[:300]
        log(f"Erro HTTP da API Gemini ({exc.code}): {err_body}. Mantendo site intacto.")
        return 0
    except Exception as exc:
        log(f"Falha ao gerar artigo com Gemini: {exc}. Mantendo site intacto.")
        return 0

    # Garantir slug unico
    existing_slugs = {p.get("slug", "") for p in posts}
    base_slug = article["slug"]
    slug = base_slug
    counter = 2
    while slug in existing_slugs or (BLOG_DIR / f"{slug}.html").exists():
        slug = f"{base_slug}-{counter}"
        counter += 1
    article["slug"] = slug

    date_iso = dt.date.today().isoformat()
    date_br = format_date_br(date_iso)
    article_url = f"{DOMAIN}/blog/{slug}.html"

    # Salvar pagina HTML do artigo
    article_html = render_article_html(
        article,
        date_iso=date_iso,
        date_br=date_br,
        source_name=candidate["source"],
        source_url=candidate["url"],
    )
    (BLOG_DIR / f"{slug}.html").write_text(article_html, encoding="utf-8")

    # Atualizar posts.json (mais recente primeiro)
    new_entry = {
        "slug": slug,
        "url": article_url,
        "title": article["title"],
        "excerpt": article["excerpt"],
        "category": article["category"],
        "datePublished": date_iso,
        "dateDisplay": date_br,
        "readTime": article.get("read_time") or "5 min de leitura",
        "keywords": article["keywords"],
        "source_url": candidate["url"],
    }
    posts.insert(0, new_entry)
    data["posts"] = posts
    data["updated_at"] = date_iso
    POSTS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # Atualizar blog/index.html, sitemap.xml e legenda do LinkedIn
    update_blog_index(posts)
    update_sitemap(article_url, date_iso)
    write_linkedin_caption(article, article_url)

    log(f"Sucesso! Novo artigo publicado: blog/{slug}.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
