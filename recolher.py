"""Junta ao vagas.json as vagas de sites com feed RSS.
Uso: python recolher.py vagas.json   (antes de datas_vagas.py)"""
import datetime as dt, email.utils, html, json, re, sys, urllib.request, xml.etree.ElementTree as ET

# nome: (página do site, feeds a tentar por ordem)
SITES = {
    "oEmprego": ("https://oemprego.co.mz/", [
        "https://oemprego.co.mz/?feed=job_feed", "https://oemprego.co.mz/feed/"]),
    "Emprego Moçambique": ("https://empregomocambique.com/", [
        "https://empregomocambique.com/?feed=job_feed", "https://empregomocambique.com/feed/"]),
}

def prazo(texto):
    texto = re.sub(r"<[^>]+>", " ", html.unescape(texto))
    m = re.search(r"Closing date:\s*(\d{1,2} \w{3} \d{4})", texto)
    try:
        return dt.datetime.strptime(m[1], "%d %b %Y").date().isoformat() if m else None
    except ValueError:
        return None

def ler(xml):
    vagas = []
    for i in ET.fromstring(xml).iter("item"):
        v = {"titulo": (i.findtext("title") or "").strip(), "link": (i.findtext("link") or "").strip()}
        if not v["titulo"] or not v["link"].startswith("https://"):
            continue
        if d := i.findtext("pubDate"):
            try:
                v["publicado"] = email.utils.parsedate_to_datetime(d).date().isoformat()
            except ValueError:
                pass
        if val := prazo(i.findtext("description") or ""):
            v["validade"] = val
        vagas.append(v)
    return vagas

def abrir(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (recolha de vagas)"})
    with urllib.request.urlopen(pedido, timeout=25) as r:
        return r.read()

def main(ficheiro):
    with open(ficheiro, encoding="utf-8") as f:
        d = json.load(f)
    for nome, (url, feeds) in SITES.items():
        for feed in feeds:
            try:
                vagas = ler(abrir(feed))
            except Exception as e:
                print("Falhou:", feed, e)
                continue
            if vagas:
                d["sites"] = [s for s in d["sites"] if s["nome"] != nome]
                d["sites"].append({"nome": nome, "url": url, "vagas": vagas,
                                   "actualizado": dt.datetime.now(dt.timezone.utc).isoformat()})
                print(f"{nome}: {len(vagas)} vagas")
                break
        else:
            print(nome, "- sem vagas; mantém-se o que já havia")
    with open(ficheiro, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main(sys.argv[1])
