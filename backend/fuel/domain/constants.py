"""Domain constants. Pure data, no Django."""

from __future__ import annotations

# The assignment restricts routing to the USA. The supplied CSV also carries
# Canadian provinces (ON, AB, BC, MB, SK, YT, QC, NS, NB), which are excluded
# on import rather than silently routed through.
US_STATE_CODES: frozenset[str] = frozenset(
    """
    AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS
    MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV
    WI WY DC
    """.split()
)

# Mean radius of the Earth, in miles. Used by the haversine distance helper.
EARTH_RADIUS_MILES: float = 3958.7613
