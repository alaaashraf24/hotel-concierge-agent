# 🏨 Hotel Room Booking Concierge Agent
 
> Built with **Groq (LLaMA 3)** · **Pydantic v2** · **SQLite**

---

## Project Structure

```
hotel-concierge-agent/
│
├── main.py                          # ← Entry point — run this
│
├── src/                             # All source code
│   ├── __init__.py
│   ├── agent.py                     # Agentic loop orchestration
│   ├── tools.py                     # Mock availability tool + Groq schema
│   ├── schemas.py                   # Pydantic validation model
│   └── memory.py                    # SQLite long-term preference store
│
├── logs/                            # Sample session transcripts
│   ├── session_log_1_first_visit.txt
│   └── session_log_2_returning_guest.txt
│
├── .env.example                     # Template — copy to .env and add your key
├── .gitignore                       # Excludes .env, venv, DB, pycache
├── requirements.txt                 # Python dependencies
└── README.md
```

---

## Setup Instructions

### 1. Clone the repository
```bash
git clone https://github.com/alaaashraf24/hotel-concierge-agent.git
cd hotel-concierge-agent
```

### 2. Create and activate a virtual environment

**Windows (CMD):**
```cmd
python -m venv venv
venv\Scripts\activate
```

**macOS / Linux:**
```bash
python -m venv venv
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure your API key

Copy the example env file:

**Windows (CMD):**
```cmd
copy .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

Open `.env` in any text editor and replace the placeholder:
```
GROQ_API_KEY=your_groq_api_key_here
```

> Get a **free** Groq API key at [https://console.groq.com](https://console.groq.com) — no credit card required.

### 5. Run the agent
```bash
python main.py
```

---

## Features

### Agentic Loop & Function Calling
The agent runs a continuous loop using Groq's native tool-calling. It autonomously decides when to call `check_room_availability` and when to ask the user a clarifying question.

### Pydantic Validation + Self-Correction
`BookingRecord` enforces all field constraints. If the LLM outputs an invalid booking (e.g. vague date, wrong room type), the raw `ValidationError` is injected back into the conversation and the agent corrects itself — no user intervention needed.

### Short-Term Memory
Full `[user / assistant / tool]` message history is passed on every turn so the agent never forgets earlier details.

### Long-Term Preference Store
A local `hotel_memory.db` SQLite file is created automatically. After each session, a lightweight LLM call extracts guest preferences from the transcript. On the next run, returning guests have their preferences loaded and injected into the system prompt.

---

## Models Used

| Model | Purpose |
|---|---|
| `llama-3.3-70b-versatile` | Main agent (tool calling, conversation) |
| `llama-3.1-8b-instant` | Preference extraction (lightweight) |

Both are available on Groq's **free tier** — chosen specifically to avoid paid API keys and the rate limits of other free tiers like Gemini.

---

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEY` | ✅ | Free key from console.groq.com |

---

## Dependencies

```
groq>=0.9.0          # Groq Python SDK
pydantic>=2.0.0      # Schema validation & self-correction
python-dotenv>=1.0.0 # Loads .env automatically
```
