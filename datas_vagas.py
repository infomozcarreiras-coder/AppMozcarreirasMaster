"""Acrescenta "publicado" e "validade" (AAAA-MM-DD) a cada vaga do vagas.json.
Uso: python datas_vagas.py vagas.json   (correr depois da recolha dos links)
Só grava datas que estejam escritas na página do anúncio."""
import concurrent.futures as cf, datetime as dt, html, json, re, sys, unicodedata, urllib.request

MESES = "janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro".split()
DATA = r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{1,2}\s+de\s+[a-z]+\s+(?:de\s+)?\d{4}|[a-z]+\s+\d{1,2},\s*\d{4})"

def iso(t):
    t = t.strip()
    try:
        if m := re.match(r"(\d{4})-(\d{2})-(\d{2})", t):
            a, me, d = map(int, m.groups())
        elif m := re.match(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t):
            d, me, a = map(int, m.groups())
        elif m := re.match(r"(\d{1,2})\s+de\s+([a-z]+)\s+(?:de\s+)?(\d{4})", t):
            d, me, a = int(m[1]), MESES.index(m[2]) + 1, int(m[3])
        elif m := re.match(r"([a-z]+)\s+(\d{1,2}),\s*(\d{4})", t):
            d, me, a = int(m[2]), MESES.index(m[1]) + 1, int(m[3])
        else:
            return None
        return dt.date(a, me, d).isoformat()
    except ValueError:
        return None

def datas(pagina):
    def campo(*padroes):
        for p in padroes:
            if m := re.search(p, pagina, re.I):
                if r := iso(m[1].lower()):
                    return r
    pub = campo(r'"datePosted"\s*:\s*"([^"]+)"',
                r'article:published_time["\']\s+content=["\']([^"\']+)',
                r'"datePublished"\s*:\s*"([^"]+)"')
    val = campo(r'"validThrough"\s*:\s*"([^"]+)"')
    texto = re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", pagina, flags=re.S | re.I)
    texto = unicodedata.normalize("NFD", html.unescape(texto).lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    def no_texto(palavras):
        for m in re.finditer(r"\b(?:" + palavras + r")\b[\s:]*(?:de candidaturas?[\s:]*)?(?:ate[\s:]*)?" + DATA, texto):
            if r := iso(m[1]):
                return r
    return (pub or no_texto("publicado(?: em)?"),
            val or no_texto("validade|valido|prazo|data limite|expira(?: em| a)?"))

def processar(v):
    # alguns sites (ex.: MMO) já trazem o prazo no título recolhido
    if m := re.search(r"Prazo\s*(\d{1,2}/\d{1,2}/\d{4})", v["titulo"]):
        v["validade"] = iso(m[1])
    v["titulo"] = re.sub(r"\s*(?:Há \d+ (?:dias?|horas?))?\s*(?:Prazo \S+?)?\s*Ver vaga$", "", v["titulo"])
    try:
        req = urllib.request.Request(v["link"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            pub, val = datas(r.read().decode("utf-8", "replace"))
    except Exception as e:
        print("Falhou:", v["link"], e)
        return
    if pub: v["publicado"] = pub
    if val: v["validade"] = val

def main(ficheiro):
    with open(ficheiro, encoding="utf-8") as f:
        d = json.load(f)
    vagas = [v for site in d["sites"] for v in site["vagas"]]
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(processar, vagas))
    for site in d["sites"]:
        n = sum(1 for v in site["vagas"] if v.get("validade"))
        print(f'{site["nome"]}: {n} de {len(site["vagas"])} com data de validade')
    with open(ficheiro, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main(sys.argv[1])
