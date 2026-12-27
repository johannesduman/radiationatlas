"""
End-to-end test for BaseAdapter.run().

Checks the complete pipeline fetch → parse → normalize → validate
on a FakeAdapter with a fixed raw string. No live network calls.
"""

from typing import Any, List

import pytest

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate


# ---------------------------------------------------------------------------
# FakeAdapter — fixed raw string, no network requests
# ---------------------------------------------------------------------------

FAKE_GEOJSON = """\
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "properties": {
        "id": "FAKE001",
        "value": 0.12,
        "unit": "µSv/h",
        "end_measure": "2026-12-04T11:00:00Z"
      }
    },
    {
      "type": "Feature",
      "properties": {
        "id": "FAKE002",
        "value": -0.5,
        "unit": "µSv/h",
        "end_measure": "2026-12-04T12:00:00Z"
      }
    },
    {
      "type": "Feature",
      "properties": {
        "id": "FAKE003",
        "value": "n/a",
        "unit": "µSv/h",
        "end_measure": "2026-12-04T13:00:00Z"
      }
    }
  ]
}"""


class FakePipelineAdapter(BaseAdapter):
    """
    Minimal adapter for the pipeline test.
    Returns a fixed GeoJSON string (no network dependency).
    """

    source_id: str = "fake_pipeline"
    endpoint: str = "http://fake.example/pipeline"

    async def fetch(self) -> str:
        return FAKE_GEOJSON

    def parse(self, raw: Any) -> List[dict]:
        import json
        data = json.loads(raw)
        return data.get("features", [])

    def normalize(self, feature: dict) -> MeasurementCreate:
        import json
        props = feature.get("properties", {})
        try:
            rohwert = float(props["value"])
            qualitaetsflag = "raw_ok"
            wert_usvh = rohwert
        except (KeyError, TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        roheinheit = props.get("unit", "µSv/h")
        zeitstempel = props.get("end_measure") or props.get("start_measure", "")

        return MeasurementCreate(
            station_id=None,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit=roheinheit,
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse="Fake-ODL",
            source_id=self.source_id,
        )


# ---------------------------------------------------------------------------
# Test: pipeline fetch → parse → normalize → validate
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_adapter_run_end_to_end():
    """
    BaseAdapter.run() passes through fetch → parse → normalize → validate.
    The result is a list of MeasurementCreate with correct flags:
    - Feature 1: rohwert=0.12, positive → raw_ok
    - Feature 2: rohwert=-0.5, negative → rejected_negative
    - Feature 3: value="n/a", non-numeric → stale (from normalize)
    """
    adapter = FakePipelineAdapter()
    results = await adapter.run()

    assert isinstance(results, list)
    assert len(results) == 3

    # Feature 1: positive, valid → raw_ok
    assert results[0].rohwert == pytest.approx(0.12)
    assert results[0].qualitaetsflag == "raw_ok"
    assert results[0].source_id == "fake_pipeline"

    # Feature 2: negative → rejected_negative (validate sets the flag)
    assert results[1].rohwert == pytest.approx(-0.5)
    assert results[1].qualitaetsflag == "rejected_negative"

    # Feature 3: non-numeric "n/a" → stale (normalize sets the flag)
    assert results[2].rohwert == 0.0
    assert results[2].qualitaetsflag == "stale"
    assert results[2].wert_usvh is None

    # All results are MeasurementCreate instances
    assert all(isinstance(r, MeasurementCreate) for r in results)
