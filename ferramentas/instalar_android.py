"""Instala o dist/Helena.apk em um aparelho ligado pelo cabo USB (ou "adb connect") e envia o código: python ferramentas/instalar_android.py "Cozinha"

Precisa do adb e da depuração USB ligada no aparelho. O código aparece na tela dele para você confirmar."""
import re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    if len(sys.argv) < 2:
        sys.exit('Uso: python ferramentas/instalar_android.py "Cozinha" [aparelho]')
    room = re.sub(r"[^\w \-]", "", sys.argv[1]).strip()
    adb, apk = shutil.which("adb"), ROOT / "dist/Helena.apk"
    if not adb:
        sys.exit("Não achei o adb. É o mesmo programa usado para desbloquear o Echo Show; coloque a pasta dele no PATH.")
    if not apk.exists():
        sys.exit("Falta o dist/Helena.apk. Rode antes: python ferramentas/compilar_android.py")
    adb = [adb, *(["-s", sys.argv[2]] if sys.argv[2:] else [])]
    if (r := subprocess.run([*adb, "get-state"], capture_output=True, text=True)).stdout.strip() != "device":
        sys.exit("Nenhum aparelho pronto: " + (r.stderr.strip() or r.stdout.strip()))
    from agent.rooms import code
    subprocess.run([*adb, "install", "-r", str(apk)], check=True)
    subprocess.run([*adb, "shell", "pm", "grant", "helena.convidada", "android.permission.RECORD_AUDIO"], check=True)
    r = subprocess.run([*adb, "shell", f"am start -n helena.convidada/.Tela --es codigo {code()} --es sala '{room}'"], capture_output=True, text=True)
    if r.returncode or "Error" in r.stdout + r.stderr:
        sys.exit("O aplicativo não abriu. Abra a Helena no aparelho e cole o código.")
    print("Instalado. Confirme o código na tela do aparelho.")


if __name__ == "__main__":
    main()
