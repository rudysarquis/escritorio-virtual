"""Escritório Virtual: every feature is unlocked.

Modified on 2026-12-18 in this fork of My Virtual Office
(https://github.com/eliautobot/my-virtual-office), as its licence (AGPL-3.0-or-later) allows:
the demo limits and the license key activation were removed. The functions keep their names and
answers, so the rest of the office, and merges from the original project, work unchanged.
"""
import json

_NO_KEY_NEEDED = "This version needs no license key: every feature is already unlocked."


def get_license_status():
    """The status the pages read: never a demo, no limits."""
    return {
        "licensed": True,
        "tier": "OPEN",
        "tierName": "Open source (AGPL-3.0)",
        "demo": False,
        "limits": None,
        "activatedAt": None,
    }


def activate_license(key):
    """Kept for the original API route; nothing is sent anywhere."""
    return {"ok": False, "tier": None, "tierName": None, "error": _NO_KEY_NEEDED}


def deactivate_license():
    """Kept for the original API route; there is no activation to remove."""
    return {"ok": True}


def check_feature(feature):
    """Every feature is available."""
    return True


def get_agent_limit():
    """Maximum number of agents (0 = unlimited)."""
    return 0


if __name__ == "__main__":
    print(json.dumps(get_license_status(), indent=2))
