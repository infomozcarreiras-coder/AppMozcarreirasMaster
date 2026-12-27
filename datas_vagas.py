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

# blocos que não são o anúncio, reconhecidos pelo nome da classe ou do id
BLOCO_LIXO = re.compile(r"(^|[\s_-])(share\w*|sharing|sharedaddy|related\w*|comments?|respond|sidebar|widgets?|breadcrumbs?|newsletter|subscribe|popup|cookies?|adsbygoogle|ads?|advert\w*|author|post-navigation|menu)($|[\s_-])", re.I)
VAZIOS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
LINHA_LIXO = re.compile(r"^\W*(ver no |data de expira|emprego\W*$|receba novas vagas|publicado h[aá] |h[aá] \d+ (horas?|dias?|minutos?)\W*$|a oportunidade\W*$|conhe[cç]a a fun[cç][aã]o e prepare|partilh\w*( isto| este| esta| no| na|$)|compartilh\w*|share\b|siga[- ]nos|segue[- ]nos|junte[- ]se|entre no (nosso )?(grupo|canal)|clique para partilhar|publicidade\W*$|an[uú]ncios?\W*$|advertisement|subscrev\w*|inscreva-se na|receba (as )?vagas|facebook\W*$|twitter\W*$|whatsapp\W*$|linkedin\W*$|telegram\W*$|in[ií]cio\W*$|home\W*$|ver (mais|todas) (as )?vagas|leia tamb[eé]m|veja tamb[eé]m|publicado (por|em)\b|posted (by|on)\b|imprimir\W*$|guardar vaga)|chat\.whatsapp\.com|whatsapp\.com/channel|t\.me/", re.I)
FIM = re.compile(r"\n\W*(detalhes da vaga|clique aqui e subscreva|reclama[cç][oõ]es e sugest[oõ]es|interessado nesta vaga|detalhes\s*\n\W*entidade|partilhar vaga|reportar erro|perguntas frequentes|voltar acima|candidatar-se a esta vaga|n[aã]o foi poss[ií]vel enviar a candidatura|j[aá] tem conta|crie a sua conta|uma mensagem por dia com vagas|vagas (semelhantes|relacionadas|recentes)|outras vagas|artigos relacionados|posts? relacionados?|related (jobs|posts)|deixe um coment[aá]rio|deixe uma resposta|leave a (reply|comment)|recent posts|coment[aá]rios)\b", re.I)
REDES = re.compile(r"^sms:|/registar|/painel|/candidatos?(/|$)|/recrutador|/faq/|/empregador/|log-?in|log-?out|sign-?up|/candidaturas/?$|facebook\.com|twitter\.com|//x\.com|instagram\.com|youtube\.com|wa\.me/\?|api\.whatsapp\.com/send\?text|chat\.whatsapp|whatsapp\.com/channel|t\.me/|linkedin\.com/(shar|company)|addtoany|pinterest\.|play\.google|email-protection|wp-login|/category/|/tag/", re.I)
CANDIDATURA = re.compile(r"\bver n[oa] |candidat|apply|submeter|concorrer|inscrev(a|er)-se|clique aqui|aqui\W*$", re.I)
PLATAFORMAS = re.compile(r"forms\.gle|docs\.google\.com/forms|forms\.office|workday|oraclecloud|successfactors|smartrecruiters|greenhouse\.io|lever\.co|bamboohr|breezy\.hr|taleo|zohorecruit|kobotoolbox", re.I)

class Links(html.parser.HTMLParser):
    """Procura o link de candidatura, mesmo escondido em botões ou atributos."""
    def __init__(self, base):
        super().__init__()
        self.base, self.achados, self.actual = base, [], None

    def juntar(self, url, texto=""):
        url = (url or "").strip()
        if not url or url.startswith(("#", "javascript:", "tel:")) or REDES.search(url):
            return
        if url.startswith("mailto:"):
            url = urllib.parse.unquote(url[7:].split("?")[0])
            if not url:
                return
        elif "@" not in url.split("/")[0]:
            url = urllib.parse.urljoin(self.base, url)
        externo = "@" in url or urllib.parse.urlparse(url).netloc != urllib.parse.urlparse(self.base).netloc
        directo = re.search(r"candidat|apply", urllib.parse.urlparse(url).path, re.I)
        if PLATAFORMAS.search(url) or (url != self.base and (directo or (externo and CANDIDATURA.search(texto)))):
            if url not in self.achados:
                self.achados.append(url)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        nome = " ".join(a.get(k, "") for k in ("class", "id", "title", "aria-label", "value"))
        urls = [a[k] for k in ("href", "data-href", "data-url", "data-link", "data-apply-url") if a.get(k) and tag != "link"]
        urls += re.findall(r"""(?:window\.open\(|location(?:\.href)?\s*=)\s*['"]([^'"]+)""", a.get("onclick", ""))
        if a.get("data-cfemail"):
            email = email_cf(a["data-cfemail"])
            if email and email not in self.achados:
                self.achados.append(email)
        if tag == "form" and CANDIDATURA.search(nome):
            self.juntar(a.get("action"), nome)
        if tag in ("a", "button"):  # espera pelo texto do botão antes de decidir
            self.actual = [tag, urls, nome]
        else:
            for url in urls:
                self.juntar(url, nome)

    def handle_data(self, dados):
        if self.actual:
            self.actual[2] += " " + dados.strip()

    def handle_endtag(self, tag):
        if self.actual and tag == self.actual[0]:
            for url in self.actual[1]:
                self.juntar(url, self.actual[2])
            self.actual = None

def candidatura(pagina, base, texto):
    l = Links(base)
    l.feed(pagina)
    achados = l.achados
    # e-mails e plataformas escritos no próprio anúncio
    for x in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", texto) + [u.rstrip(".,;)") for u in re.findall(r"https?://[^\s<>()]+", texto) if PLATAFORMAS.search(u)]:
        if x not in achados:
            achados.append(x)
    return achados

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
        lixo = tag not in ("html", "body", "main", "article") and BLOCO_LIXO.search(f'{a.get("class") or ""} {a.get("id") or ""}')
        # dentro de um bloco ignorado conta as etiquetas iguais, para fechar no sítio certo
        if tag not in VAZIOS and (tag in self.IGNORAR or lixo or (self.ignorar and tag == self.ignorar[-1])):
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

def para_texto(pagina, do_titulo=True):
    p = Texto()
    p.feed(pagina)
    # começa no título do anúncio e corta só o que vem depois dele
    t = limpar("".join(p.partes[(p.titulo or 0) if do_titulo else 0:]))
    fim = FIM.search(t, 300)
    if fim:
        t = t[:fim.start()]
    return limpar("\n".join(x for x in t.split("\n") if not (LINHA_LIXO.search(x) and "@" not in x)))

def emails_escondidos(url, site):
    """Abre a página do botão de candidatura e devolve os e-mails que lá estiverem."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=NAVEGADOR), timeout=25) as r:
            p = r.read().decode("utf-8", "replace")
    except Exception as e:
        print("Falhou:", url, e)
        return []
    achados = [email_cf(c) for c in re.findall(r"""(?:data-cfemail=["']|email-protection#)([0-9a-f]+)""", p)]
    texto = urllib.parse.unquote(html.unescape(re.sub(r"<(script|style)\b.*?</\1>", " ", p, flags=re.S | re.I)))
    achados += re.findall(r"[\w.+-]+@[\w-]+(?:\.[a-z][\w-]*)+", texto, re.I)
    proprio = site.removeprefix("www.")
    return list(dict.fromkeys(e for e in achados if "@" in e and not e.endswith(proprio) and not re.search(r"\.(png|jpe?g|webp|svg)$", e)))

def sem_blog(t, site):
    """Retira publicidade, links internos e conversa de blog."""
    t = re.sub(r"(?m)^\s*←.*$", "", t)
    # linhas só com um endereço são imagens publicitárias
    t = re.sub(r"(?m)^\s*\(https?://[^)\s]*\)\s*$", "", t)
    if site:
        t = re.sub(r" ?\(https?://(?:www\.)?" + re.escape(site.removeprefix("www.")) + r"[^)\s]*\)", "", t)
    # secções de enchimento: vão até à linha em branco a seguir ao seu parágrafo
    t = re.sub(r"(?mi)^(dicas para a sua candidatura|conclus[aã]o)[ \t]*\n+[^\n]+", "", t)
    t = re.sub(r"(?i)[ \t]*(O nosso (blog|site)|Neste artigo,)[^.\n]*\.", "", t)
    t = re.split(r"(?mi)^(?:etiquetas|tags)(?=\W|[A-Z]|$)", t)[0]
    return limpar(t)

def conteudo(pagina, link=""):
    """Texto completo do anúncio; na dúvida, prefere texto a mais a texto em falta."""
    melhor = para_texto(pagina)
    if len(melhor) < 400:  # título no fim ou fora do anúncio: usa a página toda
        melhor = para_texto(pagina, False)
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
    if len(melhor) < 400:
        return ""
    titulo = re.search(r"<h1[^>]*>(.*?)</h1>", pagina, re.S | re.I)
    titulo = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", titulo[1])).split()) if titulo else ""
    if titulo and titulo not in " ".join(melhor[:400].split()):
        melhor = titulo + "\n\n" + melhor
    # 1.º o que o próprio anúncio indica (e-mail ou plataforma); só depois os botões da página
    links = re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", melhor)
    links += [u.rstrip(".,;)") for u in re.findall(r"https?://[^\s<>()]+", melhor) if PLATAFORMAS.search(u)]
    if not re.search(r"""<input[^>]+type=["']?file""", pagina, re.I):
        site = urllib.parse.urlparse(link).netloc
        # havendo contacto no anúncio, dos botões só interessam os que levam para fora do site
        links += [x for x in candidatura(pagina, link, melhor) if not links or urllib.parse.urlparse(x).netloc not in ("", site)]
    site = urllib.parse.urlparse(link).netloc
    finais = []
    for x in links:
        u = urllib.parse.urlparse(x)
        escondido = x != link and u.netloc == site and site and "candidatura" in u.path
        # anúncio repetido de outro site: vai buscar o contacto à fonte original
        fonte = u.netloc not in ("", site) and u.path.startswith("/vaga/")
        finais += (emails_escondidos(x, u.netloc) if escondido or fonte else []) or [x]
    links = finais or [link]  # candidatura na própria página da vaga
    # retira a ficha do site (datas, categoria) e os endereços internos entre parênteses
    melhor = re.sub(r"\n(?:Publicado\n+(?:Há [^\n]+\n+)?)?Prazo\n+[^\n]+\n+Categoria\n+[^\n]+\n+Localização\n+([^\n]+)", r"\nLocalização: \1", melhor)
    if links != [link]:  # o "aceda ao link" fica substituído pela secção Candidatura
        melhor = re.sub(r"\n+Como se Candidata\w*\s*\n+Para candidatar-se, aceda ao link:\s*\n+[^\n]*", "", melhor)
    melhor = re.sub(r"\n+Como Candidatar-se(?=\n+[^\n]*(\n|$))(?=\n+A |\n+O )", "", melhor)
    if site:
        melhor = re.sub(r" \(https?://" + re.escape(site) + r"[^)\s]*\)", "", melhor)
    links = oficiais(links, melhor, link)
    if agregador(link):  # a página do próprio agregador nunca serve de candidatura
        links = [x for x in links if x != link]
    melhor = sem_blog(melhor, urllib.parse.urlparse(link).netloc)
    if links:
        melhor += "\n\nCandidatura:\n" + "\n".join(links)
    else:
        melhor += ("\n\nAVISO: link oficial de candidatura não encontrado. Não usar contactos do agregador; "
                   "confirmar no site da entidade.\nFonte do anúncio: " + link)
    return melhor

# sites que repetem anúncios de outros: o link ou e-mail deles não é a candidatura oficial
AGREGADORES = ("sovagas.co.mz", "mmo.co.mz", "vagademprego.com", "mozcarreiras.blogspot.com")
SITE_ESCRITO = re.compile(r"(?i)\b(?:visite|aceda(?: a| ao)?|atrav[eé]s d[eo]|site|portal|website)\b[^\n.]{0,30}?(?<![@\w.-])"
                          r"((?:[a-z0-9-]+\.)+(?:org|com|net|int|jobs|mz)(?![\w@-]|\.\w)(?:/[^\s,;()]*)?)")

def dominio(x):
    d = x.split("@")[-1] if "@" in x.split("/")[0] else urllib.parse.urlparse(x).netloc
    return d.lower().removeprefix("www.")

def agregador(x):
    d = dominio(x)
    return any(d == a or d.endswith("." + a) for a in AGREGADORES)

def oficiais(links, texto, origem, vistos=None, nivel=0):
    """Só devolve contactos fora dos agregadores; segue os links entre agregadores até à fonte."""
    vistos = {origem} if vistos is None else vistos
    escritos = ["https://" + s.rstrip(".") for s in SITE_ESCRITO.findall(texto)]
    bons, seguir = [], []
    for x in links + escritos:
        if not agregador(x):
            bons.append(x)
        elif x.startswith("http") and x not in vistos:
            seguir.append(x)
    if not bons and nivel < 2:
        for x in seguir[:3]:
            vistos.add(x)
            try:
                pagina = abrir(x)
            except Exception as e:
                print("Falhou:", x, e)
                continue
            t = para_texto(pagina)
            bons += oficiais(candidatura(pagina, x, t), t, x, vistos, nivel + 1)
            if bons:
                break
    return list(dict.fromkeys(bons))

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
        v["conteudo"] = conteudo(pagina, v["link"])
        _, marca, fim = v["conteudo"].rpartition("\n\nCandidatura:\n")
        if marca:
            v["candidatura"] = fim.split("\n")[0]
        else:
            v.pop("candidatura", None)

EXCLUIR = {"ProAzul"}  # sites que não devem aparecer na lista

def main(ficheiro):
    with open(ficheiro, encoding="utf-8") as f:
        d = json.load(f)
    d["sites"] = [s for s in d["sites"] if s["nome"] not in EXCLUIR]
    vagas = [v for site in d["sites"] for v in site["vagas"]]
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(processar, vagas))
    # só ficam as vagas com prazo em dia (sem data de validade também saem)
    hoje = dt.date.today().isoformat()
    for site in d["sites"]:
        site["vagas"] = [v for v in site["vagas"] if v.get("validade", "") >= hoje]
    for site in d["sites"]:
        n = sum(1 for v in site["vagas"] if v.get("validade"))
        print(f'{site["nome"]}: {n} vagas com prazo em dia')
    with open(ficheiro, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main(sys.argv[1])
