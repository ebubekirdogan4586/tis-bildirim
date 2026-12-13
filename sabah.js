// Sabah özeti için yasal süreleri uygulamanın KENDİ hesabıyla bulur (tek kaynak: canlı index.html).
// Kullanım: TZ=Europe/Istanbul node sabah.js isyerleri.json  ->  JSON: [{d, ad, kr, isyeri}]
const fs = require('fs');
(async () => {
  const W = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const h = await (await fetch('https://tis-takip-b0201.firebaseapp.com/index.html', { cache: 'no-store' })).text();
  const a = h.indexOf('const p2='), b = h.indexOf('const hepsi=');
  if (a < 0 || b < 0) throw new Error('Süre hesabı index.html içinde bulunamadı');
  const kod = h.slice(a, b);
  const S = new Function('__W', kod + '\nW = __W;\nreturn {L: W.flatMap(sureler), kalan, today};')(W);
  const out = S.L.filter(x => S.kalan(x.d) >= -30).sort((x, y) => (x.d < y.d ? -1 : x.d > y.d ? 1 : 0))
    .map(x => ({ d: x.d, ad: x.ad, kr: !!x.kr, k: S.kalan(x.d), isyeri: x.w.ad || '' }));
  process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(String(e)); process.exit(1); });
