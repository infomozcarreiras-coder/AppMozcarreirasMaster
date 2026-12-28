"""Completa o vagas-brasil.json com o texto de cada vaga e junta a Gupy.
Uso: python coletar_brasil.py site/vagas-brasil.json (depois do coletar-brasil.mjs)
Usa o endereço interno do portal (não é uma API documentada; pode mudar)."""
import concurrent.futures as cf, datetime as dt, html, json, re, sys, urllib.request
import datas_vagas as dv

API = "https://portal.gupy.io/api/job-search/jobs?limit=10&offset={}"
TOTAL = 60

def texto(h):
    h = re.sub(r"(?i)<li[^>]*>", "\n- ", h or "")
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|ul|ol|h\d)>", "\n", h)
    h = html.unescape(re.sub(r"<[^>]+>", " ", h))
    h = "\n".join(" ".join(x.split()) for x in h.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", h).strip()

def vaga(j):
    titulo, link = (j.get("name") or "").strip(), j.get("jobUrl") or ""
    if not titulo or not link:
        return None
    empresa = j.get("careerPageName") or ""
    local = ", ".join(x for x in (j.get("city"), j.get("state")) if x)
    partes = [titulo, empresa, "Localização: " + local if local else "",
              texto(j.get("description")), "Candidatura:\n" + link]
    return {"titulo": f"{titulo} - {empresa}" if empresa else titulo, "link": link,
            "candidatura": link,
            "publicado": (j.get("publishedDate") or "")[:10],
            "validade": (j.get("applicationDeadline") or "")[:10],
            "conteudo": "\n\n".join(p for p in partes if p)}

def completar(v):
    """Junta o texto e as datas a uma vaga recolhida pelo coletar-brasil.mjs."""
    try:
        pagina = dv.abrir(v["link"])
        pub, val = dv.datas(pagina)
        if pub: v["publicado"] = pub
        if val: v["validade"] = val
        if t := dv.conteudo(pagina, v["link"]):
            v["conteudo"] = t
            _, marca, fim = t.rpartition("\n\nCandidatura:\n")
            if marca: v["candidatura"] = fim.split("\n")[0]
    except Exception as e:  # sem texto, o Redator Brasil extrai a partir do link
        print("Falhou:", v["link"], e)

def gupy():
    vagas = {}
    try:
        for offset in range(0, TOTAL, 10):
            pedido = urllib.request.Request(API.format(offset),
                     headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            with urllib.request.urlopen(pedido, timeout=30) as r:
                for j in json.load(r)["data"]:
                    if v := vaga(j):
                        vagas[v["link"]] = v
    except Exception as e:
        print("Gupy falhou:", e)
    print("Gupy", len(vagas))
    return list(vagas.values())

def main(ficheiro):
    try:
        with open(ficheiro, encoding="utf-8") as f:
            sites = json.load(f).get("sites", [])
    except (OSError, ValueError):
        sites = []
    sites = [s for s in sites if s["nome"] != "Gupy"]
    with cf.ThreadPoolExecutor(8) as ex:
        list(ex.map(completar, [v for s in sites for v in s["vagas"]]))
    if novas := gupy():
        sites.insert(0, {"nome": "Gupy", "url": "https://portal.gupy.io/", "vagas": novas,
                         "actualizado": dt.datetime.now(dt.timezone.utc).isoformat()})
    with open(ficheiro, "w", encoding="utf-8") as f:
        json.dump({"sites": sites}, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "site/vagas-brasil.json")
