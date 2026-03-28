#!/bin/bash
set -e

cd "$(dirname "$0")"

# ── aisstream.io API key — free at https://aisstream.io ──
export AISSTREAM_KEY="${AISSTREAM_KEY:-}"

# ── NASA FIRMS thermal anomaly key — free at https://firms.modaps.eosdis.nasa.gov/api/ ──
export FIRMS_KEY="${FIRMS_KEY:-}"

# ── Windy API keys — free at windy.com/api ──
export WINDY_KEY="${WINDY_KEY:-}"           # Webcams
export WINDY_MAP_KEY="${WINDY_MAP_KEY:-}"       # Map Forecast tiles
export WINDY_POINT_KEY="${WINDY_POINT_KEY:-}"   # Point Forecast
export WINDY_PLUGIN_KEY="${WINDY_PLUGIN_KEY:-}" # Plugins

# ── Anthropic API key — for Claude Probe (optional, requires Claude Code CLI) ──
export ANTHROPIC_API_KEY="${ANTHROPIC_API_KEY:-}"

# Install deps if needed
if ! python3 -c "import flask" 2>/dev/null; then
  echo "[*] Installing dependencies..."
  pip3 install -r requirements.txt -q
fi

echo ""
echo "╔══════════════════════════════════════════════════════╗"
echo "║        PERSIAN GULF SITUATION ROOM                   ║"
echo "╠══════════════════════════════════════════════════════╣"
echo "║  Dashboard  →  http://localhost:5005                 ║"
echo "║  ADS-B      →  LIVE  (adsb.lol, no key needed)      ║"
if [ -n "$AISSTREAM_KEY" ]; then
echo "║  AIS Ships  →  LIVE  (aisstream.io)                 ║"
else
echo "║  AIS Ships  →  OFFLINE — edit start.sh to add key   ║"
fi
echo "║  RSS        →  12 feeds (CENTCOM, Pentagon, USNI...) ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""

python3 app.py
