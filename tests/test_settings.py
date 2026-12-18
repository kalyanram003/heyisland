import tomllib

import pytest

import settings as S


def test_example_round_trips():
    data = tomllib.loads(S.EXAMPLE.read_text())
    assert tomllib.loads(S.dump_toml(data)) == data


def test_dump_quotes_odd_keys_and_values():
    data = {"dev": {"project": 'my "app"', "commands": {"run the tests": "{tests}", "git status": "git status -sb"}},
            "routines": {"work": {"say": ["work mode", "start my day"], "volume": 30, "do_not_disturb": True}},
            "island": {"clock_offset_from_right": 78, "scale": 1.5}}
    text = S.dump_toml(data)
    assert '"run the tests" = "{tests}"' in text and "[routines.work]" in text
    assert tomllib.loads(text) == data


def test_save_keeps_backup_and_is_private(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    monkeypatch.setattr(S, "CONFIG", tmp_path / "config.toml")
    (tmp_path / "config.toml").write_text('[assistant]\nuser_name = "old"\n')
    S.save_config({"assistant": {"user_name": "new"}})
    assert tomllib.loads((tmp_path / "config.toml").read_text()) == {"assistant": {"user_name": "new"}}
    assert 'user_name = "old"' in (tmp_path / "config.toml.bak").read_text()
    assert (tmp_path / "config.toml").stat().st_mode & 0o777 == 0o600


def test_save_refuses_what_it_cannot_write(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    monkeypatch.setattr(S, "CONFIG", tmp_path / "config.toml")
    with pytest.raises(TypeError):
        S.save_config({"assistant": {"when": object()}})
    assert not (tmp_path / "config.toml").exists()


def test_example_notes():
    notes, about = S.example_notes()
    assert "gitmoji" in notes[("git", "commit_style")]
    assert about["files"].startswith('"hey, open my resume"')


def test_sound_defaults_match_the_example():
    defaults = {"enabled": True, "volume": 0.10}
    assert S.sound_settings({}) == defaults
    assert S.sound_settings(tomllib.loads(S.EXAMPLE.read_text())) == defaults


def test_sound_settings_are_read():
    assert S.sound_settings({"sounds": {"enabled": False, "volume": 0.5}}) == {"enabled": False, "volume": 0.5}
    assert S.sound_settings({"sounds": {"volume": 1}}) == {"enabled": True, "volume": 1.0}


def test_sound_volume_is_kept_between_0_and_1():
    assert S.sound_settings({"sounds": {"volume": 5}})["volume"] == 1.0
    assert S.sound_settings({"sounds": {"volume": -0.3}})["volume"] == 0.0


def test_odd_sound_values_fall_back_to_the_defaults():
    for bad in ("loud", True, None, [0.5], float("nan"), float("inf")):
        assert S.sound_settings({"sounds": {"volume": bad}})["volume"] == 0.10
    assert S.sound_settings({"sounds": {"enabled": "no"}})["enabled"] is True
    assert S.sound_settings({"sounds": "off"}) == {"enabled": True, "volume": 0.10}


def test_sound_settings_read_the_config_file(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CONF_DIR", tmp_path)
    monkeypatch.setattr(S, "CONFIG", tmp_path / "config.toml")
    (tmp_path / "config.toml").write_text("[sounds]\nenabled = false\nvolume = 0.25\n")
    assert S.sound_settings() == {"enabled": False, "volume": 0.25}
    (tmp_path / "config.toml").write_text("[sounds\n")           # a broken file must not stop the sounds
    assert S.sound_settings() == {"enabled": True, "volume": 0.10}


def test_alarm_is_louder_but_never_past_full_volume():
    assert S.sound_gain(0.10) == 0.10
    assert S.sound_gain(0.10, alarm=True) == pytest.approx(0.22)      # as loud as before this setting existed
    assert S.sound_gain(0.2, alarm=True) > S.sound_gain(0.2)
    assert S.sound_gain(0.9, alarm=True) == 1.0
    assert S.sound_gain(0.0, alarm=True) == 0.0
