#!/usr/bin/env python3
"""Publicador automatico diario do blog juridico de Marina Claudino Alcantara (OAB/RO 11.938).

Usa apenas a biblioteca padrao do Python 3 (nao precisa instalar nada no GitHub Actions).
Mantem 100% de compatibilidade com:
  - blog/<slug>.html (visual editorial azul-marinho #0B1A2E, creme #FAF8F3 e dourado #C8A24A)
  - blog/posts.json (mais recente primeiro)
  - blog/index.html (insere o card estatico novo no topo e atualiza o Schema.org)
  - sitemap.xml (adiciona a URL nova)
  - linkedin/ultimo-post.txt (legenda natural pronta para o LinkedIn)

Se GEMINI_API_KEY nao estiver configurada ou ocorrer erro de rede/limite, registra
o motivo com seguranca e encerra com codigo 0 para nunca quebrar o site.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import random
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
ADDRESS = "Rua Dom Pedro I, nº 338, Sala 2, Centro, Vilhena/RO"
MODEL_NAME = "gemini-2.5-flash"

# Feeds RSS publicos e gratuitos (fontes brasileiras confiaveis com fallback)
RSS_FEEDS = [
    (
        "Agência Brasil Justiça",
        "https://agenciabrasil.ebc.com.br/rss/justica/feed.xml",
    ),
    (
        "Agência Brasil Economia",
        "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml",
    ),
    (
        "Google News TST e CLT",
        "https://news.google.com/rss/search?q=%22TST%22+OR+%22Direito+do+Trabalho%22+OR+%22CLT%22&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
    (
        "Google News INSS e Previdência",
        "https://news.google.com/rss/search?q=%22INSS%22+OR+%22previd%C3%AAncia%22+OR+%22aux%C3%ADlio-doen%C3%A7a%22+OR+%22BPC%22&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
    (
        "Google News TRT-14 e Rondônia",
        "https://news.google.com/rss/search?q=%22TRT-14%22+OR+%22TRT+14%22+%22Rond%C3%B4nia%22+trabalhista&hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ),
]

# Pautas perenes estrategicas caso todos os feeds estejam indisponiveis ou ja usados no dia
EVERGREEN_TOPICS = [
    {
        "source": "Pauta estratégica do escritório",
        "title": "Rescisão indireta: quando a falta grave da empresa autoriza sair sem perder as verbas",
        "url": "",
        "snippet": (
            "Atraso reiterado de salário, ausência de depósitos de FGTS, rigor excessivo e "
            "descumprimento do contrato podem fundamentar a rescisão indireta prevista no "
            "artigo 483 da CLT. Explique os requisitos, as provas necessárias e o que muda na prática."
        ),
        "category": "Direito do Trabalho",
    },
    {
        "source": "Pauta estratégica do escritório",
        "title": "Auxílio por incapacidade temporária negado pelo INSS: o que conferir no laudo e no CNIS",
        "url": "",
        "snippet": (
            "Muitos segurados têm o pedido negado não por falta de doença, mas porque o atestado "
            "não descreve a limitação funcional para o trabalho ou há pendência no CNIS. "
            "Explique o que prevê a Lei 8.213/91, o prazo de recurso e os documentos decisivos."
        ),
        "category": "Direito Previdenciário",
    },
    {
        "source": "Pauta estratégica do escritório",
        "title": "Vínculo de emprego sem carteira assinada: como comprovar e quais direitos podem ser cobrados",
        "url": "",
        "snippet": (
            "Quem trabalha com pessoalidade, habitualidade, onerosidade e subordinação (artigo 3º "
            "da CLT) pode ter direito ao reconhecimento do vínculo, com reflexos em férias, 13º, "
            "FGTS e até na contagem do tempo de contribuição do INSS."
        ),
        "category": "Direito do Trabalho",
    },
    {
        "source": "Pauta estratégica do escritório",
        "title": "Pensão por morte no INSS: quem tem direito, documentos exigidos e cuidados com a união estável",
        "url": "",
        "snippet": (
            "Entenda as classes de dependentes da Lei 8.213/91 (artigo 16), como funciona a "
            "comprovação da união estável e por que o prazo para requerer o benefício faz "
            "diferença na data de início do pagamento."
        ),
        "category": "Direito Previdenciário",
    },
    {
        "source": "Pauta estratégica do escritório",
        "title": "Horas extras e controle de ponto: o que o trabalhador precisa conferir todo mês no contracheque",
        "url": "",
        "snippet": (
            "Banco de horas sem validade, intervalo intrajornada cortado e trabalho fora do horário "
            "contratual geram diferenças salariais relevantes. Explique os artigos 58, 59 e 71 da "
            "CLT e como guardar provas simples no dia a dia."
        ),
        "category": "Direito do Trabalho",
    },
    {
        "source": "Pauta estratégica do escritório",
        "title": "BPC/LOAS: quem pode receber e por que a renda por pessoa nem sempre encerra a análise",
        "url": "",
        "snippet": (
            "O benefício assistencial da Lei 8.742/93 (LOAS) exige avaliação de idade ou deficiência "
            "e da vulnerabilidade socioeconômica. Explique quais despesas e benefícios podem ser "
            "discutidos na análise e a importância do CadÚnico atualizado."
        ),
        "category": "Direito Previdenciário",
    },
]

TOPIC_KEYWORDS = (
    "trabalh",
    "tst",
    "trt",
    "clt",
    "empreg",
    "salár",
    "salar",
    "rescis",
    "gestante",
    "maternidade",
    "insalubr",
    "periculos",
    "acidente de trabalho",
    "doença ocupacional",
    "hora extra",
    "jornada",
    "5x2",
    "ec 141",
    "fgts",
    "inss",
    "aposentad",
    "previd",
    "bpc",
    "loas",
    "pensão por morte",
    "auxílio",
    "cnis",
    "stf",
    "stj",
    "indeniza",
    "consumidor",
)

AI_CLICHES = [
    "no cenário atual",
    "é fundamental destacar",
    "vale ressaltar",
    "nesse contexto",
    "em suma",
    "diante do exposto",
    "navegar por",
    "navegar pelos",
    "em um mundo cada vez mais",
    "cumpre salientar",
    "imperativo destacar",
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

SVG_MENU = (
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<line x1="4" x2="20" y1="12" y2="12"/><line x1="4" x2="20" y1="6" y2="6"/>'
    '<line x1="4" x2="20" y1="18" y2="18"/></svg>'
)
SVG_ARROW = (
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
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


def sanitize_text(text: str) -> str:
    """Remove travessoes (em-dash/en-dash) e limpa espacos duplicados."""
    cleaned = text.replace("\u2014", ", ").replace("\u2013", " a ")
    cleaned = re.sub(r"\s+,", ",", cleaned)
    cleaned = re.sub(r",\s*,+", ",", cleaned)
    cleaned = re.sub(r"\(\s*,\s*", "(", cleaned)
    cleaned = re.sub(r"\s*,\s*\)", ")", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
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


def estimate_read_time(html_body: str) -> str:
    words = len(re.sub(r"<[^>]+>", " ", html_body).split())
    minutes = max(4, round(words / 200))
    return f"{minutes} min de leitura"


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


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
    """Busca noticias reais nos feeds RSS usando apenas stdlib do Python."""
    items: list[dict] = []
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (compatible; MarinaClaudinoBlogBot/2.0; "
            f"+{DOMAIN}/)"
        )
    }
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
                pub_date = (item.findtext("pubDate") or "").strip()
                if len(title) < 22 or not link.startswith(("http://", "https://")):
                    continue
                items.append(
                    {
                        "source": source_name,
                        "title": sanitize_text(title),
                        "url": link,
                        "snippet": sanitize_text(desc)[:900],
                        "pub_date": pub_date,
                    }
                )
                count += 1
                if count >= 12:
                    break
            log(f"Feed '{source_name}': {count} noticias lidas.")
        except Exception as exc:
            log(f"Aviso ao ler feed '{source_name}': {exc}")
    return items


def pick_candidate(items: list[dict], existing_posts: list[dict]) -> dict:
    """Escolhe uma noticia recente ainda nao publicada, ou uma pauta perene segura."""
    used_urls = {p.get("source_url", "") for p in existing_posts if p.get("source_url")}
    used_slugs = {p.get("slug", "") for p in existing_posts}
    used_titles = {p.get("title", "").lower().strip() for p in existing_posts}

    relevant = []
    for item in items:
        if item["url"] in used_urls:
            continue
        if item["title"].lower().strip() in used_titles:
            continue
        if slugify(item["title"]) in used_slugs:
            continue
        blob = (item["title"] + " " + item["snippet"]).lower()
        if any(kw in blob for kw in TOPIC_KEYWORDS):
            relevant.append(item)

    if relevant:
        return relevant[0]

    # Fallback para pauta perene ainda nao publicada
    for topic in EVERGREEN_TOPICS:
        if slugify(topic["title"]) not in used_slugs and topic["title"].lower() not in used_titles:
            return dict(topic)

    return dict(random.choice(EVERGREEN_TOPICS))


def call_gemini(api_key: str, candidate: dict) -> dict:
    has_source_url = bool(candidate.get("url"))
    source_block = (
        f"FONTE: {candidate['source']}\n"
        f"TITULO ORIGINAL: {candidate['title']}\n"
        f"DATA DE PUBLICACAO NO FEED: {candidate.get('pub_date', 'recente')}\n"
        f"LINK DA FONTE: {candidate['url']}\n"
        f"RESUMO DA NOTICIA: {candidate['snippet']}\n"
        if has_source_url
        else (
            f"PAUTA PERENE DO ESCRITORIO: {candidate['title']}\n"
            f"DIRETRIZ: {candidate['snippet']}\n"
            "(Artigo sem noticia especifica do dia; nao invente noticia nem fato recente.)\n"
        )
    )

    system_prompt = (
        f"Voce e {AUTHOR_FULL} ({OAB}), advogada trabalhista e previdenciaria com "
        "escritorio em Vilhena/RO (atendendo todo o Cone Sul de Rondonia, area do TRT-14) "
        "e atendimento 100% online em todo o Brasil.\n\n"
        "VOZ E ESTILO (ANTI-CARA DE IA):\n"
        "Escreva de forma acolhedora, firme, direta e didatica, como uma advogada "
        "experiente explicando uma duvida real para o cliente na mesa do escritorio. "
        "Priorize prosa fluida e paragrafos bem dosados (2 a 4 linhas cada). "
        "Evite excesso de listas com bullet points mecanicos.\n\n"
        "PROIBICOES ABSOLUTAS:\n"
        "1. ZERO travessoes (nunca use '—' nem '–'). Use virgula, ponto, parenteses ou dois-pontos.\n"
        "2. ZERO cliches de IA: nao use 'no cenario atual', 'e fundamental destacar', "
        "'vale ressaltar', 'nesse contexto', 'em suma', 'diante do exposto', 'navegar', "
        "'em um mundo cada vez mais', 'cumpre salientar' ou 'imperativo destacar'.\n"
        "3. ZERO promessas de resultado, sensacionalismo ou linguagem apelativa "
        "(cumprimento rigoroso do Provimento 205/2021 da OAB).\n"
        "4. ZERO placeholders entre colchetes.\n"
        "5. ZERO emojis.\n\n"
        "REGRA RIGIDA DE VERACIDADE:\n"
        "Nunca invente numeros de processo, nomes de ministros, valores monetarios, "
        "datas de julgamento ou fatos que nao estejam literalmente na noticia fornecida. "
        "Cite apenas artigos de lei consolidados e reais (CLT, CF/88, Lei 8.213/91, "
        "Lei 8.742/93, Lei 8.036/90, Codigo Civil, NR-15) ou o que constar na fonte. "
        "Na duvida sobre um numero especifico, explique a regra sem inventar o numero.\n\n"
        "Responda SOMENTE com um objeto JSON valido."
    )

    user_prompt = (
        "Redija um artigo completo e aprofundado (entre 950 e 1.300 palavras no body_html) "
        "a partir do insumo abaixo:\n\n"
        f"{source_block}\n"
        "ESTRUTURA OBRIGATORIA DO ARTIGO (use apenas tags HTML <p>, <h2>, <h3>, <ul>, <li>, "
        "<strong>, <em> e <div class=\"article-callout\"><p>...</p></div>):\n"
        "1. Gancho realista logo nos dois primeiros paragrafos, mostrando por que o tema "
        "afeta o bolso, a saude ou o trabalho do leitor.\n"
        "2. Explicacao juridica clara e aprofundada, citando os artigos exatos da lei aplicavel "
        "(sem juridiques vazio).\n"
        "3. O que fazer na pratica: prazos, direitos, excecoes e quais provas/documentos "
        "concretos o trabalhador, segurado ou empresa deve guardar (em prosa fluida, "
        "recorrendo a uma pequena lista apenas onde ajudar de verdade).\n"
        "4. Secao <h2>Perguntas frequentes</h2> com 3 ou 4 perguntas em <h3> que clientes "
        "realmente mandam no WhatsApp, respondidas de forma direta e honesta.\n"
        "5. Encerramento discreto e etico em <div class=\"article-callout\"><p>...</p></div> "
        "lembrando que cada caso precisa de analise individualizada e mencionando o atendimento "
        "em Vilhena, Cone Sul de Rondonia e online para todo o Brasil.\n\n"
        "Retorne apenas um JSON valido com exatamente estas chaves:\n"
        "{\n"
        '  "title": "Titulo claro e direto de 55 a 80 caracteres, sem travessoes",\n'
        '  "slug": "slug-amigavel-sem-acentos-ate-65-caracteres",\n'
        '  "category": "Direito do Trabalho | Direito Previdenciário | Direito Civil",\n'
        '  "excerpt": "Resumo convidativo de 150 a 210 caracteres, sem travessoes",\n'
        '  "meta_title": "Titulo SEO de ate 62 caracteres | Marina Claudino",\n'
        '  "meta_description": "Meta description clara de 140 a 160 caracteres",\n'
        '  "keywords": ["termo 1", "termo 2", "termo 3", "advogada trabalhista Vilhena", "advogada previdenciária online"],\n'
        '  "body_html": "HTML completo do artigo (950 a 1300 palavras), sem tag <h1> e sem travessoes",\n'
        '  "linkedin_caption": "Legenda natural para o LinkedIn com gancho forte nas 2 primeiras linhas, 2 ou 3 paragrafos curtos sem cara de IA, sem travessoes e sem promessa de resultado"\n'
        "}"
    )

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.55,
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

    raw_text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
    raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text, flags=re.IGNORECASE)
    raw_text = re.sub(r"\s*```$", "", raw_text)
    parsed = json.loads(raw_text)

    if not parsed.get("title") or not parsed.get("body_html"):
        raise ValueError("Resposta do Gemini sem title ou body_html.")

    # Higienizacao de travessoes em todos os campos textuais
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
            parsed[key] = sanitize_text(parsed[key])

    # Remove eventuais placeholders residuais entre colchetes que nao sejam texto juridico
    lower_body = parsed["body_html"].lower()
    for cliche in AI_CLICHES:
        if cliche in lower_body:
            log(f"Aviso editorial: cliche '{cliche}' detectado no rascunho.")

    valid_categories = ("Direito do Trabalho", "Direito Previdenciário", "Direito Civil")
    if parsed.get("category") not in valid_categories:
        parsed["category"] = candidate.get("category") or "Direito do Trabalho"

    if not isinstance(parsed.get("keywords"), list):
        parsed["keywords"] = ["Direito do Trabalho", "Vilhena RO", "advogada online Brasil"]
    else:
        parsed["keywords"] = [sanitize_text(str(k)) for k in parsed["keywords"] if str(k).strip()]

    parsed["slug"] = slugify(parsed.get("slug") or parsed["title"])
    parsed["read_time"] = estimate_read_time(parsed["body_html"])
    return parsed


def render_article_html(
    article: dict,
    date_iso: str,
    date_br: str,
    source_name: str,
    source_url: str,
) -> str:
    url = f"{DOMAIN}/blog/{article['slug']}.html"
    art_json_ld = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": article["title"],
        "description": article["meta_description"],
        "datePublished": date_iso,
        "dateModified": date_iso,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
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
    safe_read_time = html.escape(article["read_time"])

    source_note = ""
    if source_url:
        safe_src_name = html.escape(source_name)
        safe_src_url = html.escape(source_url)
        source_note = (
            f' Referência pública de notícia consultada ({safe_src_name}: '
            f'<a href="{safe_src_url}" target="_blank" rel="noopener noreferrer">ler fonte original</a>).'
        )

    wa_msg = urllib.parse.quote(
        f"Olá Marina, li o artigo sobre '{article['title']}' no seu blog e gostaria de tirar uma dúvida."
    )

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
  <link rel="canonical" href="{url}" />
  <meta property="og:locale" content="pt_BR" />
  <meta property="og:type" content="article" />
  <meta property="og:title" content="{safe_meta_title}" />
  <meta property="og:description" content="{safe_meta_desc}" />
  <meta property="og:url" content="{url}" />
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
        <a href="../#trabalhista" class="nav-link">Trabalhista</a>
        <a href="../#previdenciario" class="nav-link">Previdenciário</a>
        <a href="../#empresas" class="nav-link">Empresas</a>
        <a href="./" class="nav-link active">Notícias</a>
        <a href="../#sobre" class="nav-link">Sobre</a>
      </nav>
      <button id="menu-toggle" class="menu-toggle" aria-label="Abrir menu" aria-expanded="false">{SVG_MENU}</button>
    </div>
    <div id="mobile-menu" class="mobile-menu">
      <a href="../#trabalhista" class="m-link">Trabalhista</a>
      <a href="../#previdenciario" class="m-link">Previdenciário</a>
      <a href="../#empresas" class="m-link">Empresas</a>
      <a href="./" class="m-link">Notícias</a>
      <a href="../#sobre" class="m-link">Sobre</a>
      <a href="../#contato" class="m-link">Contato</a>
    </div>
  </header>

  <main class="article-main">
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
          <a href="https://wa.me/{WA_NUMBER}?text={wa_msg}" target="_blank" rel="noopener noreferrer" class="btn-primary-gold" style="padding:0.75rem 1.5rem; font-size:0.9375rem;">
            Conversar no WhatsApp {SVG_ARROW}
          </a>
        </div>
      </div>

      <p class="article-disclaimer">
        Aviso legal: este artigo possui finalidade exclusivamente informativa e educativa, nos termos do
        Provimento nº 205/2021 da OAB.{source_note} As informações apresentadas não substituem consulta
        jurídica individualizada e não representam promessa ou garantia de resultado.
      </p>
    </article>
  </main>

  <footer class="site-footer">
    <div class="container">
      <div class="footer-grid">
        <div>
          <div class="footer-brand">Marina <span class="text-gold">Claudino</span></div>
          <p class="footer-desc">{AUTHOR_FULL}: advocacia trabalhista, previdenciária e cível. {ADDRESS}. Atendimento 100% online em todo o Brasil.</p>
          <div class="text-gold" style="font-size:0.875rem;">{OAB}</div>
        </div>
        <div>
          <div class="footer-heading">Navegação</div>
          <ul class="footer-list">
            <li><a href="../#trabalhista">Trabalhista</a></li>
            <li><a href="../#previdenciario">Previdenciário</a></li>
            <li><a href="../#empresas">Empresas</a></li>
            <li><a href="./">Notícias</a></li>
            <li><a href="../#sobre">Sobre</a></li>
          </ul>
        </div>
        <div>
          <div class="footer-heading">Contato</div>
          <ul class="footer-list">
            <li><a href="https://wa.me/{WA_NUMBER}" target="_blank" rel="noopener noreferrer">{WA_DISPLAY}</a></li>
            <li><a href="mailto:{EMAIL}">{EMAIL}</a></li>
            <li>Vilhena/RO e online em todo o Brasil</li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <div>© <span id="footer-year">2026</span> {AUTHOR_FULL}. Todos os direitos reservados.</div>
        <div>Conteúdo informativo, nos termos do Provimento nº 205/2021 da OAB.</div>
      </div>
    </div>
  </footer>

  <a href="https://wa.me/{WA_NUMBER}?text=Ol%C3%A1%20Marina%2C%20gostaria%20de%20uma%20consulta." target="_blank" rel="noopener noreferrer" aria-label="Falar no WhatsApp" class="wa-float">
    <span class="wa-ping" aria-hidden="true"></span>
    {SVG_WA}
  </a>

  <script src="../script.js"></script>
</body>
</html>
"""


def build_card_html(post: dict) -> str:
    return (
        f'          <a href="./{post["slug"]}.html" class="blog-card reveal">\n'
        '            <div class="blog-card-top">\n'
        f'              <span class="blog-tag">{html.escape(post["category"])}</span>\n'
        f'              <span class="blog-date">{SVG_CALENDAR} {html.escape(post["dateDisplay"])}</span>\n'
        "            </div>\n"
        f'            <h2>{html.escape(post["title"])}</h2>\n'
        f'            <p>{html.escape(post["excerpt"])}</p>\n'
        f'            <span class="card-link">Ler artigo {SVG_ARROW}</span>\n'
        "          </a>"
    )


def update_blog_index(posts: list[dict]) -> None:
    """Atualiza os cards estaticos e o Schema.org Blog em blog/index.html."""
    if not BLOG_INDEX.exists():
        log("blog/index.html nao encontrado; pulando atualizacao.")
        return

    content = BLOG_INDEX.read_text(encoding="utf-8")
    cards_block = "\n".join(build_card_html(p) for p in posts)

    start_marker = "<!-- BLOG_CARDS_START -->"
    end_marker = "<!-- BLOG_CARDS_END -->"

    if start_marker in content and end_marker in content:
        before = content.split(start_marker, 1)[0]
        after = content.split(end_marker, 1)[1]
        content = f"{before}{start_marker}\n{cards_block}\n{end_marker}{after}"
    else:
        # Fallback seguro caso os marcadores tenham sido removidos em edicao manual
        pattern = r'(<div class="blog-grid"[^>]*>)(.*?)(</div>\s*</div>\s*</main>)'
        match = re.search(pattern, content, flags=re.S)
        if match:
            content = (
                content[: match.start(2)]
                + f"\n{start_marker}\n{cards_block}\n{end_marker}\n      "
                + content[match.end(2) :]
            )
        else:
            log("Aviso: area de cards nao localizada em blog/index.html.")

    # Atualiza tambem o bloco JSON-LD do Blog em blog/index.html
    ld_pattern = r'(<script type="application/ld\+json">)(.*?)(</script>)'
    ld_match = re.search(ld_pattern, content, flags=re.S)
    if ld_match:
        blog_json_ld = {
            "@context": "https://schema.org",
            "@type": "Blog",
            "name": "Blog Jurídico Marina Claudino",
            "url": f"{DOMAIN}/blog/",
            "description": (
                "Artigos informativos sobre Direito do Trabalho, Previdenciário (INSS) "
                "e Civil em Vilhena, Cone Sul de Rondônia e todo o Brasil."
            ),
            "publisher": {
                "@type": "Person",
                "name": AUTHOR_FULL,
                "identifier": OAB,
            },
            "blogPost": [
                {
                    "@type": "BlogPosting",
                    "headline": p["title"],
                    "description": p["excerpt"],
                    "datePublished": p["datePublished"],
                    "url": f"{DOMAIN}/blog/{p['slug']}.html",
                    "author": {
                        "@type": "Person",
                        "name": AUTHOR_FULL,
                        "identifier": OAB,
                    },
                }
                for p in posts[:20]
            ],
        }
        content = (
            content[: ld_match.start(2)]
            + "\n"
            + json.dumps(blog_json_ld, ensure_ascii=False, indent=2)
            + "\n  "
            + content[ld_match.end(2) :]
        )

    BLOG_INDEX.write_text(content, encoding="utf-8")


def update_sitemap(new_url: str, date_iso: str) -> None:
    if not SITEMAP_XML.exists():
        return
    xml_text = SITEMAP_XML.read_text(encoding="utf-8")
    if new_url in xml_text:
        return
    entry = (
        "  <url>\n"
        f"    <loc>{new_url}</loc>\n"
        f"    <lastmod>{date_iso}</lastmod>\n"
        "    <changefreq>monthly</changefreq>\n"
        "    <priority>0.8</priority>\n"
        "  </url>\n"
        "</urlset>"
    )
    xml_text = xml_text.replace("</urlset>", entry, 1)
    SITEMAP_XML.write_text(xml_text, encoding="utf-8")


def write_linkedin_caption(article: dict, article_url: str) -> None:
    LINKEDIN_FILE.parent.mkdir(parents=True, exist_ok=True)
    caption = sanitize_text(
        article.get("linkedin_caption")
        or (
            f"{article['title']}\n\n"
            f"{article['excerpt']}\n\n"
            "No blog do escritório expliquei o que a lei prevê e quais documentos "
            "ajudam na hora de avaliar cada situação."
        )
    )
    hashtags = "#DireitoDoTrabalho #DireitoPrevidenciario #Vilhena #Rondonia #DireitosTrabalhistas"
    if "previd" in article["category"].lower():
        hashtags = "#DireitoPrevidenciario #INSS #Vilhena #Rondonia #Aposentadoria"
    elif "civil" in article["category"].lower():
        hashtags = "#DireitoCivil #Contratos #Vilhena #Rondonia #DireitoDoConsumidor"

    output = (
        f"{caption}\n\n"
        f"Leia o artigo completo: {article_url}\n\n"
        "Conteúdo informativo, nos termos do Provimento nº 205/2021 da OAB.\n"
        f"{AUTHOR_FULL} | {OAB}\n"
        f"{hashtags}\n"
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

    # 1. Salvar pagina HTML do artigo
    article_html = render_article_html(
        article,
        date_iso=date_iso,
        date_br=date_br,
        source_name=candidate["source"],
        source_url=candidate.get("url", ""),
    )
    (BLOG_DIR / f"{slug}.html").write_text(article_html, encoding="utf-8")

    # 2. Atualizar blog/posts.json (mais recente primeiro)
    new_entry = {
        "slug": slug,
        "url": article_url,
        "title": article["title"],
        "excerpt": article["excerpt"],
        "category": article["category"],
        "datePublished": date_iso,
        "dateDisplay": date_br,
        "readTime": article["read_time"],
        "keywords": article["keywords"],
    }
    if candidate.get("url"):
        new_entry["source_url"] = candidate["url"]
    posts.insert(0, new_entry)
    data["posts"] = posts
    data["updated_at"] = date_iso
    POSTS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    # 3. Atualizar cards estaticos e JSON-LD em blog/index.html
    update_blog_index(posts)

    # 4. Atualizar sitemap.xml
    update_sitemap(article_url, date_iso)

    # 5. Atualizar legenda do LinkedIn
    write_linkedin_caption(article, article_url)

    log(f"Sucesso! Novo artigo publicado em blog/{slug}.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
