"""This fork has no demo mode: no agent limit, no locked features, and no license server."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import license as office_license


def test_everything_is_unlocked():
    status = office_license.get_license_status()
    assert status["licensed"] is True and status["demo"] is False and status["limits"] is None
    assert office_license.get_agent_limit() == 0
    for feature in ("browserPanel", "smsPanel", "cronManager", "whisper", "anything"):
        assert office_license.check_feature(feature) is True


def test_setup_asks_for_no_key():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "setup.html")
    with open(path, encoding="utf-8") as handle:
        page = handle.read()
    for gone in ("s-license-key", "activate-license", "checkExistingLicense", "$35.99"):
        assert gone not in page
