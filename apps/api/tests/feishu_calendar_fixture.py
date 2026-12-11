"""Loopback-only test double used by booking integration tests, never imported by the app."""

import json
from urllib.parse import parse_qs

import httpx


class TestCalendar:
    __test__ = False

    def __init__(self):
        self.events = {}
        self.calls = []
        self.invited = []
        self.fail_create_once = False
        self.force_expiry_once = False

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle))

    def handle(self, req):
        path, method = req.url.path, req.method
        body = (
            json.loads(req.content)
            if req.content and req.headers.get("content-type") == "application/json"
            else {}
        )
        self.calls.append((method, path, body))
        if path == "/oauth/v3/token":
            fields = parse_qs(req.content.decode())
            account = (fields.get("code") or fields["refresh_token"])[0].split("/")[-1]
            if fields["grant_type"] == ["authorization_code"]:
                assert (
                    fields["code_verifier"]
                    and fields["client_secret"]
                    and fields["redirect_uri"]
                )
            expiry = 1 if self.force_expiry_once else 7200
            self.force_expiry_once = False
            return httpx.Response(
                200,
                json={
                    "access_token": "a/" + account,
                    "refresh_token": "r/" + account,
                    "expires_in": expiry,
                },
            )
        user = req.headers["Authorization"].split("/")[-1]
        if path.endswith("/user_info"):
            data = {
                "open_id": "ou_" + user,
                "tenant_key": "tenant-test",
                "name": "Demo " + user,
            }
        elif path.endswith("/primary"):
            assert method == "POST"
            data = {"calendars": [{"calendar": {"calendar_id": "cal-" + user}}]}
        elif path.endswith("/attendees"):
            self.invited.extend(body["attendees"])
            data = {}
        elif path.endswith("/events"):
            key = req.url.params["idempotency_key"]
            assert set(body) == {
                "summary",
                "vchat",
                "start_time",
                "end_time",
                "visibility",
            }
            event = self.events.setdefault(
                key,
                {
                    **body,
                    "event_id": key,
                    "status": "confirmed",
                    "vchat": {"meeting_url": "https://example.test/join/" + key},
                },
            )
            if self.fail_create_once:
                self.fail_create_once = False
                raise httpx.ReadTimeout("Synthetic response loss after creation")
            data = {"event": event}
        else:
            event = self.events[path.rsplit("/", 1)[1]]
            if method == "PATCH":
                event.update(body)
            if method == "DELETE":
                event["status"] = "cancelled"
            data = {} if method == "DELETE" else {"event": event}
        return httpx.Response(200, json={"code": 0, "data": data})


def asgi_app():
    """Only the opt-in Playwright test launcher uses this factory."""
    import os

    if (
        os.environ.get("E2E_FEISHU_FIXTURE") != "1"
        or os.environ.get("APP_ENV") != "development"
    ):
        raise RuntimeError(
            "This fixture requires the isolated development test launcher"
        )
    from app.config import config
    from app.main import app
    from app.services import feishu_meeting

    fake = TestCalendar()
    config.FEISHU_MEETING_APP_ID = "e2e-synthetic"
    config.FEISHU_MEETING_APP_SECRET = "e2e-synthetic-secret"
    config.FEISHU_MEETING_REDIRECT_URI = (
        "https://example.test/feishu-meeting-callback.html"
    )
    config.FEISHU_MEETING_ORGANIZATIONS = "dev_lab"
    config.AES_KEY = "ab" * 32
    feishu_meeting.provider_client = fake.client
    return app
