#!/bin/bash
cd "$(dirname "$0")"
echo "Running SitRoom test suite..."
python3 -m pytest tests/ -v --tb=short "$@"
