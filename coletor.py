"""RSS -> Issues do GitHub (pendentes) -> docs/news.json. Só biblioteca padrão."""
import os, re, json, html, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

FONTES = {
 "Salesforce Developers": "https://developer.salesforce.com/blogs/feed",
 "Salesforce Admins": "https://admin.salesforce.com/feed",
 "Salesforce Ben": "https://www.salesforceben.com/feed/",
 "GitHub Changelog": "https://github.blog/changelog/feed/",
 "VS Code": "https://code.visualstudio.com/feed.xml",
 "Notícias NTT DATA": "https://news.google.com/rss/search?q=%22NTT+DATA%22+intelig%C3%AAncia+artificial&hl=pt-BR&gl=BR&ceid=BR:pt-419",
}
# A ordem importa: vale a categoria com mais termos encontrados
CATEGORIAS = {
 "Agentforce e Salesforce AI": r"agentforce|einstein|salesforce ai|data 360",
 "Claude Code e desenvolvimento assistido": r"claude|vibe coding|agentforce vibes|codex",
 "GitHub Copilot e VS Code": r"copilot|vs code|visual studio code",
 "Harness e Agentes": r"harness|\bagents?\b|agentes|\bmcp\b|skills",
 "Context Engineering e RAG": r"context engineering|\brag\b|retrieval|grounding",
 "Evals, Guardrails e Observability": r"\bevals?\b|guardrail|observability|testing",
 "Automação e produtividade": r"automation|automa\w+|\bflows?\b|productivity|produtividade",
 "IA corporativa e NTT DATA": r"ntt data|enterprise ai|corporativ",
 "Documentação funcional e técnica": r"documentation|documenta\w+",
 "Integrações e arquitetura": r"\bapis?\b|integration|integra\w+|architect|arquitet",
 "Modelos de IA e mercado": r"\bmodels?\b|modelos?|\bgpt\b|\bllm",
}
CRITERIOS = {
 "Salesforce": r"salesforce|apex|\bflows?\b|agentforce",
 "Aplicação prática": r"how to|guide|tutorial|como |best practice",
 "Ferramenta ou funcionalidade nova": r"announc|introduc|launch|now available|\bnew\b|lança|novo",
 "Analistas e devs": r"admin|developer|analyst|desenvolvedor|analista",
 "Projetos corporativos": r"enterprise|security|governance|corporativ|segurança",
 "Documentação e produtividade": r"document|productivity|produtividade",
}
IA = r"\bai\b|\bia\b|agent|copilot|claude|einstein|\bllm|intelig"
LISTAS = ["Pendentes", "Aprovadas", "Descartadas"]
REPO, TOKEN = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]

def github(caminho, dados=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{caminho}",
        json.dumps(dados).encode() if dados else None,
        {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json", "User-Agent": "radar/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def cards():  # só os criados pelo robô, abertos e fechados
    pagina = 1
    while lote := github(f"issues?state=all&creator=github-actions%5Bbot%5D&per_page=100&page={pagina}"):
        yield from lote
        pagina += 1

def limpa(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(t or ""))).strip()

def chave(u):
    p = urllib.parse.urlsplit(u.strip())
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.startswith("utm_")]
    return p.netloc.lower().removeprefix("www.") + p.path.rstrip("/") + urllib.parse.urlencode(q)

def ler_feed(url):
    req = urllib.request.Request(url, headers={"User-Agent": "radar/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raiz = ET.fromstring(r.read())
    for e in raiz.iter():
        if e.tag.split("}")[-1] not in ("item", "entry"): continue
        c, link = {}, ""
        for f in e:
            nome = f.tag.split("}")[-1]
            if nome == "link":
                if f.get("rel") in (None, "alternate"): link = f.get("href") or f.text or ""
            else: c[nome] = f.text or ""
        data = c.get("pubDate") or c.get("published") or c.get("updated") or ""
        try: data = parsedate_to_datetime(data).date().isoformat()
        except (ValueError, TypeError): data = data[:10]
        resumo = limpa(c.get("description") or c.get("summary"))
        yield limpa(c.get("title")), link.strip(), data, resumo, limpa(c.get("encoded") or c.get("content")) or resumo

def main():
    vistos = set()
    for c in cards():  # histórico e duplicidade
        m = re.search(r"\*\*Link:\*\* (\S+)", c["body"] or "")
        if m: vistos.add(chave(m[1]))
        vistos.add(c["title"].lower())
    for fonte, url in FONTES.items():
        try:
            novos = 0
            for titulo, link, data, resumo, texto in ler_feed(url):
                t = (titulo + " " + texto).lower()
                if novos >= 5: break
                if not link.startswith("http") or not re.search(IA, t): continue
                if chave(link) in vistos or titulo.lower() in vistos: continue
                pontos = {k: len(re.findall(v, t)) for k, v in CATEGORIAS.items()}
                cat = max(pontos, key=pontos.get) if any(pontos.values()) else "Modelos de IA e mercado"
                crit = [k for k, v in CRITERIOS.items() if re.search(v, t)]
                rel = "Alta" if "Salesforce" in crit and len(crit) >= 3 else "Média" if len(crit) >= 2 else "Baixa"
                desc = (f"**Fonte:** {fonte}\n**Link:** {link}\n**Publicado:** {data}\n"
                        f"**Critérios:** {', '.join(crit) or 'revisar'}\n\n## Resumo\n{resumo[:300]}{'…' if len(resumo) > 300 else ''}")
                github("issues", {"title": titulo, "body": desc[:60000], "labels": [cat, "Relevância: " + rel]})
                time.sleep(2)
                vistos.update([chave(link), titulo.lower()]); novos += 1
            print(fonte, novos, "novos")
        except Exception as e:
            print("FALHOU", fonte, type(e).__name__)
    saida = []
    for c in cards():
        labels = [l["name"] for l in c["labels"]]
        if "descartada" in labels: continue
        status = "Aprovada" if "aprovada" in labels else "Pendente"
        if status == "Pendente" and c["state"] == "closed": continue
        d = (c["body"] or "").replace("\r", "")
        campo = lambda n: (re.search(rf"\*\*{n}:\*\* (.*)", d) or [0, ""])[1]
        resumo = re.search(r"## Resumo\n(.*?)(\n## |$)", d, re.S)
        saida.append(dict(titulo=c["title"], status=status, fonte=campo("Fonte"), link=campo("Link"),
            data=campo("Publicado"), resumo=resumo[1].strip() if resumo else "",
            categoria=next((l for l in labels if l in CATEGORIAS), "Outras"),
            relevancia=next((l.split(": ")[1] for l in labels if l.startswith("Relevância: ")), "Baixa")))
    json.dump(saida, open("docs/news.json", "w", encoding="utf-8"), ensure_ascii=False)

main()
