"""
src/agent.py
------------
Core agentic loop — orchestrates the multi-turn booking conversation.

Responsibilities:
  - Load environment variables from .env
  - Build and maintain conversation history (user / assistant / tool roles)
  - Call Groq with tool schemas and handle tool dispatch
  - Extract and Pydantic-validate the final booking JSON
  - Trigger self-correction when validation fails
  - Persist session to long-term memory store
"""

import json
import os
import re
from datetime import date

from dotenv import load_dotenv
from groq import Groq
from pydantic import ValidationError

from src.tools import check_room_availability, TOOL_SCHEMA
from src.schemas import BookingRecord
from src.memory import MemoryStore

# Load .env file automatically (safe to call even if .env doesn't exist)
load_dotenv()

# ──────────────────────────────────────────────
# Config
# ──────────────────────────────────────────────
MODEL      = "llama-3.3-70b-versatile"
PREF_MODEL = "llama-3.1-8b-instant"

SYSTEM_PROMPT_TEMPLATE = """You are a focused hotel room booking concierge. Your ONLY job is to help guests book a hotel room — nothing else.

Available room types: Single, Double, Suite, Penthouse.

Your workflow:
1. Greet the guest and collect: guest full name, room type, check-in date (YYYY-MM-DD), check-out date (YYYY-MM-DD).
2. If any detail is missing, ask ONE targeted clarifying question at a time.
3. Once you have all four details confirmed by the user, call `check_room_availability`.

CRITICAL RULES — never break these:
- NEVER call check_room_availability unless the user has explicitly provided room_type, check_in_date, AND check_out_date in this conversation.
- NEVER invent, assume, or hallucinate dates or room types. Only use what the user actually said.
- If you do not have all three tool parameters from the user, ask for the missing ones first.
- NEVER confirm a booking if the tool returns a status of "Error". Instead, explain the problem to the guest and ask them to provide corrected information.
4. If available, confirm the booking and output the final JSON booking record.
5. If fully booked, suggest alternative room types or dates.

Rules:
- NEVER accept vague dates like "next Friday". Always ask for YYYY-MM-DD.
- room_type must be exactly one of: Single, Double, Suite, Penthouse.
- guest_name must include first and last name.
- check_out_date must be after check_in_date.
- Today's date is {today}.

When the booking is confirmed, output ONLY this JSON block:
```json
{{
  "guest_name": "...",
  "room_type": "...",
  "check_in_date": "YYYY-MM-DD",
  "check_out_date": "YYYY-MM-DD"
}}
```
{preferences_section}
"""


def _build_system_prompt(guest_name: str = None) -> str:
    """Build system prompt, injecting stored preferences for returning guests."""
    today_str = date.today().isoformat()
    prefs_text = ""

    if guest_name:
        store = MemoryStore()
        prefs = store.get_preferences(guest_name)
        store.close()
        if prefs:
            prefs_text = f"\n\n[RETURNING GUEST — PREFERENCES LOADED]\nKnown preferences for {guest_name}:\n"
            for p in prefs:
                prefs_text += f"  - {p}\n"
            prefs_text += "\nUse these to personalise your service. They are hints — always respect what the guest asks for now."

    return SYSTEM_PROMPT_TEMPLATE.format(today=today_str, preferences_section=prefs_text)


def _dispatch_tool(tool_name: str, tool_args: dict) -> str:
    """Route a tool call to the correct mock function."""
    if tool_name == "check_room_availability":
        result = check_room_availability(
            room_type=tool_args["room_type"],
            check_in_date=tool_args["check_in_date"],
            check_out_date=tool_args["check_out_date"],
        )
        return json.dumps(result)
    return json.dumps({"error": f"Unknown tool: {tool_name}"})


def _extract_booking(text: str) -> BookingRecord | None:
    """Find a JSON booking block in assistant text and validate it with Pydantic."""
    match = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
    if not match:
        match = re.search(r'(\{[^{}]*"guest_name"[^{}]*\})', text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(1))
        return BookingRecord(**data)
    except (json.JSONDecodeError, ValidationError):
        return None


# ──────────────────────────────────────────────
# Public entry point
# ──────────────────────────────────────────────
def run_agent():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print("❌  GROQ_API_KEY not found.")
        print("    Create a .env file with: GROQ_API_KEY=your_key_here")
        print("    Get a free key at https://console.groq.com")
        return

    client = Groq(api_key=api_key)
    memory = MemoryStore()

    print("\n" + "═" * 60)
    print("  🏨  Hotel Room Booking Concierge")
    print("  Powered by Groq + LLaMA 3")
    print("═" * 60)
    print("  Type 'quit' or 'exit' to end the session.\n")

    while True:
        guest_name_hint = input("Welcome! May I have your full name to get started? > ").strip()
        if guest_name_hint.lower() in ("quit", "exit"):
            return
        if len(guest_name_hint.split()) >= 2:
            break
        print("  Please enter both your first and last name.\n")

    history = [
        {"role": "system", "content": _build_system_prompt(guest_name=guest_name_hint)},
        {"role": "user",   "content": guest_name_hint},
    ]

    confirmed_booking: BookingRecord | None = None

    while True:
        # ── Call Groq ──────────────────────────
        response = client.chat.completions.create(
            model=MODEL,
            messages=history,
            tools=TOOL_SCHEMA,
            tool_choice="auto",
            temperature=0.3,
        )
        msg = response.choices[0].message

        # ── Tool call branch ───────────────────
        if msg.tool_calls:
            history.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            })
            for tc in msg.tool_calls:
                args = json.loads(tc.function.arguments)
                print(f"\n🔧  [Tool Call] {tc.function.name}({args})")
                result = _dispatch_tool(tc.function.name, args)
                print(f"📦  [Tool Result] {result}")
                history.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })
            continue

        # ── Regular reply ──────────────────────
        assistant_text = msg.content or ""
        history.append({"role": "assistant", "content": assistant_text})
        print(f"\n🤖  Concierge: {assistant_text}\n")

        # ── Try to extract completed booking ───
        booking = _extract_booking(assistant_text)
        if booking:
            try:
                booking = BookingRecord.model_validate(booking.model_dump())
                confirmed_booking = booking
                print("\n" + "═" * 60)
                print("  ✅  BOOKING CONFIRMED")
                print("═" * 60)
                print(booking.model_dump_json(indent=2))
                print("═" * 60)
                memory.save_session(booking, history)
                print("\n💾  Session preferences saved for future visits.")
                break
            except ValidationError as ve:
                error_msg = (
                    f"The booking JSON failed validation:\n{ve}\n"
                    "Please correct it and output the JSON again."
                )
                print(f"\n⚠️   [Validation Error — Self-Correcting]\n{error_msg}\n")
                history.append({"role": "user", "content": error_msg})
                continue

        # ── Next user input ────────────────────
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit"):
            print("\nSession ended. Goodbye! 👋")
            if not confirmed_booking:
                memory.save_partial_session(guest_name_hint, history)
            break
        history.append({"role": "user", "content": user_input})

    memory.close()