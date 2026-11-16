"""Bounding boxes in degrees: (west, south, east, north).

West may exceed east when the box crosses the antimeridian.
"""

type Bbox = tuple[float, float, float, float]


def contains(bbox: Bbox, lat_deg: float, lon_deg: float) -> bool:
    """Return whether the point (degrees) is inside `bbox`, including its edges."""
    west, south, east, north = bbox
    if not south <= lat_deg <= north:
        return False
    if west <= east:
        return west <= lon_deg <= east
    # The box crosses the antimeridian: it covers west..180 and -180..east.
    return lon_deg >= west or lon_deg <= east
