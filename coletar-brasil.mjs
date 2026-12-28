import fs from "fs";
import * as cheerio from "cheerio";

const sites = [
 ["Vagas.com","https://www.vagas.com.br/vagas-de-brasil"],
 ["InfoJobs","https://www.infojobs.com.br/empregos.aspx"],
 ["Empregos.com.br","https://www.empregos.com.br/vagas"],
 ["Trabalha Brasil","https://www.trabalhabrasil.com.br/"],
 ["BNE","https://www.bne.com.br/vagas-de-emprego"],
 ["RioVagas","https://riovagas.com.br/"],
 ["PCI Concursos","https://www.pciconcursos.com.br/noticias/"],
 ["Gupy","https://portal.gupy.io/"],
 ["Sólides Vagas","https://vagas.solides.com.br/"],
 ["Catho","https://www.catho.com.br/vagas/"],
 ["CIEE","https://portal.ciee.org.br/"],
 ["LinkedIn","https://www.linkedin.com/jobs/search/?location=Brasil&sortBy=DD", true]
];

// mais novas primeiro; sem data fica no fim; tira as que já fecharam
const hoje = new Date().toISOString().slice(0, 10);
// últimos 7 dias; as vagas sem data conhecida mantêm-se, no fim
const limite = new Date(Date.now() - 7 * 864e5).toISOString().slice(0, 10);
const recentes = lista => lista
  .filter(v => !v.publicado || v.publicado >= limite)
  .filter(v => !v.validade || v.validade >= hoje)
  .sort((a, b) => (b.publicado || "").localeCompare(a.publicado || ""))
  .slice(0, 20);

async function obter(url) {
  const r = await fetch(url, { signal: AbortSignal.timeout(15000), headers: { "User-Agent": "Mozilla/5.0 (compatible; ListaVagasBR/1.0)" } });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.text();
}
const limpo = t => t.replace(/\s+/g, " ").trim();

// títulos de botão não são o nome da vaga; páginas que não são anúncios
const generico = t => /^(mais detalhes|ver (vaga|mais|detalhes)|saiba mais|candidatar)/i.test(t);
// em cada site, só entra o endereço com formato de anúncio de vaga
const anuncio = {
  "vagas.com.br": /\/vagas\/v\d+/,
  "infojobs.com.br": /\/vaga-de-.+__\d+\.aspx/,
  "empregos.com.br": /\/vaga\/\d+/,
  "catho.com.br": /\/vagas\/[^/]+\/\d{6,}/,
  "riovagas.com.br": /\/riovagas\/[^/]+/,
  "pciconcursos.com.br": /\/noticias\/[^/]{20,}/
};
const lixo = v => {
  if (/^trabalhe conosco$|banco de talentos/i.test(v.titulo)) return true;
  const u = new URL(v.link), site = u.hostname.replace(/^www\./, "");
  if (anuncio[site] && !anuncio[site].test(u.pathname)) return true;
  // o PCI mistura notícias: fica só o que abre vagas
  return site === "pciconcursos.com.br" &&
    (!/abre|oferece|vagas/i.test(v.titulo) || /suspens|cancelad|revoga|retifica|gabarito|resultado|convoca/i.test(v.titulo));
};
const doEndereco = link => {
  const t = new URL(link).pathname.split("/").filter(Boolean).pop().replace(/\.aspx$/, "").replace(/-/g, " ");
  return t.charAt(0).toUpperCase() + t.slice(1);
};

async function links(url) {
  const $ = cheerio.load(await obter(url));
  const vistos = new Set(), lista = [];
  $("a[href]").each((_, a) => {
    const titulo = limpo($(a).text());
    let u; try { u = new URL($(a).attr("href"), url); } catch { return; }
    u.hash = "";
    if (!/^https?:$/.test(u.protocol) || vistos.has(u.href)) return;
    if (titulo.length < 10 || titulo.length > 160) return;
    if (u.hostname.endsWith("catho.com.br") && !/\/vagas\/[^/]+\/\d{6,}/.test(u.pathname)) return;
    if (!/\/(vaga|vagas|noticias|job|jobs|oferta-de-emprego|ofertas-de-emprego)\/[^/]+|\/20\d\d\/\d\d\/|vaga-de-[^/]+\.aspx/i.test(u.pathname)) return;
    if (/\/(categor|category|tag|author|provincia)/i.test(u.pathname)) return;
    if (lixo({ titulo, link: u.href })) return;
    vistos.add(u.href); lista.push({ titulo: generico(titulo) ? doEndereco(u.href) : titulo, link: u.href });
  });
  return lista.slice(0, 20);
}

// Gupy: endereço interno do portal (não documentado, pode mudar)
async function gupy() {
  const j = JSON.parse(await obter("https://portal.gupy.io/api/job-search/jobs?limit=100&offset=0"));
  const dia = d => d ? String(d).slice(0, 10) : undefined;
  return recentes((j.data || []).map(v => ({
    titulo: limpo([v.name, v.careerPageName].filter(Boolean).join(" - ")),
    link: v.jobUrl, publicado: dia(v.publishedDate), validade: dia(v.applicationDeadline)
  })).filter(v => v.titulo && /^https:/.test(v.link)));
}

// Sólides: quatro caminhos, do mais completo ao mais limitado
const EMPRESAS_SOLIDES = ["solides", "solonetwork", "jeronimodaveiga"];

// duas tentativas, com cabeçalhos de navegador
async function pedir(url) {
  for (let i = 0; ; i++) {
    try {
      const r = await fetch(url, { signal: AbortSignal.timeout(20000), headers: {
        "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36",
        "Accept": "text/html,application/json", "Accept-Language": "pt-BR" } });
      if (!r.ok) throw new Error("HTTP " + r.status);
      return await r.text();
    } catch (e) {
      if (i) throw e;
      await new Promise(ok => setTimeout(ok, 3000));
    }
  }
}

// procura a lista de vagas em qualquer nível de uma resposta JSON
const achar = x => Array.isArray(x) && x.some(v => v?.id && v.title) ? x
  : x && typeof x === "object" ? Object.values(x).map(achar).find(Boolean) : undefined;

const daApi = (texto, empresa) => (achar(JSON.parse(texto)) || []).filter(v => v.id && v.title).map(v => {
  const slug = v.slug && !/\s/.test(v.slug) ? v.slug : empresa;
  return {
    titulo: limpo([v.title, v.companyName].filter(Boolean).join(" - ")),
    link: slug ? `https://${slug}.vagas.solides.com.br/vaga/${v.id}` : `https://vagas.solides.com.br/vaga/${v.id}`,
    publicado: v.createdAt ? String(v.createdAt).slice(0, 10) : undefined,
    validade: v.date?.due ? String(v.date.due).slice(0, 10) : undefined
  };
});

function daPagina(html, base) {
  const $ = cheerio.load(html), lista = [];
  $('a[href*="/vaga"]').each((_, a) => {
    const link = new URL($(a).attr("href"), base).href;
    if (!/\/vagas?\/\d{4,}/.test(link)) return;
    let cartao = $(a);
    while (!cartao.find("h3").length && cartao.parent().length) cartao = cartao.parent();
    if (cartao.find("h3").length !== 1) return;
    const texto = limpo(cartao.text());
    lista.push({ titulo: limpo(cartao.find("h3").text()), link, publicado: publicadaNoTexto(texto) });
  });
  // dados embutidos na página, se existirem
  try { lista.push(...daApi($("#__NEXT_DATA__").text())); } catch {}
  return lista;
}

async function solides() {
  const vagas = new Map();
  const juntar = lista => lista.forEach(v => { if (v.titulo && !vagas.has(v.link)) vagas.set(v.link, v); });
  const tentar = async (nome, fn) => {
    try { const lista = await fn(); juntar(lista); console.log("Sólides,", nome, lista.length); }
    catch (e) { console.log("Sólides,", nome, e.message); }
  };
  const site = "https://vagas.solides.com.br", api = "https://apigw.solides.com.br/jobs/v3";

  for (const p of ["todas", "todas/sao-paulo-sp", "todas/rio-de-janeiro-rj", "todas/belo-horizonte-mg"])
    await tentar("página " + p, async () => daPagina(await pedir(`${site}/vagas/${p}`), site));
  if (recentes([...vagas.values()]).length < 10)
    for (const url of [`${site}/api/vacancies`, `${api}/home/vacancy?take=20&page=1`])
      await tentar(url, async () => daApi(await pedir(url)));
  // última reserva: empresas conhecidas, uma a uma
  if (recentes([...vagas.values()]).length < 10)
    for (const e of EMPRESAS_SOLIDES)
      await tentar("empresa " + e, async () => daApi(await pedir(`${api}/companies/${e}/vacancies`), e));

  return recentes([...vagas.values()]);
}

// CIEE: vitrine pública de estágios e aprendizes (não documentada, pode mudar)
async function ciee() {
  const j = JSON.parse(await obter("https://api.ciee.org.br/vagas/vitrine-vaga/publicadas?page=0&size=20&sort=codigoVaga,desc"));
  const lista = (j.content || []).filter(v => v.codigoVaga).map(v => {
    const area = v.areaProfissional?.descricaoAreaProfissional || v.areaProfissional || v.nomeAreaProfissional || v.descricaoAreaProfissional;
    const cidade = v.local?.cidade || v.cidade || v.nomeMunicipio;
    const tipo = /aprendiz/i.test(v.tipoVaga) ? "Aprendiz" : "Estágio";
    return {
      titulo: limpo([tipo, typeof area === "string" ? area : "", typeof cidade === "string" ? cidade : "", "código " + v.codigoVaga].filter(Boolean).join(" - ")),
      link: "https://portal.ciee.org.br/"
    };
  });
  // o primeiro registo ajuda a acertar os nomes dos campos
  console.log("CIEE, exemplo:", JSON.stringify(j.content?.[0] ?? j).slice(0, 800));
  return lista;
}

async function feed(url) {
  const $ = cheerio.load(await obter(new URL("/feed/", url).href), { xml: true });
  return recentes($("item").toArray().map(i => {
    const d = new Date($(i).children("pubDate").text());
    return {
      titulo: limpo($(i).children("title").text()), link: limpo($(i).children("link").text()),
      publicado: isNaN(d) ? undefined : d.toISOString().slice(0, 10)
    };
  }).filter(v => v.titulo && /^https?:/.test(v.link) && !lixo(v)));
}

// lê a data e o prazo na própria página do anúncio (dados JobPosting)
// data de publicação em páginas sem dados JobPosting
function dataDaPagina(pagina, link) {
  const meta = /article:published_time"\s+content="(\d{4}-\d{2}-\d{2})/.exec(pagina)?.[1];
  if (meta || !link.includes("pciconcursos.com.br")) return meta;
  // PCI: "Segunda-feira, 28 de dezembro de 2026 (2026-12-28T07:36:38-03:00)"
  return /\((\d{4}-\d{2}-\d{2})T\d{2}:\d{2}/.exec(pagina)?.[1];
}
// datas escritas no texto, a partir do título do anúncio
function textoDoAnuncio(pagina) {
  const $ = cheerio.load(pagina);
  $("script, style").remove();
  const t = limpo($("body").text()), titulo = limpo($("h1").first().text());
  return t.slice(Math.max(0, titulo ? t.indexOf(titulo) : 0)).slice(0, 6000);
}
const iso = d => d && d.split("/").reverse().join("-");
function publicadaNoTexto(t) {
  const m = /(?:publicad[ao]|anunciad[ao])(?: em)?:?\s*(?:(\d{2}\/\d{2}\/\d{4})|(hoje|ontem)|há\D{0,12}?(\d+)\s*(hora|dia))/i.exec(t);
  if (!m) return undefined;
  if (m[1]) return iso(m[1]);
  const dias = m[2] ? (m[2].toLowerCase() === "ontem" ? 1 : 0) : +m[3] / (m[4].toLowerCase() === "hora" ? 24 : 1);
  return new Date(Date.now() - dias * 864e5).toISOString().slice(0, 10);
}
const prazoNoTexto = t => iso(/(?:inscriç(?:ão|ões)|candidaturas?|prazo)[^.]{0,60}?(?:até|:)\s*(?:o dia\s*)?(\d{2}\/\d{2}\/\d{4})/i.exec(t)?.[1]);

// RioVagas e PCI publicam o contacto no texto; nos outros candidata-se na própria página
async function contacto(link) {
  if (!/riovagas\.com\.br|pciconcursos\.com\.br/.test(link)) return link;
  try {
    const pagina = await obter(link), $ = cheerio.load(pagina);
    const email = (textoDoAnuncio(pagina).match(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g) || [])
      .find(e => !/riovagas|pciconcursos/i.test(e));
    if (email) return email;
    const botao = $("a[href^=http]").toArray().find(a =>
      /candidat|inscreva-se|enviar (o )?curr[ií]culo/i.test($(a).text()) && !/riovagas|pciconcursos/i.test($(a).attr("href")));
    return botao ? $(botao).attr("href") : link;
  } catch { return link; }
}

async function datar(v) {
  if (v.publicado && v.validade) return v;
  try {
    const pagina = await obter(v.link);
    const dia = t => new RegExp(`"${t}"\\s*:\\s*"(\\d{4}-\\d{2}-\\d{2})`).exec(pagina)?.[1];
    const texto = textoDoAnuncio(pagina);
    return { ...v, publicado: v.publicado || dia("datePosted") || dia("datePublished") || dataDaPagina(pagina, v.link) || publicadaNoTexto(texto), validade: v.validade || dia("validThrough") || prazoNoTexto(texto) };
  } catch { return v; }
}
async function datarTodas(lista) {
  const fim = [];
  for (let i = 0; i < lista.length; i += 5) fim.push(...await Promise.all(lista.slice(i, i + 5).map(datar)));
  return recentes(fim);
}

let antes = {};
try { for (const s of JSON.parse(fs.readFileSync("site/vagas-brasil.json", "utf-8")).sites) antes[s.nome] = s; } catch {}

const resultado = [];
for (const [nome, url, soLink] of sites) {
  let vagas = [], actualizado = "";
  if (!soLink) {
    for (const metodo of nome === "Gupy" ? [gupy] : nome === "Sólides Vagas" ? [solides] : nome === "CIEE" ? [ciee] : [feed, links]) {
      try { vagas = await metodo(url); } catch (e) { console.log(nome, e.message); }
      if (vagas.length) break;
    }
    if (vagas.length) actualizado = new Date().toISOString();
    else if (antes[nome]) ({ vagas, actualizado } = antes[nome]);
  }
  // limpa também o que ficou guardado de recolhas anteriores
  vagas = vagas.filter(v => !lixo(v)).map(v => generico(v.titulo) ? { ...v, titulo: doEndereco(v.link) } : v);
  if (nome !== "CIEE") vagas = await datarTodas(vagas);
  // dia em que a vaga foi vista pela primeira vez (não é a data de publicação)
  const vistas = new Map((antes[nome]?.vagas || []).map(v => [v.link + v.titulo, v.recolhida]));
  vagas = vagas.map(v => ({ ...v, recolhida: vistas.get(v.link + v.titulo) || hoje }));
  // toda a vaga leva e-mail ou link de candidatura
  vagas = await Promise.all(vagas.map(async v => ({ ...v, candidatura: v.candidatura || await contacto(v.link) })));
  console.log(nome, vagas.length, "| com data:", vagas.filter(v => v.publicado).length);
  resultado.push({ nome, url, vagas, actualizado });
}
fs.writeFileSync("site/vagas-brasil.json", JSON.stringify({ sites: resultado }, null, 1));
