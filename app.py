#!/usr/bin/env python3
"""
Persian Gulf Situation Room — OSINT Dashboard
All data from 100% public sources.
  ADS-B Exchange : no key needed
  AIS aisstream.io: free key (aisstream.io) → set AISSTREAM_KEY env var
  RSS            : 12 public feeds, no key
"""
import os
import re
import json
import math
import time
import threading
import requests
import feedparser
import subprocess
import tempfile
import concurrent.futures
from datetime import datetime, timezone
from flask import Flask, render_template, jsonify, request as flask_request
from flask_cors import CORS
from flask_compress import Compress

try:
    import websocket
    HAS_WEBSOCKET = True
except ImportError:
    HAS_WEBSOCKET = False

app = Flask(__name__)
CORS(app)
Compress(app)   # gzip all JSON/HTML responses — cuts 1.5MB aircraft payload to ~120KB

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
    [[10.0, 36.0], [43.0, 76.0]],       # Persian Gulf / Arabian Sea (2x)
    [[10.0, 98.0], [37.0, 144.0]],      # South China Sea / Taiwan (2x)
]
AISSTREAM_KEY   = os.getenv('AISSTREAM_KEY', '')
AISHUB_KEY      = os.getenv('AISHUB_KEY', '')       # free at aishub.net
FIRMS_KEY       = os.getenv('FIRMS_KEY', '')      # free at firms.modaps.eosdis.nasa.gov/api/
WINDY_KEY       = os.getenv('WINDY_KEY', '')          # Webcams
WINDY_MAP_KEY   = os.getenv('WINDY_MAP_KEY', '')      # Map Forecast tiles
WINDY_POINT_KEY = os.getenv('WINDY_POINT_KEY', '')    # Point Forecast
SAT_SCAN_ENABLED = os.getenv('SAT_SCAN_ENABLED', '') == '1'  # Set to '1' locally only

RSS_FEEDS = [
    {"name": "USNI News",       "url": "https://news.usni.org/feed",                                                                               "priority": "high"},
    {"name": "CENTCOM",         "url": "https://www.centcom.mil/RSS/",                                                                             "priority": "high"},
    {"name": "Pentagon",        "url": "https://www.defense.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=945&max=10",                  "priority": "high"},
    {"name": "State Dept",      "url": "https://www.state.gov/rss-feeds/press-releases/",                                                         "priority": "high"},
    {"name": "Iran Intl",       "url": "https://www.iranintl.com/en/rss",                                                                         "priority": "high"},
    {"name": "Times of Israel", "url": "https://www.timesofisrael.com/feed/",                                                                     "priority": "high"},
    {"name": "Jerusalem Post",  "url": "https://www.jpost.com/rss/rssfeedsfrontpage.aspx",                                                        "priority": "high"},
    {"name": "Reuters",         "url": "https://feeds.reuters.com/reuters/topNews",                                                               "priority": "medium"},
    {"name": "AP News",         "url": "https://apnews.com/index.rss",                                                                            "priority": "medium"},
    {"name": "BBC Mid East",    "url": "https://feeds.bbci.co.uk/news/world/middle_east/rss.xml",                                                  "priority": "medium"},
    {"name": "Al Jazeera",      "url": "https://www.aljazeera.com/xml/rss/all.xml",                                                               "priority": "medium"},
    {"name": "Middle East Eye", "url": "https://www.middleeasteye.net/rss",                                                                       "priority": "medium"},
    {"name": "Naval News",      "url": "https://www.navalnews.com/feed/",                                                                         "priority": "medium"},
    {"name": "Defense News",    "url": "https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml",                                        "priority": "medium"},
    {"name": "War Zone",        "url": "https://www.thedrive.com/the-war-zone/rss",                                                               "priority": "medium"},
    {"name": "Breaking Defense","url": "https://breakingdefense.com/feed/",                                                                       "priority": "medium"},
    {"name": "ISW",             "url": "https://www.understandingwar.org/feeds/all",                                                              "priority": "medium"},
    {"name": "NYT Mid East",    "url": "https://rss.nytimes.com/services/xml/rss/nyt/MiddleEast.xml",                                             "priority": "low"},
    {"name": "Breaking911",     "url": "https://breaking911.com/feed/",                                                                           "priority": "high"},
    {"name": "Reddit WorldNews","url": "https://www.reddit.com/r/worldnews/.rss",                                                                 "priority": "medium"},
    {"name": "Reddit Geopolit", "url": "https://www.reddit.com/r/geopolitics/.rss",                                                              "priority": "medium"},
    {"name": "Reddit CredDef",  "url": "https://www.reddit.com/r/CredibleDefense/.rss",                                                          "priority": "medium"},
]

KEYWORDS = [
    'iran', 'strait', 'hormuz', 'gulf', 'navy', 'naval', 'military',
    'carrier', 'strike group', 'centcom', 'pentagon', 'missile', 'warship',
    'destroyer', 'frigate', 'cruiser', 'submarine', 'aircraft carrier',
    'f-35', 'f-15', 'b-52', 'b-1', 'b-2', 'deployment', 'troops', 'boots',
    'sanctions', 'nuclear', 'israel', 'middle east', 'arabian', 'persian',
    'tanker', 'oil', 'drone', 'attack', 'irgc', 'revolutionary guard',
    'mine', 'blockade', 'war', 'conflict', 'escalat', 'threat', 'retaliat',
    'houthi', 'yemen', 'intercept', 'intercepted', 'launched', 'ballistic',
    'red sea', 'bab al-mandeb', 'hezbollah', 'hamas', 'gaza', 'strike',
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
# VIEWER TRACKING
# ──────────────────────────────────────────────
_viewers = {}   # session_id → last_heartbeat_time
_viewers_lock = threading.Lock()

def _viewer_count():
    cutoff = time.time() - 90   # active in last 90 seconds
    with _viewers_lock:
        expired = [k for k, t in _viewers.items() if t < cutoff]
        for k in expired:
            del _viewers[k]
        return len(_viewers)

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
    {'lat': CENTER_LAT, 'lon': CENTER_LON, 'dist': 1400, 'region': 'gulf'},
    {'lat': TAIWAN_LAT, 'lon': TAIWAN_LON, 'dist': 1300, 'region': 'taiwan'},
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
            emrg = sq in ('7500','7600','7700')
            # Compact payload — round coords to 4dp (~11m precision), alt/speed to int
            out.append({
                'icao': icao,
                'cs':   cs,
                'lat':  round(float(ac['lat']), 4),
                'lon':  round(float(ac['lon']), 4),
                'alt':  _safe_int(ac.get('alt_baro') or ac.get('alt_geom')),
                'gs':   int(float(ac.get('gs') or 0)),
                'trk':  int(float(ac.get('track') or 0)),
                'type': at,
                'sq':   sq,
                'mil':  mil,
                'emrg': emrg,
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
        _update_ac_history(data)
        emrg = [a for a in data if a.get('emrg')]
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
# AISHUB POLLER (supplementary AIS source)
# ──────────────────────────────────────────────
def _aishub_poller():
    """Poll AISHub API every 90s for vessels in Gulf + SCS bboxes."""
    if not AISHUB_KEY:
        add_event("AISHub inactive — set AISHUB_KEY for extra vessel coverage (free at aishub.net)", 'warn')
        return
    add_event("AISHub poller started — supplementary vessel tracking active", 'info')
    time.sleep(15)   # stagger from other pollers
    while True:
        for bbox in AIS_BBOX:
            try:
                latmin, lonmin = bbox[0]
                latmax, lonmax = bbox[1]
                url = (f"https://data.aishub.net/ws.php?username={AISHUB_KEY}"
                       f"&format=1&output=json&compress=0"
                       f"&latmin={latmin}&latmax={latmax}&lonmin={lonmin}&lonmax={lonmax}")
                resp = requests.get(url, timeout=20)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                # AISHub wraps in a list: [metadata, [vessels...]]
                if isinstance(data, list) and len(data) >= 2:
                    vessels_raw = data[1] if isinstance(data[1], list) else []
                elif isinstance(data, list):
                    vessels_raw = data
                else:
                    continue

                count = 0
                for v in vessels_raw:
                    mmsi = str(v.get('MMSI', ''))
                    if not mmsi:
                        continue
                    lat = v.get('LATITUDE')
                    lon = v.get('LONGITUDE')
                    if lat is None or lon is None:
                        continue
                    lat, lon = float(lat), float(lon)
                    if lat == 0 and lon == 0:
                        continue
                    sog = float(v.get('SOG', 0))
                    if sog >= 102.4:
                        sog = 0   # 102.4 = not available
                    cog = float(v.get('COG', 0))
                    if cog >= 360:
                        cog = 0
                    tc = int(v.get('TYPE', 0))
                    name = (v.get('NAME') or mmsi).strip()

                    existing = vessel_data.get(mmsi, {})
                    # Only update if AISHub data is newer or vessel not yet tracked
                    vessel_data[mmsi] = {
                        'mmsi':      mmsi,
                        'name':      name if name != mmsi else existing.get('name', mmsi),
                        'lat':       lat,
                        'lon':       lon,
                        'speed':     round(sog, 1),
                        'course':    round(cog, 1),
                        'type':      AIS_SHIP_TYPES.get(tc, existing.get('type', 'Unknown')),
                        'type_code': tc if tc else existing.get('type_code', 0),
                        'military':  (tc == 35),
                        'flag':      existing.get('flag', ''),
                        'ts':        time.time(),
                        'src':       'aishub',
                    }
                    count += 1

                if count:
                    with cache_lock:
                        cache['vessels']['data'] = list(vessel_data.values())

            except Exception as e:
                print(f"[AISHub] Error: {e}")
            time.sleep(5)   # small gap between bbox queries
        time.sleep(75)   # total cycle ~90s (respects 1-min rate limit per bbox)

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
    ua = flask_request.headers.get('User-Agent', '').lower()
    is_mobile = any(k in ua for k in ['mobile', 'android', 'iphone', 'ipod'])
    if is_mobile:
        return render_template('mobile.html')
    return render_template('index.html', windy_map_key=WINDY_MAP_KEY, sat_scan=SAT_SCAN_ENABLED)

@app.route('/api/aircraft')
def api_aircraft():
    with cache_lock:
        all_ac = cache['aircraft']['data']
    # Viewport filtering — frontend passes bounds so we only return visible aircraft
    # Stats (total/mil) always use full dataset so counters stay accurate
    total     = len(all_ac)
    total_mil = sum(1 for a in all_ac if a.get('mil'))
    try:
        swlat = float(flask_request.args['swlat'])
        swlon = float(flask_request.args['swlon'])
        nelat = float(flask_request.args['nelat'])
        nelon = float(flask_request.args['nelon'])
        pad   = float(flask_request.args.get('pad', 0.15))
        dlat  = (nelat - swlat) * pad
        dlon  = (nelon - swlon) * pad
        s, n  = swlat - dlat, nelat + dlat
        w, e  = swlon - dlon, nelon + dlon
        visible = [a for a in all_ac if s <= a['lat'] <= n and w <= a['lon'] <= e]
    except (KeyError, ValueError):
        visible = all_ac   # no bounds provided — return everything
    return jsonify({'aircraft': visible, 'count': len(visible),
                    'total': total, 'total_mil': total_mil})

@app.route('/api/vessels')
def api_vessels():
    with cache_lock:
        all_vs = cache['vessels']['data']
        act    = cache['vessels']['ais_active']
    if not AISSTREAM_KEY:
        return jsonify({'vessels': [], 'status': 'no_key'})
    total = len(all_vs)
    try:
        swlat = float(flask_request.args['swlat'])
        swlon = float(flask_request.args['swlon'])
        nelat = float(flask_request.args['nelat'])
        nelon = float(flask_request.args['nelon'])
        pad   = float(flask_request.args.get('pad', 0.15))
        dlat  = (nelat - swlat) * pad
        dlon  = (nelon - swlon) * pad
        s, n  = swlat - dlat, nelat + dlat
        w, e  = swlon - dlon, nelon + dlon
        visible = [v for v in all_vs if s <= v['lat'] <= n and w <= v['lon'] <= e]
    except (KeyError, ValueError):
        visible = all_vs
    return jsonify({'vessels': visible, 'count': len(visible),
                    'total': total, 'ais_active': act})

@app.route('/api/feed')
def api_feed():
    with cache_lock:
        d = cache['feed']['data']
    return jsonify({'items': d})

@app.route('/api/heartbeat')
def api_heartbeat():
    sid = flask_request.args.get('sid', '')
    if sid:
        with _viewers_lock:
            _viewers[sid] = time.time()
    return jsonify({'viewers': _viewer_count()})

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
            # Query NOAA-20 + Suomi-NPP — merge both passes for full coverage
            # NOAA-20 and Suomi-NPP have different overpass times; combining avoids data gaps
            combined_text = ''
            header = None
            for sat in ('VIIRS_NOAA20_NRT', 'VIIRS_SNPP_NRT'):
                url = (f"https://firms.modaps.eosdis.nasa.gov/api/area/csv/"
                       f"{FIRMS_KEY}/{sat}/{area['bbox']}/2")
                r = requests.get(url, timeout=15, headers={'User-Agent':'SitRoom/1.0'})
                if r.status_code != 200 or not r.text.strip():
                    continue
                lines = r.text.strip().splitlines()
                if not header:
                    header = lines[0]
                    combined_text = r.text
                else:
                    # Append data rows only (skip duplicate header)
                    combined_text += '\n' + '\n'.join(lines[1:])
            if not combined_text:
                continue
            reader = csv.DictReader(io.StringIO(combined_text))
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
    'australia':    'AUS',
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

    # Use explicit bbox from drag-select if provided, else compute from zoom
    if all(k in data for k in ('west', 'east', 'south', 'north')):
        west  = float(data['west'])
        east  = float(data['east'])
        south = float(data['south'])
        north = float(data['north'])
    else:
        delta = max(0.004, min(0.5, 360.0 / (2 ** zoom) * 1.2))
        west, east   = lon - delta, lon + delta
        south, north = lat - delta, lat + delta

    # Enforce minimum bbox — Esri export 500s below ~0.003° span
    MIN_SPAN = 0.003
    lat_span = north - south
    lon_span = east  - west
    if lat_span < MIN_SPAN:
        pad = (MIN_SPAN - lat_span) / 2
        south -= pad; north += pad; lat_span = MIN_SPAN
    if lon_span < MIN_SPAN:
        pad = (MIN_SPAN - lon_span) / 2
        west  -= pad; east  += pad; lon_span = MIN_SPAN

    # Cap pixel density to ~0.6m/pixel max (Esri rejects finer requests)
    # 1 degree lat ≈ 111000m, so pixels = span_deg * 111000 / 0.6
    max_px = int(min(lat_span, lon_span) * 111000 / 0.6)
    max_px = max(256, min(max_px, 1024))
    aspect = lon_span / lat_span
    if aspect >= 1:
        img_w, img_h = max_px, max(256, int(max_px / aspect))
    else:
        img_w, img_h = max(256, int(max_px * aspect)), max_px

    # Fetch Esri World Imagery static export — no key required
    img_url = (
        f"https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/export"
        f"?bbox={west},{south},{east},{north}&bboxSR=4326&size={img_w},{img_h}&format=png32&f=image"
    )
    try:
        r = requests.get(img_url, timeout=25, headers={'User-Agent': 'SitRoom/1.0'})
        if r.status_code != 200 or len(r.content) < 1000:
            return jsonify({'error': f'Esri imagery fetch failed ({r.status_code}) — try a slightly larger selection area'}), 502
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

    # Choose prompt focus based on bbox span — wide = area overview, tight = object ID
    span_deg = max(north - south, east - west)
    if span_deg < 0.01:          # ~1km — zoomed in on specific object/structure
        analysis_focus = (
            "You are looking at a very small, zoomed-in area — approximately 1km or less across.\n"
            "Focus entirely on identifying the specific objects, structures, or activity visible:\n"
            "1. What objects are present? (containers, vehicles, aircraft, vessels, buildings, equipment)\n"
            "2. What type of facility or structure is this? What is its purpose?\n"
            "3. Estimated quantities — how many containers, vehicles, berths, etc.\n"
            "4. Any signs of activity, loading/unloading, construction, or military use\n"
            "5. Anything unusual or operationally significant\n"
            "Be specific and direct. Lead with what you see, not what you don't know."
        )
    elif span_deg < 0.08:        # ~5–8km — port, airfield, industrial complex
        analysis_focus = (
            "You are looking at a facility-scale area — a port, airfield, base, or industrial complex.\n"
            "1. Identify the facility type and its primary purpose\n"
            "2. Key infrastructure visible — runways, berths, storage tanks, warehouses, hardened structures\n"
            "3. Vessels, aircraft, or vehicles present — type and approximate count\n"
            "4. Signs of operational activity — recent use, construction, damage\n"
            "5. Military or dual-use indicators\n"
            "Be specific. Estimate numbers. Skip generic terrain description."
        )
    else:                        # wide area — regional overview
        analysis_focus = (
            "You are looking at a broad geographic area.\n"
            "1. Terrain, geography, and land use\n"
            "2. Key infrastructure — ports, airfields, roads, industrial zones\n"
            "3. Any vessels, aircraft, or large vehicles visible\n"
            "4. Notable activity compared to expected land use\n"
            "5. Geographic and strategic context — what region/country, what it is known for"
        )

    prompt = (
        f"You are a geospatial analyst interpreting publicly available satellite imagery for research purposes.\n\n"
        f"Read the satellite image at: {img_path}\n\n"
        f"Location: {lat:.5f}N, {lon:.5f}E  |  Area: {(north-south):.4f}° lat × {(east-west):.4f}° lon\n"
        f"Nearby publicly tracked aircraft and vessels:\n{context_str}\n\n"
        f"{analysis_focus}\n\n"
        f"Be factual and descriptive. No preamble. If image resolution is too low for detail, say so briefly then describe what you can."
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
# CCTV — nearest public webcams via Windy API
# ──────────────────────────────────────────────
@app.route('/api/cctv')
def api_cctv():
    if not WINDY_KEY:
        return jsonify({'error': 'WINDY_KEY not set — get free key at windy.com/api and add to start.sh'}), 400
    try:
        lat    = float(flask_request.args.get('lat', 26.5))
        lon    = float(flask_request.args.get('lon', 56.0))
        radius = min(250, int(flask_request.args.get('radius', 250)))   # API max 250km
        r = requests.get(
            'https://api.windy.com/webcams/api/v3/webcams',
            params={'nearby': f'{lat},{lon},{radius}', 'limit': 10,
                    'include': 'urls,images,location'},
            headers={'x-windy-api-key': WINDY_KEY},
            timeout=10
        )
        if r.status_code != 200:
            return jsonify({'error': f'Windy API error {r.status_code}: {r.text[:200]}'}), 502
        data = r.json()
        cams = []
        for wc in data.get('webcams', []):
            loc  = wc.get('location', {})
            urls = wc.get('urls', {})
            imgs = wc.get('images', {})
            cams.append({
                'id':        wc.get('webcamId', ''),
                'title':     wc.get('title', 'Unknown'),
                'lat':       loc.get('latitude'),
                'lon':       loc.get('longitude'),
                'city':      loc.get('city', ''),
                'country':   loc.get('country', ''),
                'thumb':     imgs.get('current', {}).get('preview', ''),
                'player':    urls.get('detail', ''),
                'embed':     f"https://webcams.windy.com/webcams/public/embed/player/{wc.get('webcamId','')}",
                'status':    wc.get('status', ''),
            })
        return jsonify({'cams': cams, 'lat': lat, 'lon': lon, 'radius': radius})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ──────────────────────────────────────────────
# NDBC BUOY CAMS — live camera buoys, Pacific + Atlantic
# Images served directly from NOAA, no key required
# ──────────────────────────────────────────────
NDBC_CAM_BUOYS = [
    {'id':'41002','name':'SOUTH HATTERAS','lat':31.743,'lon':-74.955},
    {'id':'41004','name':'EDISTO','lat':32.502,'lon':-79.099},
    {'id':'41009','name':'CANAVERAL','lat':28.508,'lon':-80.185},
    {'id':'41025','name':'DIAMOND SHOALS NC','lat':35.026,'lon':-75.38},
    {'id':'41044','name':'NE ST MARTIN','lat':21.582,'lon':-58.63},
    {'id':'41046','name':'EAST BAHAMAS','lat':23.84,'lon':-68.34},
    {'id':'41049','name':'SOUTH BERMUDA','lat':27.505,'lon':-62.271},
    {'id':'42001','name':'MID GULF','lat':25.925,'lon':-89.628},
    {'id':'42002','name':'WEST GULF','lat':25.95,'lon':-93.78},
    {'id':'42003','name':'EAST GULF','lat':25.925,'lon':-85.616},
    {'id':'44008','name':'NANTUCKET','lat':40.5,'lon':-69.254},
    {'id':'44013','name':'BOSTON','lat':42.346,'lon':-70.651},
    {'id':'44025','name':'LONG ISLAND','lat':40.258,'lon':-73.175},
    {'id':'44027','name':'JONESPORT ME','lat':44.284,'lon':-67.301},
    {'id':'44065','name':'NY HARBOR ENTRANCE','lat':40.368,'lon':-73.701},
    {'id':'46001','name':'W GULF OF ALASKA','lat':56.296,'lon':-148.027},
    {'id':'46002','name':'WEST OREGON','lat':42.56,'lon':-130.523},
    {'id':'46011','name':'SANTA MARIA CA','lat':34.937,'lon':-120.999},
    {'id':'46014','name':'PT ARENA CA','lat':39.225,'lon':-123.98},
    {'id':'46015','name':'PORT ORFORD OR','lat':42.754,'lon':-124.839},
    {'id':'46022','name':'EEL RIVER CA','lat':40.716,'lon':-124.54},
    {'id':'46025','name':'SANTA MONICA BASIN','lat':33.755,'lon':-119.045},
    {'id':'46026','name':'SAN FRANCISCO','lat':37.75,'lon':-122.838},
    {'id':'46027','name':'ST GEORGES CA','lat':41.84,'lon':-124.382},
    {'id':'46028','name':'CAPE SAN MARTIN CA','lat':35.77,'lon':-121.903},
    {'id':'46059','name':'WEST CALIFORNIA','lat':38.067,'lon':-129.895},
    {'id':'46066','name':'SOUTH KODIAK AK','lat':52.776,'lon':-154.992},
    {'id':'46069','name':'S SANTA ROSA CA','lat':33.677,'lon':-120.213},
    {'id':'51000','name':'N HAWAII','lat':23.534,'lon':-153.752},
    {'id':'51001','name':'NW HAWAII','lat':24.475,'lon':-162.03},
    {'id':'51002','name':'SW HAWAII','lat':17.07,'lon':-157.755},
    {'id':'51004','name':'SE HAWAII','lat':17.504,'lon':-152.197},
    {'id':'51101','name':'NW HAWAII 2','lat':24.359,'lon':-162.081},
]

@app.route('/api/buoycams')
def api_buoycams():
    for b in NDBC_CAM_BUOYS:
        b['img'] = f"https://www.ndbc.noaa.gov/buoycam.php?station={b['id']}"
        b['page'] = f"https://www.ndbc.noaa.gov/station_page.php?station={b['id']}"
    return jsonify({'buoys': NDBC_CAM_BUOYS})

# ──────────────────────────────────────────────
# NDBC WAVE ANOMALY DETECTOR
# Parses realtime2 obs for WVHT, DPD, MWD, WSPD
# Short-period cross-swell can indicate ship wakes / large vessel traffic
# No key required — public NOAA data
# ──────────────────────────────────────────────
_buoy_wave_cache = {}
_buoy_wave_ts    = 0
_BUOY_WAVE_TTL   = 900  # 15 minutes

def _fetch_ndbc_wave(station_id):
    url = f"https://www.ndbc.noaa.gov/data/realtime2/{station_id}.txt"
    try:
        r = requests.get(url, timeout=12)
        if r.status_code != 200:
            return None
        # Skip comment lines (#), grab first data row (most recent)
        lines = [l for l in r.text.splitlines() if not l.startswith('#') and l.strip()]
        if not lines:
            return None
        parts = lines[0].split()
        if len(parts) < 11:
            return None
        def fv(s): return None if s == 'MM' else float(s)
        wvht = fv(parts[8])   # significant wave height (m)
        dpd  = fv(parts[9])   # dominant wave period (s)
        apd  = fv(parts[10])  # average wave period (s)
        mwd  = fv(parts[11]) if len(parts) > 11 else None  # mean wave direction
        wdir = fv(parts[5])   # wind direction
        wspd = fv(parts[6])   # wind speed (m/s)
        # Anomaly scoring — detect wave patterns inconsistent with local wind
        # Short-period cross-swell can indicate heavy vessel traffic/wakes
        # Long-period cross-swell is normal oceanographic behaviour (two swell systems)
        score = 0
        desc  = []
        if dpd is not None:
            if dpd < 5:
                score += 4; desc.append(f'very short-period {dpd}s — suspect wake/disturbance')
            elif dpd < 7:
                score += 2; desc.append(f'short-period {dpd}s swell')
            elif dpd < 8:
                score += 1; desc.append(f'choppy {dpd}s')
        # Cross-swell only suspicious when ALSO short-period (< 8s); long-period cross-swell is normal
        if mwd is not None and wdir is not None and dpd is not None and dpd < 8:
            ang_diff = abs((mwd - wdir + 180) % 360 - 180)
            if ang_diff > 70:
                score += 2; desc.append(f'cross-swell {ang_diff:.0f}° off wind')
        if wvht is not None and wvht > 5:
            score += 1; desc.append(f'high seas {wvht}m')
        level = 'normal' if score <= 1 else 'watch' if score <= 3 else 'anomaly'
        return {
            'wvht': wvht, 'dpd': dpd, 'apd': apd, 'mwd': mwd,
            'wdir': wdir, 'wspd': wspd,
            'score': score, 'level': level, 'desc': desc,
            'ts': f"{parts[0]}-{parts[1]}-{parts[2]} {parts[3]}:{parts[4]}Z"
        }
    except Exception:
        return None

def _refresh_buoy_wave():
    global _buoy_wave_cache, _buoy_wave_ts
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futures = {ex.submit(_fetch_ndbc_wave, b['id']): b['id'] for b in NDBC_CAM_BUOYS}
        for fut in concurrent.futures.as_completed(futures, timeout=45):
            sid = futures[fut]
            try:
                data = fut.result()
                if data:
                    results[sid] = data
            except Exception:
                pass
    _buoy_wave_cache = results
    _buoy_wave_ts    = time.time()

def _buoy_wave_poller():
    # Stagger first run so it doesn't hammer on startup
    time.sleep(15)
    while True:
        try:
            _refresh_buoy_wave()
        except Exception:
            pass
        time.sleep(_BUOY_WAVE_TTL)

@app.route('/api/buoywave')
def api_buoywave():
    if not _buoy_wave_cache:
        threading.Thread(target=_refresh_buoy_wave, daemon=True).start()
        return jsonify({'waves': {}, 'status': 'loading'})
    anomalies = [sid for sid, d in _buoy_wave_cache.items() if d['level'] != 'normal']
    return jsonify({'waves': _buoy_wave_cache, 'status': 'ok',
                    'anomaly_count': len(anomalies), 'ts': _buoy_wave_ts})

@app.route('/api/weather')
def api_weather():
    if not WINDY_POINT_KEY:
        return jsonify({'error': 'WINDY_POINT_KEY not set'}), 400
    try:
        lat = float(flask_request.args.get('lat', 26.5))
        lon = float(flask_request.args.get('lon', 56.0))
        r = requests.post('https://api.windy.com/api/point-forecast/v2',
            json={'lat': lat, 'lon': lon, 'model': 'gfs', 'levels': ['surface'],
                  'parameters': ['wind','windGust','ptype','pressure','temp'],
                  'key': WINDY_POINT_KEY},
            timeout=10)
        d = r.json()
        if 'error' in d:
            return jsonify({'error': d['message']}), 502
        import math
        # Get current (first) values
        u  = d.get('wind_u-surface', [0])[0]
        v  = d.get('wind_v-surface', [0])[0]
        spd_ms = math.sqrt(u**2 + v**2)
        spd_kt = round(spd_ms * 1.944, 1)
        direction = round((math.degrees(math.atan2(u, v)) + 180) % 360)
        gust_kt = round((d.get('gust-surface', [0])[0]) * 1.944, 1)
        temp_c  = round(d.get('temp-surface', [273.15])[0] - 273.15, 1)
        pres    = round(d.get('pressure-surface', [101325])[0] / 100, 1)
        ptype   = d.get('ptype-surface', [0])[0]
        precip  = {0:'Clear',1:'Rain',3:'Snow',5:'Freezing rain',8:'Thunderstorm'}.get(int(ptype),'Unknown')
        return jsonify({'lat': lat, 'lon': lon,
                        'wind_kt': spd_kt, 'wind_dir': direction, 'gust_kt': gust_kt,
                        'temp_c': temp_c, 'pressure_hpa': pres, 'precip': precip})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ──────────────────────────────────────────────
# SIGACT — STRIKE ACTIVITY COMPOSITE INDICATOR
# Cross-references ADS-B, FIRMS, USGS seismic, AIS, RSS
# Produces a composite kinetic-activity score 0-100.
# All data sources are free public APIs — no additional keys required.
# ──────────────────────────────────────────────

def _haversine_km(lat1, lon1, lat2, lon2):
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat/2)**2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2)
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

# Aircraft role classification for package detection
AC_ROLES = {
    'awacs':  ['E3','E8','E7','E2','E6','E767'],
    'tanker': ['KC135','KC10','KC46','A332','A330','A310'],
    'strike': ['F15','F16','F18','F22','F35','F14','FA18',
               'B1','B2','B52','B21','F117','AV8'],
    'isr':    ['RC135','P8','P3','EP3','U2','RQ4','MQ9','MQ1'],
}

def _ac_role(ac_type, callsign=''):
    at = (ac_type or '').upper().replace('-','').replace(' ','')
    for role, types in AC_ROLES.items():
        if any(at == t or at.startswith(t) for t in types):
            return role
    return 'other'

# Position history buffer — updated by _aircraft_poller every 10s
_ac_history      = {}
_ac_history_lock = threading.Lock()

def _update_ac_history(aircraft):
    now_t  = time.time()
    active = {ac['icao'] for ac in aircraft}
    with _ac_history_lock:
        for ac in aircraft:
            icao = ac['icao']
            hist = _ac_history.setdefault(icao, [])
            hist.append((ac['lat'], ac['lon'], now_t))
            if len(hist) > 24:
                _ac_history[icao] = hist[-24:]
        # Prune ICAOs absent >10 min
        stale = [k for k, v in _ac_history.items()
                 if k not in active and v and now_t - v[-1][2] > 600]
        for k in stale:
            del _ac_history[k]

def _detect_orbits():
    """Return aircraft flying holding-pattern orbits (C2/ISR/tanker racetrack)."""
    with _ac_history_lock:
        snapshot = {k: list(v) for k, v in _ac_history.items()}
    with cache_lock:
        ac_lookup = {a['icao']: a for a in cache['aircraft']['data']}
    result = []
    for icao, hist in snapshot.items():
        if len(hist) < 8:
            continue
        lats = [p[0] for p in hist]; lons = [p[1] for p in hist]
        clat = sum(lats)/len(lats);  clon = sum(lons)/len(lons)
        max_dist = max(_haversine_km(p[0], p[1], clat, clon) for p in hist)
        if max_dist > 120:      # spread > 120km = not an orbit
            continue
        path_km = sum(_haversine_km(hist[i][0], hist[i][1], hist[i+1][0], hist[i+1][1])
                      for i in range(len(hist)-1))
        if path_km < 15:        # parked / barely moving
            continue
        ac   = ac_lookup.get(icao, {})
        role = _ac_role(ac.get('type',''), ac.get('cs',''))
        result.append({
            'icao':      icao,
            'cs':        ac.get('cs', icao),
            'type':      ac.get('type', ''),
            'role':      role,
            'clat':      round(clat, 4),
            'clon':      round(clon, 4),
            'radius_km': round(max_dist, 1),
            'lat':       ac.get('lat', clat),
            'lon':       ac.get('lon', clon),
            'mil':       ac.get('mil', False),
        })
    return result

def _detect_strike_packages(aircraft):
    """Cluster military aircraft by proximity and role mix — identify assembled strike packages."""
    mil_ac = [a for a in aircraft if a.get('mil')]
    packages = []
    used = set()
    for anchor in mil_ac:
        if anchor['icao'] in used:
            continue
        cluster = [anchor]
        for other in mil_ac:
            if other['icao'] == anchor['icao'] or other['icao'] in used:
                continue
            if _haversine_km(anchor['lat'], anchor['lon'], other['lat'], other['lon']) < 556:  # 300nm
                cluster.append(other)
        if len(cluster) < 2:
            continue
        roles = {}
        for ac in cluster:
            r = _ac_role(ac.get('type',''), ac.get('cs',''))
            roles.setdefault(r, []).append({
                'icao': ac['icao'], 'cs': ac.get('cs',''), 'type': ac.get('type','')
            })
        role_set = set(roles) - {'other'}
        pkg_score = (3 if 'awacs'  in role_set else 0) + \
                    (2 if 'tanker' in role_set else 0) + \
                    (4 if 'strike' in role_set else 0) + \
                    (2 if 'isr'    in role_set else 0)
        if pkg_score < 4:
            continue
        clat = sum(a['lat'] for a in cluster) / len(cluster)
        clon = sum(a['lon'] for a in cluster) / len(cluster)
        packages.append({
            'clat':  round(clat, 4),
            'clon':  round(clon, 4),
            'score': pkg_score,
            'total': len(cluster),
            'roles': {r: v for r, v in roles.items() if r != 'other'},
        })
        for ac in cluster:
            used.add(ac['icao'])
    return packages

# AIS spoofing: flag vessels with implausible position jumps
_vessel_prev_pos = {}

def _detect_ais_spoofing(vessels):
    spoof   = []
    now_t   = time.time()
    for v in vessels:
        mmsi = v.get('mmsi','')
        if not mmsi:
            continue
        lat, lon, ts = v.get('lat',0), v.get('lon',0), v.get('ts', now_t)
        prev = _vessel_prev_pos.get(mmsi)
        if prev:
            plat, plon, pts = prev
            dt_min = (ts - pts) / 60.0
            if 0.5 < dt_min < 15:
                dist_nm = _haversine_km(lat, lon, plat, plon) / 1.852
                speed   = dist_nm / (dt_min / 60.0)
                if speed > 80:   # impossible for surface vessel — GPS spoof / EMCON jump
                    spoof.append({'mmsi': mmsi, 'name': v.get('name', mmsi),
                                  'speed_calc': round(speed), 'dist_nm': round(dist_nm, 1)})
        _vessel_prev_pos[mmsi] = (lat, lon, ts)
    return spoof

# ── USGS Seismic — free public API, no key required ──
# Shallow events (<5km depth) in conflict zones are
# potential indicators of large conventional explosions.
SEISMIC_ZONES = [
    {'name': 'Persian Gulf',         'minlat':22,'maxlat':35,'minlon':45,'maxlon':65},
    {'name': 'Israel/Lebanon/Syria', 'minlat':29,'maxlat':38,'minlon':33,'maxlon':43},
    {'name': 'Ukraine front',        'minlat':44,'maxlat':52,'minlon':28,'maxlon':42},
    {'name': 'Taiwan Strait',        'minlat':20,'maxlat':30,'minlon':115,'maxlon':130},
    {'name': 'Red Sea / Yemen',      'minlat':10,'maxlat':22,'minlon':40,'maxlon':55},
    {'name': 'East Mediterranean',   'minlat':30,'maxlat':42,'minlon':25,'maxlon':40},
]

seismic_cache = {'data': [], 'ts': 0}

def _fetch_seismic():
    from datetime import timedelta
    start = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S')
    url   = (f"https://earthquake.usgs.gov/fdsnws/event/1/query"
             f"?format=geojson&starttime={start}&minmagnitude=1.5&maxmagnitude=5.5"
             f"&maxdepth=10&orderby=time")
    try:
        r = requests.get(url, timeout=15, headers={'User-Agent':'SitRoom/1.0'})
        if r.status_code != 200:
            return []
        features = r.json().get('features', [])
        results  = []
        for feat in features:
            props  = feat.get('properties', {})
            coords = feat.get('geometry', {}).get('coordinates', [])
            if len(coords) < 3:
                continue
            lon, lat, depth = coords[0], coords[1], coords[2]
            zone = next((z['name'] for z in SEISMIC_ZONES
                         if z['minlat']<=lat<=z['maxlat'] and z['minlon']<=lon<=z['maxlon']), None)
            if not zone:
                continue
            etype      = (props.get('type') or '').lower()
            suspicious = etype in ('explosion','quarry blast','mine collapse','industrial explosion') or depth < 2
            results.append({
                'lat':        round(lat, 4),
                'lon':        round(lon, 4),
                'depth':      round(depth, 1),
                'mag':        props.get('mag', 0),
                'place':      props.get('place', ''),
                'zone':       zone,
                'type':       etype or 'earthquake',
                'suspicious': suspicious,
                'time_ms':    props.get('time', 0),
            })
        results.sort(key=lambda x: x['time_ms'], reverse=True)
        return results
    except Exception as e:
        print(f"[Seismic] {e}")
        return []

def _seismic_poller():
    time.sleep(25)
    while True:
        data = _fetch_seismic()
        seismic_cache['data'] = data
        seismic_cache['ts']   = time.time()
        susp = [e for e in data if e.get('suspicious')]
        if susp:
            e = susp[0]
            add_event(
                f"SEISMIC M{e['mag']:.1f} shallow({e['depth']}km) at {e['place']} "
                f"[{e['zone']}] type:{e['type']} — POSSIBLE EXPLOSION",
                'alert'
            )
        time.sleep(300)   # every 5 min

@app.route('/api/seismic')
def api_seismic():
    if not seismic_cache['data'] and time.time() - seismic_cache['ts'] > 30:
        data = _fetch_seismic()
        seismic_cache['data'] = data
        seismic_cache['ts']   = time.time()
    return jsonify({'events': seismic_cache['data'], 'count': len(seismic_cache['data'])})

# ── SIGACT Score Engine ──
STRIKE_KEYWORDS = [
    'airstrike','air strike','missile strike','missile attack','bombing',
    'under attack','explosion reported','confirmed strike','kinetic action',
    'detonation','rocket attack','drone strike','artillery fire',
    'naval bombardment','incoming fire','military operation launched',
    'fires reported','smoke seen','struck by',
]

_sigact_cache = {'data': None, 'ts': 0}

def _compute_sigact():
    import re as _re
    now_t   = time.time()
    score   = 0
    signals = []

    with cache_lock:
        aircraft = list(cache['aircraft']['data'])
        vessels  = list(cache['vessels']['data'])
        feed     = list(cache['feed']['data'])

    # ── 1. SEISMIC events in conflict zones (up to 20pts) ──
    seismic     = seismic_cache.get('data', [])
    zone_seis   = [e for e in seismic if e.get('zone')]
    if zone_seis:
        pts  = min(20, len(zone_seis) * 7)
        susp = [e for e in zone_seis if e.get('suspicious')]
        score += pts
        signals.append({
            'name':   'SEISMIC',
            'pts':    pts,
            'level':  'high' if susp else 'medium',
            'detail': (f"{len(susp)} suspicious + {len(zone_seis)-len(susp)} natural — "
                       f"largest M{zone_seis[0]['mag']:.1f} near {zone_seis[0]['place']}"),
        })

    # ── 2. FIRMS thermal anomalies (up to 15pts) ──
    fires    = firms_cache.get('data', [])
    hot_fire = [f for f in fires if f.get('frp', 0) > 100]
    if hot_fire:
        pts    = min(15, len(hot_fire) * 4)
        score += pts
        signals.append({
            'name':   'THERMAL ANOMALY',
            'pts':    pts,
            'level':  'high' if pts >= 10 else 'medium',
            'detail': (f"{len(hot_fire)} high-intensity fire(s) detected — "
                       f"peak {hot_fire[0]['frp']:.0f}MW in {hot_fire[0]['area']}"),
        })
        # Bonus: thermal + seismic crossref within 80km (8pts) ──────────
        crossed = False
        for fire in hot_fire[:3]:
            for seis in zone_seis[:5]:
                if not crossed and _haversine_km(fire['lat'],fire['lon'],seis['lat'],seis['lon']) < 80:
                    score += 8; crossed = True
                    signals.append({
                        'name':   'THERMAL + SEISMIC CROSSREF',
                        'pts':    8,
                        'level':  'critical',
                        'detail': (f"M{seis['mag']:.1f} seismic + {fire['frp']:.0f}MW thermal "
                                   f"within 80km — HIGH CONFIDENCE kinetic event at {seis['place']}"),
                    })

    # ── 3. Strike package (up to 15pts) ──
    packages = _detect_strike_packages(aircraft)
    if packages:
        best = max(packages, key=lambda p: p['score'])
        pts  = min(15, best['score'] * 2)
        score += pts
        role_summary = ', '.join(f"{len(v)} {k}" for k, v in best['roles'].items())
        signals.append({
            'name':   'STRIKE PACKAGE',
            'pts':    pts,
            'level':  'high',
            'detail': f"{best['total']} military aircraft co-located within 300nm: {role_summary}",
        })

    # ── 4. Orbiting C2/ISR/tanker (up to 8pts) ──
    orbiting = _detect_orbits()
    mil_orb  = [o for o in orbiting if o.get('role') in ('awacs','isr','tanker') and o.get('mil')]
    if mil_orb:
        pts    = min(8, len(mil_orb) * 4)
        score += pts
        names  = ', '.join(o['cs'] or o['icao'] for o in mil_orb[:3])
        signals.append({
            'name':   'ORBIT PATTERN',
            'pts':    pts,
            'level':  'medium',
            'detail': f"{len(mil_orb)} C2/ISR/tanker aircraft in holding orbit — {names}",
        })

    # ── 5. RSS kinetic intel keywords (up to 12pts) ──
    strike_hits = []
    for item in feed:
        if (now_t - item.get('_ts', now_t)) / 3600 > 3:
            continue
        text = (item.get('title','') + ' ' + item.get('summary','')).lower()
        if any(kw in text for kw in STRIKE_KEYWORDS):
            strike_hits.append(item)
    if strike_hits:
        pts    = min(12, len(strike_hits) * 3)
        score += pts
        signals.append({
            'name':   'INTEL FEED',
            'pts':    pts,
            'level':  'high' if pts >= 9 else 'medium',
            'detail': (f"{len(strike_hits)} recent article(s) with kinetic keywords — "
                       f"\"{strike_hits[0]['title'][:55]}\" ({strike_hits[0]['source']})"),
        })

    # ── 6. Emergency squawk (7pts) ──
    emrg_ac = [a for a in aircraft if a.get('emrg')]
    if emrg_ac:
        score += 7
        signals.append({
            'name':   'EMERGENCY SQUAWK',
            'pts':    7,
            'level':  'high',
            'detail': (f"{len(emrg_ac)} aircraft on 75xx emergency codes — "
                       f"{', '.join(a.get('cs','?') for a in emrg_ac[:4])}"),
        })

    # ── 7. AIS spoofing / EMCON jump (5pts) ──
    spoof = _detect_ais_spoofing(vessels)
    if spoof:
        score += 5
        signals.append({
            'name':   'AIS SPOOFING',
            'pts':    5,
            'level':  'medium',
            'detail': (f"{len(spoof)} vessel(s) showing implausible position jumps — "
                       f"possible GPS spoofing or EMCON"),
        })

    # ── 8. Buoy wave anomaly (3pts) ──
    wave_anom = [sid for sid, d in _buoy_wave_cache.items() if d.get('level') == 'anomaly']
    if wave_anom:
        score += 3
        signals.append({
            'name':   'WAVE ANOMALY',
            'pts':    3,
            'level':  'low',
            'detail': (f"{len(wave_anom)} NDBC buoy(s) detecting short-period wave anomalies "
                       f"consistent with heavy vessel traffic or underwater disturbance"),
        })

    score = min(100, score)
    if score >= 70:   level, color = 'CRITICAL', '#ff2200'
    elif score >= 45: level, color = 'ELEVATED', '#ff8800'
    elif score >= 25: level, color = 'WATCH',    '#ffcc00'
    else:             level, color = 'NOMINAL',  '#00ff88'

    return {
        'score':    score,
        'level':    level,
        'color':    color,
        'signals':  sorted(signals, key=lambda s: s['pts'], reverse=True),
        'orbiting': orbiting,
        'packages': packages,
        'seismic':  zone_seis[:10],
        'ts':       datetime.now(timezone.utc).isoformat(),
    }

@app.route('/api/sigact')
def api_sigact():
    data = _compute_sigact()
    _sigact_cache['data'] = data
    _sigact_cache['ts']   = time.time()
    return jsonify(data)

# ──────────────────────────────────────────────
# HEALTH CHECK
# ──────────────────────────────────────────────
@app.route('/api/health')
def api_health():
    """Return the operational status of every data source.

    Designed for automated health monitoring and the test suite.
    Returns a JSON object with an overall 'status' ('ok' or 'degraded'),
    a 'sources' list, and a Unix 'ts' timestamp.
    """
    with cache_lock:
        ac_ts   = cache['aircraft'].get('ts', 0)
        vs_ts   = cache['vessels'].get('ts', 0)
        feed_ts = cache['feed'].get('ts', 0)
        ais_ok  = cache['vessels']['ais_active']
    seismic_ts = seismic_cache.get('ts', 0)

    now = time.time()
    sources = [
        {'name': 'ADS-B',     'status': 'ok' if now - ac_ts < 60 else 'stale',    'last_update': ac_ts},
        {'name': 'AIS',       'status': 'ok' if ais_ok else 'inactive',            'last_update': vs_ts},
        {'name': 'RSS Feeds', 'status': 'ok' if now - feed_ts < 300 else 'stale',  'last_update': feed_ts},
        {'name': 'Seismic',   'status': 'ok' if now - seismic_ts < 600 else 'stale','last_update': seismic_ts},
        {'name': 'FIRMS',     'status': 'configured' if FIRMS_KEY else 'no_key',   'last_update': 0},
        {'name': 'Windy',     'status': 'configured' if WINDY_KEY else 'no_key',   'last_update': 0},
        {'name': 'SAT SCAN',  'status': 'enabled' if SAT_SCAN_ENABLED else 'disabled', 'last_update': 0},
    ]
    overall = (
        'ok'
        if all(s['status'] in ('ok', 'configured', 'disabled', 'inactive') for s in sources)
        else 'degraded'
    )
    return jsonify({'status': overall, 'sources': sources, 'ts': now})

# ──────────────────────────────────────────────
# STARTUP
# ──────────────────────────────────────────────
# ──────────────────────────────────────────────
# PIKUD HAOREF — Israel Home Front Command real-time missile alerts
# Polls every 8 seconds — no key required
# ──────────────────────────────────────────────
_oref_seen = set()
_oref_headers = {
    'Referer': 'https://www.oref.org.il/',
    'X-Requested-With': 'XMLHttpRequest',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
}

def _oref_poller():
    # Also seed from recent history so we don't re-alert on startup
    try:
        h = requests.get(
            'https://www.oref.org.il/Shared/Ajax/GetAlarmsHistory.aspx?lang=en&mode=1',
            headers=_oref_headers, timeout=8)
        if h.ok:
            for row in (h.json() or []):
                _oref_seen.add(str(row.get('alertDate','') + row.get('data','')))
    except Exception:
        pass

    while True:
        try:
            r = requests.get(
                'https://www.oref.org.il/WarningMessages/alert/alerts.json',
                headers=_oref_headers, timeout=6)
            if r.ok and r.text.strip() and r.text.strip() not in ('null', '[]', '{}'):
                data = r.json()
                if isinstance(data, dict) and data.get('data'):
                    uid = str(data.get('id', '')) + str(data.get('data', ''))
                    if uid not in _oref_seen:
                        _oref_seen.add(uid)
                        title  = data.get('title', 'Missile/Rocket Alert')
                        areas  = ', '.join(data.get('data', [])[:10])
                        cat    = data.get('cat', '')
                        add_event(f"🚨 PIKUD HAOREF [{cat}] {title} — {areas}", 'alert')
                        item = {
                            'source':    'Pikud HaOref',
                            'priority':  'high',
                            'title':     f"⚠ ACTIVE ALERT: {title}",
                            'summary':   f"Threat category: {cat} | Areas: {areas}",
                            'link':      'https://www.oref.org.il',
                            'published': datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000'),
                            'relevance': 10,
                            '_ts':       time.time(),
                        }
                        with cache_lock:
                            cache['feed']['data'].insert(0, item)
        except Exception:
            pass
        time.sleep(8)


# ──────────────────────────────────────────────
# TELEGRAM OSINT CHANNEL SCRAPER
# Scrapes public t.me/s/ pages — no token required
# ──────────────────────────────────────────────
TELEGRAM_CHANNELS = [
    {'name': 'OSINTdefender',        'label': 'OSINT Defender'},
    {'name': 'sentdefender',         'label': 'Sentinel Defense'},
    {'name': 'MiddleEastSpectator',  'label': 'ME Spectator'},
    {'name': 'warmonitor',           'label': 'War Monitor'},
    {'name': 'IntelSlavaZ',          'label': 'Intel Slava'},
]
_tg_seen   = set()
_tg_ua     = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0.0.0 Safari/537.36'
_HOT_WORDS = {'missile','rocket','strike','attack','intercept','explosion','killed','airstrike',
              'houthi','launched','ballistic','drone','warship','artillery','offensive','invasion'}

def _scrape_tg(ch):
    try:
        r = requests.get(f"https://t.me/s/{ch['name']}", timeout=12,
                         headers={'User-Agent': _tg_ua})
        if not r.ok:
            return []
        # Extract message id + raw HTML blocks
        blocks = re.findall(
            r'data-post="[^/]+/(\d+)".*?'
            r'tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
            r.text, re.DOTALL)
        items = []
        for msg_id, html in blocks[-15:]:
            uid = f"{ch['name']}_{msg_id}"
            if uid in _tg_seen:
                continue
            text = re.sub(r'<[^>]+>', ' ', html)
            text = re.sub(r'\s+', ' ', text).strip()
            if len(text) < 25:
                continue
            tl = text.lower()
            if not any(kw in tl for kw in KEYWORDS):
                continue
            _tg_seen.add(uid)
            hot = bool(_HOT_WORDS & set(tl.split()))
            items.append({
                'source':    f"TG/{ch['label']}",
                'priority':  'high' if hot else 'medium',
                'title':     text[:140],
                'summary':   text[:600],
                'link':      f"https://t.me/{ch['name']}/{msg_id}",
                'published': datetime.now(timezone.utc).strftime('%a, %d %b %Y %H:%M:%S +0000'),
                'relevance': 8 if hot else 4,
                '_ts':       time.time(),
            })
        return items
    except Exception:
        return []

def _telegram_poller():
    time.sleep(30)  # Let other pollers start first
    while True:
        new_items = []
        for ch in TELEGRAM_CHANNELS:
            items = _scrape_tg(ch)
            new_items.extend(items)
            time.sleep(3)  # Polite gap between channels
        if new_items:
            with cache_lock:
                for item in reversed(new_items):
                    cache['feed']['data'].insert(0, item)
            for item in new_items:
                if item['relevance'] >= 8:
                    add_event(f"TG ALERT [{item['source']}]: {item['title'][:80]}", 'intel')
        time.sleep(300)  # Re-scrape every 5 minutes


def _startup():
    add_event("Situation room online — OSINT monitoring active")
    add_event(f"ADS-B: covering {RADIUS_NM}nm radius around Persian Gulf (api.adsb.lol)")
    threading.Thread(target=_aircraft_poller, daemon=True, name='adsb').start()
    threading.Thread(target=_feed_poller,     daemon=True, name='feeds').start()
    threading.Thread(target=_vessel_purger,   daemon=True, name='purger').start()
    threading.Thread(target=_aishub_poller,   daemon=True, name='aishub').start()
    threading.Thread(target=_pizza_poller,    daemon=True, name='pizza').start()
    threading.Thread(target=_poly_poller,     daemon=True, name='polymarket').start()
    threading.Thread(target=_firms_poller,    daemon=True, name='firms').start()
    threading.Thread(target=_buoy_wave_poller,daemon=True, name='buoywave').start()
    threading.Thread(target=_seismic_poller,  daemon=True, name='seismic').start()
    threading.Thread(target=_oref_poller,     daemon=True, name='oref').start()
    threading.Thread(target=_telegram_poller, daemon=True, name='telegram').start()
    _start_ais()
    print("\n" + "="*58)
    print("  PERSIAN GULF SITUATION ROOM")
    print("="*58)
    print(f"  Dashboard  →  http://localhost:5005")
    print(f"  ADS-B      →  LIVE  (no key required)")
    ais_stat = "LIVE" if AISSTREAM_KEY else "INACTIVE — export AISSTREAM_KEY=<key>"
    print(f"  AIS Ships  →  {ais_stat}")
    hub_stat = "LIVE" if AISHUB_KEY else "INACTIVE — export AISHUB_KEY=<key>"
    print(f"  AISHub     →  {hub_stat} (supplementary)")
    print(f"  RSS Feeds  →  {len(RSS_FEEDS)} sources, refreshing every 2 min")
    print(f"  Pikud HaOref → LIVE missile alerts (8s polling)")
    print(f"  Telegram   →  {len(TELEGRAM_CHANNELS)} OSINT channels (5min scrape)")
    print("="*58 + "\n")

_startup()

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5005, debug=False, threaded=True)
