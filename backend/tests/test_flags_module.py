import pytest

from roboforge.flags import UnknownFlag, is_on, load_flags


def test_all_off_by_default():
    flags = load_flags(run_overrides="")
    assert flags and not any(flags.values())


def test_run_override_turns_one_flag_on():
    flags = load_flags(run_overrides="importer")
    assert flags["importer"] is True
    assert sum(flags.values()) == 1


def test_unknown_flag_raises():
    with pytest.raises(UnknownFlag):
        is_on("imoprter", load_flags(run_overrides=""))
    with pytest.raises(UnknownFlag):
        load_flags(run_overrides="no_such_flag")
