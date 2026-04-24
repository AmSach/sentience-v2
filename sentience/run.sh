#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Create venv if needed
if [ ! -d "venv" ]; then
    echo "Setting up Sentience for first run..."
    python3 -m venv venv
    source venv/bin/activate
    pip install --quiet PySide6 requests python-dotenv pyttsx3 SpeechRecognition
    pip install --quiet playwright
    playwright install chromium
    echo "Setup complete."
else
    source venv/bin/activate
fi

python src/main.py "$@"
