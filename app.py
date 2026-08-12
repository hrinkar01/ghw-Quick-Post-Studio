import asyncio
import json
import os
import threading
from pathlib import Path
from typing import Dict

from flask import Flask, jsonify, request, send_from_directory
from backboard import BackboardClient

APP_DIR = Path(__file__).resolve().parent
AGENTS_FILE = APP_DIR / "agents.json"

ASSISTANT_SPECS = {
    "fact_finder": {
        "name": "Fact Finder",
        "system_prompt": "You are a concise researcher. Given a topic, list exactly 3 interesting facts in short bullet points.",
    },
    "content_writer": {
        "name": "Content Writer",
        "system_prompt": "You are a micro-blog writer. Turn 3 facts into a compelling 100-word post.",
    },
    "social_media_lead": {
        "name": "Social Media Lead",
        "system_prompt": "You are a social strategist. Turn a blog post into 2 catchy tweets and 3 hashtags.",
    },
}

# Keep defaults fast and inexpensive while allowing local overrides.
LLM_PROVIDER = os.getenv("BACKBOARD_LLM_PROVIDER", "openai")
MODEL_NAME = os.getenv("BACKBOARD_MODEL_NAME", "gpt-4o-mini")

app = Flask(__name__, static_folder="static", static_url_path="")
_agents_lock = threading.Lock()


class AppError(Exception):
    """User-facing application error."""


def _api_key() -> str:
    key = os.getenv("BACKBOARD_API_KEY", "").strip()
    if not key:
        raise AppError("BACKBOARD_API_KEY is not set. Add it to your environment and restart the server.")
    return key


def _load_agent_ids() -> Dict[str, str]:
    if not AGENTS_FILE.exists():
        return {}
    try:
        data = json.loads(AGENTS_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {key: value for key, value in data.items() if isinstance(value, str) and value.strip()}


def _save_agent_ids(agent_ids: Dict[str, str]) -> None:
    AGENTS_FILE.write_text(json.dumps(agent_ids, indent=2) + "\n")


async def _ensure_agents() -> Dict[str, str]:
    """Create the three saved Backboard assistants on first run."""
    existing = _load_agent_ids()
    if all(key in existing for key in ASSISTANT_SPECS):
        return existing

    client = BackboardClient(api_key=_api_key())
    agent_ids = dict(existing)

    for key, spec in ASSISTANT_SPECS.items():
        if key in agent_ids:
            continue
        assistant = await client.create_assistant(
            name=spec["name"],
            system_prompt=spec["system_prompt"],
            tok_k=1,
        )
        agent_ids[key] = str(assistant.assistant_id)

    _save_agent_ids(agent_ids)
    return agent_ids


async def _ask_agent(client: BackboardClient, assistant_id: str, prompt: str) -> str:
    response = await client.send_message(
        prompt,
        assistant_id=assistant_id,
        llm_provider=LLM_PROVIDER,
        model_name=MODEL_NAME,
        memory="off",
        stream=False,
    )
    content = (response.content or "").strip()
    if not content:
        raise AppError("An assistant returned an empty response. Please try again.")
    return content


async def _generate_content(topic: str) -> Dict[str, str]:
    with _agents_lock:
        agent_ids = await _ensure_agents()

    client = BackboardClient(api_key=_api_key())

    facts = await _ask_agent(
        client,
        agent_ids["fact_finder"],
        f"Topic: {topic}\n\nList exactly 3 interesting facts as short bullet points. Keep each bullet under 18 words.",
    )
    post = await _ask_agent(
        client,
        agent_ids["content_writer"],
        f"Turn these 3 facts into one compelling micro-blog post of about 100 words. Keep it concise.\n\nFacts:\n{facts}",
    )
    tweets = await _ask_agent(
        client,
        agent_ids["social_media_lead"],
        f"Turn this blog post into exactly 2 catchy tweets and exactly 3 hashtags. Keep it short.\n\nPost:\n{post}",
    )

    return {
        "facts": facts,
        "post": post,
        "tweets": tweets,
        "agent_ids": agent_ids,
    }


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.post("/api/generate")
def generate():
    payload = request.get_json(silent=True) or {}
    topic = str(payload.get("topic", "")).strip()
    if not topic:
        return jsonify({"error": "Please enter a topic."}), 400
    if len(topic) > 180:
        return jsonify({"error": "Please keep the topic under 180 characters."}), 400

    try:
        result = asyncio.run(_generate_content(topic))
        return jsonify(result)
    except AppError as exc:
        return jsonify({"error": str(exc)}), 500
    except Exception as exc:  # Keep API failures clean for the UI.
        app.logger.exception("Generation failed")
        return jsonify({"error": f"Generation failed: {exc}"}), 502


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug, use_reloader=False)
