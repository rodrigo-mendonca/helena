"""Gera dist/Helena.exe com o compilador C# que já vem no Windows: python ferramentas/compilar.py

O exe leva dentro o próprio projeto (só o que o Git publica) e baixa o resto na máquina da pessoa."""
import hashlib, os, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conferir_publicacao as check

ROOT = check.ROOT
DEV = ("programa/", ".signpath/", "testes/", "ferramentas/", "android/", ".git", "CONTRIBUTING.md", "docs/tela.jpg")      # não vai para a instalação
CSC = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
USES = ("System.Core", "System.Drawing", "System.Windows.Forms", "System.Web.Extensions", "System.IO.Compression", "System.IO.Compression.FileSystem", "Microsoft.CSharp")


def in_use(f):
    try:
        f.open("r+b").close()
        return False
    except OSError:
        return True


def seal(out):
    """Grava o SHA-256 ao lado. Depois de assinar o exe, rode de novo só isto: python ferramentas/compilar.py --so-hash"""
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    (out.parent / "Helena.exe.sha256").write_text(f"{digest}  Helena.exe\n", newline="\n")
    return digest


def main():
    if check.main():
        sys.exit("Corrija os itens acima antes de compilar: eles iriam dentro do exe.")
    version, out = (ROOT / "VERSAO").read_text().strip(), ROOT / "dist/Helena.exe"
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        new = Path(t) / "Helena.exe"
        pack, info = Path(t) / "projeto.zip", Path(t) / "Versao.cs"
        with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in check.files():
                if not f.startswith(DEV):
                    item = zipfile.ZipInfo(f, (2026, 1, 1, 0, 0, 0))                          # data fixa: o mesmo código gera o mesmo pacote
                    item.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(item, (ROOT / f).read_bytes())
        info.write_text(f'''using System.Reflection;
[assembly: AssemblyTitle("Helena, assistente de voz")]
[assembly: AssemblyProduct("Helena")]
[assembly: AssemblyCopyright("Licença MIT")]
[assembly: AssemblyVersion("{version}.0")]
[assembly: AssemblyFileVersion("{version}.0")]
[assembly: AssemblyInformationalVersion("{version}")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8")]
''', encoding="utf-8")
        subprocess.run([str(CSC), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001", "/warn:4", f"/out:{new}", f"/win32icon:{ROOT / 'web/logo.ico'}",
                        f"/win32manifest:{ROOT / 'programa/app.manifest'}", f"/resource:{pack},projeto.zip", f"/resource:{ROOT / 'web/logo.ico'},logo.ico", f"/resource:{ROOT / 'PRIVACIDADE.md'},privacidade.md",
                        *(f"/reference:{x}.dll" for x in USES), str(info), *map(str, sorted((ROOT / "programa").glob("*.cs")))], check=True)
        if out.exists():                                      # um exe em uso pode ser renomeado, mas não sobrescrito
            old = out.with_suffix(".antigo")
            old.unlink(missing_ok=True) if not old.exists() or not in_use(old) else None
            out.replace(old if not old.exists() else out.with_suffix(f".antigo{os.getpid()}"))
        shutil.copy2(new, out)
    digest = seal(out)
    print(f"{out} ({out.stat().st_size / 2**20:.1f} MB), versão {version}\nSHA-256 {digest}")


if __name__ == "__main__":
    print(seal(ROOT / "dist/Helena.exe")) if "--so-hash" in sys.argv else main()
