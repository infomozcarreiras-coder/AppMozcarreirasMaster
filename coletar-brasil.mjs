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
    vistos.add(u.href); lista.push({ titulo, link: u.href });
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

// Sólides: endereço público usado pelo portal (não documentado, pode mudar)
async function solides() {
  const j = JSON.parse(await obter("https://apigw.solides.com.br/jobs/v3/home/vacancy"));
  const itens = [j?.data?.data, j?.data, j].find(Array.isArray) || [];
  const lista = recentes(itens.filter(v => v.id).map(v => ({
    titulo: limpo([v.title || v.name, v.companyName].filter(Boolean).join(" - ")),
    link: v.slug ? `https://${v.slug}.vagas.solides.com.br/vaga/${v.id}` : `https://vagas.solides.com.br/vaga/${v.id}`,
    publicado: v.createdAt ? String(v.createdAt).slice(0, 10) : undefined,
    validade: v.date?.due ? String(v.date.due).slice(0, 10) : undefined
  })).filter(v => v.titulo));
  // se o formato for outro, mostra-o no registo do Actions
  if (!lista.length) console.log("Sólides, resposta:", JSON.stringify(j).slice(0, 800));
  return lista;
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
  }).filter(v => v.titulo && /^https?:/.test(v.link)));
}

// lê a data e o prazo na própria página do anúncio (dados JobPosting)
async function datar(v) {
  if (v.publicado && v.validade) return v;
  try {
    const pagina = await obter(v.link);
    const dia = t => new RegExp(`"${t}"\\s*:\\s*"(\\d{4}-\\d{2}-\\d{2})`).exec(pagina)?.[1];
    return { ...v, publicado: v.publicado || dia("datePosted"), validade: v.validade || dia("validThrough") };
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
  if (nome !== "CIEE") vagas = await datarTodas(vagas);
  console.log(nome, vagas.length, "| com data:", vagas.filter(v => v.publicado).length);
  resultado.push({ nome, url, vagas, actualizado });
}
fs.writeFileSync("site/vagas-brasil.json", JSON.stringify({ sites: resultado }, null, 1));
