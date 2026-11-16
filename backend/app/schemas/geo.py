"""Shared geographic types: a validated bounding box in degrees."""

from typing import Annotated

from pydantic import AfterValidator

type BboxTuple = tuple[float, float, float, float]


def validate_bbox(bbox: BboxTuple) -> BboxTuple:
    """Reject boxes outside valid longitude and latitude ranges (degrees)."""
    west, south, east, north = bbox
    if not (-180 <= west <= 180 and -180 <= east <= 180):
        raise ValueError("longitudes must be between -180 and 180 degrees")
    if not (-90 <= south <= 90 and -90 <= north <= 90):
        raise ValueError("latitudes must be between -90 and 90 degrees")
    if south >= north:
        raise ValueError("south must be less than north")
    return bbox


# West, south, east, north in degrees. West may exceed east across the antimeridian.
RegionBbox = Annotated[BboxTuple, AfterValidator(validate_bbox)]
