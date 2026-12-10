#!/usr/bin/env bash
# Install the WSL2 side: copy server, create venv, register the systemd unit.
# Run from the release folder:  sudo bash packaging/install_server.sh
set -euo pipefail

SERVICE_ONLY=0
[[ "${1:-}" == "--service-only" ]] && SERVICE_ONLY=1

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_USER="${SUDO_USER:-$USER}"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
SERVER_DIR="${LUMINE_SERVER_DIR:-$TARGET_HOME/Lumine2/server}"
MODEL_DIR="${LUMINE_MODEL_DIR:-$TARGET_HOME/model/Lumine2}"

echo "user:        $TARGET_USER"
echo "server dir:  $SERVER_DIR"
echo "model dir:   $MODEL_DIR"

if [[ $SERVICE_ONLY -eq 0 ]]; then
  if [[ ! -f "$SERVER_DIR/sash/server.py" ]]; then
    echo "copying server sources -> $SERVER_DIR"
    mkdir -p "$SERVER_DIR"
    cp -r "$REPO_DIR/server/." "$SERVER_DIR/"
    chown -R "$TARGET_USER":"$TARGET_USER" "$(dirname "$SERVER_DIR")"
  else
    echo "server sources already present; leaving them untouched"
  fi

  if [[ ! -x "$SERVER_DIR/.venv/bin/python" ]]; then
    echo "creating virtualenv (this takes a while)"
    sudo -u "$TARGET_USER" python3 -m venv "$SERVER_DIR/.venv"
    sudo -u "$TARGET_USER" "$SERVER_DIR/.venv/bin/pip" install --upgrade pip
    sudo -u "$TARGET_USER" "$SERVER_DIR/.venv/bin/pip" install -e "$SERVER_DIR"
  else
    echo "virtualenv already present"
  fi

  if [[ ! -f "$MODEL_DIR/config.json" ]]; then
    echo
    echo "WARNING: model weights not found at $MODEL_DIR"
    echo "         download the Lumine2 weights there before starting the service."
    echo
  fi
fi

TMP_UNIT="$(mktemp)"
sed -e "s|__SERVER_DIR__|$SERVER_DIR|g" -e "s|__MODEL_DIR__|$MODEL_DIR|g" \
  "$REPO_DIR/packaging/lumine2-server.service" > "$TMP_UNIT"
install -m 644 "$TMP_UNIT" /etc/systemd/system/lumine2-server.service
rm -f "$TMP_UNIT"
systemctl daemon-reload
systemctl enable lumine2-server

echo
echo "service installed. start it with:"
echo "  systemctl start lumine2-server"
echo "  curl -s localhost:8000/health | head -c 200"
echo
echo "note: WSL stops the whole VM when the last session exits. Keep one"
echo "      'wsl -d $WSL_DISTRO_NAME' terminal open, or let the GUI hold it."
