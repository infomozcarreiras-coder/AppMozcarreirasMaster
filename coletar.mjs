import fs from "fs";
import * as cheerio from "cheerio";

const sites = [
 ["emprego.co.mz","https://www.emprego.co.mz/"],
 ["MMO Emprego","https://emprego.mmo.co.mz/vagas/"],
 ["Só Vagas","https://sovagas.co.mz/"],
 ["Vagas Moz","https://vagasmoz.com/"],
 ["Njobs","https://njobs.co.mz/"],
 ["Trovagas","https://www.trovagas.com/"],
 ["Vaga Emprego MZ","https://vagaempregomz.com/"],
 ["LinkedIn","https://www.linkedin.com/jobs/search/?location=Mozambique&sortBy=DD", true],
 ["Infromoz","https://infromoz.online/"],
 ["Careerjet","https://www.careerjet.co.mz/"],
 ["Contact","https://www.contact.co.mz/pt/recrutamento/ofertas-de-emprego"],
 ["CBE","https://www.cbe.co.mz/index.php/pt/recrutamento"],
 ["Aldelia","https://www.aldelia.com/pt-br/mo%C3%A7ambique"],
 ["SDO Moçambique","https://sdo.co.mz/"],
 ["Empower","https://www.empower.co.mz/"],
 ["ReliefWeb","https://reliefweb.int/jobs?search=country%3AMozambique"],
 ["ProAzul","https://www.proazul.gov.mz/anuncios-de-vagas/"],
 ["Portal do Governo","https://www.portaldogoverno.gov.mz/"]
];

async function obter(url) {
  const r = await fetch(url, { signal: AbortSignal.timeout(15000), headers: { "User-Agent": "Mozilla/5.0 (compatible; ListaVagasMZ/1.0)" } });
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
    if (!/\/(vaga|job|jobs|oferta-de-emprego|ofertas-de-emprego)\/[^/]+|\/20\d\d\/\d\d\//i.test(u.pathname)) return;
    if (/\/(categor|category|tag|author|provincia)/i.test(u.pathname)) return;
    vistos.add(u.href); lista.push({ titulo, link: u.href });
  });
  return lista.slice(0, 20);
}

async function feed(url) {
  const $ = cheerio.load(await obter(new URL("/feed/", url).href), { xml: true });
  return $("item").toArray().slice(0, 20).map(i => ({
    titulo: limpo($(i).children("title").text()), link: limpo($(i).children("link").text())
  })).filter(v => v.titulo && /^https?:/.test(v.link));
}

let antes = {};
try { for (const s of JSON.parse(fs.readFileSync("site/vagas.json", "utf-8")).sites) antes[s.nome] = s; } catch {}

const resultado = [];
for (const [nome, url, soLink] of sites) {
  let vagas = [], actualizado = "";
  if (!soLink) {
    for (const metodo of [links, feed]) {
      try { vagas = await metodo(url); } catch (e) { console.log(nome, e.message); }
      if (vagas.length) break;
    }
    if (vagas.length) actualizado = new Date().toISOString();
    else if (antes[nome]) ({ vagas, actualizado } = antes[nome]);
  }
  console.log(nome, vagas.length);
  resultado.push({ nome, url, vagas, actualizado });
}
fs.writeFileSync("site/vagas.json", JSON.stringify({ sites: resultado }, null, 1));
