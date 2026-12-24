"""Guild membership and player role verification guard for DMs, slash commands, and private threads."""

from __future__ import annotations

from typing import Any, Literal

import discord
from loguru import logger
from pydantic import BaseModel, ConfigDict

AuthReason = Literal["ok", "not_in_guild", "missing_role", "guild_unavailable", "api_error"]


class AuthorizationResult(BaseModel):
    """Structured outcome of checking guild membership and configured player role possession."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    authorized: bool
    reason: AuthReason


def _member_has_role(member: Any, player_role_id: int) -> bool:
    """Return True if the member object has a role matching player_role_id."""
    roles = getattr(member, "roles", None) or []
    return any(getattr(role, "id", None) == player_role_id for role in roles)


async def check_player_authorization(
    guild: Any | None,
    user_id: int,
    player_role_id: int,
) -> AuthorizationResult:
    """Verify user_id belongs to guild and holds player_role_id via cache hit with fetch_member fallback."""
    if guild is None:
        logger.warning(f"Guardia de autorización falló para user_id={user_id}: guild_unavailable")
        return AuthorizationResult(authorized=False, reason="guild_unavailable")

    member = guild.get_member(user_id)
    if member is not None and _member_has_role(member, player_role_id):
        return AuthorizationResult(authorized=True, reason="ok")

    # Cache miss or cached member lacks role (could be stale cache right after role assignment): fallback to API
    try:
        fetched_member = await guild.fetch_member(user_id)
    except discord.NotFound:
        logger.info(f"Acceso rechazado para user_id={user_id}: not_in_guild")
        return AuthorizationResult(authorized=False, reason="not_in_guild")
    except discord.HTTPException as exc:
        logger.warning(f"Error de API de Discord verificando user_id={user_id}: {exc}")
        if member is not None:
            # If API failed but we had a cached member without role
            return AuthorizationResult(authorized=False, reason="missing_role")
        return AuthorizationResult(authorized=False, reason="api_error")
    except Exception as exc:
        logger.warning(f"Error inesperado verificando autorización para user_id={user_id}: {exc}")
        return AuthorizationResult(authorized=False, reason="api_error")

    if fetched_member is None:
        logger.info(f"Acceso rechazado para user_id={user_id}: not_in_guild")
        return AuthorizationResult(authorized=False, reason="not_in_guild")

    if _member_has_role(fetched_member, player_role_id):
        return AuthorizationResult(authorized=True, reason="ok")

    logger.info(f"Acceso rechazado para user_id={user_id}: missing_role")
    return AuthorizationResult(authorized=False, reason="missing_role")
