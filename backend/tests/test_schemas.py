"""The schemas that keep the agents' JSON concrete and bounded."""

import pytest

from agents.schemas import CreativeVision, EntitySpec, Palette, Tunable, schema_hint


def _palette(**overrides):
    values = dict(
        background="000",
        background_alt="111",
        primary="#FFF",
        secondary="222222",
        accent="333333",
        danger="444444",
        text="555555",
    )
    values.update(overrides)
    return Palette(**values)


def test_hex_colours_are_normalised():
    palette = _palette()
    assert palette.background == "#000000"
    assert palette.primary == "#ffffff"


def test_a_non_hex_colour_is_rejected():
    with pytest.raises(Exception):
        _palette(primary="red")


def _entity(**overrides):
    values = dict(
        name="Coin",
        role="pickup",
        shape="circle",
        size_px=12,
        color="#ffcc00",
        appearance="gold circle with a glow",
        behavior="static",
        spawn_rule="every 1s",
    )
    values.update(overrides)
    return EntitySpec(**values)


@pytest.mark.parametrize(
    "role, expected",
    [("Collectible", "pickup"), ("Boss", "enemy"), ("Bullet", "projectile"), ("Goal", "target")],
)
def test_entity_roles_are_normalised(role, expected):
    assert _entity(role=role).role == expected


def test_an_unknown_entity_role_is_rejected():
    with pytest.raises(Exception):
        _entity(role="nonsense")


def test_tunable_names_become_upper_snake_case():
    assert Tunable(name="player speed", value=200, purpose="walk").name == "PLAYER_SPEED"


def test_schema_hint_carries_the_limits_as_comments():
    hint = schema_hint(CreativeVision)
    assert "max " in hint and "chars" in hint
    assert "palette" in hint
