import helena.convidada.*;
import java.io.*;
import java.net.*;
import java.nio.file.*;
import java.util.*;

/** Testa a ligação do aplicativo fora do Android, contra um computador principal de verdade: Teste codigo [vrm] */
public class Teste {
    static byte[] get(Pagina p, String path, String key) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(p.url() + path).openConnection();
        c.setReadTimeout(15000);
        if (key != null) c.setRequestProperty("Cookie", "x=1; k=" + key);
        if (c.getResponseCode() != 200) return ("" + c.getResponseCode()).getBytes();
        try (InputStream in = c.getInputStream()) { ByteArrayOutputStream b = new ByteArrayOutputStream(); byte[] x = new byte[65536]; for (int n; (n = in.read(x)) > 0; ) b.write(x, 0, n); return b.toByteArray(); }
    }
    static String wrong(String code, String from, String to) { return Base64.getUrlEncoder().encodeToString(new String(Base64.getUrlDecoder().decode(code)).replaceAll(from, to).getBytes()); }

    public static void main(String[] a) throws Exception {
        String code = a[0];
        Random r = new Random(1);
        short[] far = new short[Som.RATE], mic = new short[Som.FRAME], other = new short[Som.FRAME];
        for (int i = 0; i < far.length; i++) far[i] = (short) (r.nextGaussian() * 4000);
        for (int i = 0; i < mic.length; i++) { mic[i] = (short) (far[7000 + i] / 3 + r.nextGaussian() * 200); other[i] = (short) (r.nextGaussian() * 3000); }
        Som s = new Som();
        s.played(far, 0);
        long t0 = System.nanoTime();
        float same = s.likeness(mic);
        long ms = (System.nanoTime() - t0) / 1000000;
        System.out.printf("eco: igual %.2f, outra voz %.2f, %d ms%n", same, s.likeness(other), ms);
        Ligacao k = new Ligacao(code, "Echo");
        Pagina p = new Pagina(k);
        System.out.println("sem chave: " + new String(get(p, "", null)) + ", chave errada: " + new String(get(p, "", "abc")) + ", pagina: " + get(p, "?leve", p.key).length + ", personagem: " + get(p, "helena.vrm", p.key).length);
        Socket c = k.connect(false);
        DataInputStream in = new DataInputStream(new BufferedInputStream(c.getInputStream()));
        System.out.println("aceito: " + Ligacao.read(in).kind);
        Thread send = new Thread(() -> { try { while (true) { Ligacao.send(c.getOutputStream(), 'A', Som.packet(false, 0, new short[Som.FRAME])); Thread.sleep(80); } } catch (Exception e) { } });
        send.setDaemon(true); send.start();
        System.out.println("LIGADO"); System.out.flush();
        long end = System.currentTimeMillis() + 25000; int samples = 0, peak = 0;
        while (System.currentTimeMillis() < end) {
            Ligacao.Mensagem m = Ligacao.read(in);
            if (m.kind == 'V') { short[] x = Som.shorts(m.data, 4); samples += x.length; for (short v : x) peak = Math.max(peak, Math.abs(v)); }
            else if (m.kind == 'P' && samples > 20000) break;
        }
        System.out.println("voz: " + samples + " amostras, pico " + peak);
        try { Ligacao.read(new DataInputStream(new Ligacao(wrong(code, "\"s\": \"...", "\"s\": \"xyz"), "Echo").connect(false).getInputStream())); System.out.println("ERRO: aceitou"); }
        catch (Ligacao.Recusado e) { System.out.println("codigo errado: recusado"); }
        try { new Ligacao(wrong(code, "\"d\": \"[0-9a-f]{4}", "\"d\": \"0000"), "Echo").connect(false); System.out.println("ERRO: aceitou"); }
        catch (IOException e) { System.out.println("outro computador: recusado"); }
        for (String bad : new String[] { "", "abc", code.substring(0, 60) }) try { new Ligacao(bad, "Echo"); System.out.println("ERRO"); } catch (IllegalArgumentException e) { }
        System.exit(0);
    }
}
