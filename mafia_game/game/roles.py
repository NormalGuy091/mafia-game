"""Role definitions: the single place to tweak roles.

To add or change a role, edit the registry below:

- ``team``: ``"mafia"``, ``"town"`` or ``"neutral"`` (drives victory checks
  and who may use the night team chat).
- ``night_action``: ``"kill"`` (Mafia), ``"protect"`` (Doctor), ``"reveal"``
  (Seer) or ``None``. A brand-new mechanic needs a small handler in
  ``engine.py``; reusing these action types needs no engine changes.
- ``knows``: ``"mafia_team"`` if members of the team learn each other.
- ``texts``: display text per language (``en`` required, ``id`` optional,
  English is the fallback). Clients render whatever the server sends, so a
  new role appears on Android/CLI with no client update.

Counts come from :func:`role_counts_for`: Mafia ≈ 1 per 4 players (or the
host's override), then Seer from 6 players, Doctor from 8, and Civilians
fill the rest — unless a room config supplies a complete ``role_counts``
override, which the engine validates.
"""

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional, Sequence


class Role(str, Enum):
    MAFIA = "mafia"
    CIVILIAN = "civilian"
    DOCTOR = "doctor"
    SEER = "seer"

    @property
    def label(self) -> str:
        return ROLES[self.value].texts["en"]["name"]


@dataclass(frozen=True)
class RoleDef:
    code: str
    team: str                       # "mafia" | "town" | "neutral"
    night_action: Optional[str]     # "kill" | "protect" | "reveal" | None
    knows: str = "none"             # "mafia_team" | "none"
    day_vote: bool = True
    texts: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def text(self, lang: str) -> Dict[str, str]:
        chosen = self.texts.get(lang) or self.texts.get("en") or {}
        fallback = self.texts.get("en") or {}
        return {key: chosen.get(key) or fallback.get(key, "")
                for key in ("name", "description", "night_instruction", "action_label")}


# === EDIT ME: the roles in the game ==========================================
ROLES: Dict[str, RoleDef] = {
    "mafia": RoleDef(
        code="mafia", team="mafia", night_action="kill", knows="mafia_team",
        texts={
            "en": {
                "name": "Mafia",
                "description": "You are Mafia. At night, eliminate a civilian with your team.",
                "night_instruction": "Choose a civilian to eliminate tonight",
                "action_label": "Submit night vote",
            },
            "id": {
                "name": "Mafia",
                "description": "Kamu adalah Mafia. Di malam hari, eliminasi warga bersama timmu.",
                "night_instruction": "Pilih warga yang mau dieliminasi malam ini",
                "action_label": "Kirim vote malam",
            },
        },
    ),
    "doctor": RoleDef(
        code="doctor", team="town", night_action="protect",
        texts={
            "en": {
                "name": "Doctor",
                "description": "You are the Doctor. At night, protect one player from elimination.",
                "night_instruction": "Choose who to protect tonight",
                "action_label": "Submit protection",
            },
            "id": {
                "name": "Dokter",
                "description": "Kamu adalah Dokter. Di malam hari, lindungi satu pemain dari eliminasi.",
                "night_instruction": "Pilih siapa yang mau dilindungi malam ini",
                "action_label": "Kirim perlindungan",
            },
        },
    ),
    "seer": RoleDef(
        code="seer", team="town", night_action="reveal",
        texts={
            "en": {
                "name": "Seer",
                "description": "You are the Seer. At night, investigate one player to learn their team.",
                "night_instruction": "Choose who to investigate tonight",
                "action_label": "Submit investigation",
            },
            "id": {
                "name": "Peramal",
                "description": "Kamu adalah Peramal. Di malam hari, selidiki satu pemain untuk mengetahui timnya.",
                "night_instruction": "Pilih siapa yang mau diselidiki malam ini",
                "action_label": "Kirim penyelidikan",
            },
        },
    ),
    "civilian": RoleDef(
        code="civilian", team="town", night_action=None,
        texts={
            "en": {
                "name": "Civilian",
                "description": "You are a plain civilian. Find the Mafia through discussion and voting.",
                "night_instruction": "",
                "action_label": "",
            },
            "id": {
                "name": "Warga",
                "description": "Kamu adalah warga biasa. Tebak dan temukan mafia melalui diskusi.",
                "night_instruction": "",
                "action_label": "",
            },
        },
    ),
}
# === END EDIT ME ==============================================================


def code_of(role) -> Optional[str]:
    if role is None:
        return None
    return role.value if isinstance(role, Role) else str(role)


def get_role_def(role) -> Optional[RoleDef]:
    code = code_of(role)
    return ROLES.get(code) if code else None


def team_of(role) -> Optional[str]:
    definition = get_role_def(role)
    return definition.team if definition else None


def night_action_of(role) -> Optional[str]:
    definition = get_role_def(role)
    return definition.night_action if definition else None


def normalize_lang(value) -> str:
    """Client language codes: 'id' (incl. 'in'/'id-ID') or English fallback."""
    if isinstance(value, str) and value.lower().replace("_", "-").split("-")[0] in ("id", "in"):
        return "id"
    return "en"


def localized_definitions(lang: str) -> Dict[str, dict]:
    """Role display texts in one language, as sent to clients in state views."""
    result = {}
    for code, definition in ROLES.items():
        text = definition.text(lang)
        result[code] = {
            "name": text["name"],
            "team": definition.team,
            "night_action": definition.night_action,
            "description": text["description"],
            "night_instruction": text["night_instruction"],
            "action_label": text["action_label"],
        }
    return result


def mafia_count_for(player_count: int, override: Optional[int] = None) -> int:
    """Number of Mafia for a game of ``player_count`` players.

    Default formula: one Mafia per four players (rounded), at least one,
    but always strictly fewer Mafia than Civilians so the game is winnable.
    """
    if player_count < 2:
        raise ValueError("need at least 2 players to assign roles")
    if override is not None:
        if override < 1 or override >= player_count - override:
            raise ValueError(
                "mafia_count must be at least 1 and smaller than the civilian count")
        return override
    count = max(1, round(player_count / 4))
    while count >= player_count - count:
        count -= 1
    return count


def role_counts_for(player_count: int, mafia_override: Optional[int] = None,
                    role_counts_override: Optional[dict] = None) -> Dict[str, int]:
    """Complete {role_code: count} for a game, including zero counts."""
    counts = {code: 0 for code in ROLES}
    if role_counts_override is not None:
        if not isinstance(role_counts_override, dict) or not role_counts_override:
            raise ValueError("role_counts must be a non-empty object")
        for code, value in role_counts_override.items():
            if code not in ROLES:
                raise ValueError(f"unknown role in role_counts: {code}")
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"role_counts[{code}] must be a non-negative integer")
            counts[str(code)] = value
        if sum(counts.values()) != player_count:
            raise ValueError(
                f"role_counts must add up to the player count ({player_count})")
    else:
        counts["mafia"] = mafia_count_for(player_count, mafia_override)
        counts["seer"] = 1 if player_count >= 6 else 0
        counts["doctor"] = 1 if player_count >= 8 else 0
        counts["civilian"] = player_count - counts["mafia"] - counts["seer"] - counts["doctor"]
    mafia = counts.get("mafia", 0)
    if mafia < 1 or mafia >= player_count - mafia:
        raise ValueError("the Mafia team must have at least 1 member and be outnumbered")
    if counts.get("civilian", 0) < 1 and player_count > mafia:
        # A town without plain civilians is fine as long as someone is town;
        # the check above (mafia outnumbered) is the real invariant.
        pass
    return counts


def assign_roles(player_ids: Sequence[str], mafia_count: Optional[int] = None,
                 rng: Optional[random.Random] = None,
                 counts: Optional[Dict[str, int]] = None) -> Dict[str, Role]:
    """Shuffle a copy of the ids and deal roles according to ``counts``."""
    rng = rng or random
    if counts is None:
        counts = role_counts_for(len(player_ids), mafia_override=mafia_count)
    shuffled = list(player_ids)
    rng.shuffle(shuffled)
    result: Dict[str, Role] = {}
    index = 0
    for code in ROLES:
        for _ in range(counts.get(code, 0)):
            result[shuffled[index]] = Role(code)
            index += 1
    return result
