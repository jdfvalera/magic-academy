"""Fixed world facts: the 8 departments and how they relate. See DESIGN.md §2."""

DEPARTMENTS = [
    "Abjuration",
    "Conjuration",
    "Divination",
    "Enchantment",
    "Evocation",
    "Illusion",
    "Necromancy",
    "Transmutation",
]
N_DEPTS = len(DEPARTMENTS)
IDX = {name: i for i, name in enumerate(DEPARTMENTS)}

# Cousin magics: correlated affinities at birth, synergy for hybrid spells (later versions).
COUSINS = [
    ("Enchantment", "Illusion"),
    ("Conjuration", "Transmutation"),
    ("Necromancy", "Transmutation"),
    ("Abjuration", "Divination"),
]

# Duel advantage matrix (v4 tournament). Each magic beats 2, loses to 2.
BEATS = {
    "Abjuration": ["Evocation", "Necromancy"],
    "Conjuration": ["Divination", "Illusion"],
    "Divination": ["Illusion", "Abjuration"],
    "Enchantment": ["Abjuration", "Transmutation"],
    "Evocation": ["Conjuration", "Enchantment"],
    "Illusion": ["Evocation", "Transmutation"],
    "Necromancy": ["Enchantment", "Conjuration"],
    "Transmutation": ["Divination", "Necromancy"],
}

# Plotting colors, one per department, fixed order (validated categorical palette:
# CVD-safe for adjacent bands in a stack). Color follows the department, never its rank.
COLORS = {
    "Abjuration": "#2a78d6",
    "Conjuration": "#eb6834",
    "Divination": "#1baf7a",
    "Enchantment": "#eda100",
    "Evocation": "#e87ba4",
    "Illusion": "#008300",
    "Necromancy": "#6250d6",
    "Transmutation": "#e34948",
}
