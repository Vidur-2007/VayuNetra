"""A0.4: ports_impl has exactly the master §9.2 functions with the same parameter names."""
import inspect

import pytest

from vayunetra_api.engines import ports_impl

from . import spec

SAMPLE_ARGS = {"ward_id": "W-KKP-03", "lat": 17.45, "lng": 78.43, "radius_km": 5.0, "hours": 24, "station_id": "st-x",
               "pollutant": "pm25", "at": None, "kinds": ["industrial"], "kind": "ward", "id": "W-KKP-03"}


def test_port_functions_match_master_spec():
    expected = spec.port_signatures()
    assert len(expected) == 13
    assert {f.__name__ for f in ports_impl.PORT_FUNCTIONS} == set(expected)
    for name, params in expected.items():
        fn = getattr(ports_impl, name)
        assert list(inspect.signature(fn).parameters) == params, f"{name}: parameters differ from §9.2"


@pytest.mark.parametrize("name", sorted(spec.port_signatures()))
def test_unfilled_ports_raise_not_implemented(name):
    fn = getattr(ports_impl, name)
    args = [SAMPLE_ARGS[p] for p in inspect.signature(fn).parameters]
    with pytest.raises(NotImplementedError):
        fn(*args)
