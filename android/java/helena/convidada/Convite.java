package helena.convidada;

import android.content.*;

/** O código e o cômodo, guardados só na área privada do aplicativo (fora do backup do Android). */
final class Convite {
    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("convite", Context.MODE_PRIVATE); }

    static Ligacao load(Context c) {
        SharedPreferences p = prefs(c);
        try { return p.contains("codigo") ? new Ligacao(p.getString("codigo", ""), p.getString("sala", "")) : null; }
        catch (IllegalArgumentException e) { return null; }
    }

    static void save(Context c, String code, String room) { prefs(c).edit().putString("codigo", code.replaceAll("\\s+", "")).putString("sala", room.trim()).commit(); }
}
