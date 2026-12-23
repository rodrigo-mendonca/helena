package helena.convidada;

import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.media.*;
import android.media.audiofx.*;
import android.net.wifi.WifiManager;
import android.os.*;
import java.io.*;
import java.util.concurrent.*;
import javax.net.ssl.SSLSocket;

/** Fica ligado enquanto o aplicativo estiver em uso: manda o microfone ao principal e toca a voz dela. */
public final class Escuta extends Service {
    static volatile Pagina page;
    static volatile String state = "";
    private static final int VOICE = 24000;
    private volatile boolean alive;
    private volatile SSLSocket live;
    private Thread loop;
    private final Som sound = new Som();
    private final LinkedBlockingQueue<short[]> play = new LinkedBlockingQueue<>();
    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int id) {
        NotificationManager nm = getSystemService(NotificationManager.class);
        nm.createNotificationChannel(new NotificationChannel("som", "Microfone ligado", NotificationManager.IMPORTANCE_LOW));
        Notification n = new Notification.Builder(this, "som").setSmallIcon(R.drawable.icone).setContentTitle("Helena está ouvindo")
            .setContentText("O som vai só para o computador principal.").setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Tela.class), PendingIntent.FLAG_IMMUTABLE)).build();
        if (Build.VERSION.SDK_INT >= 30) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE); else startForeground(1, n);
        if (loop == null) {
            Ligacao link = Convite.load(this);
            if (link == null) { stopSelf(); return START_NOT_STICKY; }
            alive = true;
            wake = getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "helena:som");
            wifi = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "helena:som");
            wake.acquire();
            wifi.acquire();
            try { page = new Pagina(link); } catch (IOException e) { state = "Não consegui abrir a tela: " + e.getMessage(); }
            loop = new Thread(() -> run(link), "ligacao");
            loop.start();
            new Thread(this::speak, "voz").start();
        }
        return START_STICKY;
    }

    @Override public void onDestroy() {
        alive = false;
        final SSLSocket s = live;
        new Thread(() -> shut(s)).start();             // o Android proíbe usar a rede nesta thread, até para fechar
        if (page != null) { page.close(); page = null; }
        if (wake != null && wake.isHeld()) wake.release();
        if (wifi != null && wifi.isHeld()) wifi.release();
    }

    private static void shut(Closeable x) { if (x != null) try { x.close(); } catch (IOException e) { } }

    private void run(Ligacao link) {
        while (alive) {
            Thread mic = null;
            try (SSLSocket s = link.connect(false)) {
                live = s;
                DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 65536));
                while (alive) {
                    Ligacao.Mensagem m = Ligacao.read(in);
                    if (mic == null) {                 // a primeira resposta confirma que o código foi aceito
                        state = "";
                        final boolean far = m.data.length > 0 && m.data[0] == 'R';     // o principal sabe tirar o eco
                        mic = new Thread(() -> listen(s, far), "microfone");
                        mic.start();
                    }
                    if (m.kind == 'V' && m.data.length > 4) {
                        int rate = java.nio.ByteBuffer.wrap(m.data).order(java.nio.ByteOrder.LITTLE_ENDIAN).getInt();
                        if (rate >= 8000 && rate <= 48000) play.add(Som.fit(Som.shorts(m.data, 4), rate, VOICE));
                    } else if (m.kind == 'X') { play.clear(); cut = true; }
                }
            } catch (Ligacao.Recusado e) { state = "O código não vale mais. Pegue outro no computador principal."; }
            catch (IOException e) { if (!state.startsWith("Não consegui usar o microfone")) state = "Procurando o computador principal..."; }
            live = null;
            play.clear();
            if (mic != null) try { mic.join(2000); } catch (InterruptedException e) { return; }
            SystemClock.sleep(3000);
        }
    }

    private volatile boolean cut;

    /** Toca em pedaços de 20 ms, para calar na hora quando a pessoa interrompe. */
    private void speak() {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
        AudioFormat f = new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(VOICE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build();
        AudioTrack t = new AudioTrack.Builder().setAudioFormat(f).setTransferMode(AudioTrack.MODE_STREAM)
            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setBufferSizeInBytes(Math.max(AudioTrack.getMinBufferSize(VOICE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT), VOICE / 5)).build();
        t.play();
        while (alive) {
            short[] x;
            try { x = play.poll(300, TimeUnit.MILLISECONDS); } catch (InterruptedException e) { break; }
            if (cut) { cut = false; t.pause(); t.flush(); t.play(); if (x != null && play.isEmpty()) x = null; }
            if (x == null) continue;
            for (int i = 0; i < x.length && !cut && alive; i += VOICE / 50) {
                int n = Math.min(VOICE / 50, x.length - i);
                short[] part = java.util.Arrays.copyOfRange(x, i, i + n);
                t.write(part, 0, n);
                sound.played(Som.fit(part, VOICE, Som.RATE), SystemClock.elapsedRealtime());
            }
        }
        t.release();
    }

    /** far: manda o som sem tratamento e o que tocou junto. O cancelador do Android distorce a voz e, fora de ligações, deixa o eco passar. */
    private void listen(SSLSocket s, boolean far) {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
        boolean cancel = !far && AcousticEchoCanceler.isAvailable();
        AudioRecord r = null;
        AcousticEchoCanceler echo = null;
        try {
            int size = Math.max(AudioRecord.getMinBufferSize(Som.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT), Som.FRAME * 8);
            r = new AudioRecord(cancel ? MediaRecorder.AudioSource.VOICE_COMMUNICATION : MediaRecorder.AudioSource.VOICE_RECOGNITION, Som.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, size);
            if (r.getState() != AudioRecord.STATE_INITIALIZED) throw new IOException("ocupado ou sem permissão");
            if (cancel && (echo = AcousticEchoCanceler.create(r.getAudioSessionId())) != null) echo.setEnabled(true);
            r.startRecording();
            short[] x = new short[Som.FRAME];
            while (alive && !s.isClosed()) {
                int n = r.read(x, 0, x.length);
                if (n != x.length) throw new IOException("parou de responder (" + n + ")");
                long now = SystemClock.elapsedRealtime();
                boolean talk = sound.talking(now);
                float like = talk ? sound.likeness(x) : 0;
                try { Ligacao.send(s.getOutputStream(), far ? 'R' : 'A', far ? Som.packet(talk, like, x, sound.behind(x.length, now)) : Som.packet(talk, like, x)); }
                catch (IOException e) { return; }        // a ligação caiu: quem reconecta é run()
            }
        } catch (IOException | RuntimeException e) { state = "Não consegui usar o microfone: " + e.getMessage(); shut(s); }
        finally {
            if (echo != null) echo.release();
            if (r != null) r.release();
        }
    }
}
