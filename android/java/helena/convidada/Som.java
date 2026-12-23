package helena.convidada;

import java.nio.*;

/** Contas de som, em Java puro. As mesmas de satelite/helena_sala.py. */
public final class Som {
    public static final int RATE = 16000, FRAME = 1280;      // 80 ms
    private static final int N = 1 << 15;
    private final float[] ref = new float[RATE];              // último 1 s tocado
    private long until;
    private final short[] far = new short[8 * RATE];          // o que tocou, indexado pelo relógio: o atraso caixa -> microfone fica constante
    private long w, r;

    /** Guarda o que saiu na caixa, já a 16 kHz. */
    public synchronized void played(short[] x, long now) {
        int n = Math.min(x.length, ref.length);
        System.arraycopy(ref, n, ref, 0, ref.length - n);
        for (int i = 0; i < n; i++) ref[ref.length - n + i] = x[x.length - n + i];
        w = Math.max(w, now * RATE / 1000);
        for (short v : x) far[(int) (w++ % far.length)] = v;
        until = now + 450;                                    // a caixa do Android soa um pouco depois
    }

    /** O que tocou durante estes quadros do microfone, para o principal tirar o eco. */
    public synchronized short[] behind(int n, long now) {
        long start = now * RATE / 1000 - n;
        if (Math.abs(start - r) > RATE / 20) r = start;       // contínuo; só realinha se desviar mais de 50 ms
        short[] o = new short[n];
        for (int i = 0; i < n; i++, r++) { int at = (int) (r % far.length); o[i] = far[at]; far[at] = 0; }
        return o;
    }

    public synchronized boolean talking(long now) { return now < until; }

    /** De 0 a 1: quanto o microfone se parece com o que está tocando, em qualquer atraso do último segundo. */
    public float likeness(short[] mic) {
        float[] r;
        synchronized (this) { r = ref.clone(); }
        int m = mic.length - 1, k = r.length - 1;
        double[] ar = new double[N], ai = new double[N], br = new double[N], bi = new double[N], sum = new double[k + 1];
        double size = 0;
        for (int i = 0; i < k; i++) { ar[i] = r[i + 1] - r[i]; sum[i + 1] = sum[i] + ar[i] * ar[i]; }
        for (int i = 0; i < m; i++) { br[i] = mic[i + 1] - mic[i]; size += br[i] * br[i]; }
        size = Math.sqrt(size) + 1;
        fft(ar, ai, false);
        fft(br, bi, false);
        for (int i = 0; i < N; i++) {
            double x = ar[i] * br[i] + ai[i] * bi[i], y = ai[i] * br[i] - ar[i] * bi[i];
            ar[i] = x; ai[i] = y;
        }
        fft(ar, ai, true);
        double best = 0;
        for (int i = 0; i < k - m; i++) best = Math.max(best, Math.abs(ar[i]) / N / (Math.sqrt(Math.max(sum[i + m] - sum[i], 1)) * size));
        return (float) best;
    }

    static void fft(double[] a, double[] b, boolean back) {
        int n = a.length;
        for (int i = 1, j = 0; i < n; i++) {
            int bit = n >> 1;
            for (; (j & bit) != 0; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) { double t = a[i]; a[i] = a[j]; a[j] = t; t = b[i]; b[i] = b[j]; b[j] = t; }
        }
        for (int len = 2; len <= n; len <<= 1) {
            double w = 2 * Math.PI / len * (back ? 1 : -1);
            int h = len / 2;
            for (int k = 0; k < h; k++) {
                double c = Math.cos(w * k), s = Math.sin(w * k);
                for (int i = k; i < n; i += len) {
                    int j = i + h;
                    double x = a[j] * c - b[j] * s, y = a[j] * s + b[j] * c;
                    a[j] = a[i] - x; b[j] = b[i] - y;
                    a[i] += x; b[i] += y;
                }
            }
        }
    }

    public static short[] fit(short[] x, int from, int to) {
        if (from == to) return x;
        short[] o = new short[(int) Math.round((double) x.length * to / from)];
        for (int i = 0; i < o.length; i++) {
            double p = (double) i * from / to;
            int j = Math.min((int) p, x.length - 1), k = Math.min(j + 1, x.length - 1);
            o[i] = (short) (x[j] + (x[k] - x[j]) * (p - j));
        }
        return o;
    }

    public static short[] shorts(byte[] b, int skip) {
        short[] x = new short[(b.length - skip) / 2];
        ByteBuffer.wrap(b, skip, x.length * 2).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer().get(x);
        return x;
    }

    /** As mensagens "A" (está tocando?, semelhança, som) e "R" (com o que tocou no mesmo instante). */
    public static byte[] packet(boolean talk, float like, short[]... parts) {
        ByteBuffer b = ByteBuffer.allocate(5 + parts.length * parts[0].length * 2).order(ByteOrder.LITTLE_ENDIAN);
        b.put((byte) (talk ? 1 : 0)).putFloat(like);
        for (short[] x : parts) for (short v : x) b.putShort(v);
        return b.array();
    }
}
