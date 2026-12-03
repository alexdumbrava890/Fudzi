#!/usr/bin/env python3
"""
Сборщик и анализатор единой базы треков для «Путь к Фудзияме» -> tracks.json
Запуск: python build_tracks_json.py
Зависимостей не требует (только стандартная библиотека Python 3).
"""

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ARTISTS = [
    'Три дня дождя',
    'playingtheangel',
    'МУККА',
    'pyrokinesis',
    'гнилаялирика',
    'Pepel Nahudi',
    'Нервы',
    'тринадцать карат',
    'aikko',
    'Джизус',
    'Дора',
    'неисправность',
    'Макс Корж',
    'Роки',
]

UNIQUE_TARGETS = {
    'Три дня дождя': ['Отпускай'],
    'playingtheangel': ['Фудзи', 'Фудзи. Извержение'],
    'МУККА': ['Девочка с каре'],
    'pyrokinesis': ['videoGames over'],
    'гнилаялирика': ['любить тебя легко'],
    'Pepel Nahudi': ['Заново завоевать'],
    'Нервы': ['Батареи'],
    'тринадцать карат': ['пока он тебя не бросит'],
    'aikko': ['триггерит'],
    'Джизус': ['Ван Гог'],
    'Дора': ['Втюрилась'],
    'неисправность': ['разрушительно'],
    'Макс Корж': ['Малый повзрослел'],
    'Роки': ['Любовь моя'],
}

BOOSTED_RARITIES = {
    'гнилаялирика': {'закат': 'mythic'},
    'Джизус': {'каккрасивазимавтвоейкомнате': 'mythic'},
}

FEAT_PAIR_QUERIES = [
    ('playingtheangel', 'pyrokinesis'),
    ('aikko', 'гнилаялирика'),
    ('Три дня дождя', 'МУККА'),
    ('Дора', 'МУККА'),
    ('playingtheangel', 'aikko'),
    ('pyrokinesis', 'aikko'),
    ('playingtheangel', 'МУККА'),
    ('playingtheangel', 'гнилаялирика'),
    ('aikko', 'МУККА'),
    ('тринадцать карат', 'Три дня дождя'),
    ('Три дня дождя', 'pyrokinesis'),
    ('Три дня дождя', 'Дора'),
    ('playingtheangel', 'Три дня дождя'),
    ('неисправность', 'aikko'),
    ('неисправность', 'гнилаялирика'),
    ('Джизус', 'МУККА'),
]

NEISPRAVNOST_BANNED = [
    'прятки', 'дед инсайд', 'неприлично', 'не поможет', 'траты', 'несмотря ни', 'стаф', 'безумие',
    'helldes', 'экспозиция', 'привыкли меня обсуждать', 'выбор есть всегда', 'остаюсь таким же',
    'ложное пробуждение', 'мой путь', 'смотрю снова на нее', 'смотрю снова на неё',
]


def normalize_text(s: str) -> str:
    s = str(s or '').lower().replace('ё', 'е')
    s = re.sub(r'[^a-zа-я0-9\s]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def normalize_compact(s: str) -> str:
    return normalize_text(s).replace(' ', '')


def clean_track_title(raw: str) -> str:
    s = str(raw or '')
    s = re.sub(r'\s*[\(\[](?:feat|ft|prod|при уч)\.?\s+[^\)\]]+[\)\]]', '', s, flags=re.I)
    s = re.sub(r'\s+(?:feat|ft)\.?\s+.+$', '', s, flags=re.I)
    return s.strip()


def is_clean_studio_title(track_name: str, collection_name: str) -> bool:
    t = str(track_name or '').lower()
    c = str(collection_name or '').lower()
    banned_track = r'(?:\b|\(|\[)(karaoke|караоке|cover|кавер|remix|ремикс|slowed|reverb|sped\s*up|speed\s*up|nightcore|instrumental|инструментал|minus|минус|8d|ringtone|рингтон|skit|скит|tribute|трибьют|piano\s*version|piano|пианино|acoustic|акустика|live|лайв|radio\s*edit|club\s*mix)(?:\b|\)|\])'
    banned_album = r'(?:\b|\(|\[)(karaoke|караоке|tribute|трибьют|8d|ringtone|рингтон|instrumental|инструментал|minus|минус|sped\s*up|speed\s*up|slowed)(?:\b|\)|\])'
    return not re.search(banned_track, t, re.I) and not re.search(banned_album, c, re.I)


def is_neispravnost_homonym(track_name: str, collection_name: str) -> bool:
    comb = normalize_text(f"{track_name} {collection_name}")
    return any(bad in comb for bad in NEISPRAVNOST_BANNED)


def is_dora_homonym(raw_artist: str, track_name: str, collection_name: str) -> bool:
    c = f"{raw_artist} {track_name} {collection_name}".lower()
    return bool(re.search(r'explorer|doraemon|marquez|la exploradora|nickelodeon|cartoon|kids|lullaby', c))


def is_roki_homonym(raw_artist: str, track_name: str, collection_name: str) -> bool:
    c = f"{raw_artist} {track_name} {collection_name}".lower()
    return bool(re.search(r'a\$ap|asap|balboa|sylvester|stallone|soundtrack|eye of the tiger', c))


def artist_matches_strict(canonical: str, raw_artist: str, track_name: str, collection_name: str) -> bool:
    raw = str(raw_artist or '').strip()
    raw_l = raw.lower()
    norm = normalize_text(raw)
    ns = norm.replace(' ', '')

    if canonical == 'playingtheangel':
        if re.search(r'\bplaying\s+the\s+angel\b', raw_l):
            return False
        return 'playingtheangel' in ns
    if canonical == 'гнилаялирика':
        return 'гнилаялирика' in ns or 'gnilayalirika' in ns
    if canonical == 'aikko':
        return bool(re.search(r'(?:^|[^a-z])aikko(?:$|[^a-z])', raw_l))
    if canonical == 'Джизус':
        return 'джизус' in norm or 'dzhizus' in norm
    if canonical == 'МУККА':
        return bool(re.search(r'(?:^|\s)(?:мукка|mukka)(?:\s|$)', norm)) or ns in ('мукка', 'mukka')
    if canonical == 'Нервы':
        return bool(re.search(r'(?:^|\s)(?:нервы|nervy)(?:\s|$)', norm))
    if canonical == 'Дора':
        if is_dora_homonym(raw_artist, track_name, collection_name):
            return False
        return bool(re.search(r'(?:^|\s)дора(?:\s|$)', norm)) or norm == 'dora' or 'mentaldora' in norm
    if canonical == 'Роки':
        if is_roki_homonym(raw_artist, track_name, collection_name):
            return False
        return bool(re.search(r'(?:^|\s)роки(?:\s|$)', norm))
    if canonical == 'неисправность':
        if is_neispravnost_homonym(track_name, collection_name):
            return False
        return bool(re.search(r'(?:^|\s)неисправность(?:\s|$)', norm))
    if canonical == 'Pepel Nahudi':
        return 'pepelnahudi' in ns or 'пепелнахуди' in ns
    if canonical == 'Три дня дождя':
        return 'три дня дождя' in norm or 'tri dnya dozhdya' in norm
    if canonical == 'Макс Корж':
        return 'макс корж' in norm or 'max korzh' in norm or 'maks korzh' in norm
    if canonical == 'тринадцать карат':
        return 'тринадцать карат' in norm or '13 карат' in norm or 'trinadtsat karat' in norm
    return normalize_text(canonical) in norm


def extract_feat_clause_only(raw_track: str) -> str:
    s = str(raw_track or '')
    chunks = []
    for m in re.findall(r'[\(\[](?:feat|ft|при уч)\.?\s+([^\)\]]+)[\)\]]', s, flags=re.I):
        chunks.append(m)
    tail = re.search(r'\s+(?:feat|ft|при уч)\.?\s+(.+)$', s, flags=re.I)
    if tail:
        chunks.append(tail.group(1))
    return ' '.join(chunks)


def detect_roster_artists(raw_artist: str, raw_track: str, contributors: list, collection_name: str) -> list:
    found = []
    contrib_txt = ' '.join(contributors or [])
    feat_clause = extract_feat_clause_only(raw_track)
    full_text = f"{raw_artist} {feat_clause} {contrib_txt}"
    norm_full = normalize_text(full_text)
    compact_full = norm_full.replace(' ', '')

    for a in ARTISTS:
        if a == 'playingtheangel':
            if 'playingtheangel' in compact_full and (not re.search(r'\bplaying\s+the\s+angel\b', raw_artist or '', re.I) or found):
                found.append(a)
        elif a == 'гнилаялирика':
            if 'гнилаялирика' in compact_full or 'gnilayalirika' in compact_full:
                found.append(a)
        elif a == 'Pepel Nahudi':
            if 'pepelnahudi' in compact_full or 'пепелнахуди' in compact_full:
                found.append(a)
        elif a == 'aikko':
            if re.search(r'(?:^|[^a-z])aikko(?:$|[^a-z])', full_text, re.I) or re.search(r'(?:^|\s)айкко(?:\s|$)', norm_full):
                found.append(a)
        elif a == 'pyrokinesis':
            if 'pyrokinesis' in compact_full or 'пирокинезис' in compact_full:
                found.append(a)
        elif a == 'Дора':
            if not is_dora_homonym(raw_artist, raw_track, collection_name) and (re.search(r'(?:^|\s)(?:дора|dora)(?:\s|$)', norm_full) or 'mentaldora' in norm_full):
                found.append(a)
        elif a == 'Роки':
            if not is_roki_homonym(raw_artist, raw_track, collection_name) and re.search(r'(?:^|\s)роки(?:\s|$)', norm_full):
                found.append(a)
        elif a == 'неисправность':
            if not is_neispravnost_homonym(raw_track, collection_name) and re.search(r'(?:^|\s)неисправность(?:\s|$)', norm_full):
                found.append(a)
        elif a == 'МУККА':
            if re.search(r'(?:^|\s)(?:мукка|mukka)(?:\s|$)', norm_full):
                found.append(a)
        elif a == 'Нервы':
            if re.search(r'(?:^|\s)(?:нервы|nervy)(?:\s|$)', norm_full):
                found.append(a)
        elif a == 'Три дня дождя':
            if 'три дня дождя' in norm_full or 'tri dnya dozhdya' in norm_full or 'триднядождя' in compact_full:
                found.append(a)
        elif a == 'Макс Корж':
            if 'макс корж' in norm_full or 'max korzh' in norm_full or 'maks korzh' in norm_full:
                found.append(a)
        elif a == 'тринадцать карат':
            if 'тринадцать карат' in norm_full or '13 карат' in norm_full or 'trinadtsat karat' in norm_full:
                found.append(a)
        elif a == 'Джизус':
            if 'джизус' in norm_full or 'dzhizus' in norm_full:
                found.append(a)
        elif normalize_text(a) in norm_full:
            found.append(a)
    return found


def build_display_artist(roster_artists: list, raw_artist: str, raw_track: str, contributors: list) -> str:
    base = list(roster_artists)
    base_keys = {normalize_compact(a) for a in base}
    raw_chunks = [raw_artist or '', extract_feat_clause_only(raw_track), *(contributors or [])]
    parts = []
    for chunk in raw_chunks:
        for p in re.split(r'(?:\s*,\s*|\s*&\s*|\s+×\s+|\s+x\s+|\s+feat\.?\s+|\s+ft\.?\s+|\s+при\s+уч\.?\s+)', chunk, flags=re.I):
            p = p.strip()
            if len(p) >= 2 and not re.match(r'^(?:prod|remaster|single|explicit)', p, re.I):
                parts.append(p)
    for g in parts:
        gk = normalize_compact(g)
        if not gk:
            continue
        if any(gk == normalize_compact(ra) or gk in normalize_compact(ra) or normalize_compact(ra) in gk for ra in base):
            continue
        if gk not in base_keys:
            base.append(g)
            base_keys.add(gk)
    return ' × '.join(base)


def http_get_json(url: str, timeout: int = 8) -> dict:
    req = urllib.request.Request(url, headers={'User-Agent': 'FudziTrackBuilder/3.21'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8', errors='replace'))
    except Exception:
        return {}


def query_itunes(term: str, country: str = 'RU', limit: int = 200) -> list:
    url = f"https://itunes.apple.com/search?term={urllib.parse.quote(term)}&media=music&entity=song&country={country}&limit={limit}"
    data = http_get_json(url)
    out = []
    for it in data.get('results') or []:
        if it.get('wrapperType') != 'track':
            continue
        prev = str(it.get('previewUrl') or '').strip()
        art = str(it.get('artworkUrl100') or it.get('artworkUrl60') or '').strip()
        if not prev.startswith('http') or not art.startswith('http'):
            continue
        out.append({
            'source': 'itunes',
            'artistId': it.get('artistId'),
            'artistName': it.get('artistName', ''),
            'trackName': it.get('trackName', ''),
            'collectionName': it.get('collectionName', ''),
            'contributors': [],
            'previewUrl': prev,
            'artworkUrl': re.sub(r'(?:100x100|60x60)bb(\.[a-z]+)$', r'400x400bb\1', art, flags=re.I),
            'artworkFallbackUrl': art,
        })
    return out


def lookup_itunes_artist(artist_id, country: str = 'RU', limit: int = 100) -> list:
    if not artist_id:
        return []
    url = f"https://itunes.apple.com/lookup?id={artist_id}&entity=song&country={country}&limit={limit}"
    data = http_get_json(url)
    out = []
    for it in data.get('results') or []:
        if it.get('wrapperType') != 'track':
            continue
        prev = str(it.get('previewUrl') or '').strip()
        art = str(it.get('artworkUrl100') or it.get('artworkUrl60') or '').strip()
        if not prev.startswith('http') or not art.startswith('http'):
            continue
        out.append({
            'source': 'itunes',
            'artistId': it.get('artistId'),
            'artistName': it.get('artistName', ''),
            'trackName': it.get('trackName', ''),
            'collectionName': it.get('collectionName', ''),
            'contributors': [],
            'previewUrl': prev,
            'artworkUrl': re.sub(r'(?:100x100|60x60)bb(\.[a-z]+)$', r'400x400bb\1', art, flags=re.I),
            'artworkFallbackUrl': art,
        })
    return out


def query_deezer(term: str, limit: int = 60) -> list:
    url = f"https://api.deezer.com/search?q={urllib.parse.quote(term)}&limit={limit}"
    data = http_get_json(url)
    out = []
    for it in data.get('data') or []:
        prev = str(it.get('preview') or '').strip()
        alb = it.get('album') or {}
        art = str(alb.get('cover_big') or alb.get('cover_medium') or alb.get('cover') or '').strip()
        if not prev.startswith('http') or not art.startswith('http'):
            continue
        out.append({
            'source': 'deezer',
            'artistId': (it.get('artist') or {}).get('id'),
            'artistName': (it.get('artist') or {}).get('name', ''),
            'trackName': it.get('title', ''),
            'collectionName': alb.get('title', ''),
            'contributors': [c.get('name', '') for c in (it.get('contributors') or [])],
            'previewUrl': prev,
            'artworkUrl': art,
            'artworkFallbackUrl': str(alb.get('cover_medium') or art),
        })
    return out


def match_unique_index(artist: str, title: str) -> int:
    nc = normalize_compact(title)
    for i, target in enumerate(UNIQUE_TARGETS.get(artist, [])):
        if nc == normalize_compact(target):
            return i
    return -1


def build_database():
    pool = []
    banned_neisp_ids = set()
    real_neisp_id = None
    strict_neisp_lock = False

    def merge(canonical, items, allow_feat_only=False, force_unique_only=False):
        nonlocal pool
        count = sum(1 for t in pool if canonical and canonical in t['artists'])
        for item in items:
            if not is_clean_studio_title(item['trackName'], item['collectionName']):
                continue
            if canonical == 'неисправность':
                if is_neispravnost_homonym(item['trackName'], item['collectionName']):
                    if item.get('artistId'):
                        banned_neisp_ids.add(str(item['artistId']))
                    continue
                if item.get('artistId') and str(item['artistId']) in banned_neisp_ids:
                    continue
                if strict_neisp_lock and real_neisp_id and item['source'] == 'itunes' and str(item.get('artistId')) != str(real_neisp_id):
                    if len(detect_roster_artists(item['artistName'], item['trackName'], item['contributors'], item['collectionName'])) < 2:
                        continue

            detected = detect_roster_artists(item['artistName'], item['trackName'], item['contributors'], item['collectionName'])
            matches = (artist_matches_strict(canonical, item['artistName'], item['trackName'], item['collectionName']) or canonical in detected) if canonical else len(detected) >= 2
            if not matches:
                continue

            artists_arr = list(detected) if detected else ([canonical] if canonical else [])
            if canonical and canonical not in artists_arr:
                artists_arr.insert(0, canonical)
            is_feat = len(artists_arr) >= 2

            if not allow_feat_only and not force_unique_only and not is_feat and count >= 40:
                continue
            if allow_feat_only and not is_feat:
                continue

            clean_t = clean_track_title(item['trackName'])
            compact_t = normalize_compact(clean_t)
            if not compact_t:
                continue

            is_unique = any(match_unique_index(a, clean_t) != -1 for a in artists_arr)
            if force_unique_only and not is_unique:
                continue

            existing = next((
                t for t in pool
                if t['previewUrl'] == item['previewUrl']
                or (normalize_compact(t['title']) == compact_t and any(a in t['artists'] for a in artists_arr))
            ), None)

            display_artist = build_display_artist(artists_arr, item['artistName'], item['trackName'], item['contributors'])
            if existing:
                merged_arts = list(dict.fromkeys(existing['artists'] + artists_arr))
                existing['artists'] = merged_arts
                existing['artist'] = build_display_artist(merged_arts, existing['artist'] + ' × ' + display_artist, '', [])
                existing['isFeat'] = len(merged_arts) >= 2
                existing['hasGuestFeat'] = existing['isFeat'] or (' × ' in existing['artist'])
                if item['source'] == 'itunes' and existing['source'] == 'deezer':
                    existing['previewUrl'] = item['previewUrl']
                    existing['source'] = 'itunes'
                continue

            primary = artists_arr[0]
            pool.append({
                'id': f"tr_{normalize_compact(primary)[:6]}_{len(pool)}",
                'artist': display_artist,
                'artists': artists_arr,
                'isFeat': is_feat,
                'hasGuestFeat': is_feat or (' × ' in display_artist),
                'title': clean_t,
                'album': item['collectionName'],
                'rarity': 'unique' if is_unique else 'common',
                'source': item['source'],
                'previewUrl': item['previewUrl'],
                'artworkUrl': item['artworkUrl'],
                'artworkFallbackUrl': item['artworkFallbackUrl'],
            })
            if canonical and canonical in artists_arr:
                count += 1

    print("1/3 Загрузка 14 артистов...")
    for idx, artist in enumerate(ARTISTS, 1):
        print(f"  [{idx:02d}/{len(ARTISTS)}] {artist}...")
        if artist == 'неисправность':
            anchor = query_itunes('неисправность разрушительно', 'RU', 15)
            valid = next((it for it in anchor if artist_matches_strict(artist, it['artistName'], it['trackName'], it['collectionName'])), None)
            merge(artist, anchor)
            if not valid:
                time.sleep(0.4)
                anchor2 = query_itunes('неисправность страдай со мной', 'RU', 15)
                valid = next((it for it in anchor2 if artist_matches_strict(artist, it['artistName'], it['trackName'], it['collectionName'])), None)
                merge(artist, anchor2)
            if valid and valid.get('artistId'):
                real_neisp_id = valid['artistId']
                time.sleep(0.5)
                look = lookup_itunes_artist(real_neisp_id, 'RU', 100) or lookup_itunes_artist(real_neisp_id, 'US', 100)
                merge(artist, look)
                if sum(1 for t in pool if artist in t['artists']) >= 5:
                    strict_neisp_lock = True
            if sum(1 for t in pool if artist in t['artists']) < 10:
                time.sleep(0.4)
                merge(artist, query_itunes('неисправность', 'RU', 200))
            if sum(1 for t in pool if artist in t['artists']) < 15:
                time.sleep(0.3)
                merge(artist, query_deezer('неисправность', 60))
        else:
            merge(artist, query_itunes(artist, 'RU', 200))
            time.sleep(0.35)
            if sum(1 for t in pool if artist in t['artists']) < 25:
                merge(artist, query_deezer(artist, 60))
                time.sleep(0.25)

        for ut in UNIQUE_TARGETS.get(artist, []):
            has_u = any(t['artists'][0] == artist and normalize_compact(t['title']) == normalize_compact(ut) for t in pool)
            if not has_u:
                q_list = [f"{artist} {ut}"]
                if 'videoGames' in ut:
                    q_list.append(f"{artist} video games over")
                for q in q_list:
                    u_items = query_itunes(q, 'RU', 15) or query_deezer(q, 15)
                    merge(artist, u_items, force_unique_only=True)
                    time.sleep(0.3)

    print("2/3 Добор совместных треков (фитов)...")
    for a1, a2 in FEAT_PAIR_QUERIES:
        if any(a1 in t['artists'] and a2 in t['artists'] for t in pool):
            continue
        merge(None, query_itunes(f"{a1} {a2}", 'RU', 25), allow_feat_only=True)
        time.sleep(0.35)

    print("3/3 Распределение одинаковых пропорций редкостей и анализ базы...")
    for artist in ARTISTS:
        tracks = [t for t in pool if t['artists'][0] == artist]
        claimed = set()
        non_unique = []
        for t in tracks:
            u_idx = match_unique_index(artist, t['title'])
            if u_idx != -1 and u_idx not in claimed:
                claimed.add(u_idx)
                t['rarity'] = 'unique'
            else:
                non_unique.append(t)

        total = len(non_unique)
        mythic_c = max(1, round(total * 0.05)) if total >= 12 else (1 if total >= 6 else 0)
        leg_c = max(1, round(total * 0.10)) if total >= 8 else 0
        epic_c = max(1, round(total * 0.18)) if total >= 5 else 0
        rare_c = max(1, round(total * 0.27)) if total >= 3 else 0

        boost_map = BOOSTED_RARITIES.get(artist, {})
        for idx, t in enumerate(non_unique):
            nc = normalize_compact(t['title'])
            boosted = next((v for k, v in boost_map.items() if nc == k or k in nc), None)
            if boosted:
                t['rarity'] = boosted
            elif idx < mythic_c:
                t['rarity'] = 'mythic'
            elif idx < mythic_c + leg_c:
                t['rarity'] = 'legendary'
            elif idx < mythic_c + leg_c + epic_c:
                t['rarity'] = 'epic'
            elif idx < mythic_c + leg_c + epic_c + rare_c:
                t['rarity'] = 'rare'
            else:
                t['rarity'] = 'common'

    by_rarity = {k: 0 for k in ('unique', 'mythic', 'legendary', 'epic', 'rare', 'common')}
    by_artist = {a: {'total': 0, 'feats': 0, 'unique': 0, 'mythic': 0, 'legendary': 0, 'epic': 0, 'rare': 0, 'common': 0} for a in ARTISTS}
    by_source = {'itunes': 0, 'deezer': 0}
    missing_uniques = []

    for t in pool:
        rk = t['rarity']
        by_rarity[rk] = by_rarity.get(rk, 0) + 1
        by_source[t['source']] = by_source.get(t['source'], 0) + 1
        for a in t['artists']:
            if a in by_artist:
                by_artist[a]['total'] += 1
                if t['isFeat']:
                    by_artist[a]['feats'] += 1
                by_artist[a][rk] += 1

    for a, targets in UNIQUE_TARGETS.items():
        for ut in targets:
            if not any(t['artists'][0] == a and normalize_compact(t['title']) == normalize_compact(ut) for t in pool):
                missing_uniques.append(f"{a} — {ut}")

    payload = {
        'schemaVersion': '3.21',
        'generatedAt': datetime.now(timezone.utc).isoformat(),
        'summary': {
            'totalTracks': len(pool),
            'totalFeats': sum(1 for t in pool if t['isFeat']),
            'byRarity': by_rarity,
            'bySource': by_source,
            'missingUniques': missing_uniques,
            'byArtist': by_artist,
        },
        'tracks': pool,
    }

    with open('tracks.json', 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("\n=== ОТЧЁТ ПО БАЗЕ tracks.json ===")
    print(f"Всего треков: {payload['summary']['totalTracks']} | Фитов: {payload['summary']['totalFeats']}")
    print("По редкостям:", by_rarity)
    print("По источникам:", by_source)
    for a, st in by_artist.items():
        print(f"  - {a:18s}: {st['total']:2d} треков (фитов: {st['feats']}, уник: {st['unique']}, миф: {st['mythic']}, лег: {st['legendary']}, эпик: {st['epic']})")
    if missing_uniques:
        print("Не найдены уникальные:", missing_uniques)
    print("\nГотово! Файл tracks.json сохранён — загрузите его в корень репозитория GitHub рядом с index.html.")


if __name__ == '__main__':
    build_database()
