#!/usr/bin/env python3
"""Publicador automatico diario do blog juridico de Marina Claudino Alcantara (OAB/RO 11.938).

Versao editorial completa (100% autocontida):
- Usa exclusivamente a biblioteca padrao do Python 3 (zero dependencias externas).
- Totalmente compativel com .github/workflows/daily-blog.yml (GEMINI_API_KEY).
- Atualiza blog/<slug>.html, blog/posts.json, blog/index.html, sitemap.xml e linkedin/ultimo-post.txt.
- Embute CSS e JS editorial proprios em cada artigo (Source Serif 4 + Inter, barra de progresso,
  sumario automatico clicavel, JSON-LD completo, CTAs sobrios compativeis com o Provimento 205/2021
  da OAB, bio da autora, artigos relacionados e aviso de cookies).
- Se GEMINI_API_KEY nao estiver configurada ou ocorrer erro de rede/limite, registra o motivo
  e encerra com codigo 0 para nao quebrar o site nem o deploy no GitHub Pages.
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
AUTHOR_SHORT = "Marina Claudino"
AUTHOR_FULL = "Marina Claudino Alcantara"
MODEL_NAME = "gemini-3.5-flash-lite"

CATEGORIES = (
    "Direito Trabalhista",
    "Direito Previdenciário (INSS)",
    "Direito Cível",
    "Decisões dos Tribunais",
)

# Fontes RSS oficiais e confiaveis (pt-BR)
RSS_FEEDS = [
    ("Agência Brasil Justiça", "https://agenciabrasil.ebc.com.br/rss/justica/feed.xml"),
    ("Agência Brasil Economia", "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"),
    ("ConJur", "https://www.conjur.com.br/rss.xml"),
    (
        "Google News TST/CLT",
        "https://news.google.com/rss/search?q=TST+CLT+direito+do+trabalho&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
    (
        "Google News INSS/Previdência",
        "https://news.google.com/rss/search?q=INSS+previdencia+aposentadoria+BPC+STF&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
    (
        "Google News TRT-14/Rondônia",
        "https://news.google.com/rss/search?q=TRT+14+Rondonia+trabalhista&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
]

# Pautas evergreen caso os feeds RSS falhem ou todas as noticias ja tenham sido publicadas
EVERGREEN_TOPICS = [
    {
        "source": "Acervo Editorial",
        "title": "Como conferir o CNIS no Meu INSS e corrigir vínculos antes de pedir aposentadoria",
        "url": "https://www.gov.br/inss/pt-br",
        "snippet": (
            "Guia prático sobre como baixar o extrato previdenciário (CNIS), identificar indicadores "
            "como PEXT, PREM e IREC, reunir carteira de trabalho e holerites e solicitar acerto de vínculos "
            "ou complementação de contribuição pelo Meu INSS antes do requerimento de aposentadoria."
        ),
    },
    {
        "source": "Acervo Editorial",
        "title": "Rescisão indireta: em quais situações o trabalhador pode encerrar o contrato sem perder verbas",
        "url": "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452.htm",
        "snippet": (
            "Explicação didática do art. 483 da CLT: falta de recolhimento do FGTS, atrasos reiterados de "
            "salário, assédio moral, desvio grave de função e riscos à saúde. Como reunir provas e o que "
            "muda na rescisão trabalhista."
        ),
    },
    {
        "source": "Acervo Editorial",
        "title": "Auxílio-doença e auxílio-acidente: diferenças práticas, estabilidade e documentos no INSS",
        "url": "https://www.planalto.gov.br/ccivil_03/leis/l8213cons.htm",
        "snippet": (
            "Comparativo prático entre benefício por incapacidade temporária comum (B-31), acidentário "
            "(B-91) e auxílio-acidente (B-94) na Lei 8.213/1991, com foco em perícia médica, CAT e "
            "estabilidade de 12 meses após a alta."
        ),
    },
    {
        "source": "Acervo Editorial",
        "title": "Contratos civis e inadimplemento: quando cabe indenização por danos materiais e morais",
        "url": "https://www.planalto.gov.br/ccivil_03/leis/2002/l10406compilada.htm",
        "snippet": (
            "Noções práticas sobre responsabilidade civil (arts. 186 e 927 do Código Civil), ônus da prova "
            "(art. 373, I, do CPC) e quais documentos ajudam a comprovar prejuízos materiais em acidentes, "
            "descumprimento contratual e relações de consumo."
        ),
    },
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
    "maternidade",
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
    "pensao",
    "auxilio",
)

SVG_ARROW = (
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>'
)
SVG_ARROW_LEFT = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/></svg>'
)
SVG_CALENDAR = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<rect width="18" height="18" x="3" y="4" rx="2"/><line x1="16" x2="16" y1="2" y2="6"/>'
    '<line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y1="10" y2="10"/></svg>'
)
SVG_CLOCK = (
    '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>'
)
SVG_WA_SM = (
    '<svg width="17" height="17" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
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
SVG_WA_LG = SVG_WA_SM.replace('width="17" height="17"', 'width="22" height="22"')


def log(msg: str) -> None:
    print(f"[auto_blog] {msg}", flush=True)


def sanitize_no_dashes(text: str) -> str:
    """Remove travessoes (em-dash/en-dash) e limpa espacos duplicados."""
    if not text:
        return ""
    cleaned = text.replace("\u2014", ", ").replace("\u2013", " a ")
    cleaned = re.sub(r"\s+,\s+", ", ", cleaned)
    cleaned = re.sub(r",\s*,", ",", cleaned)
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    return cleaned.strip()


def slugify(text: str, max_len: int = 72) -> str:
    norm = unicodedata.normalize("NFD", (text or "").lower())
    ascii_str = norm.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_str).strip("-")
    if max_len and len(slug) > max_len:
        slug = slug[:max_len].rstrip("-")
    return slug or f"artigo-{dt.date.today().isoformat()}"


def format_date_br(date_iso: str) -> str:
    try:
        d = dt.date.fromisoformat(date_iso)
    except ValueError:
        d = dt.date.today()
    return f"{d.day:02d} de {MONTHS_PT[d.month]} de {d.year}"


def format_date_short_br(date_iso: str) -> str:
    try:
        d = dt.date.fromisoformat(date_iso)
    except ValueError:
        d = dt.date.today()
    return d.strftime("%d/%m/%Y")


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_category(raw_cat: str) -> str:
    """Normaliza a categoria para um dos 4 rotulos editoriais padrao."""
    low = slugify(raw_cat or "", max_len=60)
    if any(k in low for k in ("previd", "inss", "aposent", "bpc", "loas", "beneficio")):
        return "Direito Previdenciário (INSS)"
    if any(k in low for k in ("civel", "civil", "consumidor", "contrato", "familia", "indeniza")):
        return "Direito Cível"
    if any(k in low for k in ("tribunal", "stf", "stj", "tst", "trt", "decisao", "jurisprudencia")):
        return "Decisões dos Tribunais"
    return "Direito Trabalhista"


def load_posts_data() -> dict:
    if POSTS_JSON.exists():
        return json.loads(POSTS_JSON.read_text(encoding="utf-8"))
    return {
        "site": DOMAIN,
        "author": f"{AUTHOR_FULL} ({OAB})",
        "updated_at": dt.date.today().isoformat(),
        "posts": [],
    }


def fetch_rss_items() -> list[dict]:
    items: list[dict] = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; MarinaClaudinoBlogBot/2.0)"}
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
                        "snippet": sanitize_no_dashes(desc)[:900],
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

    relevant: list[dict] = []
    fallback: list[dict] = []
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

    # Fallback evergreen caso RSS esteja vazio ou esgotado
    for topic in EVERGREEN_TOPICS:
        if slugify(topic["title"]) not in used_slugs and topic["title"].lower() not in used_titles:
            return topic
    return None


def call_gemini(api_key: str, candidate: dict) -> dict:
    categories_str = " | ".join(CATEGORIES)
    system_prompt = (
        f"Você é {AUTHOR_FULL} ({OAB}), advogada brasileira atuante em Direito do Trabalho "
        "(empregados e empresas), Direito Previdenciário (INSS) e Direito Civil, com escritório "
        "em Vilhena/RO (TRT-14) e atendimento 100% online em todo o Brasil. "
        "Sua escrita é clara, humana, acolhedora, técnica na medida certa e acessível ao cidadão comum "
        "(como um bom jornalismo jurídico explicativo).\n\n"
        "CONFORMIDADE OBRIGATÓRIA COM O PROVIMENTO 205/2021 DA OAB:\n"
        "- Tom exclusivamente informativo e educativo.\n"
        "- NUNCA prometa resultado, ganho de causa ou indenização garantida.\n"
        "- NUNCA use expressões mercantilistas como 'análise sem custo', 'consulta grátis', "
        "'garanta já', 'última chance' ou sensacionalismo.\n\n"
        "REGRAS DE ESTILO INEGOCIÁVEIS:\n"
        "- PROIBIDO usar travessões (nem — nem –). Use vírgulas, pontos ou dois-pontos.\n"
        "- PROIBIDO usar clichês de IA ('no cenário atual', 'vale ressaltar', 'é crucial', "
        "'em suma', 'navegar pelas complexidades', 'em um mundo em constante mudança', 'mergulhe neste guia').\n"
        "- PROIBIDO usar colchetes como placeholders ou emojis no texto do artigo.\n"
        "- Cite sempre a base legal pertinente (artigos da CF/88, CLT, Lei 8.213/1991, CPC, CC, súmulas ou "
        "teses do STF/STJ/TST), sem inventar números de processos não informados na notícia.\n"
        "- Responda SOMENTE com um objeto JSON válido."
    )

    user_prompt = (
        "Redija um artigo jurídico completo, aprofundado e original (entre 1.100 e 1.500 palavras no total) "
        "com base na pauta abaixo, explicando em linguagem simples o que aconteceu, quais são as regras "
        "legais e o que muda na prática para trabalhadores, segurados, empresas ou cidadãos.\n\n"
        f"FONTE: {candidate['source']}\n"
        f"TÍTULO DE REFERÊNCIA: {candidate['title']}\n"
        f"RESUMO: {candidate['snippet']}\n\n"
        "ESTRUTURA OBRIGATÓRIA:\n"
        "1. 'summary_bullets': 3 a 5 tópicos curtos e diretos para o bloco 'Em resumo' logo no topo.\n"
        "2. 'body_html': entre 5 e 7 seções <h2> bem divididas e escaneáveis, incluindo:\n"
        "   - Uma explicação direta do tema/decisão em palavras simples;\n"
        "   - Uma tabela comparativa HTML usando <table><thead><tr><th>...</th></tr></thead><tbody>...</tbody></table> "
        "quando fizer sentido prático (ex: Situação | Regra | O que muda para você);\n"
        "   - Uma seção de erros comuns ou alertas práticos (<ul> com 4 a 5 itens);\n"
        "   - Uma seção 'O que fazer agora' com passo a passo numerado (<ol> com 4 a 5 itens).\n"
        "   Use apenas as tags HTML: <p>, <h2>, <h3>, <ul>, <ol>, <li>, <strong>, <em>, <table>, "
        "<thead>, <tbody>, <tr>, <th>, <td> e <div class=\"article-callout\"><p>...</p></div>.\n"
        "   NÃO inclua 'Em resumo', 'Perguntas frequentes', 'Fontes' nem <h1> dentro de 'body_html' "
        "(eles serão montados automaticamente em blocos dedicados).\n"
        "3. 'faq': lista com 4 a 5 perguntas frequentes objetivas (cada item com 'question' e 'answer').\n"
        "4. 'sources': lista de 2 a 5 fontes oficiais citadas (leis, súmulas, portais oficiais), cada item com "
        "'label' e 'url' (URL vazia se não tiver certeza da URL exata).\n"
        "5. 'linkedin_caption': legenda pronta para LinkedIn (5 a 8 linhas, tom sóbrio, educativo, sem "
        "travessões, sem clichês, sem promessa de resultado).\n\n"
        "Retorne apenas JSON válido com exatamente estas chaves:\n"
        "{\n"
        '  "title": "Título claro e atrativo de 50 a 80 caracteres (sem travessões)",\n'
        '  "slug": "slug-amigavel-sem-acentos",\n'
        f'  "category": "{categories_str}",\n'
        '  "excerpt": "Lead/subtítulo claro de 140 a 210 caracteres",\n'
        '  "meta_title": "Título SEO de até 65 caracteres | Marina Claudino",\n'
        '  "meta_description": "Meta description de 140 a 160 caracteres",\n'
        '  "keywords": ["palavra-chave 1", "palavra-chave 2", "advogada Vilhena RO"],\n'
        '  "summary_bullets": ["Ponto 1", "Ponto 2", "Ponto 3"],\n'
        '  "body_html": "<h2>...</h2><p>...</p>...",\n'
        '  "faq": [{"question": "Pergunta?", "answer": "Resposta direta em 2 a 4 frases."}],\n'
        '  "sources": [{"label": "Nome da lei ou notícia", "url": "https://..."}],\n'
        '  "linkedin_caption": "Legenda pronta para o LinkedIn"\n'
        "}"
    )

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.45,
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
    with urllib.request.urlopen(req, timeout=90) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    parsed = json.loads(text)

    if not parsed.get("title") or not parsed.get("body_html"):
        raise ValueError("Resposta do Gemini sem campos obrigatorios (title/body_html).")

    # Higienizacao de travessoes em todos os campos de texto
    for key in (
        "title",
        "category",
        "excerpt",
        "meta_title",
        "meta_description",
        "body_html",
        "linkedin_caption",
    ):
        if isinstance(parsed.get(key), str):
            parsed[key] = sanitize_no_dashes(parsed[key])

    parsed["category"] = normalize_category(parsed.get("category", ""))

    if not isinstance(parsed.get("keywords"), list):
        parsed["keywords"] = [parsed["category"], "Vilhena RO", "advogada online Brasil"]
    else:
        parsed["keywords"] = [
            sanitize_no_dashes(str(k)) for k in parsed["keywords"] if str(k).strip()
        ]

    if not isinstance(parsed.get("summary_bullets"), list):
        parsed["summary_bullets"] = []
    else:
        parsed["summary_bullets"] = [
            sanitize_no_dashes(strip_html(str(b)))
            for b in parsed["summary_bullets"]
            if strip_html(str(b))
        ][:5]

    clean_faq = []
    if isinstance(parsed.get("faq"), list):
        for item in parsed["faq"]:
            if not isinstance(item, dict):
                continue
            q = sanitize_no_dashes(strip_html(str(item.get("question", ""))))
            a = sanitize_no_dashes(strip_html(str(item.get("answer", ""))))
            if q and a:
                clean_faq.append({"question": q, "answer": a})
    parsed["faq"] = clean_faq[:6]

    clean_sources = []
    if isinstance(parsed.get("sources"), list):
        for item in parsed["sources"]:
            if not isinstance(item, dict):
                continue
            label = sanitize_no_dashes(strip_html(str(item.get("label", ""))))
            src_url = str(item.get("url", "")).strip()
            if src_url and not src_url.startswith(("http://", "https://")):
                src_url = ""
            if label:
                clean_sources.append({"label": label, "url": src_url})
    parsed["sources"] = clean_sources[:6]

    parsed["slug"] = slugify(parsed.get("slug") or parsed["title"])
    return parsed


def inject_h2_anchors(body_html: str) -> tuple[str, list[tuple[str, str]]]:
    """Adiciona IDs de ancora unicos em todos os H2 e retorna (html_atualizado, [(id, texto)])."""
    toc: list[tuple[str, str]] = []
    used_ids: set[str] = set()

    def repl(match: re.Match[str]) -> str:
        inner = match.group(2)
        plain = strip_html(inner)
        if not plain:
            return match.group(0)
        base_id = slugify(plain, max_len=64)
        anchor_id = base_id
        counter = 2
        while anchor_id in used_ids:
            anchor_id = f"{base_id}-{counter}"
            counter += 1
        used_ids.add(anchor_id)
        toc.append((anchor_id, plain))
        return f'<h2 id="{anchor_id}">{inner}</h2>'

    updated = re.sub(
        r"<h2(\s[^>]*)?>(.*?)</h2>",
        repl,
        body_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return updated, toc


def wrap_tables_responsive(body_html: str) -> str:
    """Envolve cada <table> em um container com rolagem horizontal segura no mobile."""
    return re.sub(
        r"(<table\b.*?</table>)",
        r'<div class="table-wrap">\1</div>',
        body_html,
        flags=re.IGNORECASE | re.DOTALL,
    )


def inject_mid_article_cta(body_html: str, wa_url: str) -> str:
    """Insere o primeiro CTA sobrio de WhatsApp apos a terceira secao H2 (ou no meio do texto)."""
    cta_html = f"""
<aside class="wa-cta-box" aria-label="Canal de atendimento informativo">
  <div class="wa-cta-content">
    <p class="wa-cta-kicker">Atendimento em Vilhena/RO e online no Brasil</p>
    <h3 class="wa-cta-title">Ficou com dúvida sobre como essa regra se aplica ao seu caso?</h3>
    <p class="wa-cta-text">Envie uma mensagem para conversar com a equipe sobre a documentação necessária e os caminhos possíveis.</p>
  </div>
  <a href="{html.escape(wa_url)}" target="_blank" rel="noopener noreferrer" class="wa-cta-btn">
    {SVG_WA_SM}
    <span>Falar pelo WhatsApp</span>
  </a>
</aside>
"""
    h2_positions = [m.start() for m in re.finditer(r"<h2\b", body_html, flags=re.IGNORECASE)]
    if len(h2_positions) >= 4:
        pos = h2_positions[3]
        return body_html[:pos] + cta_html + body_html[pos:]
    if len(h2_positions) >= 2:
        pos = h2_positions[-1]
        return body_html[:pos] + cta_html + body_html[pos:]
    return body_html + cta_html


def parse_faq_from_html(faq_section_html: str) -> list[dict]:
    """Extrai pares <h3> + <p> para gerar schema FAQPage automaticamente."""
    pairs: list[dict] = []
    for match in re.finditer(
        r"<h3[^>]*>(.*?)</h3>\s*<p[^>]*>(.*?)</p>",
        faq_section_html,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        q = strip_html(match.group(1))
        a = strip_html(match.group(2))
        if q and a:
            pairs.append({"question": q, "answer": a})
    return pairs


def compute_read_time(article: dict) -> str:
    """Calcula tempo de leitura automatico: max(3, round(palavras / 200)) min."""
    chunks = [
        article.get("title", ""),
        article.get("excerpt", ""),
        " ".join(article.get("summary_bullets", [])),
        strip_html(article.get("body_html", "")),
    ]
    for item in article.get("faq", []):
        chunks.append(item.get("question", ""))
        chunks.append(item.get("answer", ""))
    total_words = len(" ".join(chunks).split())
    minutes = max(3, round(total_words / 200))
    return f"{minutes} min de leitura"


def pick_related_posts(
    current_slug: str, current_category: str, existing_posts: list[dict], limit: int = 3
) -> list[dict]:
    """Seleciona ate 3 artigos relacionados priorizando a mesma categoria."""
    candidates = [p for p in existing_posts if p.get("slug") and p.get("slug") != current_slug]
    norm_cur = normalize_category(current_category)
    same_cat = [p for p in candidates if normalize_category(p.get("category", "")) == norm_cur]
    others = [p for p in candidates if p not in same_cat]
    return (same_cat + others)[:limit]


def build_article_styles() -> str:
    """CSS editorial autocontido inspirado em portais juridicos de referencia."""
    return """
    :root {
      --bg-cream: #FAF8F4;
      --bg-card: #FFFFFF;
      --navy: #141C24;
      --navy-soft: #1F2B37;
      --bronze: #B08D57;
      --bronze-dark: #8C6E3F;
      --bronze-soft: #F5EFE6;
      --ink: #111827;
      --body: #334155;
      --muted: #64748B;
      --border: #E5E0D8;
      --wa: #1FA855;
      --wa-dark: #168743;
      --wa-bg: #EBF7F0;
      --wa-border: #C2E5CF;
      --font-serif: "Source Serif 4", Georgia, "Times New Roman", serif;
      --font-sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }

    *, *::before, *::after { box-sizing: border-box; }

    html { scroll-behavior: smooth; }

    body {
      margin: 0;
      background: var(--bg-cream);
      color: var(--body);
      font-family: var(--font-sans);
      font-size: 16px;
      line-height: 1.75;
      -webkit-font-smoothing: antialiased;
    }

    /* Barra de progresso de leitura */
    .read-progress {
      position: fixed;
      top: 0;
      left: 0;
      width: 0%;
      height: 3.5px;
      background: linear-gradient(90deg, var(--bronze), #D1B07C);
      z-index: 1000;
      transition: width 80ms linear;
    }

    /* Header */
    .ed-header {
      background: var(--navy);
      border-bottom: 3px solid var(--bronze);
      position: sticky;
      top: 0;
      z-index: 900;
    }
    .ed-header-inner {
      max-width: 1120px;
      margin: 0 auto;
      padding: 0 1.25rem;
      height: 66px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
    }
    .ed-brand {
      color: #FFFFFF;
      text-decoration: none;
      font-family: var(--font-serif);
      font-size: 1.2rem;
      font-weight: 700;
      letter-spacing: -0.01em;
      white-space: nowrap;
    }
    .ed-brand span { color: var(--bronze); font-weight: 500; }
    .ed-nav {
      display: flex;
      align-items: center;
      gap: 1.25rem;
      overflow-x: auto;
      scrollbar-width: none;
    }
    .ed-nav::-webkit-scrollbar { display: none; }
    .ed-nav a {
      color: #E2E8F0;
      text-decoration: none;
      font-size: 0.875rem;
      font-weight: 500;
      white-space: nowrap;
      transition: color 0.15s ease;
    }
    .ed-nav a:hover { color: var(--bronze); }
    .ed-nav a.ed-nav-cta {
      color: var(--navy);
      background: var(--bronze);
      padding: 0.42rem 0.9rem;
      border-radius: 6px;
      font-weight: 600;
    }
    .ed-nav a.ed-nav-cta:hover { background: #C4A26C; color: var(--navy); }

    /* Wrapper e card do artigo */
    .ed-main {
      padding: 2rem 1rem 4rem;
    }
    .ed-card {
      max-width: 760px;
      margin: 0 auto;
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 2.5rem 2.25rem;
      box-shadow: 0 8px 30px rgba(20, 28, 36, 0.045);
    }
    .ed-measure {
      max-width: 680px;
      margin: 0 auto;
    }

    /* Breadcrumb e voltar */
    .ed-breadcrumb {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.45rem;
      font-size: 0.8125rem;
      color: var(--muted);
      margin-bottom: 1.25rem;
    }
    .ed-breadcrumb a {
      color: var(--muted);
      text-decoration: none;
    }
    .ed-breadcrumb a:hover { color: var(--bronze-dark); text-decoration: underline; }
    .ed-back {
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      font-size: 0.8125rem;
      font-weight: 600;
      color: var(--bronze-dark);
      text-decoration: none;
      margin-bottom: 1rem;
    }
    .ed-back:hover { text-decoration: underline; }

    /* Badge de categoria + H1 + Lead */
    .ed-cat-badge {
      display: inline-block;
      background: var(--bronze-soft);
      color: var(--navy);
      border: 1px solid #DFD3BF;
      font-size: 0.7rem;
      font-weight: 800;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      padding: 0.3rem 0.65rem;
      border-radius: 999px;
      margin-bottom: 0.9rem;
    }
    h1.ed-title {
      font-family: var(--font-serif);
      font-size: clamp(1.9rem, 4vw, 2.55rem);
      font-weight: 800;
      line-height: 1.15;
      color: var(--ink);
      margin: 0 0 1rem;
      letter-spacing: -0.02em;
    }
    .ed-lead {
      font-size: 1.125rem;
      line-height: 1.6;
      color: #475569;
      margin: 0 0 1.4rem;
    }

    /* Byline */
    .ed-byline {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 0.85rem;
      padding: 0.95rem 0;
      border-top: 1px solid var(--border);
      border-bottom: 1px solid var(--border);
      margin-bottom: 1.75rem;
      font-size: 0.84rem;
      color: var(--muted);
    }
    .ed-byline-left {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.5rem 1rem;
    }
    .ed-author-name { color: var(--ink); font-weight: 700; }
    .ed-meta-item {
      display: inline-flex;
      align-items: center;
      gap: 0.32rem;
    }
    .ed-share-pill {
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.38rem 0.85rem;
      border-radius: 999px;
      border: 1px solid var(--wa-border);
      background: var(--wa-bg);
      color: var(--wa-dark);
      font-size: 0.8rem;
      font-weight: 600;
      text-decoration: none;
      transition: background 0.15s ease, border-color 0.15s ease;
    }
    .ed-share-pill:hover { background: #D7EFE0; border-color: var(--wa); }

    /* Em resumo */
    .ed-summary {
      background: var(--bronze-soft);
      border-left: 4px solid var(--bronze);
      border-radius: 0 10px 10px 0;
      padding: 1.2rem 1.35rem;
      margin: 0 0 1.65rem;
    }
    .ed-summary-title {
      font-size: 0.78rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--bronze-dark);
      margin: 0 0 0.55rem;
    }
    .ed-summary ul {
      margin: 0;
      padding-left: 1.2rem;
      color: var(--ink);
    }
    .ed-summary li { margin-bottom: 0.35rem; font-size: 0.96rem; }
    .ed-summary li:last-child { margin-bottom: 0; }

    /* Sumario (TOC) */
    .ed-toc {
      background: #F8F7F4;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1.25rem 1.4rem;
      margin: 0 0 2.1rem;
    }
    .ed-toc-title {
      font-family: var(--font-sans);
      font-size: 0.82rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--navy);
      margin: 0 0 0.65rem;
    }
    .ed-toc ol {
      margin: 0;
      padding-left: 1.25rem;
      display: grid;
      gap: 0.35rem;
    }
    .ed-toc a {
      color: var(--navy-soft);
      text-decoration: none;
      font-size: 0.94rem;
      font-weight: 500;
    }
    .ed-toc a:hover {
      color: var(--bronze-dark);
      text-decoration: underline;
      text-underline-offset: 3px;
    }

    /* Corpo editorial */
    .ed-body {
      font-size: 1.0625rem;
      line-height: 1.8;
      color: var(--body);
    }
    .ed-body h2 {
      font-family: var(--font-serif);
      font-size: clamp(1.45rem, 2.8vw, 1.8rem);
      font-weight: 700;
      line-height: 1.25;
      color: var(--ink);
      margin: 2.6rem 0 0.85rem;
      scroll-margin-top: 84px;
    }
    .ed-body h3 {
      font-family: var(--font-serif);
      font-size: 1.22rem;
      font-weight: 700;
      line-height: 1.3;
      color: var(--navy);
      margin: 1.75rem 0 0.55rem;
      scroll-margin-top: 84px;
    }
    .ed-body p { margin: 0 0 1.15rem; }
    .ed-body ul, .ed-body ol {
      margin: 0 0 1.3rem;
      padding-left: 1.35rem;
    }
    .ed-body li { margin-bottom: 0.5rem; }
    .ed-body a {
      color: var(--bronze-dark);
      text-decoration: underline;
      text-decoration-color: var(--bronze);
      text-underline-offset: 3px;
    }
    .ed-body a:hover { color: var(--navy); }
    .ed-body strong { color: var(--ink); font-weight: 700; }

    /* Callout editorial */
    .article-callout {
      background: #F4F6F8;
      border-left: 4px solid var(--navy);
      border-radius: 0 8px 8px 0;
      padding: 1rem 1.25rem;
      margin: 1.5rem 0;
      color: var(--navy);
      font-size: 0.98rem;
    }
    .article-callout p { margin: 0; }

    /* Tabelas comparativas */
    .table-wrap {
      overflow-x: auto;
      margin: 1.65rem 0;
      border: 1px solid var(--border);
      border-radius: 10px;
    }
    .ed-body table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.93rem;
      min-width: 480px;
    }
    .ed-body thead {
      background: var(--navy);
      color: #FFFFFF;
    }
    .ed-body th {
      text-align: left;
      padding: 0.78rem 0.95rem;
      font-weight: 700;
      font-size: 0.84rem;
      letter-spacing: 0.02em;
    }
    .ed-body td {
      padding: 0.75rem 0.95rem;
      border-top: 1px solid var(--border);
      vertical-align: top;
      line-height: 1.55;
    }
    .ed-body tbody tr:nth-child(even) { background: #FAF9F6; }

    /* CTAs WhatsApp sobrios (OAB 205/2021) */
    .wa-cta-box {
      background: var(--wa-bg);
      border: 1px solid var(--wa-border);
      border-left: 5px solid var(--wa);
      border-radius: 12px;
      padding: 1.35rem 1.5rem;
      margin: 2.1rem 0;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 1rem 1.25rem;
    }
    .wa-cta-content { flex: 1 1 300px; }
    .wa-cta-kicker {
      font-size: 0.72rem;
      font-weight: 800;
      letter-spacing: 0.07em;
      text-transform: uppercase;
      color: var(--wa-dark);
      margin: 0 0 0.25rem;
    }
    .wa-cta-title {
      font-family: var(--font-serif);
      font-size: 1.18rem;
      font-weight: 700;
      color: var(--navy);
      margin: 0 0 0.3rem;
      line-height: 1.3;
    }
    .wa-cta-text {
      margin: 0;
      font-size: 0.91rem;
      color: #334155;
      line-height: 1.5;
    }
    .wa-cta-btn {
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      background: var(--wa);
      color: #FFFFFF !important;
      text-decoration: none !important;
      font-size: 0.9rem;
      font-weight: 700;
      padding: 0.72rem 1.2rem;
      border-radius: 8px;
      white-space: nowrap;
      transition: background 0.15s ease, transform 0.1s ease;
    }
    .wa-cta-btn:hover { background: var(--wa-dark); transform: translateY(-1px); }

    /* FAQ */
    .ed-faq-item {
      border-bottom: 1px solid var(--border);
      padding: 0.9rem 0;
    }
    .ed-faq-item:last-child { border-bottom: none; }
    .ed-faq-item h3 {
      margin: 0 0 0.4rem !important;
      font-size: 1.12rem !important;
      color: var(--ink) !important;
    }
    .ed-faq-item p { margin: 0 !important; font-size: 0.98rem; }

    /* Fontes */
    .ed-sources {
      margin-top: 2rem;
      padding-top: 1.25rem;
      border-top: 1px solid var(--border);
    }
    .ed-sources h2 { margin-top: 0 !important; font-size: 1.25rem !important; }
    .ed-sources ul { font-size: 0.9rem; color: var(--muted); }
    .ed-sources a { color: var(--bronze-dark); }

    /* Aviso informativo obrigatorio */
    .ed-disclaimer {
      font-size: 0.85rem;
      font-style: italic;
      color: var(--muted);
      background: #F8F7F4;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.9rem 1.1rem;
      margin: 1.75rem 0 0;
      line-height: 1.55;
    }

    /* Bio da autora */
    .ed-author-card {
      margin-top: 2.25rem;
      padding: 1.5rem;
      background: var(--bg-cream);
      border: 1px solid var(--border);
      border-top: 3px solid var(--bronze);
      border-radius: 10px;
      display: flex;
      gap: 1.15rem;
      align-items: flex-start;
    }
    .ed-author-avatar {
      width: 68px;
      height: 68px;
      border-radius: 50%;
      object-fit: cover;
      border: 2px solid var(--bronze);
      flex-shrink: 0;
    }
    .ed-author-label {
      font-size: 0.72rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--bronze-dark);
      margin-bottom: 0.2rem;
    }
    .ed-author-card h3 {
      font-family: var(--font-serif);
      font-size: 1.18rem;
      margin: 0 0 0.35rem;
      color: var(--ink);
    }
    .ed-author-card p {
      margin: 0;
      font-size: 0.9rem;
      line-height: 1.6;
      color: var(--body);
    }

    /* Artigos relacionados */
    .ed-related {
      max-width: 760px;
      margin: 2rem auto 0;
    }
    .ed-related h2 {
      font-family: var(--font-serif);
      font-size: 1.35rem;
      color: var(--ink);
      margin: 0 0 1rem;
    }
    .ed-related-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 1rem;
    }
    .ed-related-card {
      background: #FFFFFF;
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1.1rem 1.15rem;
      text-decoration: none;
      display: flex;
      flex-direction: column;
      gap: 0.45rem;
      transition: border-color 0.15s ease, transform 0.12s ease;
    }
    .ed-related-card:hover { border-color: var(--bronze); transform: translateY(-2px); }
    .ed-related-cat {
      font-size: 0.68rem;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.07em;
      color: var(--bronze-dark);
    }
    .ed-related-card h3 {
      font-family: var(--font-serif);
      font-size: 1rem;
      line-height: 1.32;
      color: var(--ink);
      margin: 0;
    }
    .ed-related-link {
      margin-top: auto;
      font-size: 0.8rem;
      font-weight: 600;
      color: var(--navy);
      display: inline-flex;
      align-items: center;
      gap: 0.28rem;
    }

    /* Rodape institucional */
    .ed-footer {
      background: var(--navy);
      color: #CBD5E1;
      border-top: 3px solid var(--bronze);
      padding: 2.75rem 1.25rem 2rem;
      font-size: 0.875rem;
    }
    .ed-footer-inner {
      max-width: 1120px;
      margin: 0 auto;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 2rem;
    }
    .ed-footer-brand {
      font-family: var(--font-serif);
      font-size: 1.25rem;
      font-weight: 700;
      color: #FFFFFF;
      margin-bottom: 0.5rem;
    }
    .ed-footer-brand span { color: var(--bronze); }
    .ed-footer h4 {
      color: #FFFFFF;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      margin: 0 0 0.75rem;
    }
    .ed-footer ul {
      list-style: none;
      margin: 0;
      padding: 0;
      display: grid;
      gap: 0.4rem;
    }
    .ed-footer a { color: #CBD5E1; text-decoration: none; }
    .ed-footer a:hover { color: var(--bronze); }
    .ed-footer-bottom {
      max-width: 1120px;
      margin: 2rem auto 0;
      padding-top: 1.25rem;
      border-top: 1px solid rgba(255, 255, 255, 0.12);
      font-size: 0.8rem;
      color: #94A3B8;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 0.5rem 1.5rem;
    }

    /* Botao flutuante WhatsApp (foco mobile) */
    .ed-wa-float {
      position: fixed;
      right: 16px;
      bottom: 16px;
      z-index: 850;
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      background: var(--wa);
      color: #FFFFFF;
      text-decoration: none;
      font-size: 0.86rem;
      font-weight: 700;
      padding: 0.72rem 1.05rem;
      border-radius: 999px;
      box-shadow: 0 8px 24px rgba(20, 28, 36, 0.22);
      transition: background 0.15s ease, transform 0.12s ease;
    }
    .ed-wa-float:hover { background: var(--wa-dark); transform: translateY(-2px); }

    /* Aviso discreto de cookies/privacidade */
    .ed-cookie-bar {
      position: fixed;
      left: 16px;
      bottom: 16px;
      max-width: 420px;
      background: var(--navy);
      color: #E2E8F0;
      border: 1px solid rgba(176, 141, 87, 0.45);
      border-radius: 10px;
      padding: 0.85rem 1rem;
      font-size: 0.8rem;
      line-height: 1.45;
      display: none;
      align-items: center;
      gap: 0.85rem;
      z-index: 950;
      box-shadow: 0 10px 30px rgba(0, 0, 0, 0.25);
    }
    .ed-cookie-bar.show { display: flex; }
    .ed-cookie-btn {
      background: var(--bronze);
      color: var(--navy);
      border: none;
      border-radius: 6px;
      padding: 0.4rem 0.78rem;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
      white-space: nowrap;
    }

    @media (max-width: 640px) {
      .ed-main { padding: 1rem 0.65rem 5rem; }
      .ed-card { padding: 1.5rem 1.15rem; border-radius: 10px; }
      .ed-author-card { flex-direction: column; align-items: flex-start; }
      .ed-wa-float span { display: inline; }
      .ed-cookie-bar { left: 10px; right: 10px; bottom: 72px; max-width: none; }
      .ed-nav a.hide-sm { display: none; }
    }
    """


def render_article_html(
    article: dict,
    date_iso: str,
    date_br: str,
    source_name: str,
    source_url: str,
    related_posts: list[dict],
) -> str:
    article_url = f"{DOMAIN}/blog/{article['slug']}.html"
    date_short = format_date_short_br(date_iso)

    # 1) Ancoras nos H2 + Sumario automatico ("Neste artigo")
    body_with_ids, toc_items = inject_h2_anchors(article["body_html"].strip())
    body_with_ids = wrap_tables_responsive(body_with_ids)

    # 2) WhatsApp links com titulo do artigo
    wa_msg = urllib.parse.quote(
        f"Olá, Marina! Li o artigo \"{article['title']}\" no seu site e gostaria de tirar uma dúvida sobre o meu caso."
    )
    wa_url = f"https://wa.me/{WA_NUMBER}?text={wa_msg}"
    share_msg = urllib.parse.quote(f"{article['title']} - {article_url}")
    share_url = f"https://api.whatsapp.com/send?text={share_msg}"

    # 3) Inserir CTA de WhatsApp no meio do artigo
    body_with_cta = inject_mid_article_cta(body_with_ids, wa_url)

    # 4) Tempo de leitura real
    read_time = compute_read_time(article)
    article["read_time"] = read_time

    # 5) Bloco "Em resumo"
    summary_html = ""
    if article.get("summary_bullets"):
        bullets = "\n".join(
            f"            <li>{html.escape(b)}</li>" for b in article["summary_bullets"]
        )
        summary_html = f"""          <section class="ed-summary" aria-label="Resumo do artigo">
            <p class="ed-summary-title">Em resumo</p>
            <ul>
{bullets}
            </ul>
          </section>"""

    # 6) FAQ HTML + extracao para JSON-LD
    faq_html = ""
    faq_items = article.get("faq") or []
    if faq_items:
        faq_blocks = []
        for item in faq_items:
            faq_blocks.append(
                f"""            <div class="ed-faq-item">
              <h3 id="{slugify(item['question'], max_len=64)}">{html.escape(item['question'])}</h3>
              <p>{html.escape(item['answer'])}</p>
            </div>"""
            )
        faq_html = (
            '\n          <section aria-labelledby="perguntas-frequentes">\n'
            '            <h2 id="perguntas-frequentes">Perguntas frequentes</h2>\n'
            + "\n".join(faq_blocks)
            + "\n          </section>"
        )
        toc_items.append(("perguntas-frequentes", "Perguntas frequentes"))
        faq_pairs_for_ld = parse_faq_from_html(faq_html)
    else:
        faq_pairs_for_ld = []

    # 7) Fontes
    sources_list = list(article.get("sources") or [])
    if source_name and source_url and not any(s.get("url") == source_url for s in sources_list):
        sources_list.append({"label": f"{source_name} (referência de pauta)", "url": source_url})
    sources_html = ""
    if sources_list:
        li_items = []
        for src in sources_list:
            lbl = html.escape(src["label"])
            surl = src.get("url", "").strip()
            if surl:
                li_items.append(
                    f'              <li><a href="{html.escape(surl)}" target="_blank" rel="noopener noreferrer">{lbl}</a></li>'
                )
            else:
                li_items.append(f"              <li>{lbl}</li>")
        sources_html = (
            '\n          <section class="ed-sources" aria-labelledby="fontes">\n'
            '            <h2 id="fontes">Fontes</h2>\n'
            "            <ul>\n"
            + "\n".join(li_items)
            + "\n            </ul>\n          </section>"
        )

    # 8) Montar Sumario "Neste artigo"
    toc_html = ""
    if len(toc_items) >= 2:
        toc_li = "\n".join(
            f'              <li><a href="#{aid}">{html.escape(label)}</a></li>'
            for aid, label in toc_items
        )
        toc_html = f"""          <nav class="ed-toc" aria-label="Sumário do artigo">
            <p class="ed-toc-title">Neste artigo</p>
            <ol>
{toc_li}
            </ol>
          </nav>"""

    # 9) Artigos relacionados
    related_html = ""
    if related_posts:
        rel_cards = []
        for p in related_posts:
            rel_cards.append(
                f"""        <a href="./{html.escape(p['slug'])}.html" class="ed-related-card">
          <span class="ed-related-cat">{html.escape(p.get('category', 'Direito'))}</span>
          <h3>{html.escape(p.get('title', 'Artigo'))}</h3>
          <span class="ed-related-link">Ler artigo {SVG_ARROW}</span>
        </a>"""
            )
        related_html = f"""    <section class="ed-related" aria-label="Artigos relacionados">
      <h2>Leia também</h2>
      <div class="ed-related-grid">
{chr(10).join(rel_cards)}
      </div>
    </section>"""

    # 10) JSON-LD estruturado (@graph: LegalService + Article + BreadcrumbList + FAQPage)
    graph: list[dict] = [
        {
            "@type": "LegalService",
            "@id": f"{DOMAIN}/#legalservice",
            "name": f"{AUTHOR_FULL} Advocacia",
            "url": f"{DOMAIN}/",
            "telephone": f"+{WA_NUMBER}",
            "email": EMAIL,
            "image": f"{DOMAIN}/assets/marina-real.jpg",
            "priceRange": "$$",
            "address": {
                "@type": "PostalAddress",
                "addressLocality": "Vilhena",
                "addressRegion": "RO",
                "addressCountry": "BR",
            },
            "areaServed": [
                {"@type": "City", "name": "Vilhena"},
                {"@type": "State", "name": "Rondônia"},
                {"@type": "Country", "name": "Brasil"},
            ],
            "founder": {
                "@type": "Person",
                "name": AUTHOR_FULL,
                "identifier": OAB,
                "jobTitle": "Advogada",
            },
        },
        {
            "@type": "Article",
            "headline": article["title"],
            "description": article["meta_description"],
            "articleSection": article["category"],
            "datePublished": date_iso,
            "dateModified": date_iso,
            "mainEntityOfPage": {"@type": "WebPage", "@id": article_url},
            "image": f"{DOMAIN}/assets/marina-real.jpg",
            "author": {
                "@type": "Person",
                "name": AUTHOR_FULL,
                "identifier": OAB,
                "jobTitle": "Advogada em Direito do Trabalho, Previdenciário e Civil",
                "url": f"{DOMAIN}/",
            },
            "publisher": {"@id": f"{DOMAIN}/#legalservice"},
            "keywords": ", ".join(article["keywords"]),
            "inLanguage": "pt-BR",
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Início", "item": f"{DOMAIN}/"},
                {"@type": "ListItem", "position": 2, "name": "Blog", "item": f"{DOMAIN}/blog/"},
                {
                    "@type": "ListItem",
                    "position": 3,
                    "name": article["category"],
                    "item": f"{DOMAIN}/blog/",
                },
                {"@type": "ListItem", "position": 4, "name": article["title"], "item": article_url},
            ],
        },
    ]
    if faq_pairs_for_ld:
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": pair["question"],
                        "acceptedAnswer": {"@type": "Answer", "text": pair["answer"]},
                    }
                    for pair in faq_pairs_for_ld
                ],
            }
        )

    json_ld = {"@context": "https://schema.org", "@graph": graph}

    safe_title = html.escape(article["title"])
    safe_meta_title = html.escape(article["meta_title"])
    safe_meta_desc = html.escape(article["meta_description"])
    safe_keywords = html.escape(", ".join(article["keywords"]))
    safe_cat = html.escape(article["category"])
    safe_excerpt = html.escape(article["excerpt"])
    safe_read_time = html.escape(read_time)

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
  <link rel="canonical" href="{article_url}" />
  <meta property="og:locale" content="pt_BR" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{safe_meta_title}" />
  <meta property="og:description" content="{safe_meta_desc}" />
  <meta property="og:url" content="{article_url}" />
  <meta property="og:image" content="{DOMAIN}/assets/marina-real.jpg" />
  <meta property="article:published_time" content="{date_iso}" />
  <meta property="article:modified_time" content="{date_iso}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{safe_meta_title}" />
  <meta name="twitter:description" content="{safe_meta_desc}" />
  <meta name="twitter:image" content="{DOMAIN}/assets/marina-real.jpg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;0,8..60,800;1,8..60,400&display=swap" rel="stylesheet" />
  <style>{build_article_styles()}
  </style>
  <script type="application/ld+json">
{json.dumps(json_ld, ensure_ascii=False, indent=2)}
  </script>
</head>
<body>
  <div class="read-progress" id="read-progress" aria-hidden="true"></div>

  <header class="ed-header">
    <div class="ed-header-inner">
      <a href="../" class="ed-brand">{AUTHOR_SHORT} <span>· Advocacia</span></a>
      <nav class="ed-nav" aria-label="Navegação principal">
        <a href="../" class="hide-sm">Início</a>
        <a href="./">Blog</a>
        <a href="../#areas" class="hide-sm">Áreas</a>
        <a href="../#sobre" class="hide-sm">Sobre</a>
        <a href="../#contato" class="ed-nav-cta">Contato</a>
      </nav>
    </div>
  </header>

  <main class="ed-main">
    <article class="ed-card">
      <div class="ed-measure">
        <nav class="ed-breadcrumb" aria-label="Trilha de navegação">
          <a href="../">Início</a>
          <span aria-hidden="true">/</span>
          <a href="./">Blog</a>
          <span aria-hidden="true">/</span>
          <span>{safe_cat}</span>
        </nav>

        <a href="./" class="ed-back">{SVG_ARROW_LEFT} Voltar para o blog</a>

        <div>
          <span class="ed-cat-badge">{safe_cat}</span>
        </div>

        <h1 class="ed-title">{safe_title}</h1>
        <p class="ed-lead">{safe_excerpt}</p>

        <div class="ed-byline">
          <div class="ed-byline-left">
            <span>Por <span class="ed-author-name">{AUTHOR_SHORT}</span> · {OAB}</span>
            <span class="ed-meta-item">{SVG_CALENDAR} <time datetime="{date_iso}">{date_short}</time></span>
            <span class="ed-meta-item">{SVG_CLOCK} {safe_read_time}</span>
          </div>
          <a href="{html.escape(share_url)}" target="_blank" rel="noopener noreferrer" class="ed-share-pill">
            {SVG_WA_SM}
            <span>Compartilhar</span>
          </a>
        </div>

{summary_html}

{toc_html}

        <div class="ed-body">
{body_with_cta.strip()}
{faq_html}
{sources_html}
        </div>

        <aside class="wa-cta-box" aria-label="Contato para dúvidas jurídicas">
          <div class="wa-cta-content">
            <p class="wa-cta-kicker">Orientação jurídica individualizada</p>
            <h3 class="wa-cta-title">Dúvida sobre o seu caso?</h3>
            <p class="wa-cta-text">Fale pelo WhatsApp com {AUTHOR_SHORT} ({OAB}). Atendimento presencial em Vilhena/RO e 100% online em todo o Brasil.</p>
          </div>
          <a href="{html.escape(wa_url)}" target="_blank" rel="noopener noreferrer" class="wa-cta-btn">
            {SVG_WA_SM}
            <span>Falar pelo WhatsApp</span>
          </a>
        </aside>

        <p class="ed-disclaimer">
          Este conteúdo tem caráter exclusivamente informativo e não substitui a análise jurídica individualizada do seu caso.
          Publicação em conformidade com o Provimento 205/2021 da OAB. Publicado em {date_br}.
        </p>

        <section class="ed-author-card" aria-label="Sobre a autora">
          <img src="../assets/marina-real.jpg" alt="{AUTHOR_FULL}" class="ed-author-avatar" width="68" height="68" loading="lazy" />
          <div>
            <div class="ed-author-label">Sobre a autora</div>
            <h3>{AUTHOR_FULL} · {OAB}</h3>
            <p>
              Advogada atuante desde fevereiro de 2022 em Direito do Trabalho (empregados e empresas),
              Direito Previdenciário (INSS) e Direito Civil. Bacharel em Direito pela AVEC (Vilhena/RO)
              e pós-graduada em Direito e Processo do Trabalho pela PUC-RS. Atendimento presencial em
              Vilhena/RO e Cone Sul (TRT-14) e 100% online em todo o Brasil.
            </p>
          </div>
        </section>
      </div>
    </article>

{related_html}
  </main>

  <footer class="ed-footer">
    <div class="ed-footer-inner">
      <div>
        <div class="ed-footer-brand">{AUTHOR_SHORT} <span>· Advocacia</span></div>
        <p style="margin:0 0 0.5rem;">Advocacia trabalhista, previdenciária e cível. Atendimento presencial em Vilhena/RO e 100% online em todo o Brasil.</p>
        <div style="color:var(--bronze); font-weight:600;">{OAB}</div>
      </div>
      <div>
        <h4>Navegação</h4>
        <ul>
          <li><a href="../">Início</a></li>
          <li><a href="./">Blog Jurídico</a></li>
          <li><a href="../#areas">Áreas de Atuação</a></li>
          <li><a href="../#sobre">Sobre</a></li>
          <li><a href="../#contato">Contato</a></li>
        </ul>
      </div>
      <div>
        <h4>Contato</h4>
        <ul>
          <li><a href="https://wa.me/{WA_NUMBER}" target="_blank" rel="noopener noreferrer">WhatsApp: {WA_DISPLAY}</a></li>
          <li><a href="mailto:{EMAIL}">{EMAIL}</a></li>
          <li>Vilhena/RO · Atendimento online no Brasil</li>
          <li><a href="{DOMAIN}/">marinaclaudinoadv.com.br</a></li>
        </ul>
      </div>
    </div>
    <div class="ed-footer-bottom">
      <span>© <span id="ed-year">2026</span> {AUTHOR_FULL}. Todos os direitos reservados.</span>
      <span>Este portal é informativo e não possui vínculo com o INSS ou órgãos governamentais.</span>
    </div>
  </footer>

  <a href="{html.escape(wa_url)}" target="_blank" rel="noopener noreferrer" class="ed-wa-float" aria-label="Falar pelo WhatsApp">
    {SVG_WA_LG}
    <span>WhatsApp</span>
  </a>

  <div class="ed-cookie-bar" id="ed-cookie-bar" role="dialog" aria-label="Aviso de privacidade e cookies">
    <span>Usamos cookies essenciais apenas para melhorar sua experiência de leitura neste portal informativo.</span>
    <button type="button" class="ed-cookie-btn" id="ed-cookie-ok">Entendi</button>
  </div>

  <script>
    (function () {{
      var bar = document.getElementById('read-progress');
      if (bar) {{
        window.addEventListener('scroll', function () {{
          var doc = document.documentElement;
          var total = doc.scrollHeight - doc.clientHeight;
          var pct = total > 0 ? Math.min(100, (window.scrollY / total) * 100) : 0;
          bar.style.width = pct.toFixed(2) + '%';
        }}, {{ passive: true }});
      }}
      var yr = document.getElementById('ed-year');
      if (yr) yr.textContent = String(new Date().getFullYear());
      var cBar = document.getElementById('ed-cookie-bar');
      var cBtn = document.getElementById('ed-cookie-ok');
      try {{
        if (cBar && !localStorage.getItem('mc_cookie_ok')) {{
          cBar.classList.add('show');
        }}
        if (cBtn && cBar) {{
          cBtn.addEventListener('click', function () {{
            localStorage.setItem('mc_cookie_ok', '1');
            cBar.classList.remove('show');
          }});
        }}
      }} catch (e) {{}}
    }})();
  </script>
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
            f"""          <a href="./{html.escape(p['slug'])}.html" class="blog-card reveal">
            <div class="blog-card-top">
              <span class="blog-tag">{html.escape(p.get('category', 'Direito'))}</span>
              <span class="blog-date">{SVG_CALENDAR} {html.escape(p.get('dateDisplay', ''))}</span>
            </div>
            <h2>{html.escape(p.get('title', ''))}</h2>
            <p>{html.escape(p.get('excerpt', ''))}</p>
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
        "#DireitoDoTrabalho #DireitoPrevidenciario #DireitoCivel #Vilhena #Rondonia\n"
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
    candidate = pick_candidate(items, posts)
    if not candidate:
        log("Nenhuma pauta nova disponivel hoje. Nada foi alterado.")
        return 0

    log(f"Pauta selecionada ({candidate['source']}): {candidate['title']}")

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

    related_posts = pick_related_posts(slug, article["category"], posts, limit=3)

    # Salvar pagina HTML do artigo
    article_html = render_article_html(
        article,
        date_iso=date_iso,
        date_br=date_br,
        source_name=candidate["source"],
        source_url=candidate["url"],
        related_posts=related_posts,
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

    log(f"Sucesso! Novo artigo publicado: blog/{slug}.html ({article.get('read_time')})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
