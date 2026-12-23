package helena.convidada;

import java.io.*;
import java.net.*;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.*;
import java.util.*;
import java.util.regex.*;
import javax.net.ssl.*;

/** A ligação cifrada com o computador principal (agent/rooms.py). Java puro: também roda fora do Android, nos testes. */
public final class Ligacao {
    /** O principal recusou o código. */
    public static final class Recusado extends IOException { Recusado() { super("o código não vale mais; pegue outro no computador principal"); } }

    static final int MAX = 1 << 22;
    public final String room, secret, print;
    public final int port;
    private final Deque<String> hosts = new ArrayDeque<>();

    public Ligacao(String code, String room) {
        String j;
        try { j = new String(Base64.getUrlDecoder().decode(code.replaceAll("\\s+", "")), StandardCharsets.UTF_8); }
        catch (IllegalArgumentException e) { throw new IllegalArgumentException("Esse código não está completo."); }
        secret = field(j, "\"s\":\\s*\"([^\"\\\\]+)\"");
        print = field(j, "\"d\":\\s*\"([0-9a-f]{64})\"");
        port = Integer.parseInt(field(j, "\"p\":\\s*(\\d{1,5})"));
        Matcher m = Pattern.compile("\"([\\w.:-]+)\"").matcher(field(j, "\"h\":\\s*\\[([^\\]]*)\\]"));
        while (m.find()) hosts.add(m.group(1));
        this.room = room.replaceAll("[\"\\\\\\p{Cntrl}]", "").trim();
        if (hosts.isEmpty() || port < 1 || port > 65535) throw new IllegalArgumentException("Esse código não está completo.");
        if (this.room.isEmpty()) throw new IllegalArgumentException("Diga em que cômodo fica este aparelho.");
    }

    private static String field(String j, String rx) {
        Matcher m = Pattern.compile(rx).matcher(j);
        if (!m.find()) throw new IllegalArgumentException("Esse código não está completo.");
        return m.group(1);
    }

    public synchronized String host() { return hosts.peek(); }

    private synchronized void failed(String h) { if (h.equals(hosts.peek())) hosts.add(hosts.poll()); }     // da próxima vez, tenta o outro endereço

    /** screen: uma conexão para um pedido da página; senão, a do som. */
    public SSLSocket connect(boolean screen) throws IOException {
        String h = host();
        Socket raw = new Socket();
        try {
            raw.connect(new InetSocketAddress(h, port), screen ? 2500 : 5000);
            raw.setTcpNoDelay(true);
            raw.setSoTimeout(screen ? 90000 : 12000);
            SSLSocket s = (SSLSocket) context().getSocketFactory().createSocket(raw, h, port, true);
            s.startHandshake();
            byte[] hello = ("{\"sala\":\"" + room + "\",\"senha\":\"" + secret + "\"" + (screen ? ",\"tela\":true" : "") + "}").getBytes(StandardCharsets.UTF_8);
            send(s.getOutputStream(), 'H', hello);
            return s;
        } catch (IOException | RuntimeException e) {
            try { raw.close(); } catch (IOException x) { }
            failed(h);
            throw e instanceof IOException ? (IOException) e : new IOException(e);
        } catch (GeneralSecurityException e) { raw.close(); throw new IOException(e); }
    }

    /** O certificado é próprio: em vez de uma autoridade, vale a impressão digital que veio no código. */
    private SSLContext context() throws GeneralSecurityException {
        SSLContext c = SSLContext.getInstance("TLS");
        c.init(null, new TrustManager[] { new X509TrustManager() {
            public void checkClientTrusted(X509Certificate[] a, String b) throws CertificateException { throw new CertificateException(); }
            public X509Certificate[] getAcceptedIssuers() { return new X509Certificate[0]; }
            public void checkServerTrusted(X509Certificate[] a, String b) throws CertificateException {
                try {
                    StringBuilder x = new StringBuilder();
                    for (byte v : MessageDigest.getInstance("SHA-256").digest(a[0].getEncoded())) x.append(String.format("%02x", v));
                    if (!MessageDigest.isEqual(x.toString().getBytes(), print.getBytes())) throw new CertificateException("quem respondeu não é a Helena deste código");
                } catch (NoSuchAlgorithmException e) { throw new CertificateException(e); }
            }
        } }, null);
        return c;
    }

    // --- mensagens: 1 letra + tamanho (uint32) + dados
    public static void send(OutputStream o, char kind, byte[] data) throws IOException {
        byte[] b = ByteBuffer.allocate(5 + data.length).order(ByteOrder.LITTLE_ENDIAN).put((byte) kind).putInt(data.length).put(data).array();
        o.write(b);
        o.flush();
    }

    public static final class Mensagem { public char kind; public byte[] data; }

    public static Mensagem read(DataInputStream in) throws IOException {
        Mensagem m = new Mensagem();
        m.kind = (char) in.readUnsignedByte();
        int n = Integer.reverseBytes(in.readInt());
        if (n < 0 || n > MAX) throw new IOException("mensagem grande demais");
        in.readFully(m.data = new byte[n]);
        if (m.kind == 'N') throw new Recusado();
        return m;
    }
}
