"""DAB stations of a receiver of your own, found with the internet's (no network)."""
from sleepradiopi.web import routes_receivers as rr

BANDS = {"2m": {"name": "2 metres", "channels": [{"freq": 145500000, "name": "Rock"}]},
         "dab": {"name": "DAB", "dab": True, "channels": [{"freq": 218536800, "name": "Planet Rock", "multiplex": "Teesside"},
                                                          {"freq": 225498000, "name": "BBC Radio 4", "multiplex": "BBC National DAB"},
                                                          {"freq": 218500000, "name": "Rock Gone", "missing": True}]}}


def test_dab_stations_are_searched_by_name_or_multiplex_and_asked_for_once(monkeypatch) -> None:
    monkeypatch.setattr(rr, "_DAB", {})
    asked = []

    def ask(base):
        asked.append(base)
        if "off" in base:
            raise OSError("nobody there")
        return BANDS
    bases = {"http://pi:8074", "http://off:8074"}
    assert rr.dab_stations(bases, "ROCK planet", ask) == [{"name": "Planet Rock", "url": "http://pi:8074/audio?band=dab&hold=218.5368", "info": "DAB · Teesside"}]
    assert [s["url"] for s in rr.dab_stations(bases, "radio 4", ask)] == ["http://pi:8074/audio?band=dab&hold=225.498"]
    assert [s["name"] for s in rr.dab_stations(bases, "teesside", ask)] == ["Planet Rock"]      # (not the one the scan didn't find)
    assert len(rr.dab_stations(bases, "dab", ask)) == 2 and rr.dab_stations(bases, " ", ask) == []
    assert len(asked) == 2                                 # once each, the one that's off too
