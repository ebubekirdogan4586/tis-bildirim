# TİS Takip bildirimleri. Her 5 dakikada bir çalışır.
# 1) Yeni program veya not eklenince ekleyen hariç herkese bildirir.
# 2) Saati belli program ve TİS oturumlarından 1 saat ve 30 dakika önce herkese hatırlatır.
# Günlüğe yalnızca sayılar yazılır; program bilgisi yazılmaz.
import os, json, datetime, urllib.request, urllib.error
P = 'tis-takip-b0201'
B = f'https://firestore.googleapis.com/v1/projects/{P}/databases/(default)/documents'
T = os.environ['TOKEN']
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
def alan(d): return {k: deg(v) for k, v in d.get('fields', {}).items()}
def no(d): return d['name'].rsplit('/', 1)[1]
AY = ['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık']
GUN = ['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar']
simdi = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).replace(tzinfo=None)
bugun = simdi.date().isoformat()
prog = {no(d): alan(d) for d in liste('program')}
try:
    dur = alan(rq(f'{B}/ayarlar/bildirim'))
    gorulen, hatir, ilk = set(dur.get('gorulen') or []), set(dur.get('hatir') or []), False
except urllib.error.HTTPError as e:
    if e.code != 404: raise
    gorulen, hatir, ilk = set(), set(), True
kul = {no(d): alan(d) for d in liste('kullanicilar')}
cih = [(d['name'], alan(d)) for d in liste('cihaz')]
sayi = {'gonderilen': 0, 'silinen': 0}
def kim(u): return kul[u].get('ad') if u in kul else ('Ebubekir' if u else '')
def gonder(baslik, govde, etiket, haric=None):
    for ad, c in cih:
        if haric and c.get('uid') == haric: continue
        if kul.get(c.get('uid'), {}).get('durum') == 'kapali': continue
        m = {'message': {'token': c.get('token'), 'webpush': {
            'notification': {'title': baslik[:100], 'body': govde[:300], 'icon': '/ikon192.png', 'tag': etiket},
            'fcm_options': {'link': f'https://{P}.firebaseapp.com/#program'}}}}
        try:
            rq(f'https://fcm.googleapis.com/v1/projects/{P}/messages:send', m); sayi['gonderilen'] += 1
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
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
        k = kim(x.get('ekleyen'))
        if x.get('tur') == 'not':
            gonder(f"{k} not ekledi" if k else 'Yeni not eklendi', x.get('baslik', ''), 'n-' + i, x.get('ekleyen')); yeni += 1
        elif (x.get('tarih') or '') >= bugun:
            gonder(f"{k} program ekledi" if k else 'Yeni program eklendi', f"{zaman(x.get('tarih'), x.get('saat'))}: {x.get('baslik','')}", 'p-' + i, x.get('ekleyen')); yeni += 1
# 2) Saatli hatırlatmalar (1 saat ve 30 dakika önce)
olay = [(i, x.get('tarih'), x.get('saat'), x.get('baslik', ''), x.get('yer', '')) for i, x in prog.items() if x.get('tur') != 'not']
for d in liste('isyerleri'):
    w = alan(d)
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
if ilk or set(prog) != gorulen or yeni_hatir != hatir:
    v = lambda S: {'arrayValue': {'values': [{'stringValue': s} for s in sorted(S)]}}
    rq(f'{B}/ayarlar/bildirim', {'fields': {'gorulen': v(prog), 'hatir': v(yeni_hatir)}}, 'PATCH')
print('yeni:', yeni, 'hatırlatma:', hat, 'gönderilen:', sayi['gonderilen'], 'silinen cihaz:', sayi['silinen'], 'ilk çalışma' if ilk else '')
