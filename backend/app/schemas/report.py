"""The mission report: facts assembled in Python, and a narrative written from those facts only.

Every item carries a provenance label. See docs/contracts.md, section 5.
"""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.mission import SensorType

# Where a figure comes from: an external source, the simulation, or a language model.
Provenance = Literal["real", "simulated", "generated"]


class TargetFact(BaseModel):
    """One planned hotspot, with how sure the mission is that it is burning."""

    hotspot_id: int
    # Degrees.
    lat: float
    lon: float
    # `firms` (real) or `synthetic` (simulated), with the time the record was retrieved (UTC).
    source: Literal["firms", "synthetic"]
    retrieved_at: str
    # 0 to 1: how sure the detection itself was.
    detection_confidence: float = Field(ge=0, le=1)
    # Stored captures of this hotspot, and the sensors that made them.
    captures: int = Field(ge=0)
    sensors: list[SensorType]
    # 0 to 1: detection and capture confidences combined (`combine_confidence`).
    confidence: float = Field(ge=0, le=1)
    # The record's own provenance: real for FIRMS, simulated for synthetic data.
    provenance: Provenance
    # Simulated as soon as a simulated capture is part of it, otherwise as the record.
    confidence_provenance: Provenance


class SatelliteFact(BaseModel):
    """One satellite the plan used, and how many captures it made."""

    satellite_id: int
    callsign: str
    sensor_type: SensorType
    captures: int = Field(ge=0)
    skipped: int = Field(ge=0)
    provenance: Provenance = "simulated"


class CaptureFact(BaseModel):
    """One stored capture."""

    observation_id: int
    hotspot_id: int
    callsign: str
    sensor_type: SensorType
    # Sim minutes since the sim epoch.
    captured_at_min: float
    # 0 to 1.
    confidence: float = Field(ge=0, le=1)
    provenance: Provenance = "simulated"


class SkippedFact(BaseModel):
    """One planned capture that was not stored, and why."""

    satellite_id: int
    callsign: str
    hotspot_id: int
    # Sim minutes since the sim epoch.
    start_min: float
    reason: str
    provenance: Provenance = "simulated"


class ReportFacts(BaseModel):
    """Everything the report states as a figure, built from stored data without a model."""

    planned: int = Field(ge=0)
    captured: int = Field(ge=0)
    skipped_count: int = Field(ge=0)
    targets: list[TargetFact]
    satellites: list[SatelliteFact]
    captures: list[CaptureFact]
    skipped: list[SkippedFact]


class NarrativeReply(BaseModel):
    """What the model writes: a short summary and follow-ups, in words. It may not add figures."""

    summary: str = Field(min_length=1, max_length=600)
    follow_ups: list[str] = Field(max_length=4)


class ReportNarrative(BaseModel):
    """The words of the report, and who wrote them."""

    summary: str
    follow_ups: list[str]
    # `llm` when the model wrote it, `template` when the plain fallback did.
    source: Literal["llm", "template"]
    # Provider and model for `llm`; null for the template.
    model: str | None = None
    # Why the template was used; null when the model wrote the narrative.
    fallback_reason: str | None = None


class MissionReport(BaseModel):
    """The stored report. `summary`, `observations` and `skipped` keep the shape of the stub."""

    # The narrative's summary, repeated at the top level for readers that want one line.
    summary: str
    # Stored captures; the same figure as `facts.captured`.
    observations: int = Field(ge=0)
    # Skipped captures; the same figure as `facts.skipped_count`.
    skipped: int = Field(ge=0)
    facts: ReportFacts
    narrative: ReportNarrative
