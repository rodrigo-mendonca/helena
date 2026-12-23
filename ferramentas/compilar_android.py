"""Gera dist/Helena.apk, o aplicativo do Echo Show, tablets e celulares: python ferramentas/compilar_android.py

Precisa só do Java 17 ou mais novo. Não usa o SDK do Google: baixa do Maven peças de código aberto, conferindo cada uma."""
import hashlib, os, secrets, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC, PARTS = ROOT / "android", ROOT / "dist/android"
G, M = "https://dl.google.com/dl/android/maven2/com/android/tools", "https://repo1.maven.org/maven2/org/robolectric/android-all/11-robolectric-6757853"
NEED = {
    "aapt2.jar": (f"{G}/build/aapt2/8.7.3-12006047/aapt2-8.7.3-12006047-windows.jar", "9406af8e4742da01e4ce65773e23bda40ed5f599917b38cacc261c9ba0952331"),
    "r8.jar": (f"{G}/r8/8.7.18/r8-8.7.18.jar", "58366f77067207c39a17d469de7b05701d2877212a9c55201bcb0af43e59e903"),
    "apksig.jar": (f"{G}/build/apksig/8.7.3/apksig-8.7.3.jar", "c070ed1394629d74641aa0906f60b2ffa1ee77e6366a1f93437f59717b1aeb89"),
    "android.jar": (f"{M}/android-all-11-robolectric-6757853.jar", "62f577ca49f62f0da5d6a2a839d80ef377054b9ccd14811035593bf351295b31"),
}


def parts():
    PARTS.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in NEED.items():
        f = PARTS / name
        if not f.exists():
            print("Baixando", name, flush=True)
            part = f.with_suffix(".baixando")
            urllib.request.urlretrieve(url, part)
            part.replace(f)
        if hashlib.sha256(f.read_bytes()).hexdigest() != digest:
            f.unlink()
            sys.exit(f"{name} veio diferente do esperado e foi apagado.")
    with zipfile.ZipFile(PARTS / "aapt2.jar") as z:
        z.extract("aapt2.exe", PARTS)


def key():
    """A chave que assina. O Android só atualiza um aplicativo assinado com a mesma chave: guarde uma cópia de dados/android.p12 e android.senha."""
    store, word = ROOT / "dados/android.p12", ROOT / "dados/android.senha"
    if not store.exists():
        store.parent.mkdir(exist_ok=True)
        word.write_text(secrets.token_urlsafe(24))
        run("keytool", "-genkeypair", "-keystore", store, "-storetype", "PKCS12", "-alias", "helena", "-keyalg", "RSA", "-keysize", "3072", "-validity", "20000", "-dname", "CN=Helena",
            "-storepass:file", word, "-keypass:file", word)
    return store, word.read_text().strip()


def run(*a, **k):
    subprocess.run([str(x) for x in a], check=True, **k)


def main():
    parts()
    version = (ROOT / "VERSAO").read_text().strip()
    a, b, c = map(int, version.split("."))
    out = ROOT / "dist/Helena.apk"
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        run(PARTS / "aapt2.exe", "compile", "--dir", SRC / "res", "-o", t / "res.zip")
        run(PARTS / "aapt2.exe", "link", "-I", PARTS / "android.jar", "--manifest", SRC / "AndroidManifest.xml", "--java", t / "gen", "-o", t / "base.apk", "--min-sdk-version", "26",
            "--target-sdk-version", "34", "--version-code", a * 10000 + b * 100 + c, "--version-name", version, t / "res.zip")
        run("javac", "-nowarn", "-Xlint:-options", "--release", "8", "-encoding", "UTF-8", "-cp", PARTS / "android.jar", "-d", t / "classes", *(SRC / "java").rglob("*.java"), *(t / "gen").rglob("*.java"))
        (t / "dex").mkdir()
        run("java", "-cp", PARTS / "r8.jar", "com.android.tools.r8.D8", "--release", "--min-api", "26", "--lib", PARTS / "android.jar", "--output", t / "dex", *(t / "classes").rglob("*.class"))
        with zipfile.ZipFile(t / "base.apk", "a", zipfile.ZIP_DEFLATED) as z:
            z.write(t / "dex/classes.dex", "classes.dex")
        store, word = key()
        run("java", "-cp", PARTS / "apksig.jar", ROOT / "ferramentas/Assina.java", store, t / "base.apk", t / "pronto.apk", env={**os.environ, "CHAVE_SENHA": word})
        shutil.copy2(t / "pronto.apk", out)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    (out.parent / "Helena.apk.sha256").write_text(f"{digest}  Helena.apk\n", newline="\n")
    print(f"{out} ({out.stat().st_size / 1024:.0f} KB), versão {version}\nSHA-256 {digest}")


if __name__ == "__main__":
    main()
