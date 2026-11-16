"""Unit tests for bounding-box containment, including boxes across the antimeridian."""

from app.geospatial.bbox import contains


def test_point_inside_box_is_contained() -> None:
    assert contains((-10.0, 30.0, 10.0, 50.0), 40.0, 0.0)


def test_point_on_the_edge_is_contained() -> None:
    assert contains((-10.0, 30.0, 10.0, 50.0), 30.0, 10.0)


def test_point_north_of_box_is_not_contained() -> None:
    assert not contains((-10.0, 30.0, 10.0, 50.0), 51.0, 0.0)


def test_point_east_of_box_is_not_contained() -> None:
    assert not contains((-10.0, 30.0, 10.0, 50.0), 40.0, 11.0)


def test_box_across_the_antimeridian_contains_both_sides() -> None:
    box = (170.0, -20.0, -170.0, 0.0)

    assert contains(box, -10.0, 175.0)
    assert contains(box, -10.0, -175.0)


def test_box_across_the_antimeridian_excludes_the_middle() -> None:
    assert not contains((170.0, -20.0, -170.0, 0.0), -10.0, 0.0)
