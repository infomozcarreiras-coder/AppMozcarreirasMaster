"""Acrescenta "publicado" e "validade" (AAAA-MM-DD) a cada vaga do vagas.json.
Uso: python datas_vagas.py vagas.json   (correr depois da recolha dos links)
Só grava datas que estejam escritas na página do anúncio."""
import concurrent.futures as cf, datetime as dt, html, html.parser, json, re, subprocess, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request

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
    val = val or no_texto("validade|valido|prazo|data limite|expira(?: em| a)?")
    # frases corridas: "o prazo termina às 15h30 de 5 de Janeiro", "envie ... até às 15:30 do dia 05 de ..."
    for p in (r"\bprazo (?:termina|encerra|expira)\b[^.;]{0,40}?\b",
              r"\b(?:candidatur|submet|envi)[^;]{0,200}?\bate\b[^.;]{0,40}?\bdia\s+",
              r"\bcandidaturas?\b[^.;]{0,60}?\bate\s+(?:ao?\s+)?"):
        if not val and (m := re.search(p + DATA, texto)):
            val = iso(m[1])
    return pub or no_texto("publicado(?: em)?"), val

NAVEGADOR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
             "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
             "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8"}

def abrir(link):
    """Devolve o HTML do anúncio. Tenta duas vezes com o Python e depois com o curl."""
    url = urllib.parse.quote(link, safe=":/?&=#%+,;@!$'()*-._~")
    erro = ""
    for tentativa in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=NAVEGADOR), timeout=25) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            erro = e
            corpo = e.read().decode("utf-8", "replace")
            if datas(corpo)[1]:  # há sites que respondem 404 mas enviam o anúncio completo
                return corpo
        except Exception as e:
            erro = e
        time.sleep(2)
    cmd = ["curl", "-sSL", "--compressed", "--max-time", "25"]
    for nome, valor in NAVEGADOR.items():
        cmd += ["-H", f"{nome}: {valor}"]
    r = subprocess.run(cmd + [url], capture_output=True)
    pagina = r.stdout.decode("utf-8", "replace")
    if datas(pagina)[1]:
        return pagina
    raise OSError(erro)

def email_cf(codigo):
    """Recupera um e-mail escondido pela protecção do Cloudflare."""
    try:
        b = bytes.fromhex(codigo)
        return bytes(x ^ b[0] for x in b[1:]).decode("utf-8", "replace")
    except (ValueError, IndexError):
        return ""

class Texto(html.parser.HTMLParser):
    """Converte a página em texto. Só ignora o que nunca faz parte do anúncio."""
    IGNORAR = {"script", "style", "nav", "footer", "aside", "noscript", "svg", "select", "iframe", "template", "title"}
    BLOCOS = {"p", "div", "ul", "ol", "table", "tr", "section", "article", "header", "h1", "h2", "h3", "h4", "h5", "h6"}
    PARTILHA = ("facebook.com", "twitter.com", "wa.me", "api.whatsapp", "linkedin.com/shar", "t.me/share", "addtoany", "email-protection")

    def __init__(self):
        super().__init__()
        self.partes, self.ignorar, self.titulo = [], [], None
        self.link, self.email = "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.IGNORAR:
            self.ignorar.append(tag)
        if self.ignorar:
            return
        if a.get("data-cfemail"):
            self.partes.append(email_cf(a["data-cfemail"]))
            self.email = True
        if tag == "h1" and self.titulo is None:
            self.titulo = len(self.partes)
        if tag == "li":
            self.partes.append("\n- ")
        elif tag == "br" or tag in self.BLOCOS:
            self.partes.append("\n")
        elif tag == "a":
            h = a.get("href") or ""
            self.link = h if h.startswith(("http", "mailto:")) and not any(p in h for p in self.PARTILHA) else ""

    def handle_endtag(self, tag):
        if tag in self.ignorar:
            while self.ignorar.pop() != tag:
                pass
            return
        if self.ignorar:
            return
        self.email = False
        if tag in self.BLOCOS:
            self.partes.append("\n")
        elif tag == "a" and self.link:
            destino = self.link.removeprefix("mailto:").split("?")[0]
            if destino not in "".join(self.partes[-6:]):
                self.partes.append(f" ({destino})")
            self.link = ""

    def handle_data(self, dados):
        # o texto "[email protected]" é substituído pelo endereço já recuperado
        if not self.ignorar and not (self.email and "protected" in dados):
            self.partes.append(re.sub(r"\s+", " ", dados))

def limpar(t):
    t = "\n".join(linha.strip() for linha in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip()

def para_texto(pagina):
    p = Texto()
    p.feed(pagina)
    # começa no título do anúncio e corta só o que vem depois dele
    t = limpar("".join(p.partes[p.titulo or 0:]))
    fim = re.search(r"\n(vagas (semelhantes|relacionadas)|deixe um coment[aá]rio|leave a reply|recent posts)\b", t[300:], re.I)
    return t[:300 + fim.start()].strip() if fim else t

def conteudo(pagina):
    """Texto completo do anúncio; na dúvida, prefere texto a mais a texto em falta."""
    melhor = para_texto(pagina)
    for bloco in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', pagina, re.S | re.I):
        try:
            fila = [json.loads(bloco, strict=False)]
        except ValueError:
            continue
        while fila:
            x = fila.pop()
            if isinstance(x, list):
                fila += x
            elif isinstance(x, dict):
                if x.get("@type") == "JobPosting" and x.get("description"):
                    descricao = para_texto(html.unescape(x["description"]))
                    if len(descricao) > len(melhor):
                        melhor = descricao
                fila += x.values()
    # um texto muito curto indica anúncio em imagem, PDF ou página que não carregou
    return melhor if len(melhor) >= 400 else ""

def processar(v):
    # alguns sites (ex.: MMO) já trazem o prazo no título recolhido
    if m := re.search(r"Prazo\s*(\d{1,2}/\d{1,2}/\d{4})", v["titulo"]):
        v["validade"] = iso(m[1])
    v["titulo"] = re.sub(r"\s*(?:Há \d+ (?:dias?|horas?))?\s*(?:Prazo \S+?)?\s*Ver vaga$", "", v["titulo"])
    try:
        if "//localhost" in v["link"]:
            return
        pagina = abrir(v["link"])
        pub, val = datas(pagina)
    except Exception as e:
        print("Falhou:", v["link"], e)
        return
    if pub: v["publicado"] = pub
    if val: v["validade"] = val
    # o texto só é guardado nas vagas ainda abertas, para o ficheiro não crescer demais
    if v.get("validade", "") >= dt.date.today().isoformat():
        v["conteudo"] = conteudo(pagina)

EXCLUIR = {"ProAzul"}  # sites que não devem aparecer na lista

def main(ficheiro):
    with open(ficheiro, encoding="utf-8") as f:
        d = json.load(f)
    d["sites"] = [s for s in d["sites"] if s["nome"] not in EXCLUIR]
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
