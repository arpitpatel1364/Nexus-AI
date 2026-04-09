# Nexus-AI

A distributed edge-intelligence system for real-time vision processing and metadata extraction.

---

## Architecture

Nexus-AI is a **Flask + Pydantic-AI + Ollama** stack. The frontend communicates with the Flask backend over REST/SSE, the backend delegates reasoning to a Pydantic-AI `Agent`, and the agent talks to a locally-running Ollama instance via an OpenAI-compatible API.

### System Overview (ASCII)

```
╔══════════════════════════════════════════════════════════════════════════╗
║                          N E X U S - A I                                 ║
║                  Distributed Edge-Intelligence System                    ║
╚══════════════════════════════════════════════════════════════════════════╝

  ┌─────────────────────────────────────────────────────────────────────┐
  │                        PRESENTATION LAYER                           │
  │                                                                     │
  │   ┌──────────────────────────────────────────────────────────────┐  │
  │   │              static/index.html  (Browser UI)                 │  │
  │   │                                                              │  │
  │   │   ┌────────────┐   ┌──────────────┐   ┌──────────────────┐   │  │
  │   │   │  Chat Box  │   │  SSE Stream  │   │  Model Info Bar  │   │  │
  │   │   │  (input)   │   │  (delta out) │   │  /api/models     │   │  │
  │   │   └────────────┘   └──────────────┘   └──────────────────┘   │  │
  │   └──────────────────────────────────────────────────────────────┘  │
  └───────────────────────────┬─────────────────────────────────────────┘
                        HTTP / SSE
  ┌────────────────────────────▼────────────────────────────────────────┐
  │                     APPLICATION LAYER  (app.py)                     │
  │                                                                     │
  │   Flask  ┌──────────────────────────────────────────────────────┐  │
  │   + CORS │            ROUTE DISPATCHER                          │  │
  │          │  GET /         POST /api/chat   POST /api/chat/stream│  │
  │          │  (serve UI)    (non-streaming)  (SSE streaming)      │  │
  │          └──────────────────────┬───────────────────────────────┘  │
  │                                 │                                  │
  │          ┌──────────────────────▼───────────────────────────────┐  │
  │          │            PYDANTIC-AI  ORCHESTRATOR                 │  │
  │          │                                                      │  │
  │          │   Agent( model=OpenAIModel, system_prompt=... )      │  │
  │          │   ├── agent.run()          → awaitable result        │  │
  │          │   └── agent.run_stream()   → async delta chunks      │  │
  │          └──────────────────────┬───────────────────────────────┘  │
  └─────────────────────────────────┼───────────────────────────────────┘
                         OpenAI-compatible REST
  ┌──────────────────────────────────▼──────────────────────────────────┐
  │                       INFERENCE LAYER                               │
  │                                                                     │
  │          ╔══════════════════════════════════════════════════╗       │
  │          ║          OLLAMA  (localhost:11434/v1)            ║       │
  │          ║                                                  ║       │
  │          ║   ┌──────────┐  ┌──────────┐  ┌─────────────┐    ║       │
  │          ║   │ llama3.2 │  │ mistral  │  │  gemma2 …   │    ║       │
  │          ║   └──────────┘  └──────────┘  └─────────────┘    ║       │
  │          ╚══════════════════════════════════════════════════╝       │
  └─────────────────────────────────────────────────────────────────────┘
```

---

### Data-Flow Diagram

```mermaid
flowchart TD
    Browser(["Browser\nstatic/index.html"])

    subgraph Flask [" Flask Application  ·  app.py"]
        direction TB
        R1["GET /\nServe UI"]
        R2["POST /api/chat\nNon-streaming"]
        R3["POST /api/chat/stream\nSSE Streaming"]
        R4["GET /api/models\nModel Info"]
    end

    subgraph Pydantic [" Pydantic-AI Agent"]
        direction TB
        AG["Agent\n· system_prompt\n· OpenAIModel wrapper"]
        RUN["agent.run()\nawait → result.output"]
        STR["agent.run_stream()\nasync delta chunks"]
    end

    subgraph Ollama [" Ollama Runtime"]
        direction TB
        EP["OpenAI-compatible\nendpoint :11434/v1"]
        LLM["LLM\nllama3.2 / mistral / gemma2 …"]
    end

    Browser -- "HTTP POST {message}" --> R2
    Browser -- "HTTP POST {message}" --> R3
    Browser -- "HTTP GET" --> R1
    Browser -- "HTTP GET" --> R4

    R2 --> AG --> RUN --> EP
    R3 --> AG --> STR --> EP
    EP --> LLM
    LLM -- "token stream" --> STR
    LLM -- "full response" --> RUN
    RUN -- "{reply}" --> R2
    R2 -- "JSON response" --> Browser
    STR -- "data: {delta}\ndata: [DONE]" --> R3
    R3 -- "SSE stream" --> Browser
```

---

### Request Lifecycle

```
User types a message
        │
        ▼
 ┌──────────────┐     HTTP POST /api/chat/stream
 │  index.html  │ ──────────────────────────────────────────────────────►
 │  (Browser)   │                                                        │
 └──────────────┘                                               ┌────────┴────────┐
        ▲                                                       │   Flask Route   │
        │                                                       │  chat_stream()  │
        │  SSE:  data:{"delta":"…"} ◄──────────────────────── --│                 │
        │  SSE:  data:[DONE]                                    └────────┬────────┘
        │                                                                │
        │                                              agent.run_stream(user_message)
        │                                                                │
        │                                                       ┌────────▼────────┐
        │                                                       │  Pydantic-AI    │
        │                                                       │     Agent       │
        │                                                       └────────┬────────┘
        │                                                                │
        │                                              POST http://localhost:11434/v1
        │                                                                │
        │                                                       ┌────────▼────────┐
        │                                                       │  Ollama  LLM    │
        │          token chunks (async generator)  ◄─────────── │  (llama3.2 …)   │
        └──────────────────────────────────────────────────── --└─────────────────┘
```

---

###  Component Breakdown

| Layer | Component | Technology | Responsibility |
|:------|:----------|:-----------|:---------------|
| **Presentation** | `static/index.html` | Vanilla HTML/CSS/JS | Chat UI, SSE consumer, model info display |
| **Application** | `app.py` | Flask + Flask-CORS | Route dispatch, request validation, SSE framing |
| **Orchestration** | `Agent` | Pydantic-AI | System-prompt injection, model abstraction, streaming |
| **Model Adapter** | `OpenAIModel` + `OpenAIProvider` | Pydantic-AI | Translates agent calls → OpenAI-compatible HTTP |
| **Inference** | Ollama runtime | Ollama | Hosts LLM, serves `/v1/chat/completions` endpoint |
| **LLMs** | llama3.2 / mistral / gemma2 / qwen2.5 | GGUF / Ollama | Token generation, reasoning |

---

## Requirements

- Python 3.10+
- Ollama installed and running

---

## Setup

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Start Ollama and pull a model

```bash
# Start Ollama (if not already running as a service)
ollama serve

# Pull a model (in another terminal)
ollama pull llama3.2
```

Other models supported:
- `ollama pull mistral`
- `ollama pull gemma2`
- `ollama pull qwen2.5`

### 3. (Optional) Change the model

Edit `app.py` and update:

```python
OLLAMA_MODEL = "llama3.2"   # change to any model you pulled
```

### 4. Run the app

```bash
python app.py
```

Open your browser at: **http://localhost:5000**

---

## Project Structure

```
Nexus-AI/
├── app.py              # Flask backend + Pydantic-AI agent
├── requirements.txt    # Python dependencies
├── static/
│   └── index.html      # Frontend UI
└── README.md
```

---

## API Endpoints

| Method | Endpoint           | Description                  |
|--------|--------------------|------------------------------|
| GET    | `/`                | Serves the UI                |
| POST   | `/api/chat`        | Single-turn (non-streaming)  |
| POST   | `/api/chat/stream` | Streaming via SSE            |
| GET    | `/api/models`      | Returns current model info   |

---

## Tough Test Cases Passed

| Category | Challenge | Result |
| :--- | :--- | :--- |
| **Algorithms** | TSP solver with Held-Karp algorithm & complexity analysis. | ✅ Passed |
| **Logic** | Multi-step "apple" reasoning trick question. | ✅ Passed |
| **Data** | Entity extraction from natural text into valid JSON. | ✅ Passed |
| **Coding** | Zero-shot nested loop to list comprehension refactoring. | ✅ Passed |

---

## Work Proof

Here are screenshots demonstrating Nexus-AI in action:

**Screenshot 1 — General capabilities conversation**

![Nexus-AI general capabilities](screenshots/proof_1.png)

**Screenshot 2 — Coding assistance conversation**

![Nexus-AI coding assistance](screenshots/proof_2.png)

---

## Example Usage (curl)

```bash
curl -X POST http://localhost:5000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is pydantic-ai?"}'
```
