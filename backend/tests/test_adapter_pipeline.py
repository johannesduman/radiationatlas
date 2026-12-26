"""
End-to-end-Test fuer BaseAdapter.run().

Prueft die komplette Pipeline fetch → parse → normalize → validate
an einem FakeAdapter mit festem Roh-String. Keine Live-Netzwerkaufrufe.
"""

from typing import Any, List

import pytest

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate


# ---------------------------------------------------------------------------
# FakeAdapter — fester Roh-String, keine Netzwerkanfragen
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
    Minimaler Adapter fuer den Pipeline-Test.
    Gibt einen festen GeoJSON-String zurueck (keine Netzwerk-Abhaengigkeit).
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
# Test: Pipeline fetch → parse → normalize → validate
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_adapter_run_end_to_end():
    """
    BaseAdapter.run() durchlaeuft fetch → parse → normalize → validate.
    Ergebnis ist eine Liste von MeasurementCreate mit korrekten Flags:
    - Feature 1: rohwert=0.12, positiv → raw_ok
    - Feature 2: rohwert=-0.5, negativ → rejected_negative
    - Feature 3: value="n/a", nicht-numerisch → stale (aus normalize)
    """
    adapter = FakePipelineAdapter()
    results = await adapter.run()

    assert isinstance(results, list)
    assert len(results) == 3

    # Feature 1: positiv, gueltig → raw_ok
    assert results[0].rohwert == pytest.approx(0.12)
    assert results[0].qualitaetsflag == "raw_ok"
    assert results[0].source_id == "fake_pipeline"

    # Feature 2: negativ → rejected_negative (validate setzt das Flag)
    assert results[1].rohwert == pytest.approx(-0.5)
    assert results[1].qualitaetsflag == "rejected_negative"

    # Feature 3: nicht-numerisch "n/a" → stale (normalize setzt das Flag)
    assert results[2].rohwert == 0.0
    assert results[2].qualitaetsflag == "stale"
    assert results[2].wert_usvh is None

    # Alle Ergebnisse sind MeasurementCreate-Instanzen
    assert all(isinstance(r, MeasurementCreate) for r in results)
