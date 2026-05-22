"""
tools.py
--------
Mock hotel availability tool + Groq-compatible tool schema.
"""

from datetime import datetime

# ──────────────────────────────────────────────
# Mock availability database
# ──────────────────────────────────────────────
# Format: (room_type, check_in_date) -> status
# We deterministically mark some slots as booked for realism.
_BOOKED_SLOTS = {
    ("Suite", "2026-08-15"),
    ("Penthouse", "2026-07-04"),
    ("Single", "2026-09-01"),
}


def check_room_availability(
    room_type: str,
    check_in_date: str,
    check_out_date: str,
) -> dict:
    """
    Simulate an external hotel PMS (Property Management System) lookup.

    Parameters
    ----------
    room_type      : One of Single, Double, Suite, Penthouse
    check_in_date  : ISO date string YYYY-MM-DD
    check_out_date : ISO date string YYYY-MM-DD

    Returns
    -------
    dict with keys: status, room_type, check_in_date, check_out_date, price_per_night, message
    """
    PRICES = {
        "Single": 89,
        "Double": 139,
        "Suite": 299,
        "Penthouse": 599,
    }

    # Normalize room type capitalisation
    room_type_norm = room_type.strip().title()

    if room_type_norm not in PRICES:
        return {
            "status": "Error",
            "message": f"Unknown room type '{room_type}'. Valid options: Single, Double, Suite, Penthouse.",
        }

    # Calculate nights and validate dates
    try:
        ci = datetime.strptime(check_in_date, "%Y-%m-%d")
        co = datetime.strptime(check_out_date, "%Y-%m-%d")

        # Past date check
        if ci.date() < datetime.today().date():
            return {
                "status": "Error",
                "message": (
                    f"check_in_date {check_in_date} is in the past. "
                    "Please provide a future date."
                ),
            }

        # Checkout must be after checkin
        nights = (co - ci).days
        if nights <= 0:
            return {
                "status": "Error",
                "message": "check_out_date must be after check_in_date.",
            }

    except ValueError:
        return {"status": "Error", "message": "Invalid date format. Use YYYY-MM-DD."}

    # Check booked slots
    if (room_type_norm, check_in_date) in _BOOKED_SLOTS:
        return {
            "status": "Fully Booked",
            "room_type": room_type_norm,
            "check_in_date": check_in_date,
            "check_out_date": check_out_date,
            "message": (
                f"Sorry, all {room_type_norm} rooms are fully booked for {check_in_date}. "
                "Please try a different date or room type."
            ),
        }

    price = PRICES[room_type_norm]
    total = price * nights

    return {
        "status": "Available",
        "room_type": room_type_norm,
        "check_in_date": check_in_date,
        "check_out_date": check_out_date,
        "nights": nights,
        "price_per_night": price,
        "total_price": total,
        "currency": "USD",
        "message": (
            f"{room_type_norm} room is available from {check_in_date} to {check_out_date} "
            f"({nights} night{'s' if nights > 1 else ''}) "
            f"at ${price}/night. Total: ${total}."
        ),
    }


# ──────────────────────────────────────────────
# Groq / OpenAI-compatible tool schema
# ──────────────────────────────────────────────
TOOL_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "check_room_availability",
            "description": (
                "Check whether a specific hotel room type is available for the requested dates. "
                "Call this as soon as you have room_type, check_in_date, and check_out_date."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "room_type": {
                        "type": "string",
                        "description": "Room category. Must be one of: Single, Double, Suite, Penthouse.",
                        "enum": ["Single", "Double", "Suite", "Penthouse"],
                    },
                    "check_in_date": {
                        "type": "string",
                        "description": "Check-in date in ISO format YYYY-MM-DD.",
                    },
                    "check_out_date": {
                        "type": "string",
                        "description": "Check-out date in ISO format YYYY-MM-DD. Must be after check_in_date.",
                    },
                },
                "required": ["room_type", "check_in_date", "check_out_date"],
            },
        },
    }
]