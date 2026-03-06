import os

from models.user import User
from routers.comments import _display_name_for_user, _is_admin_request


def test_display_name_prefers_user_display_name():
    user = User(id=1, email="alpha@example.com", hashed_password="x", display_name="Alpha")
    assert _display_name_for_user(user) == "Alpha"


def test_display_name_falls_back_to_email_prefix():
    user = User(id=2, email="bravo@example.com", hashed_password="x", display_name=None)
    assert _display_name_for_user(user) == "bravo"


def test_display_name_falls_back_to_user_id():
    user = User(id=3, email="", hashed_password="x", display_name=None)
    assert _display_name_for_user(user) == "User 3"


def test_is_admin_request_matches_expected_key(monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "secret-key")
    assert _is_admin_request("secret-key") is True
    assert _is_admin_request("wrong-key") is False
    assert _is_admin_request(None) is False
