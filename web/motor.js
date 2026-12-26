/* YapAiKupon · Tahmin Motoru 4.0, tarayıcı sürümü.
   motor4.py ile aynı hesabı yapar; kontrol4.py iki tarafı karşılaştırır. */
const Motor = (() => {
  const G = 10, LG = [0];
  for (let k = 1; k <= G; k++) LG[k] = LG[k - 1] + Math.log(k);
  const kir = (x, a, b) => Math.min(Math.max(x, a), b);
  const ln = p => Math.log(Math.max(p, 1e-6));
  const lojit = p => { p = kir(p, 1e-6, 1 - 1e-6); return Math.log(p / (1 - p)); };

  // Oranlardan marjı power yöntemiyle çıkarır: Σ (1/o)^k = 1
  function marjsiz(o) {
    if (!o || o.some(x => !(x > 1))) return null;
    const l = o.map(x => -Math.log(x));
    let k = 1;
    for (let i = 0; i < 30; i++) {
      const q = l.map(x => Math.exp(k * x)), s = q.reduce((a, b) => a + b, 0);
      k = kir(k - (s - 1) / q.reduce((a, b, j) => a + b * l[j], 0), .2, 5);
    }
    const p = l.map(x => Math.exp(k * x)), s = p.reduce((a, b) => a + b, 0);
    return p.map(x => x / s);
  }

  // (G+1)×(G+1) Dixon-Coles skor matrisi, düz dizi: [ev * (G+1) + dep]
  function matris(lh, la, rho) {
    const m = new Float64Array((G + 1) ** 2);
    let t = 0;
    for (let i = 0; i <= G; i++) for (let j = 0; j <= G; j++) {
      let p = Math.exp(i * Math.log(lh) - lh - LG[i] + j * Math.log(la) - la - LG[j]);
      if (i < 2 && j < 2) p *= Math.max(i ? (j ? 1 - rho : 1 + la * rho) : (j ? 1 + lh * rho : 1 - lh * la * rho), 1e-6);
      t += m[i * (G + 1) + j] = p;
    }
    return m.map(x => x / t);
  }
  function topla(m, f) {
    let s = 0;
    for (let i = 0; i <= G; i++) for (let j = 0; j <= G; j++) if (f(i, j)) s += m[i * (G + 1) + j];
    return s;
  }
  const EV = (i, j) => i > j, X = (i, j) => i === j, DEP = (i, j) => i < j, UST = (i, j) => i + j >= 3, KG = (i, j) => i > 0 && j > 0;
  const ms3 = m => [topla(m, EV), topla(m, X), topla(m, DEP)];

  // Marjsız 1/X/2 → (λ_ev, λ_dep)
  function lambdaCoz(p, rho) {
    let x = [Math.log(1.35) + .9 * (p[0] - p[2]), Math.log(1.35) - .9 * (p[0] - p[2])];
    const F = (a, b) => { const s = ms3(matris(Math.exp(a), Math.exp(b), rho)); return [s[0], s[2]]; }, e = 1e-4;
    for (let n = 0; n < 14; n++) {
      const f = F(...x), r = [f[0] - p[0], f[1] - p[2]];
      if (Math.max(Math.abs(r[0]), Math.abs(r[1])) < 1e-7) break;
      const a = F(x[0] + e, x[1]).map((v, i) => (v - f[i]) / e), b = F(x[0], x[1] + e).map((v, i) => (v - f[i]) / e);
      let d = a[0] * b[1] - a[1] * b[0];
      if (Math.abs(d) < 1e-6) d = 1e-6;
      x = [x[0] - kir((b[1] * r[0] - b[0] * r[1]) / d, -.4, .4), x[1] - kir((a[0] * r[1] - a[1] * r[0]) / d, -.4, .4)]
        .map(v => kir(v, Math.log(.08), Math.log(6)));
    }
    return x.map(Math.exp);
  }

  // Skor matrisini üç pazarın son olasılıklarına oturtur; bütün pazarlar tutarlı kalır.
  function uyumlu(lh, la, ms, ust, kg, rho) {
    const m = matris(lh, la, rho), n = G + 1;
    for (let t = 0; t < 40; t++) for (const [f, p] of [[EV, ms[0]], [X, ms[1]], [DEP, ms[2]], [UST, ust, 1], [KG, kg, 1]]) {
      const s = topla(m, f), k = p / s, h = f === UST || f === KG ? (1 - p) / (1 - s) : 1;
      for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) m[i * n + j] *= f(i, j) ? k : h;
    }
    const s = m.reduce((a, b) => a + b, 0);
    return m.map(x => x / s);
  }

  const gunNo = s => { const [y, a, g] = s.split('-').map(Number); return Date.UTC(y, a - 1, g) / 864e5; };
  const yumusak = u => { const b = Math.max(...u), e = u.map(x => Math.exp(x - b)), s = e.reduce((a, c) => a + c, 0); return e.map(x => x / s); };

  /* mac: {lig, ev, dep, tarih:'YYYY-AA-GG', oran:[1,X,2]|null} — adlar arşivdeki adlar olmalı */
  function tahmin(V, mac) {
    const L = V.ligler[mac.lig], A = V.ayar, rho = V.model.rho;
    if (!L) return null;
    const al = ad => {
      const t = L.t.find(x => x[0] === ad);
      if (!t) return null;
      const ara = gunNo(mac.tarih) - gunNo(t[1]) > A.ara, k = ara ? A.k : 1, kp = ara ? A.kp : 1;
      const ew = i => { const n = t[10][i >> 1]; return t[9][i] * n / (n + A.kuc); };
      return { ad, son: t[1], n: t[2], h: t[3] * k, s: t[4] * k, hp: t[5] * kp, sp: t[6] * kp, elo: t[7], form: t[8] * (ara ? .5 : 1),
        golA: ew(0), golY: ew(1), isA: ew(2), isY: ew(3), mac: t[11] };
    };
    const e = al(mac.ev), d = al(mac.dep);
    if (!e || !d || mac.ev === mac.dep) return null;
    const [mu, ev, mup, evp] = L.l, l6 = x => Math.log(kir(Math.exp(x), .08, 6));
    const lh = l6(mu + ev / 2 + e.h - d.s), la = l6(mu - ev / 2 + d.h - e.s), ph = l6(mup + evp / 2 + e.hp - d.sp), pa = l6(mup - evp / 2 + d.hp - e.sp);
    const mkt = marjsiz(mac.oran), ml = mkt ? lambdaCoz(mkt, rho).map(Math.log) : [0, 0], B = V.model[mkt ? 'oranli' : 'oransiz'];
    const yil = +mac.tarih.slice(0, 4), a = (gunNo(mac.tarih) - gunNo(yil + '-01-01') + 1) / 365.25 * 2 * Math.PI, c = Math.cos(a), s = Math.sin(a);
    const f = x => kir(Math.exp(x.reduce((t, v, i) => t + v * B.lam[i], 0)), .08, 6);
    const lamH = f([1, 1, ml[0], ml[1], ph, pa, lh, la, e.isA, d.isY, e.golA, d.golY, c, s]);
    const lamA = f([1, 0, ml[1], ml[0], pa, ph, la, lh, d.isA, e.isY, d.golA, e.golY, c, s]);
    const m0 = matris(lamH, lamA, rho), o = ms3(m0);
    let ms;
    if (mkt) {
      const g = ms3(matris(Math.exp(ph), Math.exp(pa), rho)), b = B.ms;
      ms = yumusak(mkt.map((p, i) => ln(p) + b[0] * (ln(o[i]) - ln(p)) + b[1] * (ln(g[i]) - ln(p)) + (i === 1 ? b[2] : 0) + (i === 0 ? b[3] : 0) + b[4] * ln(p)));
    } else ms = yumusak(o.map((p, i) => B.ms[0] * ln(p) + (i === 1 ? B.ms[1] : 0) + (i === 0 ? B.ms[2] : 0)));
    const iki = (p, b) => 1 / (1 + Math.exp(-(lojit(p) * b[0] + b[1])));
    const ust = iki(topla(m0, UST), B.ust), kg = iki(topla(m0, KG), B.kg);
    return { lamH, lamA, ms, ust, kg, mkt, e, d };
  }

  /* Bir maçın bütün pazarları, uyumlu matristen */
  function pazarlar(m) {
    const p = f => topla(m, f), r = [];
    const ekle = (grup, ad, f, kod) => r.push({ grup, ad, p: p(f), kod });
    ekle('Maç sonucu', '1', EV, 'ms0'); ekle('Maç sonucu', 'X', X, 'ms1'); ekle('Maç sonucu', '2', DEP, 'ms2');
    ekle('Çifte şans', '1X', (i, j) => i >= j); ekle('Çifte şans', '12', (i, j) => i !== j); ekle('Çifte şans', 'X2', (i, j) => i <= j);
    for (const c of [1.5, 2.5, 3.5]) {
      const y = String(c).replace('.', ',');
      ekle('Toplam gol', y + ' üst', (i, j) => i + j > c, c === 2.5 ? 'ust' : ''); ekle('Toplam gol', y + ' alt', (i, j) => i + j < c, c === 2.5 ? 'alt' : '');
    }
    ekle('Karşılıklı gol', 'Var', KG, 'kgv'); ekle('Karşılıklı gol', 'Yok', (i, j) => !KG(i, j), 'kgy');
    ekle('Takım golü', 'Ev 1,5 üst', i => i > 1); ekle('Takım golü', 'Dep. 1,5 üst', (i, j) => j > 1);
    ekle('Kombine', '1 ve 2,5 üst', (i, j) => EV(i, j) && UST(i, j)); ekle('Kombine', '2 ve 2,5 üst', (i, j) => DEP(i, j) && UST(i, j));
    ekle('Kombine', 'KG var ve 2,5 üst', (i, j) => KG(i, j) && UST(i, j));
    return r;
  }

  // Poisson-binom: maç başına tutma olasılıklarından doğru sayısı dağılımı
  function dagilim(q) {
    let d = [1];
    for (const x of q) { const y = new Array(d.length + 1).fill(0); d.forEach((v, i) => { y[i] += v * (1 - x); y[i + 1] += v * x; }); d = y; }
    return d;
  }
  /* Spor Toto: kolon bütçesi içinde P(en az `hedef` doğru) en yüksek olacak tekli/çift/üçlü dağılımı.
     p: [[p1,px,p2],...]. Yerel arama; birden çok başlangıç. */
  function toto(p, butce, hedef) {
    const n = p.length, S = p.map(r => [0, 1, 2].sort((a, b) => r[b] - r[a]));
    const kap = p.map((r, i) => { const a = r[S[i][0]], b = a + r[S[i][1]]; return [0, a, b, 1]; });
    const puan = k => { const d = dagilim(k.map((v, i) => kap[i][v])); let s = 0; for (let i = hedef; i <= n; i++) s += d[i]; return s; };
    const bedel = k => k.reduce((a, b) => a * b, 1);
    let iyi = null;
    for (let uclu = 0; 3 ** uclu <= butce && uclu <= n; uclu++) {
      const zor = p.map((r, i) => i).sort((a, b) => kap[a][1] - kap[b][1]);
      let k = new Array(n).fill(1);
      zor.slice(0, uclu).forEach(i => k[i] = 3);
      let v = puan(k);
      for (let tur = 0; tur < 60; tur++) {
        let en = v + 1e-12, sec = null;
        const dene = y => { if (bedel(y) <= butce) { const s = puan(y); if (s > en) { en = s; sec = y; } } };
        for (let i = 0; i < n; i++) for (let a = 1; a <= 3; a++) {
          if (a === k[i]) continue;
          const y = k.slice(); y[i] = a; dene(y);
          for (let j = i + 1; j < n; j++) for (let b = 1; b <= 3; b++) if (b !== k[j]) { const z = y.slice(); z[j] = b; dene(z); }
        }
        if (!sec) break;
        k = sec; v = en;
      }
      if (!iyi || v > iyi.v + 1e-12) iyi = { k, v };
    }
    return p.map((_, i) => S[i].slice(0, iyi.k[i]).sort());
  }

  // Farklı kaynaklardaki takım adlarını eşler
  const ES = { utd: 'united', st: 'saint', munich: 'munchen', kobenhavn: 'copenhagen', sp: 'sporting', ath: 'athletic' };
  const BOS = new Set('fc cf afc sc ac fk sk bk sv as if ff ca cd ud rc club football futbol calcio de the jk us ssc ss vfl vfb tsg spor kulubu'.split(' '));
  const TAKMA = { istanbulbasaksehir: 'basaksehir', rizespor: 'rizespor', caykurrizespor: 'rizespor', gaziantepfk: 'gaziantep', buyuksehyr: 'basaksehir', manunited: 'manchesterunited', manutd: 'manchesterunited', mancity: 'manchestercity',
    tottenhamhotspur: 'tottenham', wolverhamptonwanderers: 'wolves', wolverhampton: 'wolves', nottmforest: 'nottinghamforest', qpr: 'queensparkrangers', sheffieldweds: 'sheffieldwednesday', brightonandhovealbion: 'brighton',
    athleticmadrid: 'atleticomadrid', athleticbilbao: 'bilbao', athletic: 'bilbao', sociedad: 'realsociedad', betis: 'realbetis', celta: 'celtavigo', espanol: 'espanyol', vallecano: 'rayovallecano',
    internazionale: 'inter', intermilan: 'inter', hellasverona: 'verona', bayernmunich: 'bayernmunchen', borussiadortmund: 'dortmund', '1899hoffenheim': 'hoffenheim', borussiamonchengladbach: 'monchengladbach',
    mgladbach: 'monchengladbach', koln: 'cologne', '1koln': 'cologne', rbleipzig: 'leipzig', bayer04leverkusen: 'leverkusen', bayerleverkusen: 'leverkusen', bleverkusen: 'leverkusen', eintrachtfrankfurt: 'frankfurt', einfrankfurt: 'frankfurt',
    werderbremen: 'bremen', parissaintgermain: 'parissg', psg: 'parissg', marsilya: 'marseille', saintetienne: 'etienne', sportinglisbon: 'sportingcp', sportinglisboa: 'sportingcp', sportingbraga: 'braga', vitoriaguimaraes: 'guimaraes', vitoria: 'guimaraes',
    psveindhoven: 'psv', fenerbahce: 'fenerbahce', goztep: 'goztepe', gencbirligi: 'genclerbirligi', karagumruk: 'karagumruk', fatihkaragumruk: 'karagumruk', addemirspor: 'adanademirspor', bberzurumspor: 'erzurumspor', erzurumbb: 'erzurumspor', amedsportif: 'amed', amedspor: 'amed', amedsportiffaaliyetler: 'amed' };
  const BELLEK = new Map();
  function norm(ham) {
    if (BELLEK.has(ham)) return BELLEK.get(ham);
    let s = String(ham || '').toLocaleLowerCase('tr').replace(/[ıi̇]/g, 'i').replace(/ł/g, 'l').replace(/ø/g, 'o').replace(/đ|ð/g, 'd').replace(/æ/g, 'ae').replace(/ß/g, 'ss').normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
    const t = s.replace(/\ba\.\s?ş\.?|\ba\.\s?s\.?(?=\s|$)/g, ' ').replace(/['’]/g, '').replace(/[^a-z0-9]+/g, ' ').trim().split(' ').map(x => ES[x] || x).filter(x => !BOS.has(x) && !/^(18|19|20)\d\d$/.test(x));
    const b = t.join('');
    BELLEK.set(ham, TAKMA[b] || b);
    return TAKMA[b] || b;
  }
  function benzer(a, b) { // Dice, ikili harf
    if (a === b) return 1;
    const g = x => { const m = new Map(); for (let i = 0; i < x.length - 1; i++) { const k = x.slice(i, i + 2); m.set(k, (m.get(k) || 0) + 1); } return m; };
    const A = g(a), B = g(b); let o = 0;
    for (const [k, v] of A) o += Math.min(v, B.get(k) || 0);
    return 2 * o / Math.max(1, a.length + b.length - 2);
  }
  function esle(ad, adaylar) {
    const h = norm(ad);
    if (!h) return null;
    const s = adaylar.map(x => { const n = norm(x), [k, u] = h.length < n.length ? [h, n] : [n, h]; return [n === h ? 2 : Math.max(benzer(h, n), k.length >= 4 && u.startsWith(k) ? .9 : 0), x]; }).sort((a, b) => b[0] - a[0]);
    if (!s.length) return null;
    return s[0][0] === 2 || (s[0][0] >= .8 && s[0][0] - (s[1] ? s[1][0] : 0) >= .05) ? s[0][1] : null;
  }

  return { G, marjsiz, matris, uyumlu, lambdaCoz, tahmin, pazarlar, dagilim, toto, esle, norm, topla };
})();
if (typeof module !== 'undefined') module.exports = Motor;
