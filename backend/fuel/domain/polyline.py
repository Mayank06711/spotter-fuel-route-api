"""
Google's Encoded Polyline Algorithm.

Routing APIs return route geometry this way by default because it is far
smaller than raw coordinate arrays, and it is what Google, OSRM, Valhalla
and Mapbox all speak. OSRM uses precision 5 on /route by default and
precision 6 when asked for geometries=polyline6.

Implemented here rather than pulled from a package: it is thirty lines,
it has no dependencies, and the decode step sits on the hot path.
"""

from __future__ import annotations


def decode(encoded: str, precision: int = 5) -> list[tuple[float, float]]:
    """Decode to [(latitude, longitude), ...]."""
    if not encoded:
        return []

    factor = float(10**precision)
    coordinates: list[tuple[float, float]] = []
    index = 0
    lat = 0
    lon = 0
    length = len(encoded)

    while index < length:
        for axis in range(2):
            shift = 0
            result = 0
            while True:
                if index >= length:
                    return coordinates
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            # Negative values are stored one's-complemented and shifted.
            delta = ~(result >> 1) if result & 1 else (result >> 1)
            if axis == 0:
                lat += delta
            else:
                lon += delta
        coordinates.append((lat / factor, lon / factor))

    return coordinates


def encode(coordinates: list[tuple[float, float]], precision: int = 5) -> str:
    """Encode [(latitude, longitude), ...] back into a polyline string."""
    factor = 10**precision
    output: list[str] = []
    previous_lat = 0
    previous_lon = 0

    for latitude, longitude in coordinates:
        lat = int(round(latitude * factor))
        lon = int(round(longitude * factor))
        for delta in (lat - previous_lat, lon - previous_lon):
            value = ~(delta << 1) if delta < 0 else (delta << 1)
            while value >= 0x20:
                output.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            output.append(chr(value + 63))
        previous_lat = lat
        previous_lon = lon

    return "".join(output)
