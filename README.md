# Quick Post Studio

A fast, lightweight Flask app that runs a three-assistant Backboard pipeline:

1. Fact Finder researches exactly 3 concise facts.
2. Content Writer turns those facts into a short micro-blog post.
3. Social Media Lead turns the post into 2 tweets and 3 hashtags.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export BACKBOARD_API_KEY="your-api-key"
python app.py
```

Open http://localhost:5000.

On first generation, the app creates the three Backboard assistants and stores their IDs in `agents.json`.

## API

```bash
curl -s http://localhost:5000/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"topic":"Electric Vehicles in 2026"}'
```

Optional model overrides:

```bash
export BACKBOARD_LLM_PROVIDER=openai
export BACKBOARD_MODEL_NAME=gpt-4o-mini
```
