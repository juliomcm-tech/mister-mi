/* Mister Mi · Mercado — mostra o que o Polymarket/Kalshi dá a 85%+ e presta contas com resultados conferidos. */
import { initPWA } from './pwa.js';
import { crest } from './game-card.js';
import { simLoad, simLogo } from './simbolos.js';
// símbolo verdadeiro da equipa (ESPN) por cima do escudo desenhado; se a imagem falhar, fica o escudo
const crestL = (n, sp) => { const u = simLogo(n, sp); return u ? `<span class="crest-w">${crest(n, sp)}<img src="${esc(u)}" alt="" loading="lazy" onerror="this.remove()"></span>` : crest(n, sp); };

const REPO = window.APP_CONFIG?.repository ?? 'juliomcm-tech/mister-mi';
const URL_DATA = () => `https://raw.githubusercontent.com/${REPO}/data/mercado.json?t=${Date.now()}`;
const MAX_AGE_H = 3;
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = p => p == null ? '—' : Math.round(p * 100) + '%';
// o Polymarket e o Kalshi contam em dólares: mostra em euros ao câmbio do dia do BCE (se não houver câmbio, fica em $)
const money = v => { if (!v) return '—'; const fx = DATA?.fx?.usd_eur, x = fx ? v * fx : v, u = fx ? '€' : '$';
  return x >= 1e6 ? (x / 1e6).toFixed(1).replace('.', ',') + ' M' + u : x >= 1e3 ? Math.round(x / 1e3) + ' mil ' + u : Math.round(x) + ' ' + u; };
const SPORT = { football: ['⚽', 'Futebol'], basketball: ['🏀', 'Basquetebol'], hockey: ['🏒', 'Hóquei'], american_football: ['🏈', 'F. americano'], mma: ['🥊', 'MMA'], tennis: ['🎾', 'Ténis'], rugby: ['🏉', 'Rugby'] };
const fmt = (d, o) => new Intl.DateTimeFormat('pt-PT', { timeZone: 'Europe/Lisbon', ...o }).format(d);
const dayKey = d => fmt(d, { year: 'numeric', month: '2-digit', day: '2-digit' });
const when = iso => { const d = new Date(iso), t = new Date(), m = new Date(Date.now() + 864e5); const day = dayKey(d) === dayKey(t) ? 'hoje' : dayKey(d) === dayKey(m) ? 'amanhã' : fmt(d, { weekday: 'short', day: '2-digit', month: '2-digit' }); return `${day} · ${fmt(d, { hour: '2-digit', minute: '2-digit' })}`; };

let DATA = null, CHECKED = 0, ERR = '', VIEW = (location.hash || '#hoje').slice(1), DAY = null, SPORT_F = 'all';

async function load() {
  ERR = ''; const btn = $('reload'); btn?.classList.add('spin');
  try {
    const r = await fetch(URL_DATA(), { cache: 'no-store' });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    DATA = await r.json(); CHECKED = Date.now();
  } catch (e) { ERR = navigator.onLine === false ? 'Sem ligação à Internet.' : 'Não consegui ler os dados do robô agora. Tenta daqui a pouco.'; }
  setTimeout(() => btn?.classList.remove('spin'), 400);
  render();
}
const ageH = () => DATA ? (Date.now() - Date.parse(DATA.updated_at)) / 36e5 : Infinity;

function card(p) {
  const s = SPORT[p.sport] || ['•', p.sport], bar = Math.round(p.p * 100);
  const two = p.pm != null && p.k != null ? `Polymarket ${pct(p.pm)} · Kalshi ${pct(p.k)}` : p.src === 'kalshi' ? `Kalshi ${pct(p.p)}` : `Polymarket ${pct(p.p)}`;
  return `<article class="card">
    <div class="meta"><span>${s[0]} ${esc(p.league_name || s[1])}</span><span>${when(p.start)}</span></div>
    <div class="row"><div class="teams">${crestL(p.teams[0], p.sport)}<div><b>${esc(p.teams[0])}</b><b>${esc(p.teams[1])}</b></div>${crestL(p.teams[1], p.sport)}</div>
      <div class="big">${pct(p.p)}</div></div>
    <div class="pick">${p.kind === 'dc' ? '🛡️' : '✅'} ${esc(p.label)}</div>
    <div class="bar"><i style="width:${bar}%"></i></div>
    <div class="foot">${two} · ${money(p.volume)} apostados</div>${typeof betBtn === 'function' ? `<div style="margin-top:8px">${betBtn(p.teams[0], p.teams[1], p.start)}</div>` : ''}</article>`;
}

function vHoje() {
  if (!DATA) return '';
  const tomorrow = dayKey(new Date(Date.now() + 864e5)), today = dayKey(new Date());
  const all = DATA.picks || [], days = { hoje: all.filter(p => dayKey(new Date(p.start)) === today), amanha: all.filter(p => dayKey(new Date(p.start)) === tomorrow) };
  if (!DAY) DAY = !days.hoje.length && days.amanha.length ? 'amanha' : 'hoje';   // à noite, se hoje já não há nada, abre em amanhã
  const L = days[DAY].filter(p => SPORT_F === 'all' || p.sport === SPORT_F);
  const sports = [...new Set(days[DAY].map(p => p.sport))];
  const S = DATA.stats?.all;
  return `<section class="hero"><img src="./assets/mister-mi.webp" alt="" width="96" height="96"><div>
      <h1>O que o dinheiro dá como <span>quase certo</span>.</h1>
      <p>Jogos em que o Polymarket ou o Kalshi dão ${pct(DATA.min_p)} ou mais a um resultado, com preço fiável. ${S && S.n ? `Até agora acertaram <b>${pct(S.hit)}</b> quando prometiam ${pct(S.promised)} (${S.n} jogos).` : 'Os resultados começam a contar a partir de agora.'}</p></div></section>
    <div class="chips">${[['hoje', 'Hoje'], ['amanha', 'Amanhã']].map(([k, t]) => `<button class="${DAY === k ? 'on' : ''}" data-day="${k}">${t} <small>${days[k].length}</small></button>`).join('')}</div>
    ${sports.length > 1 ? `<div class="chips small">${[['all', 'Todos']].concat(sports.map(s => [s, (SPORT[s] || ['', s]).join(' ')])).map(([k, t]) => `<button class="${SPORT_F === k ? 'on' : ''}" data-sport="${k}">${esc(t)}</button>`).join('')}</div>` : ''}
    ${L.length ? L.map(card).join('') : `<div class="empty">Nada a ${pct(DATA.min_p)} ou mais ${DAY === 'hoje' ? 'hoje' : 'amanhã'} por agora. Os preços ficam mais fiáveis perto dos jogos — volta mais tarde.</div>`}
    <p class="note">Cada seleção vale o que diz a percentagem. Juntar várias no mesmo boletim baixa a probabilidade (5 a 90% ≈ 59%). Estas seleções pagam pouco: o mercado acerta, mas não dá vantagem sobre as casas.</p>`;
}

function vDinheiro() {
  if (!DATA) return '';
  return `<h2>Onde está mais dinheiro</h2><p class="lead">Os jogos com mais dinheiro já negociado no Polymarket${DATA.fx ? ` (convertido de dólares ao câmbio do BCE de ${esc(DATA.fx.date.split('-').reverse().join('/'))})` : ''}. Muito dinheiro quer dizer preço mais fiável — <b>não</b> quer dizer resultado mais certo: o que diz o quão provável é, é a percentagem.</p>
    ${(DATA.top || []).map(g => { const s = SPORT[g.sport] || ['•', g.sport]; return `<article class="card slim"><div class="meta"><span>${s[0]} ${esc(g.league_name || s[1])}</span><span>${when(g.start)}</span></div>
      <div class="row"><b class="t">${esc(g.title)}</b><div class="vol">${money(g.volume)}</div></div>
      <div class="foot">Favorito: <b>${esc(g.fav || '—')}</b> ${pct(g.fav_p)}${g.draw != null ? ` · empate ${pct(g.draw)}` : ''}${g.fav_p >= DATA.min_p && g.q ? ' · <b class="ok">está nas seleções</b>' : ''}</div></article>`; }).join('') || '<div class="empty">Sem jogos.</div>'}`;
}

function aggRow(lab, a) {
  if (!a || !a.n) return `<tr><td>${esc(lab)}</td><td colspan="3" class="muted">sem jogos ainda</td></tr>`;
  const d = a.hit - a.promised;
  return `<tr><td>${esc(lab)}</td><td>${a.n}</td><td>${pct(a.promised)}</td><td class="${d >= -0.02 ? 'ok' : 'bad'}"><b>${pct(a.hit)}</b></td></tr>`;
}
// por liga: as 8 com mais jogos à vista, o resto escondido em «ver mais» para não ficar extenso
function ligas(L) {
  const E = Object.entries(L || {}); if (!E.length) return '';
  const row = ([k, v]) => aggRow(`${(SPORT[v.sport] || ['•'])[0]} ${k}`, v);
  const head = '<tr><th></th><th>Jogos</th><th>Prometia</th><th>Acertou</th></tr>';
  return `<h3>Por liga</h3><table>${head}${E.slice(0, 8).map(row).join('')}</table>${E.length > 8 ? `<details class="more"><summary>Ver mais ${E.length - 8} ligas</summary><table>${head}${E.slice(8).map(row).join('')}</table></details>` : ''}`;
}
function vResultados() {
  if (!DATA) return '';
  const S = DATA.stats || {}, A = S.all || {};
  const tbl = (title, O, lab = k => k) => `<h3>${title}</h3><table><tr><th></th><th>Jogos</th><th>Prometia</th><th>Acertou</th></tr>${Object.entries(O || {}).map(([k, v]) => aggRow(lab(k), v)).join('')}</table>`;
  return `<h2>Resultados, conferidos</h2><p class="lead">Cada seleção é guardada antes do jogo e conferida depois com o resultado oficial do Polymarket. Verde = acertou o que prometia (ou mais).</p>
    <div class="kpis"><div><small>Jogos</small><b>${A.n || 0}</b></div><div><small>Prometia</small><b>${pct(A.promised)}</b></div><div><small>Acertou</small><b class="${A.n && A.hit >= A.promised - 0.02 ? 'ok' : A.n ? 'bad' : ''}">${pct(A.hit)}</b></div></div>
    ${tbl('Por confiança', S.bands)}${tbl('Por dinheiro apostado', S.volume)}${tbl('Por desporto', S.sports, k => (SPORT[k] || ['', k]).join(' '))}${ligas(S.leagues)}
    <h3>Últimos jogos</h3>${(S.recent || []).map(r => `<div class="res"><span>${r.result === 'won' ? '<b class="ok">✓</b>' : '<b class="bad">✗</b>'} ${esc(r.label)} <small class="muted">${esc(r.title)} · ${when(r.start)}</small></span><b>${pct(r.p)}</b></div>`).join('') || '<div class="empty">Ainda nenhum jogo conferido: começa a contar a partir de agora.</div>'}
    <p class="note">Com 30+ jogos numa linha já dá para confiar no número; com menos, é sorte ou azar.</p>`;
}

function vSobre() {
  return `<h2>Como funciona</h2>
  <p class="lead">O Mister Mi deixou de juntar palpites de sites de prognósticos — falhava muito e não ajudava. Agora lê os mercados de previsão.</p>
  <ol class="how"><li><b>Lê o Polymarket e o Kalshi</b> a cada ~25 minutos (futebol, NBA, Euroliga, Liga Endesa, BBL, NHL, NFL, UFC, ténis — incluindo Challenger — e rugby).</li>
  <li><b>Fica só com preços fiáveis</b>: diferença entre compra e venda de 10 pontos ou menos e pelo menos ~1000 € negociados no jogo. O preço é a probabilidade que o dinheiro dá.</li>
  <li><b>«X mil € apostados»</b> é o dinheiro já negociado nesse jogo (o Polymarket conta em dólares; o Mi converte ao câmbio do dia). Cresce muito nas horas antes do jogo.</li>
  <li><b>Mostra o que está a ${pct(DATA?.min_p ?? 0.85)} ou mais</b>: a vitória do favorito ou, no futebol, a dupla hipótese.</li>
  <li><b>Presta contas</b>: regista antes do jogo e confere depois, por confiança, desporto e dinheiro apostado.</li></ol>
  <p class="lead">Num estudo com 4800 jogos (out.–dez. 2026) estes preços acertaram o que prometiam: um favorito a 85% ganhou ~85% das vezes. Mas não ganham às casas de apostas — servem para escolher com segurança, não para lucrar. Os mesmos preços são o filtro final do Mister Boss.</p>
  <p class="note">Simulação, sem dinheiro real · +18 · Joga com responsabilidade.</p>`;
}

function render() {
  document.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.v === VIEW));
  let h = '';
  if (ERR && !DATA) h = VIEW === 'sobre' ? vSobre() : `<div class="empty">${esc(ERR)}</div>`;
  else if (!DATA) h = '<div class="empty">A carregar…</div>';
  else {
    const old = ageH() > MAX_AGE_H;
    h = `<div class="fresh ${old ? 'old' : ''}">${old ? `⚠️ Dados de há ${Math.round(ageH())} h: o robô pode estar parado. As seleções ficam escondidas até haver dados novos.` : `Dados do robô das ${fmt(new Date(DATA.updated_at), { hour: '2-digit', minute: '2-digit' })} (o robô passa de meia em meia hora)${CHECKED ? ` · verificado às ${fmt(new Date(CHECKED), { hour: '2-digit', minute: '2-digit', second: '2-digit' })}` : ''}`}</div>`;
    h += old && VIEW !== 'resultados' && VIEW !== 'sobre' ? '' : ({ hoje: vHoje, dinheiro: vDinheiro, resultados: vResultados, sobre: vSobre }[VIEW] || vHoje)();
  }
  $('main').innerHTML = h;
}

document.addEventListener('click', e => {
  const t = e.target.closest('button'); if (!t) return;
  if (t.dataset.v) { VIEW = t.dataset.v; history.replaceState(null, '', '#' + VIEW); render(); scrollTo(0, 0); }
  else if (t.dataset.day) { DAY = t.dataset.day; SPORT_F = 'all'; render(); }
  else if (t.dataset.sport) { SPORT_F = t.dataset.sport; render(); }
  else if (t.id === 'reload') load();
});
if (!['hoje', 'dinheiro', 'resultados', 'sobre'].includes(VIEW)) VIEW = 'hoje';
addEventListener('hashchange', () => { const v = location.hash.slice(1); if (['hoje', 'dinheiro', 'resultados', 'sobre'].includes(v) && v !== VIEW) { VIEW = v; render(); } });
initPWA({ onOffline: off => { if (!off) load(); } });
simLoad(() => render());
load();
setInterval(() => { if (document.visibilityState === 'visible') load(); }, 10 * 60e3);
