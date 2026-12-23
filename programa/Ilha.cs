// A ilha: uma pílula no topo do monitor enquanto a tela da assistente está minimizada. O conteúdo vem de agent/ilha.py.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

class Ilha : Form
{
    static readonly Dictionary<string, Color> Colors = new Dictionary<string, Color> {
        { "espera", Color.FromArgb(0x8d, 0x95, 0xb5) }, { "ouvindo", Color.FromArgb(0x3d, 0xdc, 0x97) }, { "pensando", Color.FromArgb(0x5a, 0xa9, 0xff) },
        { "falando", Tema.Laranja }, { "mudo", Color.FromArgb(0xf0, 0x6a, 0x6a) }, { "jogo", Color.FromArgb(0xa7, 0x8b, 0xfa) } };
    static readonly float[] Rest = { .72f, .24f, .46f, .24f, .72f };       // as barras da logo
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    readonly Timer clock = new Timer { Interval = 33 };
    readonly Font bold = new Font("Segoe UI Semibold", 10f), plain = new Font("Segoe UI", 10f);
    string name = "Helena", state = "espera", text = "", drawn = "";
    float level, wide, tall, show, phase;
    float place = .5f;                                                    // centro da ilha, de 0 a 1 na largura do monitor
    int tick;
    static string Memory { get { return Path.Combine(Helena.Root, "dados", "ilha.txt"); } }
    static int Cursor_() { return Control.MousePosition.X; }
    IntPtr screen;                                                        // a janela da tela, quando minimizada

    public Ilha()
    {
        FormBorderStyle = FormBorderStyle.None; ShowInTaskbar = false; StartPosition = FormStartPosition.Manual; Text = "Ilha da assistente"; Cursor = Cursors.Hand;
        AccessibleName = Text; AccessibleDescription = "Mostra o que a assistente está fazendo. Clique para abrir a tela.";
        var menu = new ContextMenuStrip();
        menu.Items.Add("Abrir a tela", null, (s, e) => Open());
        menu.Items.Add("Esconder a ilha até reabrir a assistente", null, (s, e) => { clock.Stop(); Hide(); });
        ContextMenuStrip = menu;
        // arrastar move para os lados, e ela lembra; um clique abre a tela
        int from = 0; float began = 0; bool moved = false;
        MouseDown += (s, e) => { from = Cursor_(); began = place; moved = false; };
        MouseMove += (s, e) =>
        {
            if (e.Button != MouseButtons.Left || !moved && Math.Abs(Cursor_() - from) < Tema.Px(5)) return;
            moved = true; drawn = "";
            place = Math.Max(0, Math.Min(1, began + (Cursor_() - from) / (float)Screen.PrimaryScreen.WorkingArea.Width));
        };
        MouseUp += (s, e) =>
        {
            if (e.Button != MouseButtons.Left) return;
            if (!moved) { Open(); return; }
            try { Directory.CreateDirectory(Path.GetDirectoryName(Memory)); File.WriteAllText(Memory, place.ToString(CultureInfo.InvariantCulture)); } catch (IOException) { }
        };
        float saved;
        if (File.Exists(Memory) && float.TryParse(File.ReadAllText(Memory), NumberStyles.Float, CultureInfo.InvariantCulture, out saved)) place = Math.Max(0, Math.Min(1, saved));
        clock.Tick += (s, e) => Step();
        var h = Handle;                                                   // cria a janela sem mostrar
    }

    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { var p = base.CreateParams; p.ExStyle |= 0x80000 | 0x8000000 | 0x80 | 0x8; return p; } }   // transparente, não rouba o foco, fora do Alt+Tab, sempre no topo

    public void Feed(string line)
    {
        var x = json.Deserialize<Dictionary<string, object>>(line);
        name = (string)x["nome"]; state = (string)x["estado"]; text = (string)x["texto"]; level = Convert.ToSingle(x["nivel"]);
        if (!clock.Enabled && tick == 0) clock.Start();
    }

    public void Stop() { clock.Stop(); Hide(); }

    void Step()
    {
        if (tick++ % 8 == 0) screen = Busy() ? IntPtr.Zero : Find();
        bool on = screen != IntPtr.Zero;
        show += ((on ? 1 : 0) - show) * .28f;
        if (!on && show < .03f) { show = 0; drawn = ""; if (Visible) Hide(); return; }
        var size = Goal();
        if (wide == 0) { wide = Tema.Px(60); tall = size.Height; }
        wide += (size.Width - wide) * .3f; tall += (size.Height - tall) * .3f;
        bool moving = state == "pensando" || level > .01f;
        if (moving) phase += .22f;
        string now = state + text + name + Math.Round(wide) + "," + Math.Round(tall) + "," + Math.Round(show, 2) + (moving ? "" + phase + level : "");
        if (now == drawn) return;                                         // parada, não gasta nada
        drawn = now;
        if (!Visible) Show();
        Render();
    }

    Size Goal()
    {
        int edge = Tema.Px(16), bars = Tema.Px(40), h = Tema.Px(36);
        if (text == "") return new Size(Tema.Px(56), Tema.Px(28));        // parada: só as barras, para não cobrir nada
        int w = edge * 2 + bars + TextRenderer.MeasureText(name, bold).Width;
        var t = TextRenderer.MeasureText(text, plain);
        int max = Tema.Px(400);
        if (t.Width <= max) return new Size(w + t.Width + Tema.Px(8), h);
        return new Size(w + max + Tema.Px(8), Tema.Px(56));               // frase longa: duas linhas
    }

    void Render()
    {
        int pad = Tema.Px(10), w = (int)wide, h = (int)tall;
        var color = Colors.ContainsKey(state) ? Colors[state] : Colors["espera"];
        using (var bmp = new Bitmap(w + pad * 2, h + pad * 2, PixelFormat.Format32bppPArgb))
        {
            using (var g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias; g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
                for (int i = pad / 2; i > 0; i--)                         // sombra suave
                    using (var p = Pill(pad - i, pad - i + Tema.Px(2), w + i * 2, h + i * 2)) using (var b = new SolidBrush(Color.FromArgb(14, 0, 0, 0))) g.FillPath(b, p);
                using (var p = Pill(pad, pad, w, h))
                {
                    using (var b = new SolidBrush(Tema.Escuro)) g.FillPath(b, p);
                    using (var pen = new Pen(Color.FromArgb(state == "espera" ? 70 : 190, color), Tema.Px(1) * 1.5f)) g.DrawPath(pen, p);
                    g.SetClip(p);
                }
                float x = pad + Tema.Px(16), mid = pad + h / 2f, step = Tema.Px(6);
                using (var pen = new Pen(color, Tema.Px(3)) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    for (int i = 0; i < 5; i++)
                    {
                        float a = Rest[i];
                        if (state == "pensando") a = .3f + .35f * (1 + (float)Math.Sin(phase * 1.4f - i * .9f)) / 2;
                        else if (level > .01f) a = Math.Min(1, .22f + level * (.6f + .4f * (float)Math.Sin(phase * 2.3f + i * 1.9f)) * 1.1f);
                        float half = Tema.Px(9) * a;
                        g.DrawLine(pen, x + i * step, mid - half, x + i * step, mid + half);
                    }
                int left = (int)x + Tema.Px(38), nw = TextRenderer.MeasureText(name, bold).Width;
                using (var f = new StringFormat { LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisWord })
                using (var white = new SolidBrush(Color.White)) using (var soft = new SolidBrush(Color.FromArgb(0xd5, 0xd9, 0xec)))
                {
                    if (text != "" && wide > Tema.Px(100)) g.DrawString(name, bold, white, new RectangleF(left, pad, nw + Tema.Px(4), h), f);
                    float room = pad + w - Tema.Px(12) - left - nw;
                    if (text != "" && room > Tema.Px(20)) g.DrawString(text, plain, soft, new RectangleF(left + nw + Tema.Px(2), pad, room, h), f);
                }
            }
            var area = Screen.PrimaryScreen.WorkingArea;
            Put(bmp, Math.Max(area.Left - pad, Math.Min(area.Right + pad - bmp.Width, area.Left + (int)(area.Width * place) - bmp.Width / 2)), area.Top + Tema.Px(6) - pad - (int)((1 - show) * Tema.Px(30)), (byte)(255 * Math.Min(1, show)));
        }
    }

    static GraphicsPath Pill(float x, float y, float w, float h)
    {
        float d = Math.Min(h, Tema.Px(40)); var p = new GraphicsPath();
        p.AddArc(x, y, d, d, 180, 90); p.AddArc(x + w - d, y, d, d, 270, 90); p.AddArc(x + w - d, y + h - d, d, d, 0, 90); p.AddArc(x, y + h - d, d, d, 90, 90); p.CloseFigure();
        return p;
    }

    void Put(Bitmap bmp, int x, int y, byte alpha)
    {
        IntPtr dc = GetDC(IntPtr.Zero), mem = CreateCompatibleDC(dc), hb = bmp.GetHbitmap(Color.FromArgb(0)), old = SelectObject(mem, hb);
        var at = new Point(x, y); var zero = new Point(); var size = bmp.Size; var blend = new Blend { Alpha = alpha, Format = 1 };
        UpdateLayeredWindow(Handle, dc, ref at, ref size, mem, ref zero, 0, ref blend, 2);
        SelectObject(mem, old); DeleteObject(hb); DeleteDC(mem); ReleaseDC(IntPtr.Zero, dc);
    }

    // --- a janela da tela (Edge em modo aplicativo, com o nome da assistente no título)
    IntPtr Find()
    {
        IntPtr found = IntPtr.Zero; bool open = false;
        var b = new StringBuilder(256);
        EnumWindows((h, l) =>
        {
            if (!IsWindowVisible(h)) return true;
            b.Length = 0; GetClassName(h, b, 256);
            if (b.ToString() != "Chrome_WidgetWin_1") return true;
            b.Length = 0; GetWindowText(h, b, 256);
            if (b.ToString() != name) return true;
            if (IsIconic(h)) found = h; else open = true;
            return true;
        }, IntPtr.Zero);
        return open ? IntPtr.Zero : found;
    }

    void Open() { if (screen == IntPtr.Zero) return; ShowWindow(screen, 9); SetForegroundWindow(screen); }

    /// Jogo, vídeo ou apresentação em tela cheia: a ilha não atrapalha.
    static bool Busy() { int s; return SHQueryUserNotificationState(out s) == 0 && s >= 2 && s <= 4; }

    delegate bool Each(IntPtr h, IntPtr l);
    [StructLayout(LayoutKind.Sequential, Pack = 1)] struct Blend { public byte Op, Flags, Alpha, Format; }
    [DllImport("user32.dll")] static extern bool EnumWindows(Each f, IntPtr l);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h, IntPtr dst, ref Point at, ref Size size, IntPtr src, ref Point from, int key, ref Blend b, int flags);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr h);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr h, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr o);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr o);
    [DllImport("shell32.dll")] static extern int SHQueryUserNotificationState(out int s);
}
