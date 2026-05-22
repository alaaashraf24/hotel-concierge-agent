"""
src/memory.py
-------------
Long-term preference store (Bonus Track).

Uses SQLite for zero-dependency persistence. Two tables:
  - bookings    : completed booking records per guest
  - preferences : extracted preference strings per guest

Flow:
  - End of session  → extract preferences via LLM → write to DB
  - Start of session → load preferences → inject into system prompt
"""

import json
import os
import sqlite3
from datetime import datetime
from typing import List

from dotenv import load_dotenv
from groq import Groq

from src.schemas import BookingRecord

load_dotenv()

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "hotel_memory.db")
PREF_MODEL = "llama-3.1-8b-instant"


class MemoryStore:
    """Handles all SQLite reads and writes for guest profiles."""

    def __init__(self, db_path: str = DB_PATH):
        self.conn = sqlite3.connect(db_path)
        self._init_schema()

    def _init_schema(self):
        cur = self.conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                guest_name  TEXT NOT NULL,
                room_type   TEXT NOT NULL,
                check_in    TEXT NOT NULL,
                check_out   TEXT NOT NULL,
                booked_at   TEXT NOT NULL
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS preferences (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                guest_name  TEXT NOT NULL,
                preference  TEXT NOT NULL,
                created_at  TEXT NOT NULL
            )
        """)

        self.conn.commit()

    # ── Read ──────────────────────────────────
    def get_preferences(self, guest_name: str) -> List[str]:
        cur = self.conn.cursor()

        cur.execute(
            "SELECT DISTINCT preference FROM preferences WHERE LOWER(guest_name) = LOWER(?)",
            (guest_name.strip(),),
        )

        return [r[0] for r in cur.fetchall()]

    def get_booking_history(self, guest_name: str) -> List[dict]:
        cur = self.conn.cursor()

        cur.execute(
            "SELECT room_type, check_in, check_out, booked_at "
            "FROM bookings WHERE LOWER(guest_name) = LOWER(?)",
            (guest_name.strip(),),
        )

        return [
            {
                "room_type": r[0],
                "check_in": r[1],
                "check_out": r[2],
                "booked_at": r[3],
            }
            for r in cur.fetchall()
        ]

    # ── Write ─────────────────────────────────
    def _save_booking(self, booking: BookingRecord):
        cur = self.conn.cursor()

        cur.execute(
            "INSERT INTO bookings (guest_name, room_type, check_in, check_out, booked_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                booking.guest_name,
                booking.room_type,
                booking.check_in_date,
                booking.check_out_date,
                datetime.now().isoformat(),
            ),
        )

        self.conn.commit()

    def _save_preferences(self, guest_name: str, preferences: List[str]):
        if not preferences:
            return

        cur = self.conn.cursor()
        now = datetime.now().isoformat()

        for pref in preferences:
            cur.execute(
                "INSERT INTO preferences (guest_name, preference, created_at) VALUES (?, ?, ?)",
                (guest_name, pref, now),
            )

        self.conn.commit()

    # ── High-level savers ─────────────────────
    def save_session(self, booking: BookingRecord, history: list):
        self._save_booking(booking)

        prefs = self._extract_preferences(
            booking.guest_name,
            history,
        )

        self._save_preferences(
            booking.guest_name,
            prefs,
        )

    def save_partial_session(self, guest_name: str, history: list):
        if len(history) < 4:
            return

        prefs = self._extract_preferences(
            guest_name,
            history,
        )

        self._save_preferences(
            guest_name,
            prefs,
        )

    # ── Preference Extraction ─────────────────
    def _extract_preferences(self, guest_name: str, history: list) -> List[str]:
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            return []

        lines = [
            f"{m['role'].upper()}: {m['content']}"
            for m in history
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]

        if not lines:
            return []

        prompt = (
            "Extract guest preferences from this hotel booking conversation.\n"
            "Return ONLY a JSON array of short strings. No explanation, no markdown, no extra text.\n"
            "Example output: [\"Prefers Suite rooms\", \"Requests high floor\"]\n"
            "If nothing found, return exactly: []\n\n"
            "Conversation:\n" + "\n".join(lines)
        )

        try:
            client = Groq(api_key=api_key)

            resp = client.chat.completions.create(
                model=PREF_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
                temperature=0.1,
                max_tokens=300,
            )

            raw = resp.choices[0].message.content.strip()

            # Strip markdown fences if model adds them
            raw = raw.replace("```json", "").replace("```", "").strip()

            # Empty response fallback
            if not raw:
                return []

            prefs = json.loads(raw)

            if isinstance(prefs, list):
                return [str(p) for p in prefs if p]

        except Exception as e:
            print(f"[Memory] Preference extraction skipped: {e}")

        return []

    def close(self):
        self.conn.close()