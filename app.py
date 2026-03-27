#!/usr/bin/env python3
"""
Persian Gulf Situation Room — OSINT Dashboard
All data from 100% public sources.
  ADS-B Exchange : no key needed
  AIS aisstream.io: free key (aisstream.io) → set AISSTREAM_KEY env var
  RSS            : 12 public feeds, no key
"""
import os
import json
import time
import threading
import requests
import feedparser
import subprocess
import tempfile
from datetime import datetime, timezone
from flask import Flask, render_template, jsonify, request as flask_request
from flask_cors import CORS

try:
    import websocket
    HAS_WEBSOCKET = True
except ImportError:
    HAS_WEBSOCKET = False

app = Flask(__name__)
CORS(app)

# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────
ADSB_API      = "https://api.adsb.lol/v2"

# Zone 1 — Persian Gulf / Hormuz
CENTER_LAT    = 26.5
CENTER_LON    = 56.0
RADIUS_NM     = 700

# Zone 2 — Taiwan / South China Sea
TAIWAN_LAT    = 23.5
TAIWAN_LON    = 121.0
TAIWAN_RADIUS = 650   # covers Taiwan Strait, SCS, East China Sea, Okinawa

# AIS bounding boxes — Persian Gulf + South China Sea
AIS_BBOX      = [
    [[22.0, 48.0], [31.0, 65.0]],    # Persian Gulf + Gulf of Oman
    [[0.0,  99.0], [40.0, 135.0]],   # South China Sea + Taiwan Strait + East China Sea
]
AISSTREAM_KEY   = os.getenv('AISSTREAM_KEY', '')
FIRMS_KEY       = os.getenv('FIRMS_KEY', '')      # free at firms.modaps.eosdis.nasa.gov/api/

RSS_FEEDS = [
    {"name": "USNI News",    "url": "https://news.usni.org/feed",                                                                               "priority": "high"},
    {"name": "CENTCOM",      "url": "https://www.centcom.mil/RSS/",                                                                             "priority": "high"},
    {"name": "Pentagon",     "url": "https://www.defense.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=945&max=10",                  "priority": "high"},
    {"name": "State Dept",   "url": "https://www.state.gov/rss-feeds/press-releases/",                                                         "priority": "high"},
    {"name": "Reuters",      "url": "https://feeds.reuters.com/reuters/topNews",                                                                "priority": "medium"},
    {"name": "AP News",      "url": "https://apnews.com/index.rss",                                                                            "priority": "medium"},
    {"name": "BBC Mid East", "url": "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml",                                                  "priority": "medium"},
    {"name": "Al Jazeera",   "url": "https://www.aljazeera.com/xml/rss/all.xml",                                                               "priority": "medium"},
    {"name": "Naval News",   "url": "https://www.navalnews.com/feed/",                                                                         "priority": "medium"},
    {"name": "Defense News", "url": "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml",                                        "priority": "medium"},
    {"name": "War Zone",     "url": "https://www.thedrive.com/the-war-zone/rss",                                                               "priority": "medium"},
    {"name": "NYT Mid East", "url": "https://rss.nytimes.com/services/xml/rss/nyt/MiddleEast.xml",                                             "priority": "low"},
]

KEYWORDS = [
    'iran', 'strait', 'hormuz', 'gulf', 'navy', 'naval', 'military',
    'carrier', 'strike group', 'centcom', 'pentagon', 'missile', 'warship',
    'destroyer', 'frigate', 'cruiser', 'submarine', 'aircraft carrier',
    'f-35', 'f-15', 'b-52', 'b-1', 'b-2', 'deployment', 'troops', 'boots',
    'sanctions', 'nuclear', 'israel', 'middle east', 'arabian', 'persian',
    'tanker', 'oil', 'drone', 'attack', 'irgc', 'revolutionary guard',
    'mine', 'blockade', 'war', 'conflict', 'escalat', 'threat', 'retaliat',
    'strike', 'bomb', 'explosion', 'combat', 'forces', 'hostil', 'aggress',
    '5th fleet', 'bahrain', 'qatar', 'oman', 'uae', 'saudi',
]

MILITARY_CS_PREFIXES = [
    'RCH','REACH','KNIFE','DOOM','VIPER','HOBO','JAKE','GHOST','MAGIC',
    'BRONCO','TIGER','SENTRY','COBRA','EAGLE','RAPTOR','TALON','HAVOC',
    'REAPER','GLOBAL','VENUS','IRON','RANGER','TORCH','SLAYER','BUCKSHOT',
    'TOPCAT','FURY','GATOR','HAMMER','ROCKY','BOXER','JOLLY','PEDRO',
    'BARON','DUKE','ACE','WOLF','FALCON','HAWK','RAVEN','OWL','DAGGER',
    'SWORD','LANCE','ARROW','SHIELD','ANVIL','FORGE','TROUT','COLT',
    'ATLAS','HERKY','BISON','BEAR','CONDOR','STRIX','VALOR','TROY',
]

MILITARY_AC_TYPES = [
    'F16','F18','F15','F22','F35','F14','FA18',
    'B52','B1','B2','B21',
    'E3','E8','E2','E6',
    'RC135','P8','P3','EP3',
    'C17','C130','C5','C141','C40',
    'KC135','KC10','KC46',
    'MQ9','MQ1','RQ4','U2',
    'AV8','V22','CH47','MH60',
]

AIS_SHIP_TYPES = {
    0:'Unknown', 30:'Fishing', 31:'Towing', 32:'Towing (Large)',
    33:'Dredging', 34:'Diving Ops', 35:'Military', 36:'Sailing',
    37:'Pleasure Craft', 40:'High Speed', 50:'Pilot', 51:'SAR',
    52:'Tug', 53:'Port Tender', 54:'Anti-Pollution', 55:'Law Enforcement',
    58:'Medical', 59:'Non-Combatant', 60:'Passenger', 70:'Cargo',
    71:'Cargo/DG-A', 72:'Cargo/DG-B', 73:'Cargo/DG-C', 74:'Cargo/DG-D',
    80:'Tanker', 81:'Tanker/DG-A', 82:'Tanker/DG-B',
    83:'Tanker/DG-C', 84:'Tanker/DG-D', 90:'Other',
}

# ──────────────────────────────────────────────
# SHARED STATE
# ──────────────────────────────────────────────
cache = {
    'aircraft': {'data': [], 'ts': 0},
    'vessels':  {'data': [], 'ts': 0, 'ais_active': False},
    'feed':     {'data': [], 'ts': 0},
    'events':   [],
    'manual_markers': [],   # user-placed markers (carrier groups etc)
}
cache_lock  = threading.Lock()
vessel_data = {}   # mmsi → dict

def add_event(msg, level='info'):
    ts = datetime.now(timezone.utc).strftime('%H:%M:%SZ')
    with cache_lock:
        cache['events'].insert(0, {'time': ts, 'msg': msg, 'level': level})
        if len(cache['events']) > 500:
            cache['events'].pop()

# ──────────────────────────────────────────────
# ADS-B POLLER
# ──────────────────────────────────────────────
def _safe_int(v):
    try: return int(v)
    except: return 0

def _is_military(callsign, ac_type, squawk):
    cs = (callsign or '').strip().upper()
    at = (ac_type or '').upper()
    if any(cs.startswith(p) for p in MILITARY_CS_PREFIXES):
        return True
    if any(at == mt or at.startswith(mt + ' ') or at.startswith(mt + '-') for mt in MILITARY_AC_TYPES):
        return True
    return False

ADSB_ZONES = [
    {'lat': CENTER_LAT, 'lon': CENTER_LON, 'dist': RADIUS_NM,     'region': 'gulf'},
    {'lat': TAIWAN_LAT, 'lon': TAIWAN_LON, 'dist': TAIWAN_RADIUS, 'region': 'taiwan'},
]

def _fetch_zone(zone):
    url = f"{ADSB_API}/lat/{zone['lat']}/lon/{zone['lon']}/dist/{zone['dist']}"
    try:
        r = requests.get(url, timeout=15, headers={'User-Agent': 'SitRoom/1.0'})
        if r.status_code != 200:
            return []
        out = []
        seen = set()
        for ac in r.json().get('ac', []):
            if not ac.get('lat') or not ac.get('lon'):
                continue
            icao = ac.get('hex', '')
            if icao in seen:
                continue
            seen.add(icao)
            cs  = (ac.get('flight') or '').strip()
            at  = ac.get('t') or ''
            sq  = ac.get('squawk') or ''
            mil = _is_military(cs, at, sq)
            out.append({
                'icao':     icao,
                'callsign': cs,
                'lat':      float(ac['lat']),
                'lon':      float(ac['lon']),
                'alt':      _safe_int(ac.get('alt_baro') or ac.get('alt_geom')),
                'speed':    float(ac.get('gs') or 0),
                'track':    float(ac.get('track') or 0),
                'type':     at,
                'squawk':   sq,
                'military': mil,
                'emergency': sq in ('7500','7600','7700'),
                'region':   zone['region'],
            })
        return out
    except Exception as e:
        print(f"[ADS-B:{zone['region']}] {e}")
        return []

def _fetch_aircraft():
    seen_icao = set()
    combined  = []
    for zone in ADSB_ZONES:
        for ac in _fetch_zone(zone):
            if ac['icao'] not in seen_icao:
                seen_icao.add(ac['icao'])
                combined.append(ac)
    return combined

def _aircraft_poller():
    while True:
        data = _fetch_aircraft()
        with cache_lock:
            cache['aircraft']['data'] = data
            cache['aircraft']['ts']   = time.time()
        emrg = [a for a in data if a['emergency']]
        if emrg:
            add_event(f"EMERGENCY SQUAWK — {len(emrg)} aircraft on 75xx codes", 'alert')
        time.sleep(10)

# ──────────────────────────────────────────────
# AIS WebSocket (aisstream.io)
# ──────────────────────────────────────────────
def _ais_on_open(ws):
    print("[AIS] Connected — subscribing to Persian Gulf bbox")
    add_event("AIS stream connected — ship tracking active (Hormuz/Gulf)", 'info')
    ws.send(json.dumps({
        "APIKey": AISSTREAM_KEY,
        "BoundingBoxes": AIS_BBOX,
        "FilterMessageTypes": ["PositionReport", "ShipStaticData"],
    }))

def _ais_on_message(ws, raw):
    try:
        msg  = json.loads(raw)
        mtype = msg.get('MessageType','')
        meta  = msg.get('MetaData', {})
        mmsi  = str(meta.get('MMSI',''))
        if not mmsi:
            return

        if mtype == 'PositionReport':
            pos = msg.get('Message',{}).get('PositionReport',{})
            lat = meta.get('latitude')  or pos.get('Latitude')
            lon = meta.get('longitude') or pos.get('Longitude')
            if not lat or not lon:
                return
            existing = vessel_data.get(mmsi, {})
            vessel_data[mmsi] = {
                'mmsi':     mmsi,
                'name':     (meta.get('ShipName') or existing.get('name') or mmsi).strip(),
                'lat':      float(lat),
                'lon':      float(lon),
                'speed':    round(float(pos.get('Sog') or 0), 1),
                'course':   round(float(pos.get('Cog') or 0), 1),
                'type':     existing.get('type', 'Unknown'),
                'type_code':existing.get('type_code', 0),
                'military': existing.get('military', False),
                'flag':     meta.get('MMSI_CountryCode',''),
                'ts':       time.time(),
            }
            with cache_lock:
                cache['vessels']['data']       = list(vessel_data.values())
                cache['vessels']['ais_active'] = True

        elif mtype == 'ShipStaticData':
            sd   = msg.get('Message',{}).get('ShipStaticData',
                   msg.get('Message',{}).get('Type5ScheduledVoyage', {}))
            tc   = int(sd.get('Type') or sd.get('ShipType') or 0)
            name = (sd.get('Name') or meta.get('ShipName') or '').strip()
            if mmsi in vessel_data:
                vessel_data[mmsi]['type']      = AIS_SHIP_TYPES.get(tc, str(tc))
                vessel_data[mmsi]['type_code'] = tc
                vessel_data[mmsi]['military']  = (tc == 35)
                if name:
                    vessel_data[mmsi]['name'] = name
    except Exception:
        pass

def _ais_on_error(ws, err):
    print(f"[AIS] Error: {err}")

def _ais_on_close(ws, code, msg):
    print(f"[AIS] Closed: {code}")
    with cache_lock:
        cache['vessels']['ais_active'] = False

def _start_ais():
    if not AISSTREAM_KEY:
        add_event("AIS inactive — set AISSTREAM_KEY for ship tracking (free at aisstream.io)", 'warn')
        return
    if not HAS_WEBSOCKET:
        add_event("AIS inactive — run: pip install websocket-client", 'warn')
        return

    def _run():
        while True:
            try:
                ws = websocket.WebSocketApp(
                    "wss://stream.aisstream.io/v0/stream",
                    on_open=_ais_on_open, on_message=_ais_on_message,
                    on_error=_ais_on_error, on_close=_ais_on_close,
                )
                ws.run_forever(ping_interval=30, ping_timeout=10)
            except Exception as e:
                print(f"[AIS] {e}")
            time.sleep(30)

    threading.Thread(target=_run, daemon=True, name='ais-ws').start()

def _vessel_purger():
    """Remove vessels not seen in 5 minutes."""
    while True:
        time.sleep(60)
        cutoff = time.time() - 300
        stale  = [m for m, v in vessel_data.items() if v.get('ts', 0) < cutoff]
        for m in stale:
            del vessel_data[m]
        if stale:
            with cache_lock:
                cache['vessels']['data'] = list(vessel_data.values())

# ──────────────────────────────────────────────
# RSS FEED POLLER
# ──────────────────────────────────────────────
def _score(title, summary):
    t = (title + ' ' + summary).lower()
    return sum(1 for kw in KEYWORDS if kw in t)

def _fetch_feeds():
    items = []
    for fi in RSS_FEEDS:
        try:
            f = feedparser.parse(fi['url'])
            for e in f.entries[:15]:
                title   = e.get('title','')
                summary = (e.get('summary') or e.get('description',''))[:500]
                items.append({
                    'source':    fi['name'],
                    'priority':  fi['priority'],
                    'title':     title,
                    'summary':   summary,
                    'link':      e.get('link',''),
                    'published': e.get('published', e.get('updated','')),
                    'relevance': _score(title, summary),
                    '_ts':       time.time(),
                })
        except Exception as e:
            print(f"[Feed] {fi['name']}: {e}")
    items.sort(key=lambda x: (x['relevance'],), reverse=True)
    return items[:150]

def _feed_poller():
    while True:
        data = _fetch_feeds()
        with cache_lock:
            cache['feed']['data'] = data
            cache['feed']['ts']   = time.time()
        hot = [i for i in data if i['relevance'] >= 3]
        if hot:
            add_event(f"HOT INTEL [{hot[0]['source']}] {hot[0]['title'][:70]}", 'intel')
        time.sleep(120)

# ──────────────────────────────────────────────
# FLASK ROUTES
# ──────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/aircraft')
def api_aircraft():
    with cache_lock:
        d = cache['aircraft']['data']
    return jsonify({'aircraft': d, 'count': len(d)})

@app.route('/api/vessels')
def api_vessels():
    with cache_lock:
        d   = cache['vessels']['data']
        act = cache['vessels']['ais_active']
    if not AISSTREAM_KEY:
        return jsonify({'vessels': [], 'status': 'no_key'})
    return jsonify({'vessels': d, 'count': len(d), 'ais_active': act})

@app.route('/api/feed')
def api_feed():
    with cache_lock:
        d = cache['feed']['data']
    return jsonify({'items': d})

@app.route('/api/events')
def api_events():
    with cache_lock:
        d = cache['events'][:200]
    return jsonify({'events': d})

@app.route('/api/status')
def api_status():
    with cache_lock:
        ac   = cache['aircraft']['data']
        vs   = cache['vessels']['data']
        feed = cache['feed']['data']
        ais  = cache['vessels']['ais_active']
    return jsonify({
        'time':     datetime.now(timezone.utc).isoformat(),
        'aircraft': {'total': len(ac), 'military': sum(1 for a in ac if a['military']),
                     'emergency': sum(1 for a in ac if a['emergency'])},
        'vessels':  {'total': len(vs), 'ais_active': ais},
        'feed':     {'total': len(feed), 'hot': sum(1 for i in feed if i['relevance'] >= 3)},
        'ais_key':  bool(AISSTREAM_KEY),
    })

@app.route('/api/marker', methods=['POST'])
def add_marker():
    """Manual marker — place carrier groups, reported incidents etc."""
    data = flask_request.json
    with cache_lock:
        data['id']  = str(int(time.time() * 1000))
        cache['manual_markers'].append(data)
    return jsonify({'ok': True, 'id': data['id']})

@app.route('/api/marker/<mid>', methods=['DELETE'])
def del_marker(mid):
    with cache_lock:
        cache['manual_markers'] = [m for m in cache['manual_markers'] if m['id'] != mid]
    return jsonify({'ok': True})

@app.route('/api/markers')
def get_markers():
    with cache_lock:
        d = cache['manual_markers']
    return jsonify({'markers': d})

# ──────────────────────────────────────────────
# PIZZA INDEX
# Late-night activity monitor for key US govt buildings.
# Uses two signals:
#   1. Google Maps "currently busy %" via unofficial page scrape (no key)
#   2. RSS feed DC activity keyword scoring (always works)
# ──────────────────────────────────────────────

PIZZA_LOCATIONS = [
    {'id': 'pentagon',    'name': 'Pentagon',              'query': 'Pentagon+Arlington+VA',                 'lat': 38.8719, 'lon': -77.0563, 'note': 'DoD HQ — JCS, SecDef, all service chiefs'},
    {'id': 'cia',         'name': 'CIA HQ (Langley)',      'query': 'CIA+Headquarters+McLean+VA',            'lat': 38.9511, 'lon': -77.1459, 'note': 'Intelligence — NCS, analysis directorates'},
    {'id': 'state',       'name': 'State Dept',            'query': 'US+Department+of+State+Washington+DC', 'lat': 38.8951, 'lon': -77.0500, 'note': 'SecState, Iran nuclear negotiations'},
    {'id': 'whitehouse',  'name': 'White House / NSC',     'query': 'White+House+Washington+DC',            'lat': 38.8977, 'lon': -77.0365, 'note': 'POTUS, NSA, Principals Committee'},
    {'id': 'centcom',     'name': 'CENTCOM (MacDill AFB)', 'query': 'CENTCOM+MacDill+AFB+Tampa+FL',         'lat': 27.8494, 'lon': -82.5212, 'note': 'Commands all US forces in Middle East AOR'},
    {'id': 'nsa',         'name': 'NSA (Ft Meade)',        'query': 'NSA+Fort+Meade+Maryland',              'lat': 39.1083, 'lon': -76.7706, 'note': 'Signals intelligence — comms intercept'},
    {'id': 'dia',         'name': 'DIA (Bolling)',         'query': 'Defense+Intelligence+Agency+Washington+DC', 'lat': 38.8333, 'lon': -77.0167, 'note': 'Military intelligence analysis'},
]

# Keywords that signal late-night DC crisis activity
# Pizza keywords — ONLY things that signal DC staff working late/overnight
# NOT general war news. "Pentagon" in a headline ≠ pizza order at midnight.
PIZZA_KEYWORDS = [
    # Hard signals — people are physically in buildings at odd hours
    ('situation room',              5),
    ('principals committee',        5),
    ('national security council convened', 5),
    ('war cabinet',                 5),
    ('defcon',                      5),
    ('working through the night',   5),
    ('burned the midnight oil',     5),
    ('overnight session',           4),
    ('emergency session',           4),
    ('emergency meeting tonight',   4),
    ('crisis meeting',              4),
    ('recalled to washington',      4),
    ('cancel.{0,20}trip',           4),   # regex: "cancelled his trip"
    ('return.{0,20}washington',     4),
    ('cut short.{0,20}trip',        4),
    ('all-night',                   4),
    ('through the night',           4),
    ('late into the night',         4),
    # Medium — elevated operational tempo
    ('war room',                    3),
    ('joint chiefs convened',       3),
    ('oval office meeting',         3),
    ('emergency cabinet',           3),
    ('nsc meeting',                 3),
    ('deputies committee',          3),
]

def _scrape_gmaps_busyness(query):
    """Try to get live busyness % from Google Maps page source. No key required."""
    try:
        url = f"https://www.google.com/maps/search/{query.replace(' ','+')}"
        headers = {
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9',
        }
        r = requests.get(url, headers=headers, timeout=8)
        # Google embeds live busyness as popularTimesLivePercent in the page
        import re
        m = re.search(r'popularTimesLivePercent["\s:]+(\d+)', r.text)
        if m:
            return int(m.group(1))
        # Some pages use currentPopularity
        m2 = re.search(r'currentPopularity["\s:]+(\d+)', r.text)
        if m2:
            return int(m2.group(1))
    except Exception:
        pass
    return None

def _dc_activity_score():
    """
    Score how active DC is right now — ONLY signals that people are
    physically working late/overnight. NOT general war news.
    """
    import re as _re
    with cache_lock:
        items = cache['feed']['data']

    score = 0
    triggered = []
    now = time.time()

    for item in items:
        text = (item.get('title','') + ' ' + item.get('summary','')).lower()
        item_age_hrs = (now - item.get('_ts', now)) / 3600 if '_ts' in item else 6
        recency_mult = 2.0 if item_age_hrs < 1 else 1.5 if item_age_hrs < 3 else 1.0

        for kw, weight in PIZZA_KEYWORDS:
            try:
                if _re.search(kw, text):
                    pts = weight * recency_mult
                    score += pts
                    label = kw[:40]
                    if label not in triggered:
                        triggered.append(label)
            except Exception:
                if kw in text:
                    score += weight * recency_mult
                    if kw not in triggered:
                        triggered.append(kw)

    normalised = min(100, int(score * 4))
    return normalised, triggered

def _fetch_pizza_index():
    results = []
    dc_score, triggers = _dc_activity_score()

    for loc in PIZZA_LOCATIONS:
        busyness = _scrape_gmaps_busyness(loc['query'])
        # Classify level
        if busyness is not None:
            if busyness >= 80:   level = 'critical'
            elif busyness >= 55: level = 'elevated'
            elif busyness >= 30: level = 'normal'
            else:                level = 'quiet'
        else:
            level = 'unknown'

        results.append({
            'id':       loc['id'],
            'name':     loc['name'],
            'note':     loc['note'],
            'busyness': busyness,
            'level':    level,
        })

    # Overall signal
    if dc_score >= 60:   overall = 'critical'
    elif dc_score >= 35: overall = 'elevated'
    elif dc_score >= 15: overall = 'active'
    else:                overall = 'normal'

    return {
        'locations':   results,
        'dc_score':    dc_score,
        'overall':     overall,
        'triggers':    triggers[:8],
        'ts':          datetime.now(timezone.utc).isoformat(),
    }

pizza_cache = {'data': None, 'ts': 0}

def _pizza_poller():
    time.sleep(45)   # wait for feeds to load first
    while True:
        data = _fetch_pizza_index()
        pizza_cache['data'] = data
        pizza_cache['ts']   = time.time()
        if data['overall'] in ('critical','elevated'):
            add_event(f"PIZZA INDEX: DC activity {data['overall'].upper()} — score {data['dc_score']}/100", 'alert')
        time.sleep(180)   # every 3 min

@app.route('/api/pizza')
def api_pizza():
    # Recompute if feed has refreshed since last pizza compute, or cache is empty
    feed_ts  = cache.get('feed', {}).get('ts', 0)
    pizza_ts = pizza_cache.get('ts', 0)
    if pizza_cache['data'] is None or feed_ts > pizza_ts:
        data = _fetch_pizza_index()
        pizza_cache['data'] = data
        pizza_cache['ts']   = time.time()
        return jsonify(data)
    return jsonify(pizza_cache['data'])

# ──────────────────────────────────────────────
# POLYMARKET BILATERAL THREAT MONITOR
# Pulls live prediction market odds for conflict pairs
# ──────────────────────────────────────────────

# Polymarket market slugs for bilateral conflicts
# These are the specific markets pizzint.watch/PolyPulse tracks
POLY_MARKETS = [
    {'pair': 'USA/IRN', 'label': 'US invades Iran',          'slug': 'will-the-us-invade-iran-before-2027'},
    {'pair': 'IRN/NUK', 'label': 'Iran gets nuke',           'slug': 'iran-nuke-before-2027'},
    {'pair': 'IRN/NPT', 'label': 'Iran leaves NPT',          'slug': 'will-iran-withdraw-from-the-npt-before-2027'},
    {'pair': 'IRN/REG', 'label': 'Iranian regime falls',     'slug': 'will-the-iranian-regime-fall-by-the-end-of-2026'},
    {'pair': 'USA/IRN', 'label': 'US–Iran nuclear deal',     'slug': 'us-iran-nuclear-deal-before-2027'},
    {'pair': 'CHN/TWN', 'label': 'China invades Taiwan',     'slug': 'will-china-invade-taiwan-before-2027'},
    {'pair': 'RUS/UKR', 'label': 'Russia–Ukraine ceasefire', 'slug': 'russia-x-ukraine-ceasefire-before-2027'},
    {'pair': 'NATO/RUS','label': 'NATO x Russia clash',      'slug': 'nato-x-russia-military-clash-by-march-31-2026'},
    {'pair': 'CHN/TWN', 'label': 'China blockades Taiwan',   'slug': 'will-china-blockade-taiwan-by-june-30'},
]

def _pct_to_level(pct):
    if pct is None: return 'unknown'
    if pct >= 60:   return 'critical'
    if pct >= 35:   return 'elevated'
    if pct >= 15:   return 'moderate'
    return 'low'

poly_cache = {'data': [], 'ts': 0}

def _fetch_polymarket():
    results = []
    base = 'https://gamma-api.polymarket.com/markets?slug='
    for m in POLY_MARKETS:
        try:
            r = requests.get(base + m['slug'], timeout=8,
                             headers={'User-Agent': 'SitRoom/1.0'})
            if r.status_code == 200:
                data = r.json()
                market = data[0] if isinstance(data, list) and data else data
                # outcomePrices is JSON string like '["0.72","0.28"]'
                prices_raw = market.get('outcomePrices') or market.get('bestBid','')
                yes_pct = None
                if prices_raw:
                    try:
                        prices = json.loads(prices_raw) if isinstance(prices_raw, str) else prices_raw
                        yes_pct = round(float(prices[0]) * 100, 1)
                    except Exception:
                        pass
                results.append({
                    'pair':  m['pair'],
                    'label': m['label'],
                    'pct':   yes_pct,
                    'level': _pct_to_level(yes_pct),
                    'url':   f"https://polymarket.com/event/{m['slug']}",
                })
            else:
                results.append({'pair': m['pair'], 'label': m['label'], 'pct': None, 'level': 'unknown', 'url': ''})
        except Exception as e:
            results.append({'pair': m['pair'], 'label': m['label'], 'pct': None, 'level': 'unknown', 'url': ''})
    return results

def _poly_poller():
    time.sleep(20)
    while True:
        data = _fetch_polymarket()
        poly_cache['data'] = data
        poly_cache['ts']   = time.time()
        time.sleep(300)   # every 5 min

@app.route('/api/polymarket')
def api_polymarket():
    if not poly_cache['data']:
        data = _fetch_polymarket()
        poly_cache['data'] = data
        poly_cache['ts']   = time.time()
        return jsonify({'markets': data})
    return jsonify({'markets': poly_cache['data']})

# ──────────────────────────────────────────────
# NASA FIRMS — THERMAL ANOMALY DETECTION
# Detects fires, explosions, industrial heat — updated every ~3 hours
# Free key at: firms.modaps.eosdis.nasa.gov/api/
# ──────────────────────────────────────────────

# Bounding boxes to monitor: Persian Gulf + Taiwan/SCS
FIRMS_AREAS = [
    {'name': 'Persian Gulf / Iran',  'bbox': '48.0,22.0,65.0,35.0',   'min_frp': 50},
    {'name': 'Taiwan Strait',        'bbox': '115.0,20.0,130.0,30.0', 'min_frp': 30},
    {'name': 'South China Sea',      'bbox': '105.0,5.0,125.0,22.0',  'min_frp': 80},
    {'name': 'East China Sea',       'bbox': '118.0,28.0,135.0,40.0', 'min_frp': 50},
    {'name': 'Israel/Lebanon/Syria', 'bbox': '33.0,29.0,40.0,37.0',   'min_frp': 20},
    {'name': 'Ukraine front',        'bbox': '30.0,44.0,40.0,52.0',   'min_frp': 20},
    {'name': 'Red Sea / Houthis',    'bbox': '40.0,10.0,55.0,22.0',   'min_frp': 30},
]

firms_cache = {'data': [], 'ts': 0}

def _fetch_firms():
    if not FIRMS_KEY:
        return []

    import csv, io
    all_fires = []
    for area in FIRMS_AREAS:
        try:
            # VIIRS NOAA-20 Near Real Time — last 24h
            url = (f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
                   f"{FIRMS_KEY}/VIIRS_NOAA20_NRT/{area['bbox']}/1")
            r = requests.get(url, timeout=15, headers={'User-Agent':'SitRoom/1.0'})
            if r.status_code != 200:
                continue
            reader = csv.DictReader(io.StringIO(r.text))
            for row in reader:
                try:
                    frp  = float(row.get('frp', 0) or 0)
                    conf = row.get('confidence','')
                    min_frp = area.get('min_frp', 20)
                    if frp < min_frp:
                        continue
                    all_fires.append({
                        'lat':    float(row['latitude']),
                        'lon':    float(row['longitude']),
                        'frp':    frp,
                        'conf':   conf,
                        'bright': float(row.get('bright_ti4') or row.get('brightness',0) or 0),
                        'acq_date': row.get('acq_date',''),
                        'acq_time': row.get('acq_time',''),
                        'area':   area['name'],
                        # Classify
                        'level':  'critical' if frp > 500 else 'high' if frp > 100 else 'moderate' if frp > 30 else 'low',
                    })
                except (ValueError, KeyError):
                    continue
        except Exception as e:
            print(f"[FIRMS:{area['name']}] {e}")

    # Sort hottest first
    all_fires.sort(key=lambda x: x['frp'], reverse=True)
    return all_fires[:500]

def _firms_poller():
    time.sleep(30)
    while True:
        if FIRMS_KEY:
            data = _fetch_firms()
            firms_cache['data'] = data
            firms_cache['ts']   = time.time()
            hot = [f for f in data if f['frp'] > 300]
            if hot:
                add_event(f"FIRMS THERMAL: {len(hot)} high-intensity anomalies — largest {hot[0]['frp']:.0f}MW at {hot[0]['lat']:.2f},{hot[0]['lon']:.2f} ({hot[0]['area']})", 'alert')
        time.sleep(600)   # every 10 min (FIRMS updates ~3h but polling more is fine)

@app.route('/api/firms')
def api_firms():
    if not FIRMS_KEY:
        return jsonify({'fires': [], 'status': 'no_key',
                        'message': 'Get free key at firms.modaps.eosdis.nasa.gov/api/ then export FIRMS_KEY=...'})
    if not firms_cache['data'] and time.time() - firms_cache['ts'] > 30:
        data = _fetch_firms()
        firms_cache['data'] = data
        firms_cache['ts']   = time.time()
        return jsonify({'fires': data, 'count': len(data)})
    return jsonify({'fires': firms_cache['data'], 'count': len(firms_cache['data'])})

# ──────────────────────────────────────────────
# COUNTRY GEOJSON PROXY
# Serves individual country GeoJSON for map highlighting.
# Source: github.com/johan/world.geo.json (public domain)
# ──────────────────────────────────────────────

COUNTRY_CODES = {
    'iran':         'IRN',
    'usa':          'USA',
    'israel':       'ISR',
    'saudi':        'SAU',
    'iraq':         'IRQ',
    'uae':          'ARE',
    'qatar':        'QAT',
    'bahrain':      'BHR',
    'oman':         'OMN',
    'kuwait':       'KWT',
    'russia':       'RUS',
    'china':        'CHN',
    'pakistan':     'PAK',
}

geojson_cache = {}

@app.route('/api/country/<name>')
def api_country(name):
    name = name.lower()
    code = COUNTRY_CODES.get(name)
    if not code:
        return jsonify({'error': 'unknown country'}), 404
    if code in geojson_cache:
        return jsonify(geojson_cache[code])
    try:
        url = f"https://raw.githubusercontent.com/johan/world.geo.json/master/countries/{code}.geo.json"
        r = requests.get(url, timeout=10)
        data = r.json()
        geojson_cache[code] = data
        return jsonify(data)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ──────────────────────────────────────────────
# CLAUDE PROBE — satellite imagery via claude CLI
# Uses `claude -p` subprocess (same auth as Claude Code)
# No API key needed — goes through WSL claude command
# ──────────────────────────────────────────────
@app.route('/api/probe', methods=['POST'])
def probe_location():
    data  = flask_request.get_json()
    lat   = float(data['lat'])
    lon   = float(data['lon'])
    zoom  = int(data.get('zoom', 14))

    # Scale bbox to zoom — narrower at high zoom, wider at low
    delta = max(0.004, min(0.5, 360.0 / (2 ** zoom) * 1.2))
    west, east  = lon - delta, lon + delta
    south, north = lat - delta, lat + delta

    # Fetch Esri World Imagery static export — no key required
    img_url = (
        f"https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/export"
        f"?bbox={west},{south},{east},{north}&bboxSR=4326&size=800,800&format=png32&f=image"
    )
    try:
        r = requests.get(img_url, timeout=20, headers={'User-Agent': 'SitRoom/1.0'})
        if r.status_code != 200 or len(r.content) < 1000:
            return jsonify({'error': f'Esri imagery fetch failed ({r.status_code})'}), 502
    except Exception as e:
        return jsonify({'error': f'Image fetch error: {e}'}), 502

    # Save to temp file — claude CLI Read tool picks it up
    img_path = f'/tmp/sitroom_probe_{int(time.time())}.png'
    with open(img_path, 'wb') as f:
        f.write(r.content)

    # Build nearby asset context from live feed
    context_lines = []
    with cache_lock:
        for ac in cache['aircraft']['data']:
            if abs(ac['lat'] - lat) < 1.5 and abs(ac['lon'] - lon) < 1.5:
                cs = ac.get('callsign') or ac.get('icao', '?')
                context_lines.append(f"  Aircraft: {cs} type={ac.get('type','?')} alt={ac.get('alt',0)}ft {'[MILITARY]' if ac.get('military') else ''}")
        for vs in cache['vessels']['data']:
            if abs(vs['lat'] - lat) < 1.5 and abs(vs['lon'] - lon) < 1.5:
                context_lines.append(f"  Vessel: {vs.get('name','?')} type={vs.get('type','?')} spd={vs.get('speed',0)}kts")
    context_str = "\n".join(context_lines[:10]) if context_lines else "  None tracked nearby."

    prompt = (
        f"You are an OSINT military analyst with expertise in satellite imagery interpretation.\n\n"
        f"Read the satellite image at: {img_path}\n\n"
        f"Location: {lat:.5f}N, {lon:.5f}E  (map zoom ~{zoom})\n"
        f"Nearby live-tracked assets:\n{context_str}\n\n"
        f"Analyse the image. Identify:\n"
        f"1. Infrastructure, facilities, or terrain visible\n"
        f"2. Military or dual-use assets — runways, naval berths, missile sites, hardened shelters, radar arrays, vehicle staging\n"
        f"3. Vessel or vehicle concentrations\n"
        f"4. Anything anomalous or operationally significant\n"
        f"5. Strategic assessment — why does this location matter right now?\n\n"
        f"Be direct and specific. No preamble. If resolution is too low for detail, say so."
    )

    # Call claude CLI — same auth as Claude Code, no API key needed
    # Unset CLAUDECODE so nested call works (Spawn pattern)
    env = os.environ.copy()
    env.pop('CLAUDECODE', None)
    try:
        result = subprocess.run(
            ['claude', '-p', prompt,
             '--allowedTools', 'Read',
             '--model', 'claude-sonnet-4-6',
             '--dangerously-skip-permissions'],
            capture_output=True, text=True, env=env,
            timeout=90, cwd='/tmp'
        )
        analysis = result.stdout.strip()
        if not analysis:
            err = result.stderr.strip()[:300] if result.stderr else 'No output from claude CLI'
            return jsonify({'error': err}), 500
    except subprocess.TimeoutExpired:
        return jsonify({'error': 'Claude CLI timed out (90s)'}), 500
    except FileNotFoundError:
        return jsonify({'error': '`claude` not found in PATH — is Claude Code installed?'}), 500
    except Exception as e:
        return jsonify({'error': f'Subprocess error: {e}'}), 500
    finally:
        try: os.unlink(img_path)
        except: pass

    add_event(f"PROBE {lat:.4f},{lon:.4f} — Claude analysis complete", 'info')
    return jsonify({'lat': lat, 'lon': lon, 'zoom': zoom, 'analysis': analysis, 'bbox': [west, south, east, north]})

# ──────────────────────────────────────────────
# STARTUP
# ──────────────────────────────────────────────
def _startup():
    add_event("Situation room online — OSINT monitoring active")
    add_event(f"ADS-B: covering {RADIUS_NM}nm radius around Persian Gulf (api.adsb.lol)")
    threading.Thread(target=_aircraft_poller, daemon=True, name='adsb').start()
    threading.Thread(target=_feed_poller,     daemon=True, name='feeds').start()
    threading.Thread(target=_vessel_purger,   daemon=True, name='purger').start()
    threading.Thread(target=_pizza_poller,    daemon=True, name='pizza').start()
    threading.Thread(target=_poly_poller,     daemon=True, name='polymarket').start()
    threading.Thread(target=_firms_poller,    daemon=True, name='firms').start()
    _start_ais()
    print("\n" + "="*58)
    print("  PERSIAN GULF SITUATION ROOM")
    print("="*58)
    print(f"  Dashboard  →  http://localhost:5005")
    print(f"  ADS-B      →  LIVE  (no key required)")
    ais_stat = "LIVE" if AISSTREAM_KEY else "INACTIVE — export AISSTREAM_KEY=<key>"
    print(f"  AIS Ships  →  {ais_stat}")
    print(f"  RSS Feeds  →  {len(RSS_FEEDS)} sources, refreshing every 2 min")
    print("="*58 + "\n")

_startup()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5005, debug=False, threaded=True)
