/* ---------- Símbolos das equipas (lista semanal da ESPN gravada pelo robô do Mister Pro; igual em todos os Misters) ---------- */
const SIM_URL = 'https://raw.githubusercontent.com/juliomcm-tech/mister-pro/dados/simbolos.json';
const SIM_STOP = new Set('fc cf sc ac as cd sd ud sad club clube de da do del la le the afc ssc us rc rcd ca cp sl vfb vfl tsg sv fk bk if calcio futebol football futbol 1 04 05 sk cs hsc ss uc ce usl fsv gf bc sfk fco foot'.split(' '));
const SIM_ALIAS = { man: 'manchester', utd: 'united' };
const SIM_GEN = new Set('united city real athletic atletico sporting town county rovers wanderers albion deportivo sport racing olympique stade union inter internacional nacional dynamo dinamo lisboa'.split(' '));
const simNorm = s => { const t = String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(Boolean).map(w => SIM_ALIAS[w] || w);
  const k = t.filter(w => !SIM_STOP.has(w) && !/^(18|19|20)\d\d$/.test(w)); return (k.length ? k : t).join(' '); };
let SIM = null, SIM_C = {};
export function simLoad(onNew) {
  try { const c = JSON.parse(localStorage.getItem('sim_v1')); if (c && c.t) { SIM = c; if (Date.now() - (c._at || 0) < 3 * 864e5) return; } } catch (e) {}
  fetch(SIM_URL + '?t=' + Date.now(), { cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(j => {
    if (!j || !j.t) return; j._at = Date.now(); SIM = j; SIM_C = {};
    try { localStorage.setItem('sim_v1', JSON.stringify(j)); } catch (e) {}
    if (onNew) onNew();
  }).catch(() => {});
}
/* endereço do símbolo (ou null). Regras: nome exato; senão todas as palavras do nome batem e o nome da lista tem no máximo mais 1;
   senão todas as palavras do nome da lista (com 2 ou mais) batem e o nosso tem no máximo mais 1. Nunca adivinha com uma palavra genérica. */
export function simLogo(name, sport) {
  if (!SIM || !name) return null;
  const sp = sport || 'football', ck = sp + '|' + name; if (ck in SIM_C) return SIM_C[ck];
  const T = SIM.t[sp] || {}, n = simNorm(name); let p = T[n] || null;
  if (!p) {
    const A = n.split(' '), eq = (w, x) => w === x || (w.length >= 5 && x.length >= 5 && (x.startsWith(w) || w.startsWith(x)));
    let best = 9;
    for (const key in T) {
      const B = key.split(' ');
      const allA = A.every(w => B.some(x => eq(w, x))), allB = B.every(x => A.some(w => eq(w, x)));
      let extra = 9;
      if (allA && B.length - A.length <= 1 && !(A.length === 1 && SIM_GEN.has(A[0]))) extra = B.length - A.length;
      else if (allB && B.length >= 2 && A.length - B.length <= 1) extra = A.length - B.length + 0.5;
      if (extra < best) { best = extra; p = T[key]; }
    }
    // último recurso: uma palavra própria do nome (≥5 letras, não genérica) que seja sozinha o nome de um único clube da lista
    if (!p) { const H = [...new Set(A.filter(w => w.length >= 5 && !SIM_GEN.has(w) && T[w]).map(w => T[w]))]; if (H.length === 1) p = H[0]; }
  }
  return (SIM_C[ck] = p ? SIM.base + p + '&w=80&h=80' : null);
}
