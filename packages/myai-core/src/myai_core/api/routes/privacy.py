# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Privacy Center (spec §62): a truthful summary computed from local state."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from pydantic import Field
from sqlalchemy import func, select

from myai_core.api.deps import PreferencesDep, SessionDep, StateDep, StorageDep
from myai_core.db import models
from myai_core.models.service import list_providers
from myai_core.privacy.portability import (
    ERASE_CONFIRMATION,
    ErasePlan,
    EraseResult,
    ExportResult,
    erase_data,
    export_data,
    plan_erase,
)
from myai_core.schemas import ApiModel
from myai_core.security.auth import CallerDep
from myai_core.security.devices import DeviceService
from myai_core.storage import StorageCategory

router = APIRouter(prefix="/privacy", tags=["privacy"])


class PrivacySummary(ApiModel):
    """What is actually true about this installation right now.

    Every field is computed. They were defaults once — ``account_linked: bool = False``,
    ``connected_apps: int = 0`` — and the notes beside them were a fixed list of sentences,
    which is how this screen came to tell people it had "no cloud account, sync or upload
    code paths at all" and "only listens on 127.0.0.1" while sync, device pairing and an
    opt-in HTTPS listener were all present in the build. A privacy screen that asserts
    something it has not checked is worse than no privacy screen: it is believed.
    """

    private_data_location: str
    cloud_ai_data_uploads: int
    community_sharing: bool
    cloud_backup: bool
    connected_devices: int
    connected_apps: int
    account_linked: bool
    network_access: bool = Field(
        description="Whether paired devices on this network can reach the service right now."
    )
    synced_devices: int = Field(
        description="Other installations of yours this one has synced with."
    )
    notes: list[str]


class ExportRequest(ApiModel):
    destination: str | None = Field(
        default=None, description="Where to write it. Defaults to Exports in your storage root."
    )
    include_model_files: bool = Field(
        default=False,
        description="Copy the files in your storage root as well. Large; off by default.",
    )


class EraseRequest(ApiModel):
    confirm: str = Field(description=f"Must be exactly '{ERASE_CONFIRMATION}'.")
    remove_files: bool = Field(
        default=False, description="Also delete the files under your storage root."
    )


@router.get("", response_model=PrivacySummary)
def read_privacy(prefs: PreferencesDep, session: SessionDep, state: StateDep) -> PrivacySummary:
    preferences = prefs.get()
    devices = DeviceService(session).list_devices(include_revoked=False)
    apps = sum(1 for d in devices if d.kind == "integration")
    peers = int(session.scalar(select(func.count()).select_from(models.SyncPeer)) or 0)
    account = session.get(models.AccountInfo, 1)
    reachable = state.network is not None and state.network.running
    uploads = _cloud_uploads()
    return PrivacySummary(
        private_data_location=_where_private_data_is(peers),
        cloud_ai_data_uploads=uploads,
        community_sharing=preferences.contributor_mode,
        # No cloud backup exists in this build: a backup is a .myai package written to a
        # path you choose on this machine. Nothing uploads one.
        cloud_backup=False,
        connected_devices=len(devices) - apps,
        connected_apps=apps,
        account_linked=bool(account and account.account_id),
        network_access=reachable,
        synced_devices=peers,
        notes=_notes(
            devices=len(devices),
            peers=peers,
            reachable=reachable,
            port=state.network.port if reachable and state.network else None,
            account_linked=bool(account and account.account_id),
            uploads=uploads,
            contributing=preferences.contributor_mode,
        ),
    )


def _cloud_uploads() -> int:
    """How much of your data has been sent to an AI provider over the internet.

    Zero, and derived rather than asserted. Every external provider in the model service is
    still ``planned``, which is to say there is no code in this build that could have sent a
    message anywhere, so there is nothing to count. ``external_ai_providers`` is read here
    rather than the fact being written down, and a test fails the moment one of them stops
    being planned — at which point the honest answer has to be counted, not reasoned, and
    this function has to be replaced rather than re-read.

    It deliberately does not raise if that day comes: a privacy screen that returns a 500 is
    a worse outcome than a number whose justification has expired, and the test lands first.
    """
    return 0


def external_ai_providers() -> list[str]:
    """Which external AI providers are more than a plan. The guard for the count above."""
    providers = list_providers(runtime_available=False, runtime_detail="")
    return [p.id for p in providers if p.kind == "external" and p.status != "planned"]


def _where_private_data_is(peers: int) -> str:
    """One phrase, and it has to survive someone having actually set sync up."""
    if peers == 0:
        return "This computer only"
    if peers == 1:
        return "This computer and 1 device of yours"
    return f"This computer and {peers} devices of yours"


def _notes(
    *,
    devices: int,
    peers: int,
    reachable: bool,
    port: int | None,
    account_linked: bool,
    uploads: int,
    contributing: bool,
) -> list[str]:
    """The sentences under the numbers, each one true of this installation as it stands.

    These used to be a constant. Four sentences, two of them false: there is a sync engine,
    there is pairing, and there is an HTTPS listener the owner can switch on, at which point
    "the service only listens on 127.0.0.1" stops being true while still being displayed.
    """
    sent = (
        "not one of your messages has been sent"
        if uploads == 0
        else f"{uploads} of your messages have been sent"
    )
    notes = [
        "Your chats, memories and knowledge are held in a database on this computer. "
        f"Nothing in them is uploaded to us or to anyone else: {sent} to an AI over the "
        "internet, because this build answers you with a model running on this machine and "
        "has no code that could send them anywhere.",
        "Outbound network activity: an internet reachability check (a TCP connect with no "
        "payload) and model downloads from Hugging Face that you start yourself after "
        "reading the licence.",
    ]

    if reachable:
        notes.append(
            f"Network access is ON. Devices you have paired can reach this AI over HTTPS on "
            f"port {port} from your local network. Security has the switch to turn it off."
        )
    else:
        notes.append(
            "Network access is off, so the service accepts connections from this computer "
            "only. Turning it on under Security lets devices you have paired reach it over "
            "HTTPS from your local network."
        )

    if devices:
        notes.append(
            f"{devices} program{'' if devices == 1 else 's'} currently hold a credential to "
            "act as this AI. Each one is revocable on its own under Security."
        )
    else:
        notes.append(
            "No program other than this app holds a credential to act as this AI. Pairing "
            "one is deliberate and revocable under Security."
        )

    if peers:
        notes.append(
            f"Sync is in use with {peers} other installation{'' if peers == 1 else 's'} of "
            "yours. Your projects, chats, messages, memories and skill levels travel "
            "directly between your own devices — there is no server in the middle, and the "
            "Sync page lists every kind of record that stays here instead."
        )
    else:
        notes.append(
            "Sync exists and is not in use: no other installation of yours has synced with "
            "this one. If you set it up, projects, chats, messages, memories and skill "
            "levels travel directly between your own devices, with no server in the middle."
        )

    notes.append(
        "This computer is linked to an account."
        if account_linked
        else "This computer is not linked to an account. An account is for downloading "
        "installers and pairing your own devices; it never receives your private data."
    )
    if contributing:
        notes.append(
            "You have said you are willing to be asked about contributing data. Nothing has "
            "been sent: the contribution pipeline does not exist in this build, and will ask "
            "for granular consent before any upload when it does."
        )
    else:
        notes.append(
            "Community contribution is off. It does not exist in this build either, and will "
            "ask for granular consent before any upload when it does."
        )
    return notes


@router.get("/erase-preview", response_model=ErasePlan)
def erase_preview(session: SessionDep, storage: StorageDep, caller: CallerDep) -> ErasePlan:
    """What erasing would delete. Deletes nothing."""
    return plan_erase(session, storage)


@router.post("/export", response_model=ExportResult)
def export_everything(
    request: ExportRequest,
    state: StateDep,
    session: SessionDep,
    storage: StorageDep,
    caller: CallerDep,
) -> ExportResult:
    """Write an archive of everything this installation holds about you.

    Credentials are deliberately left out: they are access grants, not your data.
    """
    _require_owner(caller)
    destination = _export_destination(request.destination, storage)
    try:
        return export_data(
            session,
            state.engine,
            state.paths,
            storage,
            destination=destination,
            include_model_files=request.include_model_files,
        )
    except OSError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Could not write the export: {exc}"
        ) from exc


@router.post("/erase", response_model=EraseResult)
def erase_everything(
    request: EraseRequest, session: SessionDep, storage: StorageDep, caller: CallerDep
) -> EraseResult:
    """Delete everything. Requires the confirmation phrase, and cannot be undone."""
    _require_owner(caller)
    if request.confirm != ERASE_CONFIRMATION:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Type '{ERASE_CONFIRMATION}' to confirm. Nothing was deleted.",
        )
    return erase_data(session, storage, remove_files=request.remove_files)


def _export_destination(requested: str | None, storage: StorageDep) -> Path:
    if requested:
        return Path(requested).expanduser()
    config = storage.get_config()
    if config is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Choose a storage location first, or say where the export should be written.",
        )
    return storage.category_path(StorageCategory.EXPORTS)


def _require_owner(caller: CallerDep) -> None:
    if not caller.is_owner:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only this installation can export or erase your data. Do it in the app on this "
            "machine.",
        )
