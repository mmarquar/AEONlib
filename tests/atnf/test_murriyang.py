import pytest
from pydantic import TypeAdapter, ValidationError

from aeonlib.atnf.murriyang.facility import MurriyangFacility
from aeonlib.atnf.murriyang.models import MURRIYANG_TRACKS, CryopafTrack, UwlTrack
from aeonlib.conf import Settings
from aeonlib.models import SiderealTarget


@pytest.fixture
def target():
    return SiderealTarget(name="S9", type="ICRS", ra=268.0, dec=-34.4)


def test_minimal_request_sets_only_the_caller_fields(target):
    track = UwlTrack(program="P747", target=target, duration=300, fold={})

    assert track.receiver == "uwl"
    assert track.to_sb_params() == {
        "duration": 300.0,
        "fold": {},
        "field_name": "S9",
        "field_direction": [268.0, -34.4, "J2000"],
    }


def test_program_is_required_and_not_an_sb_parameter(target):
    with pytest.raises(ValidationError, match="program"):
        UwlTrack.model_validate({"target": target, "duration": 300})

    assert (
        "program"
        not in UwlTrack(
            program="P747", target=target, duration=300, fold={}
        ).to_sb_params()
    )


def test_each_receiver_offers_only_its_own_overrides():
    for name in ("footprint", "stream", "pol_axis", "stream_band"):
        assert name not in UwlTrack.model_fields
        assert name in CryopafTrack.model_fields


def test_overrides_are_included(target):
    track = CryopafTrack(
        program="P747",
        target=target,
        duration=300,
        fold={},
        stream_band="b",
        spectra={"zooms": [{"start_freq": 1415, "end_freq": 1425}]},
        cal_signal=True,
        footprint={"name": "hextile72", "pitch": 0.162},
    )

    params = track.to_sb_params()

    assert params["spectra"] == {
        "boreas.spectra.nzoom": [
            {"boreas.spectra.start_freq%d": 1415, "boreas.spectra.end_freq%d": 1425}
        ]
    }
    assert params["cal_signal"] is True
    assert params["footprint"] == {"name": "hextile72", "pitch": 0.162, "rotation": 0.0}
    assert "receiver" not in params
    assert "target" not in params


def test_processing_mode_settings_are_parset_keys(target):
    track = UwlTrack(program="P747", target=target, duration=300, search={})
    track.search.output_nchan = 512

    assert track.to_sb_params()["search"] == {
        "apollo.search.subband%d.output_nchan": 512
    }
    with pytest.raises(ValidationError, match="at least one of"):
        UwlTrack(program="P747", target=target, duration=300)


def test_footprint_pitch_comes_from_the_released_weights(target):
    track = CryopafTrack(
        program="P747",
        target=target,
        duration=300,
        fold={},
        footprint={"name": "hextile72"},
    )
    assert track.footprint.pitch == 0.162
    with pytest.raises(ValidationError, match="no released beam weights"):
        CryopafTrack(
            program="P747", target=target, duration=300, fold={}, stream_band="a"
        )


def test_duration_is_required_and_bounded(target):
    with pytest.raises(ValidationError, match="duration"):
        UwlTrack.model_validate({"program": "P747", "target": target})
    with pytest.raises(ValidationError, match="duration"):
        UwlTrack.model_validate({"program": "P747", "target": target, "duration": 5})


def test_receiver_is_fixed_by_the_class(target):
    with pytest.raises(ValidationError, match="receiver"):
        UwlTrack.model_validate(
            {
                "program": "P747",
                "target": target,
                "duration": 300,
                "fold": {},
                "receiver": "cryopaf",
            }
        )


def test_json_round_trip_picks_the_class_from_the_receiver(target):
    adapter = TypeAdapter(MURRIYANG_TRACKS)
    track = CryopafTrack(
        program="P747", target=target, duration=300, fold={}, pol_axis=("pa_fixed", 0.0)
    )

    parsed = adapter.validate_python(track.model_dump(mode="json", exclude_none=True))

    assert isinstance(parsed, CryopafTrack)
    assert parsed.to_sb_params() == track.to_sb_params()

    uwl = UwlTrack(program="P747", target=target, duration=60, fold={})
    assert isinstance(adapter.validate_python(uwl.model_dump(mode="json")), UwlTrack)


def test_settings_are_required():
    with pytest.raises(ValueError, match="AEON_MURRIYANG_API_ROOT"):
        MurriyangFacility(Settings(murriyang_api_root="", murriyang_token="t"))
    with pytest.raises(ValueError, match="AEON_MURRIYANG_TOKEN"):
        MurriyangFacility(
            Settings(murriyang_api_root="https://relay.test", murriyang_token="")
        )
