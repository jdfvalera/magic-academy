"""Random fantasy names for people and spells (syllable-based, seeded)."""

import numpy as np

_FIRST_A = ["Ae", "Bri", "Cal", "Da", "El", "Fen", "Ga", "Hal", "Is", "Jor", "Ka", "Li", "Mi",
            "Nor", "Or", "Pe", "Quin", "Ro", "Sa", "Tor", "Ul", "Ve", "Wy", "Xa", "Yo", "Ze",
            "Ar", "Bel", "Cor", "Dru", "Ev", "Ith", "Lor", "Mor", "Nes", "Ser", "Tam", "Vy"]
_FIRST_B = ["ra", "lin", "dor", "wen", "ric", "sa", "nel", "mir", "tha", "ven", "lo", "ria",
            "ek", "is", "an", "ys", "ette", "ond", "a", "en"]
_LAST_A = ["Ash", "Black", "Bright", "Crow", "Dusk", "Ember", "Fair", "Frost", "Gold", "Grey",
           "Hollow", "Iron", "Marsh", "Moon", "Oak", "Raven", "Silver", "Stone", "Thorn", "Wind",
           "Alder", "Briar", "Cinder", "Dawn", "Elm", "Fern", "Glen", "Hawk", "Ivy", "Lark",
           "Mist", "North", "Pine", "Rook", "Salt", "Star", "Storm", "Tide", "Wolf", "Yew"]
_LAST_B = ["wood", "field", "brook", "vale", "mere", "ford", "well", "hart", "wick", "more",
           "crest", "bane", "holm", "ridge", "shaw", "ley", "gate", "hollow", "moor", "stead",
           "thorne", "water", "wyn", "cliff", "dale", "fell", "garde", "hurst", "mantle", "row"]

_SPELL_ADJ = ["Ashen", "Silver", "Hollow", "Crimson", "Twin", "Silent", "Endless", "Lesser",
              "Greater", "Verdant", "Shrouded", "Radiant", "Bitter", "Gilded", "Wandering",
              "Ninefold", "Quiet", "Iron", "Moonlit", "Shattered"]
_SPELL_NOUN = {
    "Abjuration": ["Ward", "Aegis", "Bulwark", "Seal", "Bastion"],
    "Conjuration": ["Gate", "Summons", "Call", "Portal", "Tether"],
    "Divination": ["Sight", "Omen", "Augury", "Eye", "Reckoning"],
    "Enchantment": ["Charm", "Whisper", "Command", "Allure", "Lull"],
    "Evocation": ["Bolt", "Flare", "Storm", "Lance", "Nova"],
    "Illusion": ["Veil", "Mirage", "Phantasm", "Glamour", "Mask"],
    "Necromancy": ["Grasp", "Pall", "Rite", "Requiem", "Wake"],
    "Transmutation": ["Shift", "Forge", "Mutation", "Shaping", "Bloom"],
}


def make_given(rng: np.random.Generator) -> str:
    return str(rng.choice(_FIRST_A) + rng.choice(_FIRST_B))


def make_surname(rng: np.random.Generator) -> str:
    return str(rng.choice(_LAST_A) + rng.choice(_LAST_B))


def make_name(rng: np.random.Generator) -> str:
    return f"{make_given(rng)} {make_surname(rng)}"


def make_spell(rng: np.random.Generator, dept: str, inventor: str, dept2: str | None = None) -> str:
    adj = rng.choice(_SPELL_ADJ)
    noun = rng.choice(_SPELL_NOUN[dept])
    surname = inventor.split()[-1]
    if dept2:
        noun2 = rng.choice(_SPELL_NOUN[dept2])
        return f"{surname}'s {adj} {noun}-{noun2}"
    return f"{surname}'s {adj} {noun}"
