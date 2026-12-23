package helena.convidada;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.text.InputType;
import android.view.*;
import android.webkit.*;
import android.widget.*;

/** Mostra a Helena em tela cheia. Na primeira vez, pede o código do computador principal. */
public final class Tela extends Activity {
    private static final int DARK = 0xff1b2140, ORANGE = 0xffffb347, SOFT = 0xffaeb6dc;
    private final Handler hand = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private WebView web;
    private TextView note;
    private String shown;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        root = new FrameLayout(this);
        root.setBackgroundColor(DARK);
        setContentView(root);
        if (!invited(getIntent())) begin();
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); invited(i); }

    /** Um código que chega de fora (link ou cabo) nunca vale sem a pessoa confirmar: ele decide para onde vai o microfone. */
    private boolean invited(Intent i) {
        Uri u = i == null ? null : i.getData();
        String code = u != null && "helena".equals(u.getScheme()) ? u.getLastPathSegment() : i == null ? null : i.getStringExtra("codigo");
        if (code == null) return false;
        String room = u != null && u.isHierarchical() ? u.getQueryParameter("sala") : i.getStringExtra("sala");
        setIntent(new Intent());
        try {
            Ligacao k = new Ligacao(code, room == null || room.isEmpty() ? "Sala" : room);
            form(code, k.room, "Chegou um código para ligar este aparelho ao computador " + k.host() + ". Só continue se foi você quem enviou.");
        } catch (IllegalArgumentException e) { form(code, room, e.getMessage()); }
        return true;
    }

    private void begin() {
        if (Convite.load(this) == null) { form("", "", null); return; }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(Build.VERSION.SDK_INT >= 33 ? new String[] { Manifest.permission.RECORD_AUDIO, "android.permission.POST_NOTIFICATIONS" } : new String[] { Manifest.permission.RECORD_AUDIO }, 1);
            return;
        }
        startForegroundService(new Intent(this, Escuta.class));
        page();
    }

    @Override public void onRequestPermissionsResult(int code, String[] what, int[] ok) {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) { begin(); return; }
        root.removeAllViews();
        LinearLayout p = column();
        p.addView(text("Sem o microfone, ela não ouve", 22, Color.WHITE, true));
        p.addView(text("Libere o microfone para a Helena nas permissões do Android. O som vai só para o seu computador.", 16, SOFT, false));
        p.addView(button("Tentar de novo", true, v -> begin()));
        p.addView(button("Abrir as permissões", false, v -> startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null)))));
        root.addView(p);
    }

    // --- a página
    private void page() {
        root.removeAllViews();
        if (web != null) web.destroy();
        shown = null;
        web = new WebView(this);
        web.setBackgroundColor(DARK);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return shown == null || !r.getUrl().toString().startsWith(shown); }     // só a página dela
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { hand.post(() -> page()); return true; }     // faltou memória: abre de novo
        });
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        note = text("", 14, Color.WHITE, false);
        note.setBackground(round(0xdd0b0f24));
        note.setPadding(px(14), px(8), px(14), px(8));
        note.setVisibility(View.GONE);
        FrameLayout.LayoutParams at = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        at.bottomMargin = px(12);
        root.addView(note, at);
        TextView more = text("⋮", 24, SOFT, true);
        more.setGravity(Gravity.CENTER);
        more.setContentDescription("Opções");
        more.setOnClickListener(this::menu);
        root.addView(more, new FrameLayout.LayoutParams(px(48), px(48), Gravity.TOP | Gravity.START));
        hand.removeCallbacks(watch);
        watch.run();
        android.content.pm.PackageInfo v = WebView.getCurrentWebViewPackage();
        String n = v == null ? "" : v.versionName.split("\\.")[0];
        if (n.matches("\\d+") && Integer.parseInt(n) < 94)
            Toast.makeText(this, "O navegador interno deste aparelho é antigo (versão " + n + "). Para vê-la em 3D, atualize o Android System WebView. A conversa funciona.", Toast.LENGTH_LONG).show();
    }

    private final Runnable watch = new Runnable() {
        @Override public void run() {
            Pagina p = Escuta.page;
            if (web == null || isDestroyed()) return;
            if (p != null && !p.url().equals(shown)) {
                shown = p.url();
                CookieManager.getInstance().setCookie(shown, "k=" + p.key + "; HttpOnly; SameSite=Strict; Path=/");
                web.loadUrl(shown + (small() ? "?leve" : ""));
            }
            String s = Escuta.state;
            note.setText(s);
            note.setVisibility(s.isEmpty() ? View.GONE : View.VISIBLE);
            hand.postDelayed(this, 700);
        }
    };

    /** Pouca memória, como nos Echo Show: pede a página leve. */
    private boolean small() {
        ActivityManager.MemoryInfo m = new ActivityManager.MemoryInfo();
        getSystemService(ActivityManager.class).getMemoryInfo(m);
        return m.totalMem < 2600L << 20;
    }

    private void menu(View at) {
        PopupMenu m = new PopupMenu(this, at);
        ComponentName home = new ComponentName(this, "helena.convidada.Inicio");
        boolean on = getPackageManager().getComponentEnabledSetting(home) == PackageManager.COMPONENT_ENABLED_STATE_ENABLED;
        m.getMenu().add("Trocar o código ou o cômodo").setOnMenuItemClickListener(i -> { android.content.SharedPreferences p = Convite.prefs(this); form(p.getString("codigo", ""), p.getString("sala", ""), null); return true; });
        m.getMenu().add("Abrir ao ligar o aparelho").setCheckable(true).setChecked(on).setOnMenuItemClickListener(i -> {
            getPackageManager().setComponentEnabledSetting(home, on ? PackageManager.COMPONENT_ENABLED_STATE_DISABLED : PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP);
            if (!on) try { startActivity(new Intent(android.provider.Settings.ACTION_HOME_SETTINGS)); Toast.makeText(this, "Escolha a Helena como tela inicial.", Toast.LENGTH_LONG).show(); } catch (ActivityNotFoundException e) { }
            return true;
        });
        m.getMenu().add("Tornar assistente padrão").setOnMenuItemClickListener(i -> {
            try { startActivity(new Intent(android.provider.Settings.ACTION_VOICE_INPUT_SETTINGS)); Toast.makeText(this, "Em aplicativo de assistência, escolha a Helena.", Toast.LENGTH_LONG).show(); } catch (ActivityNotFoundException e) { }
            return true;
        });
        m.getMenu().add("Ajustes do Android").setOnMenuItemClickListener(i -> { startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS)); return true; });
        m.getMenu().add("Desligar a Helena").setOnMenuItemClickListener(i -> { stopService(new Intent(this, Escuta.class)); finishAndRemoveTask(); return true; });
        m.show();
    }

    // --- o código
    private void form(String code, String room, String warn) {
        hand.removeCallbacks(watch);
        root.removeAllViews();
        LinearLayout p = column();
        p.addView(text("Ligar à Helena", 24, Color.WHITE, true));
        p.addView(text(warn != null ? warn : "No computador principal: ícone da Helena > Conectar outro aparelho... Copie o código para cá.", 16, warn != null ? ORANGE : SOFT, false));
        EditText c = field("Código", code), r = field("Cômodo, como no Home Assistant", room);
        c.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        p.addView(c);
        p.addView(r);
        p.addView(button("Conectar", true, v -> {
            try { new Ligacao(c.getText().toString(), r.getText().toString()); }
            catch (IllegalArgumentException e) { Toast.makeText(this, e.getMessage(), Toast.LENGTH_LONG).show(); return; }
            Convite.save(this, c.getText().toString(), r.getText().toString());
            stopService(new Intent(this, Escuta.class));
            root.removeAllViews();
            hand.postDelayed(this::begin, 600);         // dá tempo de a ligação antiga fechar
        }));
        if (Convite.load(this) != null) p.addView(button("Cancelar", false, v -> begin()));
        ScrollView s = new ScrollView(this);
        s.addView(p);
        root.addView(s, new FrameLayout.LayoutParams(-1, -1));
    }

    // --- peças
    private int px(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }

    private GradientDrawable round(int color) { GradientDrawable g = new GradientDrawable(); g.setColor(color); g.setCornerRadius(px(14)); return g; }

    private LinearLayout column() {
        LinearLayout p = new LinearLayout(this);
        p.setOrientation(LinearLayout.VERTICAL);
        p.setPadding(px(32), px(24), px(32), px(24));
        return p;
    }

    private TextView text(String s, int size, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setPadding(0, 0, 0, px(10));
        return t;
    }

    private EditText field(String hint, String value) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setContentDescription(hint);
        e.setText(value);
        e.setSingleLine(true);
        e.setTextColor(DARK);
        e.setHintTextColor(0xff5a6080);
        e.setBackground(round(Color.WHITE));
        e.setPadding(px(14), px(12), px(14), px(12));
        LinearLayout.LayoutParams l = new LinearLayout.LayoutParams(-1, -2);
        l.bottomMargin = px(12);
        e.setLayoutParams(l);
        return e;
    }

    private Button button(String s, boolean main, View.OnClickListener go) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(17);
        b.setTextColor(DARK);
        b.setBackground(round(main ? ORANGE : Color.WHITE));
        LinearLayout.LayoutParams l = new LinearLayout.LayoutParams(-1, px(52));
        l.bottomMargin = px(10);
        b.setLayoutParams(l);
        b.setOnClickListener(go);
        return b;
    }

    @Override public void onWindowFocusChanged(boolean on) {
        super.onWindowFocusChanged(on);
        if (on) getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    @Override public void onBackPressed() { }              // é um painel: voltar não fecha

    @Override protected void onDestroy() { hand.removeCallbacksAndMessages(null); if (web != null) { web.destroy(); web = null; } super.onDestroy(); }
}
