package helena.convidada;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.concurrent.*;
import javax.net.ssl.SSLSocket;

/** A página da Helena dentro do aparelho: cada pedido segue por uma conexão cifrada até o principal.
 *  Outro aplicativo do aparelho não consegue ler a conversa: só atende quem traz a chave que a nossa tela recebeu. */
public final class Pagina implements Closeable {
    static final String WAIT = "<!doctype html><meta charset=utf-8><meta http-equiv=refresh content=4><title>Helena</title>"
        + "<body style=\"margin:0;height:100vh;display:grid;place-items:center;background:#1b2140;color:#fff;font:20px sans-serif;text-align:center\">"
        + "<div><b>Procurando a Helena...</b><p style=\"color:#aeb6dc\">Confira se o computador principal está ligado e na mesma rede.</p></div>";
    public final String key;
    private final ServerSocket server;
    private final Ligacao link;
    private final ExecutorService pool = Executors.newCachedThreadPool(r -> { Thread t = new Thread(r, "pagina"); t.setDaemon(true); return t; });

    public Pagina(Ligacao link) throws IOException {
        this.link = link;
        byte[] k = new byte[24];
        new SecureRandom().nextBytes(k);
        key = java.util.Base64.getUrlEncoder().withoutPadding().encodeToString(k);
        server = new ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"));
        pool.execute(this::accept);
    }

    public String url() { return "http://127.0.0.1:" + server.getLocalPort() + "/"; }

    private void accept() {
        while (!server.isClosed()) {
            try {
                Socket c = server.accept();
                pool.execute(() -> serve(c));
            } catch (IOException e) { return; }
        }
    }

    private void serve(Socket c) {
        SSLSocket s = null;
        try {
            c.setSoTimeout(90000);
            InputStream in = c.getInputStream();
            byte[] head = head(in);
            String text = new String(head, StandardCharsets.ISO_8859_1);
            if (!allowed(text)) { reply(c, "403 -", ""); return; }
            try { s = link.connect(true); }
            catch (IOException e) {
                if (text.startsWith("GET / ") || text.startsWith("GET /?")) reply(c, "503 -", WAIT);     // o resto, a página tenta de novo sozinha
                return;
            }
            final SSLSocket t = s;
            t.getOutputStream().write(head);
            t.getOutputStream().flush();
            pool.execute(() -> { try { copy(t.getInputStream(), c.getOutputStream()); } catch (IOException e) { } finally { close(c); close(t); } });
            copy(in, t.getOutputStream());
        } catch (IOException e) {
        } finally { close(c); if (s != null) close(s); }
    }

    boolean allowed(String head) {
        for (String line : head.split("\r\n"))
            if (line.regionMatches(true, 0, "cookie:", 0, 7))
                for (String x : line.substring(7).split(";"))
                    if (MessageDigest.isEqual(x.trim().getBytes(StandardCharsets.ISO_8859_1), ("k=" + key).getBytes(StandardCharsets.ISO_8859_1))) return true;
        return false;
    }

    private static byte[] head(InputStream in) throws IOException {
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        byte[] x = new byte[8192];
        while (b.size() < 65536) {
            int n = in.read(x);
            if (n < 0) throw new EOFException();
            b.write(x, 0, n);
            if (b.toString("ISO-8859-1").contains("\r\n\r\n")) return b.toByteArray();
        }
        throw new IOException("pedido grande demais");
    }

    private static void reply(Socket c, String status, String page) throws IOException {
        byte[] b = page.getBytes(StandardCharsets.UTF_8);
        OutputStream o = c.getOutputStream();
        o.write(("HTTP/1.1 " + status + "\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Length: " + b.length + "\r\n\r\n").getBytes(StandardCharsets.ISO_8859_1));
        o.write(b);
        o.flush();
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] b = new byte[65536];
        for (int n; (n = in.read(b)) >= 0; ) { out.write(b, 0, n); out.flush(); }
    }

    private static void close(Closeable x) { try { x.close(); } catch (IOException e) { } }

    @Override public void close() { close(server); pool.shutdownNow(); }
}
