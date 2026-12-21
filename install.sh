#!/bin/sh
# HeyIsland installer: Python environment, models, settings, autostart and Super+J.
# Usage: ./install.sh            (safe to run again; it skips what is already done)
set -e
cd "$(dirname "$0")"
DIR="$PWD"
CONF="${XDG_CONFIG_HOME:-$HOME/.config}/heyisland"

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

say "1/6 Checking system tools"
missing=""
for t in xdotool wmctrl playerctl xclip scrot pactl notify-send; do
    command -v "$t" >/dev/null 2>&1 || missing="$missing $t"
done
/usr/bin/python3 -c "import gi; gi.require_version('Gtk','3.0'); gi.require_version('XApp','1.0')" 2>/dev/null \
    || missing="$missing gir1.2-xapp-1.0(python3-gi)"
ldconfig -p 2>/dev/null | grep -q libportaudio || missing="$missing libportaudio2"
if [ -n "$missing" ]; then
    echo "Missing:$missing"
    echo "On Debian/Ubuntu/Mint: sudo apt install xdotool wmctrl playerctl xclip scrot pulseaudio-utils libnotify-bin libportaudio2 python3-gi gir1.2-xapp-1.0"
    exit 1
fi
if [ "${XDG_CURRENT_DESKTOP:-}" != "${XDG_CURRENT_DESKTOP#*GNOME}" ]; then
    /usr/bin/python3 -c "import gi; gi.require_version('AyatanaAppIndicator3','0.1')" 2>/dev/null \
        || echo "Tip: for the tray icon on Ubuntu/GNOME: sudo apt install gir1.2-ayatanaappindicator3-0.1"
fi
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ]; then
    echo "Note: this is a Wayland session. Typing keys, switching windows and reading the clipboard need X11"
    echo "      (choose \"Ubuntu on Xorg\" at the login screen if your Ubuntu offers it)."
fi
echo "ok"

say "2/6 Python environment (.venv, Python 3.12)"
if command -v uv >/dev/null 2>&1; then
    [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
    uv pip install -q --python .venv/bin/python -r requirements.txt
    uv pip install -q --python .venv/bin/python --no-deps openwakeword==0.6.0
else
    [ -x .venv/bin/python ] || python3.12 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
    .venv/bin/pip install -q --no-deps openwakeword==0.6.0
fi
echo "ok"

say "3/6 Models (wake word, speech detector, Whisper base.en + small.en: about 650 MB)"
mkdir -p models
.venv/bin/python -c "
import openwakeword.utils as u
u.download_models(model_names=['hey_jarvis'], target_directory='models')
from faster_whisper import WhisperModel
for m in ('base.en', 'small.en'):
    WhisperModel(m, device='cpu', compute_type='int8', download_root='models/whisper')
print('ok')
"
rm -f models/*.tflite

say "4/6 Settings in $CONF"
mkdir -p "$CONF"
chmod 700 "$CONF"
[ -f "$CONF/config.toml" ] || cp config.example.toml "$CONF/config.toml"
if [ ! -f "$CONF/secrets.env" ]; then
    cat > "$CONF/secrets.env" <<'EOF'
# Private keys for HeyIsland. This file never leaves your computer.
GROQ_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
EOF
fi
chmod 600 "$CONF/config.toml" "$CONF/secrets.env"
echo "Open HeyIsland: the Get started list on Home sets up AI answers and your phone."

say "5/6 App menu, icon and start at login"
ICONS="$HOME/.local/share/icons/hicolor"
mkdir -p "$ICONS/scalable/apps" "$HOME/.local/share/applications" "$HOME/.config/autostart"
cp icons/heyisland.svg "$ICONS/scalable/apps/heyisland.svg"
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$ICONS" 2>/dev/null
cat > "$HOME/.local/share/applications/heyisland.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HeyIsland
GenericName=Voice assistant
Comment=Say "hey..." to control your laptop; answers appear in an island pop-up
Exec=/usr/bin/python3 $DIR/app.py
Icon=heyisland
Terminal=false
Categories=Utility;Accessibility;
Keywords=voice;assistant;jarvis;island;speech;
StartupWMClass=heyisland
EOF
cat > "$HOME/.config/autostart/heyisland.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HeyIsland
Comment=HeyIsland tray icon (turns HeyIsland on if you left it on)
Exec=sh -c "sleep 8; /usr/bin/python3 $DIR/app.py --hidden"
Icon=heyisland
X-GNOME-Autostart-enabled=true
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$HOME/.local/share/applications" 2>/dev/null
echo "ok: HeyIsland is in your app menu"

say "6/6 Super+J shortcut (Xfce only)"
if command -v xfconf-query >/dev/null 2>&1; then
    if xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/<Super>j" >/dev/null 2>&1; then
        echo "Super+J is already taken; skipped. Bind '/usr/bin/python3 $DIR/toggle.py --toggle' yourself."
    else
        xfconf-query -c xfce4-keyboard-shortcuts -p "/commands/custom/<Super>j" -n -t string \
            -s "/usr/bin/python3 $DIR/toggle.py --toggle"
        echo "ok"
    fi
else
    echo "Not Xfce: bind '/usr/bin/python3 $DIR/toggle.py --toggle' to a key in your desktop's settings."
fi

say "Done. Open HeyIsland from your app menu, or run:  /usr/bin/python3 $DIR/app.py &"
