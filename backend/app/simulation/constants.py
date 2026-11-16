"""Simulation constants, the single place they are defined. See docs/contracts.md, section 1."""

from datetime import UTC, datetime

# Earth turns 360 degrees in 24 hours.
EARTH_ROTATION_DEG_PER_MIN = 0.25

# Default angular radius of a sensor footprint on the ground, in degrees.
FOOTPRINT_RADIUS_DEG = 8.0

# Resource cost of one capture, in percent.
CAPTURE_BATTERY_COST_PCT = 3.0
CAPTURE_STORAGE_COST_PCT = 5.0

# Battery gained per simulated minute, in percent.
RECHARGE_PCT_PER_MIN = 0.04

# No capture at or below this battery level, in percent.
MIN_BATTERY_PCT = 10.0

# Upper bound of battery and storage, in percent.
MAX_PCT = 100.0

# Minutes before the same satellite may capture the same hotspot again.
CAPTURE_COOLDOWN_MIN = 30.0

# Most assignments in one mission plan.
MAX_PLAN_ASSIGNMENTS = 12

# Pass finder time step and search window (24 simulated hours), in minutes.
PASS_SEARCH_STEP_MIN = 0.5
PASS_SEARCH_WINDOW_MIN = 1440.0

# Sim time 0. Sim minutes count from this instant on both the real and the simulated timeline.
SIM_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
