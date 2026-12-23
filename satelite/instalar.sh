#!/usr/bin/env bash
# Instala a Helena neste aparelho (Raspberry Pi OS, Debian ou Ubuntu).
# Uso: bash instalar.sh "Quarto" CODIGO [microfone] [caixa]
set -euo pipefail
[ $# -ge 2 ] || { echo "Uso: bash instalar.sh \"Quarto\" CODIGO [microfone] [caixa]"; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"; dir="$HOME/helena"
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-numpy libportaudio2 libopenblas0 || sudo apt-get install -y python3-venv python3-numpy libportaudio2
mkdir -p "$dir"; cp "$here/helena_sala.py" "$dir/"
python3 -m venv --system-site-packages "$dir/venv"
"$dir/venv/bin/pip" install -q sounddevice
"$dir/venv/bin/pip" install -q livekit || echo "Sem cancelamento de eco (livekit não instalou neste aparelho). O resto funciona."
( umask 077; printf "HELENA_SALA=\"%s\"\nHELENA_CODIGO=\"%s\"\nHELENA_MICROFONE=\"%s\"\nHELENA_CAIXA=\"%s\"\n" "$1" "$2" "${3:-}" "${4:-}" > "$dir/config.env" )
chmod 600 "$dir/config.env"
systemctl --user stop helena 2>/dev/null || true
"$dir/venv/bin/python" "$dir/helena_sala.py" --testar --microfone "${3:-}" --caixa "${4:-}" || echo "O teste de som falhou. Veja os dispositivos: $dir/venv/bin/python $dir/helena_sala.py --listar"
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/helena.service" <<EOF
[Unit]
Description=Helena neste comodo
After=pipewire.service pulseaudio.service

[Service]
EnvironmentFile=%h/helena/config.env
ExecStart=%h/helena/venv/bin/python -u %h/helena/helena_sala.py
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
sudo loginctl enable-linger "$USER"      # liga junto com o aparelho, sem precisar entrar
systemctl --user daemon-reload
systemctl --user enable --now helena
sleep 4; journalctl --user -u helena -n 5 --no-pager || true
echo "Pronto. Diga Helena. Para ver o que acontece: journalctl --user -u helena -f"
