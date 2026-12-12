# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""The Privacy Center, held to describing this installation rather than an idea of it.

Every one of these tests exists because the page used to answer from a constant. It said
"this build has no cloud account, sync or upload code paths at all" and "the service only
listens on 127.0.0.1" while sync, device pairing and an opt-in HTTPS listener were all in
the build, and it reported `account_linked: false` and `connected_apps: 0` without looking.
A privacy screen is believed, so the interesting assertions here are the negative ones:
what the text is not allowed to say once the state has changed under it.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from myai_core.api.app import create_app
from myai_core.api.routes.privacy import external_ai_providers
from myai_core.config import CoreSettings
from myai_core.db import models
from myai_core.network import start_listener
from myai_core.paths import AppPaths
from myai_core.security.host_certificate import load_or_create

TOKEN = "owner-token"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture
def privacy_client(app_paths: AppPaths) -> Iterator[TestClient]:
    """A client whose app object we keep, so a test can change the state underneath it."""
    app = create_app(CoreSettings(), app_paths, token=TOKEN)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers.update({"Authorization": f"Bearer {TOKEN}"})
        yield c


def _summary(client: TestClient) -> dict:
    response = client.get("/api/privacy")
    assert response.status_code == 200, response.text
    return response.json()


def _text(summary: dict) -> str:
    return " ".join(summary["notes"]).lower()


def test_the_baseline_claims_are_about_this_machine(privacy_client: TestClient) -> None:
    summary = _summary(privacy_client)
    assert summary["private_data_location"] == "This computer only"
    assert summary["network_access"] is False
    assert summary["synced_devices"] == 0
    assert summary["connected_devices"] == 0
    assert summary["connected_apps"] == 0
    assert summary["account_linked"] is False
    assert "network access is off" in _text(summary)


def test_the_text_never_claims_loopback_only_while_the_listener_is_up(
    privacy_client: TestClient, app_paths: AppPaths
) -> None:
    """Bug: the page said "the service only listens on 127.0.0.1" as a fixed sentence.

    The owner can switch an HTTPS listener on for paired devices, at which point that
    sentence is false and still on screen. This drives a real listener on a real port and
    then reads the page, which is the only arrangement that would have caught it.
    """
    app = privacy_client.app
    certificate = load_or_create(app_paths.data_dir, addresses=["127.0.0.1"])
    port = _free_port()
    listener = start_listener(
        app, host="127.0.0.1", port=port, certificate=certificate, wait_seconds=10
    )
    assert listener.running, "the HTTPS listener did not start"
    app.state.core.network = listener
    try:
        summary = _summary(privacy_client)
        assert summary["network_access"] is True
        text = _text(summary)
        assert "network access is on" in text
        assert str(port) in text
        assert "127.0.0.1" not in text, "still claiming loopback only with a listener running"
        assert "this machine only" not in text
        assert "this computer only" not in text
    finally:
        listener.stop()
        app.state.core.network = None

    after = _summary(privacy_client)
    assert after["network_access"] is False
    assert "network access is off" in _text(after)


def test_the_text_never_says_sync_does_not_exist(privacy_client: TestClient) -> None:
    """It does exist. Saying otherwise was the other half of the same bug."""
    text = _text(_summary(privacy_client))
    assert "sync exists" in text
    for lie in ("no cloud account, sync or upload", "do not exist in this build"):
        assert lie not in text


def test_a_synced_peer_changes_where_the_page_says_your_data_is(
    privacy_client: TestClient,
) -> None:
    state = privacy_client.app.state.core
    with state.session_factory() as session:
        session.add(models.SyncPeer(peer_install_id="other-laptop", name="Laptop"))
        session.commit()

    summary = _summary(privacy_client)
    assert summary["synced_devices"] == 1
    assert summary["private_data_location"] == "This computer and 1 device of yours"
    assert "sync is in use with 1 other installation" in _text(summary)


def test_paired_programs_are_counted_and_apps_are_told_apart(privacy_client: TestClient) -> None:
    """``connected_apps`` was the literal 0. A third-party integration is not a device."""
    state = privacy_client.app.state.core
    with state.session_factory() as session:
        from myai_core.security.devices import DeviceService

        service = DeviceService(session)
        service.register(name="My phone", kind="mobile")
        service.register(name="Some tool", kind="integration")
        session.commit()

    summary = _summary(privacy_client)
    assert summary["connected_devices"] == 1
    assert summary["connected_apps"] == 1
    assert "2 programs currently hold a credential" in _text(summary)


def test_a_revoked_credential_stops_being_counted(privacy_client: TestClient) -> None:
    state = privacy_client.app.state.core
    with state.session_factory() as session:
        from myai_core.security.devices import DeviceService

        service = DeviceService(session)
        device, _token = service.register(name="Old phone", kind="mobile")
        service.revoke(device.id, reason="sold it")
        session.commit()

    summary = _summary(privacy_client)
    assert summary["connected_devices"] == 0
    assert "no program other than this app" in _text(summary)


def test_being_linked_to_an_account_is_read_not_assumed(privacy_client: TestClient) -> None:
    """``account_linked`` was ``False`` by default, with a table right there holding the answer."""
    state = privacy_client.app.state.core
    with state.session_factory() as session:
        session.add(models.AccountInfo(id=1, account_id="1234567890123456", account_name="Mine"))
        session.commit()

    summary = _summary(privacy_client)
    assert summary["account_linked"] is True
    assert "is linked to an account" in _text(summary)
    assert "is not linked to an account" not in _text(summary)


def test_contributing_is_reported_as_the_preference_says(privacy_client: TestClient) -> None:
    assert "community contribution is off" in _text(_summary(privacy_client))
    privacy_client.patch("/api/preferences", json={"contributor_mode": True})
    summary = _summary(privacy_client)
    assert summary["community_sharing"] is True
    assert "willing to be asked about contributing" in _text(summary)
    assert "nothing has been sent" in _text(summary)


def test_the_zero_upload_claim_is_still_justified() -> None:
    """The guard for ``cloud_ai_data_uploads``.

    The page reports 0 because no external provider is implemented, so no code could have
    sent anything. The day one of them ships, that reasoning expires and the number has to
    be counted instead. This test is what says so, loudly, before the page starts lying.
    """
    shipped = external_ai_providers()
    assert shipped == [], (
        f"{shipped} can now send data to a provider, so the Privacy Center can no longer "
        "report 0 uploads by reasoning about it. Count them."
    )


def test_erase_preview_still_deletes_nothing(privacy_client: TestClient, tmp_path: Path) -> None:
    """Unrelated to the above, and the one thing on this page that must never act."""
    privacy_client.put("/api/storage/root", json={"root_path": str(tmp_path / "MyAI")})
    before = privacy_client.get("/api/privacy/erase-preview")
    assert before.status_code == 200, before.text
    assert privacy_client.get("/api/privacy/erase-preview").json() == before.json()
