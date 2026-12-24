#!/usr/bin/env bash
# Instala a Helena neste aparelho (Raspberry Pi OS, Debian ou Ubuntu), só com som ou também com ela na tela.
# Uso: bash instalar.sh "Quarto" CODIGO [--tela] [--sem-webcam] [microfone] [caixa]
set -euo pipefail
tela=""; webcam=sim; args=()
for a in "$@"; do if [ "$a" = "--tela" ]; then tela=1; elif [ "$a" = "--sem-webcam" ]; then webcam=nao; else args+=("$a"); fi; done
set -- ${args[@]+"${args[@]}"}
[ $# -ge 2 ] || { echo "Uso: bash instalar.sh \"Quarto\" CODIGO [--tela] [microfone] [caixa]"; exit 1; }
here="$(cd "$(dirname "$0")" && pwd)"; dir="$HOME/helena"
if [ -n "$tela" ] && [ -z "$(find /usr/share/xsessions /usr/share/wayland-sessions -name '*.desktop' 2>/dev/null)" ]; then
  echo "Este sistema não tem área de trabalho, então fica só com o som. Para vê-la na tela, use o Raspberry Pi OS com desktop."; tela=""
fi
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-numpy libportaudio2 libopenblas0 || sudo apt-get install -y python3-venv python3-numpy libportaudio2
browser() { command -v chromium || command -v chromium-browser || command -v google-chrome; }
if [ -n "$tela" ] && ! browser >/dev/null; then sudo apt-get install -y -qq chromium || sudo apt-get install -y -qq chromium-browser || true; fi
mkdir -p "$dir"; cp "$here/helena_sala.py" "$here/webcam.py" "$dir/"
python3 -m venv --system-site-packages "$dir/venv"
"$dir/venv/bin/pip" install -q sounddevice
"$dir/venv/bin/pip" install -q livekit || echo "Sem cancelamento de eco (livekit não instalou neste aparelho). O resto funciona."
"$dir/venv/bin/pip" install -q "av<19" || echo "Sem webcam (o pacote av não instalou neste aparelho). O resto funciona."
( umask 077; printf "HELENA_SALA=\"%s\"\nHELENA_CODIGO=\"%s\"\nHELENA_MICROFONE=\"%s\"\nHELENA_CAIXA=\"%s\"\nHELENA_WEBCAM=\"%s\"\n" "$1" "$2" "${3:-}" "${4:-}" "${webcam:-sim}" > "$dir/config.env" )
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
ExecStart=%h/helena/venv/bin/python -u %h/helena/helena_sala.py${tela:+ --tela}
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
EOF
sudo loginctl enable-linger "$USER"      # liga junto com o aparelho, sem precisar entrar
systemctl --user daemon-reload
systemctl --user enable helena
systemctl --user restart helena

menu="$HOME/.local/share/applications/helena.desktop"; start="$HOME/.config/autostart/helena.desktop"
rm -f "$menu" "$start"
if [ -n "$tela" ]; then
  # A página fica neste aparelho; o perfil próprio do navegador deixa a tela cheia separada das suas outras janelas.
  cat > "$dir/tela.sh" <<'EOF'
#!/usr/bin/env bash
b="$(command -v chromium || command -v chromium-browser || command -v google-chrome)" || { xdg-open http://127.0.0.1:8765/; exit; }
for i in $(seq 60); do (exec 3<>/dev/tcp/127.0.0.1/8765) 2>/dev/null && break; sleep 1; done
data="$HOME/helena/navegador"; case "$(readlink -f "$b")" in *snap*) data="$HOME/snap/chromium/common/helena";; esac
exec "$b" --app=http://127.0.0.1:8765/ --start-fullscreen --user-data-dir="$data" --no-first-run --noerrdialogs --disable-session-crashed-bubble --password-store=basic
EOF
  chmod +x "$dir/tela.sh"; mkdir -p "$(dirname "$menu")" "$(dirname "$start")"
  printf "[Desktop Entry]\nType=Application\nName=Helena\nComment=Assistente de voz\nExec=%s/tela.sh\nTerminal=false\n" "$dir" | tee "$menu" > "$start"
  echo "A tela abre sozinha quando a área de trabalho iniciar. Para sair da tela cheia: F11; para fechar: Alt+F4."
  if [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then nohup "$dir/tela.sh" >/dev/null 2>&1 & fi
fi
sleep 4; journalctl --user -u helena -n 5 --no-pager || true
echo "Pronto. Diga Helena. Para ver o que acontece: journalctl --user -u helena -f"
