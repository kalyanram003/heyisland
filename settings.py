"""Where HeyIsland keeps things, and how it reads settings and keys.

Nothing personal lives in the code folder. Your settings, notes, reminders and logs
are in ~/.config/heyisland/ (created on first run from config.example.toml).

Keys are read, in order, from:
  1. environment variables (GROQ_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)
  2. ~/.config/heyisland/secrets.env   (KEY=value lines, keep it private: chmod 600)
  3. any extra file listed in config.toml -> [secrets] extra_env_files
     (for example another app's .env file)
"""
import math
import os
import shutil
import tomllib
from pathlib import Path

APP = "heyisland"
HERE = Path(__file__).resolve().parent
MODELS = HERE / "models"
CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP
CONFIG = CONF_DIR / "config.toml"
EXAMPLE = HERE / "config.example.toml"
SECRETS = CONF_DIR / "secrets.env"
NOTES = CONF_DIR / "notes.md"
REMINDERS = CONF_DIR / "reminders.json"
LAST_RUN = CONF_DIR / "last_run.log"
LOG = CONF_DIR / "heyisland.log"
ENABLED = CONF_DIR / "enabled"
# Groq models for the free plan. Change them in the app (AI answers → Advanced) or [models] in config.toml.
MODEL_DEFAULTS = {"answers": "qwen/qwen3.8-27b", "answers_backup": "openai/gpt-oss-20b",
                  "web_search": "openai/gpt-oss-120b", "web_search_backup": "openai/gpt-oss-20b",
                  "vision": "qwen/qwen3.8-27b"}
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), f"{APP}.sock")


def load_config():
    """Read ~/.config/heyisland/config.toml, creating it from the example the first time."""
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG.exists() and EXAMPLE.exists():
        shutil.copy(EXAMPLE, CONFIG)
    with CONFIG.open("rb") as fh:
        return tomllib.load(fh)


def _read_env_file(path):
    out = {}
    try:
        for line in Path(os.path.expanduser(path)).read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip().removeprefix("export ").strip()] = v.strip().strip("\"'")
    except OSError:
        pass
    return out


def secret(name, cfg=None):
    """A key from the environment, secrets.env or an extra env file. None if missing."""
    if os.environ.get(name):
        return os.environ[name]
    files = [SECRETS]
    try:
        cfg = cfg if cfg is not None else load_config()
        files += cfg.get("secrets", {}).get("extra_env_files", [])
    except (OSError, tomllib.TOMLDecodeError):
        pass
    for f in files:
        value = _read_env_file(f).get(name)
        if value:
            return value
    return None


SOUND_DEFAULTS = {"enabled": True, "volume": 0.10}
ALARM_BOOST = 2.2          # the alarm is this much louder than the other sounds (it used to be 0.22 vs 0.10)


def sound_settings(cfg=None):
    """The [sounds] options as {"enabled": bool, "volume": 0.0-1.0}.
    Anything missing or odd falls back to the default, so a typo never makes HeyIsland loud or crash."""
    if cfg is None:
        try:
            cfg = load_config()
        except (OSError, tomllib.TOMLDecodeError):
            cfg = {}
    section = cfg.get("sounds", {})
    section = section if isinstance(section, dict) else {}
    on = section.get("enabled", SOUND_DEFAULTS["enabled"])
    volume = section.get("volume", SOUND_DEFAULTS["volume"])
    if not isinstance(on, bool):
        on = SOUND_DEFAULTS["enabled"]
    if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume):
        volume = SOUND_DEFAULTS["volume"]
    return {"enabled": on, "volume": min(1.0, max(0.0, float(volume)))}


def sound_gain(volume, alarm=False):
    """How much to scale a tone: the alarm gets a boost, and nothing goes past full volume."""
    return min(1.0, volume * ALARM_BOOST) if alarm else volume


def enabled():
    try:
        return ENABLED.read_text().strip() != "off"
    except OSError:
        return True


def set_enabled(on):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    ENABLED.write_text("on\n" if on else "off\n")


# ---------------------------------------------------------------------------- writing settings
MAP_SECTIONS = ("sites", "apps", "dev.commands")     # free-form "name = value" tables


def _key(k):
    import json
    import re
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else json.dumps(k)


def _value(v):
    import json
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    raise TypeError(f"Can't write {type(v).__name__} to the settings file")


def dump_toml(data, header=""):
    """Write a settings dict as TOML (tables of scalars, lists and sub-tables)."""
    out = [header.rstrip() + "\n"] if header else []

    def table(name, d):
        scalars = {k: v for k, v in d.items() if not isinstance(v, dict)}
        out.append(f"\n[{name}]\n")
        out.extend(f"{_key(k)} = {_value(v)}\n" for k, v in scalars.items())
        for k, v in d.items():
            if isinstance(v, dict):
                table(f"{name}.{_key(k)}", v)

    for k, v in data.items():
        if isinstance(v, dict):
            table(_key(k), v)
        else:
            out.insert(1 if header else 0, f"{_key(k)} = {_value(v)}\n")
    return "".join(out).lstrip("\n")


def save_config(data):
    """Back up config.toml, write the new settings (private to you) and check they read back the same."""
    text = dump_toml(data, "# HeyIsland settings, saved by the settings window.\n"
                           "# Every option is explained in config.example.toml in the HeyIsland folder.")
    if tomllib.loads(text) != data:
        raise ValueError("The settings could not be written safely; nothing was changed.")
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG.exists():
        shutil.copy(CONFIG, CONFIG.with_suffix(".toml.bak"))
    tmp = CONFIG.with_suffix(".toml.tmp")
    tmp.write_text(text)
    tmp.chmod(0o600)
    tmp.replace(CONFIG)


def example_notes():
    """{(section, key): comment} and {section: description} from config.example.toml."""
    import re
    notes, about, section, block = {}, {}, "", []
    try:
        lines = EXAMPLE.read_text().splitlines()
    except OSError:
        return notes, about
    for line in lines:
        s = line.strip()
        m = re.fullmatch(r"\[([^\]]+)\]", s)
        if m:
            section = m.group(1)
            text = " ".join(b for b in block if not set(b) <= set("-")).strip()
            text = re.sub(r"^[A-Z][A-Z ]+:\s*", "", text)
            if text:
                about[section] = text
            block = []
        elif s.startswith("#"):
            block.append(s.lstrip("#").strip())
        elif "=" in s:
            block = []
            k, rest = s.split("=", 1)
            if "#" in rest and not rest.strip().startswith(('"', "[")) or re.search(r'["\]]\s+#', rest):
                notes[(section, k.strip().strip('"'))] = rest.rsplit("#", 1)[1].strip()
        else:
            block = []
    return notes, about


# ---------------------------------------------------------------------------- writing keys
def secret_source(name, cfg=None):
    """Where a key comes from: "environment", "secrets.env", an extra file's path, or None."""
    if os.environ.get(name):
        return "environment"
    if _read_env_file(SECRETS).get(name):
        return "secrets.env"
    try:
        cfg = cfg if cfg is not None else load_config()
        for f in cfg.get("secrets", {}).get("extra_env_files", []):
            if _read_env_file(f).get(name):
                return f
    except (OSError, tomllib.TOMLDecodeError):
        pass
    return None


def set_secret(name, value):
    """Save a key in secrets.env (private to you). An empty value removes it.
    Other lines and comments in the file are kept."""
    import re
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name):
        raise ValueError("Bad key name")
    value = (value or "").strip()
    if any(c in value for c in "\n\r\"'"):
        raise ValueError("A key can't contain quotes or line breaks.")
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    lines = SECRETS.read_text().splitlines() if SECRETS.exists() else [
        "# Private keys for HeyIsland. This file never leaves your computer."]
    out, done = [], False
    for line in lines:
        key = line.split("=", 1)[0].strip().removeprefix("export ").strip() if "=" in line else None
        if key == name:
            if value and not done:
                out.append(f"{name}={value}")
            done = True
        else:
            out.append(line)
    if value and not done:
        out.append(f"{name}={value}")
    tmp = SECRETS.with_suffix(".env.tmp")
    tmp.write_text("\n".join(out) + "\n")
    tmp.chmod(0o600)
    tmp.replace(SECRETS)
