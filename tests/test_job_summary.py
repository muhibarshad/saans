"""Which failed steps should fail an hourly run."""

from __future__ import annotations

from saans_pipelines.common import JobSummary


def test_single_sensor_failures_are_soft_when_other_sensors_worked() -> None:
    s = JobSummary(rows={"openaq": 2249, "cams": 582}, failed=["openaq:lahore:16034748"])
    assert s.hard_failures == []


def test_sensor_failures_are_hard_when_no_sensor_delivered() -> None:
    s = JobSummary(rows={"cams": 582}, failed=["openaq:lahore:16034748"])
    assert s.hard_failures == ["openaq:lahore:16034748"]


def test_cams_weather_and_discovery_failures_are_always_hard() -> None:
    failed = ["cams:lahore", "weather:multan", "openaq-sensors:lahore", "openaq:lahore:1"]
    s = JobSummary(rows={"openaq": 10}, failed=failed)
    assert s.hard_failures == ["cams:lahore", "weather:multan", "openaq-sensors:lahore"]
