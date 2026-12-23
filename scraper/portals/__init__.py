"""Portal adapters - one clean module per real estate website."""
from . import aqarmap, coldwellbanker, nawy, propertyfinder

ALL_PORTALS = {
    "propertyfinder": propertyfinder,
    "nawy": nawy,
    "coldwellbanker": coldwellbanker,
    "aqarmap": aqarmap,
}
