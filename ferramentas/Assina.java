import com.android.apksig.ApkSigner;
import java.io.*;
import java.security.*;
import java.security.cert.X509Certificate;
import java.util.*;

/** Assina o apk: java -cp apksig.jar Assina.java chave.p12 entrada.apk saida.apk   (a senha vem em CHAVE_SENHA) */
class Assina {
    public static void main(String[] a) throws Exception {
        char[] pass = System.getenv("CHAVE_SENHA").toCharArray();
        KeyStore k = KeyStore.getInstance("PKCS12");
        try (InputStream in = new FileInputStream(a[0])) { k.load(in, pass); }
        String id = k.aliases().nextElement();
        ApkSigner.SignerConfig s = new ApkSigner.SignerConfig.Builder("helena", (PrivateKey) k.getKey(id, pass), Collections.singletonList((X509Certificate) k.getCertificate(id))).build();
        new ApkSigner.Builder(Collections.singletonList(s)).setInputApk(new File(a[1])).setOutputApk(new File(a[2])).setMinSdkVersion(26).build().sign();
    }
}
