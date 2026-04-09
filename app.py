"""
Nexus-AI — Backend
Pydantic-AI + Ollama (OpenAI-compatible endpoint)

Requirements:
    pip install pydantic-ai flask flask-cors

Ollama must be running locally:
    ollama serve
    ollama pull llama3.2   (or any model you prefer)

Run:
    python app.py
"""

import asyncio
import json
from flask import Flask, request, Response, stream_with_context
from flask_cors import CORS

from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIModel
from pydantic_ai.providers.openai import OpenAIProvider

# ── Configuration ─────────────────────────────────────────────────────────────
OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_MODEL    = "llama3.2"          # change to any model you have pulled

# ── Pydantic-AI Agent ─────────────────────────────────────────────────────────
ollama_model = OpenAIModel(
    OLLAMA_MODEL,
    provider=OpenAIProvider(
        base_url=OLLAMA_BASE_URL,
        api_key="ollamssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIPvvvtOCq2bBI2WP/tlWt9XXYdVlCFy6fYWhGXzICHeN",
                ),
)

agent = Agent(
    model=ollama_model,
    system_prompt=(
        "You are Nexus-AI, a helpful and knowledgeable AI assistant. "
        "Answer questions clearly, concisely, and accurately. "
        "Be friendly but professional. "
        "When you don't know something, say so honestly."
    ),
)

# ── Flask App ─────────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="static", template_folder="templates")
CORS(app)


@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    """Non-streaming chat endpoint."""
    data = request.get_json(force=True)
    user_message = data.get("message", "").strip()

    if not user_message:
        return {"error": "Empty message"}, 400

    try:
        result = asyncio.run(agent.run(user_message))
        return {"reply": result.output}
    except Exception as exc:
        return {"error": str(exc)}, 500


@app.route("/api/chat/stream", methods=["POST"])
def chat_stream():
    """Server-Sent Events streaming chat endpoint."""
    data = request.get_json(force=True)
    user_message = data.get("message", "").strip()

    if not user_message:
        return {"error": "Empty message"}, 400

    def generate():
        async def run_stream():
            async with agent.run_stream(user_message) as streamed:
                async for chunk in streamed.stream_text(delta=True):
                    yield f"data: {json.dumps({'delta': chunk})}\n\n"
            yield "data: [DONE]\n\n"

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            async_gen = run_stream()
            while True:
                try:
                    chunk = loop.run_until_complete(async_gen.__anext__())
                    yield chunk
                except StopAsyncIteration:
                    break
        finally:
            loop.close()

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.route("/api/models", methods=["GET"])
def get_models():
    """Return the current model info."""
    return {"model": OLLAMA_MODEL, "base_url": OLLAMA_BASE_URL}


if __name__ == "__main__":
    print("=" * 50)
    print("  Nexus-AI")
    print(f"  Model  : {OLLAMA_MODEL}")
    print(f"  Ollama : {OLLAMA_BASE_URL}")
    print("  UI     : http://localhost:5000")
    print("=" * 50)
    app.run(debug=True, port=5000, threaded=True)
