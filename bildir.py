# TİS Takip bildirimleri. Her 5 dakikada bir çalışır.
# 1) Yeni program veya not eklenince ekleyen hariç herkese bildirir.
# 2) Saati belli program ve TİS oturumlarından 1 saat ve 30 dakika önce herkese hatırlatır.
# 3) Talimatlar: yeni talimat yöneticiye, durum değişikliği talimatı verene, teslim hatırlatması yöneticiye gider.
# 4) Temsilci talepleri: yeni talep yönetime, İnceleniyor / Çözüldü talebi gönderen temsilciye gider.
# 5) Sabah özeti: hafta içi 08:30'da yalnızca yöneticiye o günün programı ve 15 gün içindeki yasal süreler.
#    Süreler uygulamanın kendi hesabıyla bulunur (sabah.js, canlı index.html).
# 6) Doğum günleri: her sabah 09:00'da yönetim, denetleme, disiplin, komite ve temsilciler birbirinin doğum gününü öğrenir.
#    Üyelerinki için bildirim gitmez.
# 7) Şubeler: kurulan, kullanım sınırına yaklaşan ya da sınırı aşıp duran şube yalnızca yöneticiye bildirilir.
# 8) Şube ödemeleri: ödeme gününden 3 gün önce ve geciktiği ilk gün yalnızca yöneticiye (her sabah 09:00'dan sonra bir kez).
# 9) Manisa bitince aynı betik her şubenin kendi kasası için ayrı çalışır (PROJE, KASA, SITE); 5, 7 ve 8 dışındaki farklar yalnız adrestir.
#    Hiç bildirim açılmamış ve durdurulmuş şubede bir şey yapılmaz.
#    Temsilciler program, not ve hatırlatma bildirimi almaz.
# OKUMA TASARRUFU: program, talimat ve taleplerin tamamı yalnız bir şey değişince okunur. Değişiklik, sayımla ve açık
#    kayıtlarla anlaşılır (acik_kayitlar). Kişiler ve cihazlar yalnız bildirim gönderilecekse okunur.
# Günlüğe yalnızca sayılar yazılır; program bilgisi ve şube adı yazılmaz (bu depo herkese açık).
import http.client, os, sys, json, datetime, subprocess, tempfile, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
MANISA, SUBELER = 'tis-takip-b0201', 'sendika-perosnel'
P = os.environ.get('PROJE') or MANISA
KASA, SITE, SUBE = os.environ.get('KASA') or '(default)', os.environ.get('SITE') or P, P != MANISA
B = f'https://firestore.googleapis.com/v1/projects/{P}/databases/{KASA}/documents'
T = os.environ['TOKEN']
YON = '' if SUBE else os.environ.get('YONETICI_UID', '').strip()
def rq(u, d=None, m=None):
    r = urllib.request.Request(u, json.dumps(d).encode() if d is not None else None,
        {'Authorization': 'Bearer ' + T, 'Content-Type': 'application/json'}, method=m)
    with urllib.request.urlopen(r, timeout=30) as f:
        return json.load(f)
def deg(x):
    if 'arrayValue' in x: return [deg(y) for y in x['arrayValue'].get('values', [])]
    if 'mapValue' in x: return {k: deg(v) for k, v in x['mapValue'].get('fields', {}).items()}
    return next(iter(x.values()), None)
def liste(c):
    L, t = [], ''
    while True:
        o = rq(f'{B}/{c}?pageSize=300' + (f'&pageToken={t}' if t else ''))
        L += o.get('documents', []); t = o.get('nextPageToken')
        if not t: return L
def sorgu(c, a, op, v):
    # Yalnız eşleşen kayıtlar okunur (tek alanlı sorgu, ayrıca dizin gerekmez)
    o = rq(f'{B}:runQuery', {'structuredQuery': {'from': [{'collectionId': c}], 'where': {'fieldFilter': {'field': {'fieldPath': a}, 'op': op, 'value': v}}}})
    return [x['document'] for x in o if 'document' in x]
def adet(c, a=None, v=None):
    # Sayım 1.000 kayda kadar tek okuma sayılır
    q = {'from': [{'collectionId': c}]}
    if a: q['where'] = {'fieldFilter': {'field': {'fieldPath': a}, 'op': 'EQUAL', 'value': {'stringValue': v}}}
    o = rq(f'{B}:runAggregationQuery', {'structuredAggregationQuery': {'structuredQuery': q, 'aggregations': [{'alias': 'n', 'count': {}}]}})
    return int(o[0]['result']['aggregateFields']['n']['integerValue'])
def alan(d): return {k: deg(v) for k, v in d.get('fields', {}).items()}
def no(d): return d['name'].rsplit('/', 1)[1]
AY = ['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık']
GUN = ['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar']
simdi = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).replace(tzinfo=None)
bugun = simdi.date().isoformat()
yarin = (simdi.date() + datetime.timedelta(days=1)).isoformat()
if SUBE:
    try:
        if alan(rq(f'{B}/ayarlar/durum')).get('kapali') is True: print('kapalı'); sys.exit()
    except urllib.error.HTTPError as e:
        if e.code != 404: raise
    if not rq(f'{B}/cihaz?pageSize=1').get('documents'):
        rq(f'{B}/ayarlar/bildirim', m='DELETE')  # sonradan biri açınca ilk çalışma sayılsın, eski kayıtlar topluca gitmesin
        print('bildirim açan yok'); sys.exit()
try:
    dur = alan(rq(f'{B}/ayarlar/bildirim'))
    gorulen, hatir, ilk = set(dur.get('gorulen') or []), set(dur.get('hatir') or []), False
    tgor, tilk = set(dur.get('talimat') or []), 'talimat' not in dur
    pgor, pilk = set(dur.get('talep') or []), 'talep' not in dur
    sabah = dur.get('sabah') or ''
    dogum = dur.get('dogum') or ''
    sgor = set(dur.get('sube') or [])
    odeme = dur.get('odeme') or ''
except urllib.error.HTTPError as e:
    if e.code != 404: raise
    gorulen, hatir, ilk = set(), set(), True
    tgor, tilk = set(), True
    pgor, pilk = set(), True
    sabah = dogum = odeme = ''
    sgor = set()
sayi = {'gonderilen': 0, 'silinen': 0}
class Tembel:
    # Kişiler ve cihazlar: ilk gerektiğinde bir kez okunur
    @property
    def kul(self):
        if 'k' not in self.__dict__: self.k = {no(d): alan(d) for d in liste('kullanicilar')}
        return self.k
    @property
    def cih(self):
        if 'c' not in self.__dict__: self.c = [(d['name'], alan(d)) for d in liste('cihaz')]
        return self.c
O = Tembel()
TAM = simdi.hour == 5 and simdi.minute < 10  # günde bir kez her şey baştan okunur: sayımın göremediği bir fark kaldıysa kapanır
def dene(f, yoksa):
    # Sorgu ya da sayım çalışmazsa eskisi gibi tamamı okunur; bildirimler kesilmez
    try: return f()
    except (OSError, http.client.HTTPException, KeyError, IndexError, ValueError) as e: print('Sorgu yapılamadı:', getattr(e, 'code', type(e).__name__)); return yoksa
def acik_kayitlar(c, bitmis, acik, gor, bilinmiyor):
    # Döner: (kayıtlar, tamamı mı). Biten kayıt sayısı aynıysa ve açıkken görülen hiçbir kayıt eksilmediyse yalnız açıklar yeter.
    def kisa():
        L = {no(d): alan(d) for d in sorgu(c, 'durum', 'IN', {'arrayValue': {'values': [{'stringValue': x} for x in acik]}})}
        G = [a.split('|') for a in gor if a.count('|') == 1]
        bit = sum(d == bitmis for _, d in G)
        return L if all((i in L) == (d != bitmis) for i, d in G) and adet(c, 'durum', bitmis) == bit and adet(c) == len(L) + bit else None
    L = None if bilinmiyor or TAM else dene(kisa, None)
    if L is not None: return L, False
    return {no(d): alan(d) for d in liste(c)}, True
hafta = (simdi.date() - datetime.timedelta(days=7)).isoformat()  # geçmiş haftanın notları da doğrudan görülsün
def kisa_program():
    L = {no(d): alan(d) for d in sorgu('program', 'tarih', 'GREATER_THAN_OR_EQUAL', {'stringValue': hafta})}
    return L if set(L) <= gorulen and adet('program') == len(gorulen) else None
prog = None if ilk or TAM else dene(kisa_program, None)
if prog is None: prog = {no(d): alan(d) for d in liste('program')}; yeni_gor = set(prog)
else: yeni_gor = gorulen
# Yönetici kim? Manisa: YONETICI_UID; tanımlı değilse kullanicilar'da olmayan. Şube: cihaz kaydındaki doğrulanmış
# e-postası (e) panelde yazan yöneticininkiyle aynı olan; yöneticisi değişen şubede eskisi bildirim alamaz.
def sade(e):
    a, _, b = str(e or '').strip().lower().partition('@')
    return (a.replace('.', '') if b in ('gmail.com', 'googlemail.com') else a) + '@' + b
YE = sade(os.environ.get('SUBE_EPOSTA')) if SUBE else '@'
def yon_mu(u):
    if SUBE: return YE != '@' and any(c.get('uid') == u and sade(c.get('e')) == YE for _, c in O.cih)
    return u == YON if YON else u not in O.kul
def tem(u): return u in O.kul and O.kul[u].get('rol') != 'yonetim'  # rolü yönetim olmayan herkes kısıtlı
def kim(u):
    # Yönetici kişi adıyla değil göreviyle görünür
    a = (O.kul[u].get('ad') or '') if u and u in O.kul else ('Şube Personeli' if u else '')
    return 'Şube Personeli' if a.lower().startswith('ebubek') else a
def gonder(baslik, govde, etiket, haric=None, kime=None, link='#program', acil=False):
    # kime: None = yönetim (temsilciler hariç herkes), 'yonetici' = yalnızca yönetici, başka değer = o kullanıcı (uid)
    O.kul  # kişiler ilk gönderimden önce okunsun: okuma hata verirse yarım gönderim olmasın
    for ad, c in O.cih:
        u = c.get('uid')
        if not u or (haric and u == haric): continue
        yon = yon_mu(u)
        # Yönetici dışında yalnızca onaylı kişiler alır: silinen, bekleyen ve kapalı hesaplar almaz.
        if not yon and O.kul.get(u, {}).get('durum') != 'onayli': continue
        if kime is None and tem(u) and not yon: continue
        if kime == 'yonetici' and not yon: continue
        if kime not in (None, 'yonetici') and u != kime: continue
        n = {'title': baslik[:100], 'body': govde[:300], 'icon': '/ikon192.png', 'tag': etiket}
        if acil: n.update({'requireInteraction': True, 'renotify': True, 'vibrate': [300, 100, 300, 100, 300]})
        m = {'message': {'token': c.get('token'), 'webpush': {
            'headers': {'Urgency': 'high'} if acil else {},
            'notification': n,
            'fcm_options': {'link': f'https://{SITE}.firebaseapp.com/{link}'}}}}
        try:
            rq(f'https://fcm.googleapis.com/v1/projects/{P}/messages:send', m); sayi['gonderilen'] += 1
        except urllib.error.HTTPError as e:
            try: hata = e.read().decode('utf-8', 'replace')
            except Exception: hata = ''
            # Yalnızca geçersiz/iptal edilmiş token silinir; başka 400 hataları (ör. mesaj biçimi) cihazı silmez.
            if e.code == 404 or 'UNREGISTERED' in hata or (e.code == 400 and 'registration token' in hata):
                try: rq('https://firestore.googleapis.com/v1/' + ad, m='DELETE'); sayi['silinen'] += 1
                except urllib.error.HTTPError: pass
            else:
                print('Gönderim hatası', e.code)
def zaman(tarih, saat):
    try:
        t = datetime.date.fromisoformat(tarih)
        return f"{t.day} {AY[t.month-1]} {GUN[t.weekday()]}" + (f", {saat}" if saat else '')
    except Exception:
        return tarih or ''
# 1) Yeni program ve notlar
yeni = 0
if not ilk:
    for i, x in prog.items():
        if i in gorulen: continue
        k = 'Destek' if SUBE and x.get('ekleyenAd') == 'Destek' else kim(x.get('ekleyen'))  # şubeye merkezden girip ekleyen
        if x.get('tur') == 'not':
            gonder(f"{k} not ekledi" if k else 'Yeni not eklendi', x.get('baslik', ''), 'n-' + i, x.get('ekleyen')); yeni += 1
        elif (x.get('tarih') or '') >= bugun:
            gonder(f"{k} program ekledi" if k else 'Yeni program eklendi', f"{zaman(x.get('tarih'), x.get('saat'))}: {x.get('baslik','')}", 'p-' + i, x.get('ekleyen')); yeni += 1
# 2) Saatli hatırlatmalar (1 saat ve 30 dakika önce)
olay = [(i, x.get('tarih'), x.get('saat'), x.get('baslik', ''), x.get('yer', '')) for i, x in prog.items() if x.get('tur') != 'not']
isy = []
for d in liste('isyerleri') if simdi.hour >= 5 else ():  # gece yarısı oturum hatırlatması olmaz
    w = alan(d); isy.append(dict(w, id=no(d)))
    for j, o in enumerate(sorted(w.get('oturumlar') or [], key=lambda o: o.get('tarih') or '')):
        if isinstance(o, dict):
            olay.append((f"o-{no(d)}-{o.get('tarih')}-{o.get('saat')}", o.get('tarih'), o.get('saat'), f"{w.get('ad','')}, {j+1}. TİS oturumu", o.get('yer', '')))
yeni_hatir, hat = set(), 0
for i, tarih, saat, baslik, yer in olay:
    if tarih != bugun or not saat: continue
    try: an = datetime.datetime.fromisoformat(f'{tarih}T{saat}')
    except ValueError: continue
    dk = (an - simdi).total_seconds() / 60
    if dk <= 0: continue
    for esik, yazi in ((30, '30 dakika sonra'), (60, '1 saat sonra')):
        a = f'{i}|{tarih}|{saat}|{esik}'
        if a in hatir: yeni_hatir.add(a); continue
        if dk <= esik:
            if esik == 60 and f'{i}|{tarih}|{saat}|30' in hatir | yeni_hatir: yeni_hatir.add(a); continue
            if not ilk:
                y = yazi if dk > (50 if esik == 60 else 20) else f'{max(1, round(dk))} dakika sonra'
                gonder(f"{y}: {baslik}", f"Saat {saat}" + (f", {yer}" if yer else ''), f'h-{i}-{esik}'); hat += 1
            yeni_hatir.add(a)
            if esik == 30: yeni_hatir.add(f'{i}|{tarih}|{saat}|60')
            break
yeni_hatir |= {a for a in hatir if f'|{bugun}|' in a}
# 3) Talimatlar
tal, tam = acik_kayitlar('talimatlar', 'yapildi', ('yeni', 'alindi', 'yapiliyor'), tgor, tilk)
yeni_tgor, tsay = set() if tam else {a for a in tgor if a.split('|')[0] not in tal}, 0
DURUM = {'alindi': 'talimatınızı gördü', 'yapiliyor': 'talimatınız üzerinde çalışıyor', 'yapildi': 'talimatınızı tamamladı'}
for i, x in tal.items():
    d, metin, ver = x.get('durum') or 'yeni', x.get('metin', ''), x.get('veren')
    teslim, acil = x.get('teslim') or '', x.get('oncelik') == 'acil'
    a = f'{i}|{d}'
    yeni_tgor.add(a)
    if a not in tgor and not tilk:
        if d == 'yeni':
            bas = f"ACİL TALİMAT: {x.get('verenAd') or kim(ver)}" if acil else f"{x.get('verenAd') or kim(ver)} talimat verdi"
            gonder(bas, metin + (f" (Teslim: {zaman(teslim, '')})" if teslim else ''), 't-' + i, kime='yonetici', link='#talimat', acil=acil); tsay += 1
        elif d in DURUM and ver:
            gonder(f"Şube Personeli {DURUM[d]}", metin, 'td-' + i, kime=ver, link='#talimat'); tsay += 1
    if d != 'yapildi' and teslim and simdi.hour >= 9:
        for gun, yazi in ((bugun, 'Teslim bugün'), (yarin, 'Teslim yarın')):
            r = f'{i}|r|{gun}'
            if teslim == gun:
                if r not in tgor and not tilk:
                    gonder(f"{yazi}: {x.get('verenAd') or kim(ver)} talimatı", metin, 'tr-' + i, kime='yonetici', link='#talimat', acil=acil); tsay += 1
                yeni_tgor.add(r)
    yeni_tgor |= {r for r in tgor if r.startswith(f'{i}|r|')}
# 4) Temsilci talepleri
tlp, tam = acik_kayitlar('talepler', 'cozuldu', ('yeni', 'inceleniyor'), pgor, pilk)
yeni_pgor, psay = set() if tam else {a for a in pgor if a.split('|')[0] not in tlp}, 0
for i, x in tlp.items():
    d, konu, gon = x.get('durum') or 'yeni', x.get('konu', ''), x.get('gonderen')
    a = f'{i}|{d}'
    yeni_pgor.add(a)
    if a in pgor or pilk: continue
    if d == 'yeni':
        gonder(f"Yeni temsilci talebi: {x.get('isyeriAd', '')}", f"{x.get('gonderenAd', '')}: {konu}", 'tp-' + i, link='#talepler'); psay += 1
    elif d in ('inceleniyor', 'cozuldu') and gon in O.kul:
        if d == 'inceleniyor':
            gonder('Talebiniz inceleniyor', konu, 'tpd-' + i, kime=gon, link='#taleplerim')
        else:
            gonder('Talebiniz çözüldü', f"{konu}: {x.get('cozumNot', '')}", 'tpd-' + i, kime=gon, link='#taleplerim')
        psay += 1
# 5) Sabah özeti
yeni_sabah, ssay = sabah, 0
if not ilk and sabah != bugun and simdi.weekday() < 5 and (8, 30) <= (simdi.hour, simdi.minute) and simdi.hour < 12:
    bp = sorted(((s or ''), b) for _, t, s, b, _ in olay if t == bugun)
    parca = ['Bugün: ' + '; '.join((f'{s} ' if s else '') + b for s, b in bp) if bp else 'Bugün program yok']
    try:
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as fh: json.dump(isy, fh)
        # Canlı sayfadan gelen kod erişim anahtarını görmesin: dar ortam, yalnızca iki dosyayı okuyabilir.
        js = os.path.abspath('sabah.js')
        S = json.loads(subprocess.run(['node', '--permission', '--allow-fs-read=' + js, '--allow-fs-read=' + fh.name, js, fh.name],
                                      capture_output=True, text=True, timeout=60,
                                      env={'PATH': os.environ.get('PATH', ''), 'TZ': 'Europe/Istanbul'}, check=True).stdout)
        S = sorted((x for x in S if -30 <= x['k'] <= 15 and 'oturum' not in x['ad']), key=lambda x: (not x['kr'], x['d']))
        if S:
            gun = lambda k: 'bugün' if k == 0 else (f'{-k} gün geçti' if k < 0 else f'{k} gün')
            parca.append(f'Yasal süre ({len(S)}): ' + '; '.join(f"{'⚠ ' if x['kr'] else ''}{x['isyeri']} – {x['ad'].replace(', yetki düşer', '')}, {gun(x['k'])}" for x in S[:3]) + (' …' if len(S) > 3 else ''))
        else:
            parca.append('15 gün içinde yasal süre yok')
    except Exception as e:
        print('Sabah süre hesabı hatası:', type(e).__name__)
        parca.append('Yasal süreler hesaplanamadı, uygulamadan bakın')
    t = simdi.date()
    gonder(f'Günaydın · {t.day} {AY[t.month-1]} {GUN[t.weekday()]}', ' · '.join(parca), 's-' + bugun, kime='yonetici', link='#'); ssay = 1
    yeni_sabah = bugun
# 6) Doğum günleri
yeni_dogum, dsay = dogum, 0
if not ilk and dogum != bugun and 9 <= simdi.hour < 12:
    # Buradaki hata öteki bildirimlerin durum kaydını engellemesin
    try:
        t = simdi.date(); artik = (t + datetime.timedelta(days=1)).month
        gunler = {(t.day, t.month)} | ({(29, 2)} if (t.day, t.month) == (28, 2) and artik == 3 else set())  # 29 Şubat, artık olmayan yılda 28'inde
        acik = lambda u: yon_mu(u) or O.kul.get(u, {}).get('durum') == 'onayli'
        D = sorted((x.get('ad') or '', no(d)) for d in liste('dogum') for x in [alan(d)]
            if x.get('aktif') is True and acik(no(d)) and x.get('t') in ('yk', 'gv') and all(str(x.get(a) or '').isdigit() for a in ('gun', 'ay')) and (int(x['gun']), int(x['ay'])) in gunler)
        yeni_dogum = bugun  # liste okundu: gönderim yarıda kalsa da aynı gün tekrarlanmaz
        for u in {c.get('uid') for _, c in O.cih if c.get('uid')} if D else ():
            if not yon_mu(u) and u in O.kul and O.kul[u].get('rol') not in ('yonetim', 'temsilci'): continue
            A = [ad for ad, i in D if i != u and ad]  # kişiye kendi doğum günü bildirilmez
            if A: gonder('Bugün doğum günü' if len(A) == 1 else f'Bugün {len(A)} doğum günü', ', '.join(A), 'dg-' + bugun, kime=u, link='#dogumgunu'); dsay += 1
    except Exception as e:
        print('Doğum günü hatası:', type(e).__name__)
# 7) Şubeler: haber dosyasında yalnızca şube kimliği vardır, adı Manisa'nın kaydından okunur
yeni_sgor, sbsay = sgor, 0
try:
    if SUBE: raise StopIteration
    with urllib.request.urlopen('https://sendika-perosnel.web.app/k/haber.json', timeout=15) as f: H = json.load(f)
    H = [(str(i), t, f'{i}|{t}|{z}') for i, t, z in H if t in ('kuruldu', 'uyari', 'sinir')]
    yeniler = [h for h in H if h[2] not in sgor]; okunan = {h[2] for h in H}
    ad = {no(d): alan(d).get('ad') for d in liste('subeler')} if yeniler else {}
    for i, t, a in yeniler:
        n = ad.get(i) or 'Örnek Şube'
        if t == 'kuruldu': gonder(f'{n} hazır', 'Giriş linkini şube yöneticisine gönderebilirsiniz.', 'sb-' + i, kime='yonetici', link='#admin-sube-' + i)
        elif t == 'uyari': gonder(f'{n} çok kullanılıyor', 'Aylık kullanım sınırının yarısını geçti. Sınıra ulaşırsa şube durur.', 'sb-' + i, kime='yonetici', link='#admin-sube-' + i)
        else: gonder(f'{n} durduruldu', 'Aylık kullanım sınırı aşıldı. Yeniden açmak için dokunun.', 'sb-' + i, kime='yonetici', link='#admin-sube-' + i, acil=True)
        sbsay += 1
    yeni_sgor = okunan
except StopIteration: pass
except Exception as e:
    print('Şube haberi okunamadı:', type(e).__name__)
# 8) Şube ödemeleri. Hesap, uygulamadaki subeler.js ile aynıdır: durdurulduğu günden sonraki vadelere borç yazılmaz
def vade(ilk_gun, i):
    y, a, g = map(int, ilk_gun.split('-')); t = a - 1 + i; y, a = y + t // 12, t % 12 + 1
    son = (datetime.date(y + a // 12, a % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return f'{y}-{a:02d}-{min(g, son):02d}'
def odenmemis(x, son_gun):
    od, D, i = {o.get('v') for o in x.get('odenen') or []}, [], 0
    while x.get('ilk') and i < 1200:
        d = vade(x['ilk'], i); i += 1
        if d > son_gun: break
        if d not in od and not any(y['b'] < d and (not y.get('s') or d < y['s']) for y in x.get('dur') or []): D.append(d)
    return D
yeni_odeme, osay = odeme, 0
if not SUBE and not ilk and odeme != bugun and simdi.hour >= 9:
    try:
        gun_ekle = lambda n: (simdi.date() + datetime.timedelta(days=n)).isoformat()
        for d in liste('subeler'):
            x = alan(d); D = odenmemis(x, gun_ekle(3))
            tl = lambda v: f"{int(float(([u for u in x.get('ucretler') or [] if u['b'] <= v] or [{'t': 0}])[-1]['t'])):,}".replace(',', '.') + ' TL (KDV hariç)'
            for v, bas in ((gun_ekle(3), 'Ödemeye 3 gün'), (gun_ekle(-1), 'Ödeme gecikti')):
                if v in D: gonder(f"{bas}: {x.get('ad', '')}", f"{zaman(v, '')}, {tl(v)}", f'od-{no(d)}-{v}', kime='yonetici', link='#admin-sube-' + no(d)); osay += 1
        yeni_odeme = bugun
    except Exception as e:
        print('Ödeme hatırlatma hatası:', type(e).__name__)
if ilk or yeni_odeme != odeme or yeni_sgor != sgor or yeni_dogum != dogum or yeni_sabah != sabah or yeni_gor != gorulen or yeni_hatir != hatir or yeni_tgor != tgor or tilk or yeni_pgor != pgor or pilk:
    v = lambda S: {'arrayValue': {'values': [{'stringValue': s} for s in sorted(S)]}}
    rq(f'{B}/ayarlar/bildirim', {'fields': {'gorulen': v(yeni_gor), 'hatir': v(yeni_hatir), 'talimat': v(yeni_tgor), 'talep': v(yeni_pgor), 'sabah': {'stringValue': yeni_sabah}, 'dogum': {'stringValue': yeni_dogum}, 'sube': v(yeni_sgor), 'odeme': {'stringValue': yeni_odeme}}}, 'PATCH')
print('yeni:', yeni, 'hatırlatma:', hat, 'talimat:', tsay, 'talep:', psay, 'sabah:', ssay, 'doğum günü:', dsay, 'şube:', sbsay, 'ödeme:', osay, 'gönderilen:', sayi['gonderilen'], 'silinen cihaz:', sayi['silinen'], 'ilk çalışma' if ilk else '')
# 9) Şubeler: her biri ayrı süreçte; birinin hatası ötekini de Manisa'yı da etkilemez
if not SUBE:
    try:
        o = rq(f'https://firestore.googleapis.com/v1/projects/{SUBELER}/databases/(default)/documents/kurulum?pageSize=300')
        S = [('(default)', 'sendika-personel', '')] + [(k['kasa'], k['site'], k.get('eposta') or '') for k in map(alan, o.get('documents', [])) if k.get('hazir') is True]
        def calis(k):
            try: c = subprocess.run([sys.executable, os.path.abspath(__file__)], env={**os.environ, 'PROJE': SUBELER, 'KASA': k[0], 'SITE': k[1], 'SUBE_EPOSTA': k[2]}, capture_output=True, text=True, timeout=90)
            except subprocess.TimeoutExpired: return 'hata: süre doldu'
            return c.stdout.strip().replace('\n', ' | ') if c.returncode == 0 else 'hata: ' + ((c.stderr.strip().splitlines() or ['?'])[-1].split(':')[0])
        with ThreadPoolExecutor(5) as H: S = list(H.map(calis, S))
        for i, y in enumerate(S, 1): print(f'şube {i}:', y)
    except urllib.error.HTTPError as e:
        print('Şubelere erişilemedi', e.code)
    except Exception as e:
        print('Şube bildirimi hatası:', type(e).__name__)
