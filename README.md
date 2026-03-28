# Persian Gulf Situation Room

Real-time OSINT dashboard tracking aircraft, vessels, thermal anomalies, seismic events, and open-source intelligence feeds across the Persian Gulf and Taiwan Strait.

**Live at [sitroom.info](https://sitroom.info)**

![Dashboard](https://img.shields.io/badge/status-live-brightgreen) ![Python](https://img.shields.io/badge/python-3.8+-blue) ![License](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey) [![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-support-yellow?logo=buy-me-a-coffee)](https://buymeacoffee.com/sitroom)

---

## Features

- **ADS-B** — live military & civilian aircraft (adsb.lol, no key required)
- **AIS Ships** — live vessel tracking via WebSocket (aisstream.io)
- **FIRMS Thermal** — NASA wildfire / thermal anomaly overlay
- **USGS Seismic** — real-time earthquake overlay filtered to conflict zones (no key required)
- **Windy Weather** — forecast map tiles, webcams, point forecasts
- **RSS Intelligence** — 12 feeds: CENTCOM, Pentagon, USNI, Reuters, Al Jazeera, etc.
- **SIGACT Strike Indicator** — composite 0–100 score cross-referencing all data sources to flag potential military activity
- **Sat Scan** — click any map location to get AI analysis of satellite imagery via `claude -p` (requires Claude Code CLI)
- **NDBC Buoy Cams** — live sea state data from oceanographic buoys

---

## Quick Start

```bash
git clone https://github.com/chatGTPprobe/SitRoom.git
cd SitRoom
# Add your API keys to start.sh (see below)
bash start.sh
# Open http://localhost:5005
```

---

## API Keys

Edit `start.sh` and replace the empty values. All keys listed below are **free**.

### Required

| Key | Service | Where to get it |
|-----|---------|-----------------|
| `AISSTREAM_KEY` | Live AIS vessel tracking | [aisstream.io](https://aisstream.io) — free account |
| `FIRMS_KEY` | NASA thermal anomaly overlay | [firms.modaps.eosdis.nasa.gov/api](https://firms.modaps.eosdis.nasa.gov/api/) — free account |

### Windy (all free — one account gives all four keys)

Register at [windy.com/api](https://api.windy.com/) to get your keys.

| Key | Purpose |
|-----|---------|
| `WINDY_KEY` | Webcam overlay |
| `WINDY_MAP_KEY` | Forecast map tiles |
| `WINDY_POINT_KEY` | Point forecast data |
| `WINDY_PLUGIN_KEY` | Plugin layer access |

### Optional

| Key | Service | Notes |
|-----|---------|-------|
| `ANTHROPIC_API_KEY` | Sat Scan (AI satellite analysis) | **Requires [Claude Code CLI](https://claude.ai/code) installed** — Sat Scan runs `claude -p` as a subprocess. Install Claude Code first, then set this key. Without it the SAT SCAN button won't return analysis. |

### No Key Required

- **ADS-B aircraft** — [adsb.lol](https://adsb.lol) open API
- **USGS seismic** — [earthquake.usgs.gov](https://earthquake.usgs.gov/fdsnws/event/1/) open API
- **RSS feeds** — all public feeds, no auth needed

---

## Configuration

Keys can also be set as environment variables (takes precedence over `start.sh` defaults):

```bash
export AISSTREAM_KEY=your_key_here
export FIRMS_KEY=your_key_here
export WINDY_KEY=your_key_here
export WINDY_MAP_KEY=your_key_here
export WINDY_POINT_KEY=your_key_here
export WINDY_PLUGIN_KEY=your_key_here
export ANTHROPIC_API_KEY=your_key_here  # optional
bash start.sh
```

---

## Requirements

- Python 3.8+
- Dependencies installed automatically on first run via `start.sh`, or manually:

```bash
pip install -r requirements.txt
```

---

## Data Sources

| Source | Coverage | Update Rate |
|--------|----------|-------------|
| adsb.lol | Persian Gulf + Taiwan Strait | 10s |
| aisstream.io | Persian Gulf + Taiwan Strait | Real-time WebSocket |
| NASA FIRMS | Global | 15 min |
| USGS | Global (filtered to conflict zones) | 5 min |
| Windy | Global | Forecast tiles |
| NDBC Buoys | Persian Gulf region | 30 min |
| RSS feeds | Global (21 sources) | 2 min |
| Pikud HaOref | Israel missile alerts | 8 sec |
| Telegram OSINT | 5 channels | 5 min |
| Reddit | r/worldnews, r/geopolitics, r/CredibleDefense | 2 min |

---

## License

This project is licensed under **Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)**.

- Free to use, share, and adapt with attribution
- **Commercial use requires explicit written permission** from the author
- See [LICENSE](LICENSE) for full terms

For commercial licensing: open an issue or contact via [GitHub](https://github.com/chatGTPprobe/SitRoom)
