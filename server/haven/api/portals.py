"""The authenticated interface sends only IDs, an action and explicit consent."""
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from haven.api.deps import ERROR_RESPONSES, require_shell
from haven.errors import BadRequest, Forbidden
from haven.portal import check_kaiser_sign_in

router = APIRouter(prefix="/api/portals", tags=["portals"], responses=ERROR_RESPONSES)


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["start", "confirm", "cancel", "sync", "disconnect"]
    nonce: str | None = None
    background: bool = False
    check_availability: bool = False


class NativeAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["launch", "complete", "cancel", "closed"]
    nonce: str = Field(min_length=1, max_length=128)
    callback: str | None = Field(default=None, max_length=16384)


@router.post("/native")
async def native(body: NativeAction, request: Request):
    """Authorization URLs and callback codes never pass through the page."""
    require_shell(request)
    c = request.app.state.connections
    if c is None:
        raise Forbidden("Portal connections require the Haven Mac app and an encrypted vault.")
    return c.native_action(body.action, body.nonce, body.callback)


@router.get("/{member_id}")
async def status(member_id: str, request: Request):
    connections = request.app.state.connections
    return connections.status(member_id) if connections else {"portals": [], "invalid": False}


@router.post("/{member_id}/{provider_id}")
async def change(member_id: str, provider_id: str, body: Action, request: Request):
    c = request.app.state.connections
    if c is None:
        raise Forbidden("Portal connections require the Haven Mac app and an encrypted vault.")
    c.member(member_id)
    p = c.portals.get(provider_id)
    if body.action == "disconnect":
        c.save(member_id, provider_id, None)
    elif not p:
        raise BadRequest("This provider is unavailable.")
    elif body.action == "start":
        if body.check_availability and body.background and p.epic_registration:
            await check_kaiser_sign_in(p, body.background)
        await c.begin(member_id, p, body.background)
    elif body.action == "cancel":
        c.cancel(member_id, provider_id, body.nonce)
    elif body.action == "confirm":
        await c.confirm(member_id, p, body.nonce)
    else:
        await c.sync(member_id, p)
    return c.status(member_id)
