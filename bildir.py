# TİS Takip: yeni program eklenince diğer kullanıcılara bildirim gönderir.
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
    return next(iter(x.values()), None)
def liste(c):
    L, t = [], ''
    while True:
        o = rq(f'{B}/{c}?pageSize=300' + (f'&pageToken={t}' if t else ''))
        L += o.get('documents', []); t = o.get('nextPageToken')
        if not t: return L
def alan(d): return {k: deg(v) for k, v in d.get('fields', {}).items()}
AY = ['Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık']
GUN = ['Pazartesi','Salı','Çarşamba','Perşembe','Cuma','Cumartesi','Pazar']
bugun = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=3)).date().isoformat()
prog = {d['name'].rsplit('/', 1)[1]: alan(d) for d in liste('program')}
try:
    gorulen = set(alan(rq(f'{B}/ayarlar/bildirim')).get('gorulen') or [])
    ilk = False
except urllib.error.HTTPError as e:
    if e.code != 404: raise
    gorulen, ilk = set(), True
yeni = [] if ilk else [(i, x) for i, x in prog.items() if i not in gorulen and x.get('tur') != 'not' and (x.get('tarih') or '') >= bugun]
gonderilen = silinen = 0
if yeni:
    kul = {d['name'].rsplit('/', 1)[1]: alan(d) for d in liste('kullanicilar')}
    cih = [(d['name'], alan(d)) for d in liste('cihaz')]
    for i, x in yeni:
        try:
            t = datetime.date.fromisoformat(x['tarih'])
            zaman = f"{t.day} {AY[t.month-1]} {GUN[t.weekday()]}" + (f", {x['saat']}" if x.get('saat') else '')
        except Exception:
            zaman = x.get('tarih', '')
        govde = f"{zaman}: {x.get('baslik','')}"
        u = x.get('ekleyen')
        kim = kul[u].get('ad') if u in kul else ('Ebubekir' if u else '')
        baslik = f"{kim} program ekledi" if kim else 'Yeni program eklendi'
        for ad, c in cih:
            if c.get('uid') == x.get('ekleyen') or kul.get(c.get('uid'), {}).get('durum') == 'kapali': continue
            m = {'message': {'token': c.get('token'), 'webpush': {
                'notification': {'title': baslik[:100], 'body': govde[:300], 'icon': '/ikon192.png', 'tag': 'p-' + i},
                'fcm_options': {'link': f'https://{P}.firebaseapp.com/#program'}}}}
            try:
                rq(f'https://fcm.googleapis.com/v1/projects/{P}/messages:send', m); gonderilen += 1
            except urllib.error.HTTPError as e:
                if e.code in (400, 404):
                    rq('https://firestore.googleapis.com/v1/' + ad, m='DELETE'); silinen += 1
                else:
                    print('Gönderim hatası', e.code)
if ilk or yeni or set(prog) != gorulen:
    rq(f'{B}/ayarlar/bildirim', {'fields': {'gorulen': {'arrayValue': {'values': [{'stringValue': i} for i in sorted(prog)]}}}}, 'PATCH')
print('yeni program:', len(yeni), 'gönderilen:', gonderilen, 'silinen cihaz:', silinen, 'ilk çalışma' if ilk else '')
