// Computador convidado: só mostra a assistente e empresta microfone e som. Quem processa tudo é o computador principal.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

/// Pede o código do computador principal e o cômodo; grava em convidado.json.
class Convite : Form
{
    readonly TextBox code = new TextBox { Multiline = true, Width = Tema.Px(590), Height = Tema.Px(110), AccessibleName = "Código" }, room = new TextBox { Width = Tema.Px(300), AccessibleName = "Cômodo" };
    readonly CheckBox webcam = new CheckBox { Text = "Ela pode usar a webcam deste computador, quando alguém da casa pedir", Checked = true, AutoSize = true, Font = Tema.Normal, ForeColor = Tema.Escuro, Margin = new Padding(0, Tema.Px(14), 0, 0) };

    static string Saved { get { return Path.Combine(Helena.Root, "convidado.json"); } }
    public static bool Exists { get { return File.Exists(Saved); } }

    public static bool Ask(IWin32Window over)
    {
        using (var f = new Convite()) return (over == null ? f.ShowDialog() : f.ShowDialog(over)) == DialogResult.OK;
    }

    Convite()
    {
        Tema.Vestir(this, "Ligar ao computador principal", 680, 520);
        var p = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown, WrapContents = false, Padding = new Padding(Tema.Px(24), Tema.Px(12), Tema.Px(24), 0) };
        p.Controls.Add(Line("Código", true));
        p.Controls.Add(Line("No computador principal: ícone da assistente perto do relógio > Conectar outro aparelho... Copie o código e cole aqui.", false));
        p.Controls.Add(code);
        p.Controls.Add(Line("Em que cômodo fica este computador?", true));
        p.Controls.Add(Line("Use o nome da área no Home Assistant, como Quarto. Cada aparelho precisa de um nome diferente.", false));
        p.Controls.Add(room);
        p.Controls.Add(webcam);
        var foot = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = Tema.Px(58), FlowDirection = FlowDirection.RightToLeft, Padding = new Padding(0, 0, Tema.Px(18), 0) };
        Button ok = Tema.Botao("Conectar", true), no = Tema.Botao("Cancelar", false);
        no.DialogResult = DialogResult.Cancel;
        ok.Click += (s, e) => Save();
        foot.Controls.Add(ok); foot.Controls.Add(no);
        Controls.Add(p); Controls.Add(foot); p.BringToFront();
        CancelButton = no;
        if (Exists)
            try
            {
                var old = new JavaScriptSerializer().Deserialize<Dictionary<string, string>>(File.ReadAllText(Saved));
                code.Text = old["codigo"]; room.Text = old["sala"];
                webcam.Checked = !old.ContainsKey("webcam") || old["webcam"] != "nao";
            }
            catch (Exception) { }                                 // arquivo estragado: a pessoa digita de novo
    }

    static Label Line(string s, bool head)
    {
        return new Label { Text = s, AutoSize = true, MaximumSize = new Size(Tema.Px(620), 0), Font = head ? Tema.Grande : Tema.Normal, ForeColor = head ? Tema.Escuro : Tema.Suave, Margin = new Padding(0, Tema.Px(head ? 12 : 2), 0, Tema.Px(4)) };
    }

    void Save()
    {
        string c = string.Join("", code.Text.Split((char[])null, StringSplitOptions.RemoveEmptyEntries)), r = room.Text.Trim();
        Dictionary<string, object> d;
        try
        {
            string b = c.Replace('-', '+').Replace('_', '/');
            d = new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(Encoding.UTF8.GetString(Convert.FromBase64String(b.PadRight((b.Length + 3) / 4 * 4, '='))));
            if (d == null || !d.ContainsKey("h") || !d.ContainsKey("p") || !d.ContainsKey("s") || !d.ContainsKey("d")) throw new FormatException();
        }
        catch (Exception) { Helena.Tell("Esse código não está completo. Copie a linha inteira."); code.Focus(); return; }
        if (r == "") { Helena.Tell("Diga em que cômodo fica este computador."); room.Focus(); return; }
        Cursor = Cursors.WaitCursor;
        bool found = false;
        foreach (object h in (System.Collections.IEnumerable)d["h"]) if (found = Reach((string)h, Convert.ToInt32(d["p"]))) break;
        Cursor = Cursors.Default;
        if (!found && !Helena.Ask("Não encontrei o computador principal. Confira se ele está ligado, com a assistente aberta, e na mesma rede.\n\nGravar assim mesmo?")) return;
        Directory.CreateDirectory(Helena.Root);
        File.WriteAllText(Saved, new JavaScriptSerializer().Serialize(new Dictionary<string, string> { { "codigo", c }, { "sala", r }, { "webcam", webcam.Checked ? "sim" : "nao" } }), new UTF8Encoding(false));
        DialogResult = DialogResult.OK;
    }

    static bool Reach(string host, int port)
    {
        try { using (var t = new TcpClient()) return t.ConnectAsync(host, port).Wait(3000) && t.Connected; }
        catch (Exception) { return false; }
    }
}

/// Ícone perto do relógio e a tela, no computador convidado.
class Convidado : IDisposable
{
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string kind, string title);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int how);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

    static string UrlFile { get { return Path.Combine(Helena.Root, "tela.txt"); } }
    readonly NotifyIcon icon;
    readonly Mutex alive;
    readonly EventWaitHandle close;
    readonly RegisteredWaitHandle waiting;
    string said = "";

    public Convidado(Action quit, Action change)
    {
        // Os mesmos sinais da assistente completa: outra cópia do programa sabe que ela está aberta e pode pedir para fechar.
        alive = new Mutex(false, Helena.AgentMutex);
        close = new EventWaitHandle(false, EventResetMode.AutoReset, Helena.CloseEvent);
        waiting = ThreadPool.RegisterWaitForSingleObject(close, (s, late) => quit(), null, -1, true);
        var m = new ContextMenuStrip();
        m.Items.Add("Abrir a tela", null, (s, e) => Open());
        m.Items.Add("Trocar o código, o cômodo ou a webcam...", null, (s, e) => change());
        var auto = new ToolStripMenuItem("Iniciar com o Windows") { Checked = File.Exists(Helena.StartLink) };
        auto.Click += (s, e) => { if (auto.Checked) File.Delete(Helena.StartLink); else Helena.Shortcut(Helena.StartLink, Helena.Exe, "--inicio"); auto.Checked = File.Exists(Helena.StartLink); };
        m.Items.Add(auto);
        m.Items.Add("Sair", null, (s, e) => quit());
        icon = new NotifyIcon { Icon = Icon.ExtractAssociatedIcon(Helena.Exe), Text = "Helena: procurando o computador principal", ContextMenuStrip = m, Visible = true };
        icon.DoubleClick += (s, e) => Open();
    }

    /// Uma linha do programa que cuida do som e da página. Devolve true quando a tela já pode abrir.
    public bool Feed(string line)
    {
        if (line.StartsWith("TELA ")) { File.WriteAllText(UrlFile, line.Substring(5).Trim()); return true; }
        bool on = line.StartsWith("Conectado."), sound = line.StartsWith("Microfone ou caixa");
        if (!on && !sound && !line.StartsWith("Sem conexão")) return false;
        icon.Text = on ? "Helena: conectada" : sound ? "Helena: sem microfone ou caixa de som" : "Helena: sem ligação com o principal";
        if (!on && line != said && (sound || line.Contains("código"))) icon.ShowBalloonTip(8000, "Helena", line, ToolTipIcon.Warning);
        said = line;
        return false;
    }

    public static void Open()
    {
        if (!File.Exists(UrlFile)) return;
        string url = File.ReadAllText(UrlFile);
        if (!url.StartsWith("http://127.0.0.1:")) return;
        IntPtr h = FindWindow("Chrome_WidgetWin_1", "Helena");
        if (h != IntPtr.Zero) { ShowWindow(h, 9); SetForegroundWindow(h); return; }
        foreach (string v in new[] { "ProgramFiles(x86)", "ProgramFiles" })
        {
            string edge = Path.Combine(Environment.GetEnvironmentVariable(v) ?? "", @"Microsoft\Edge\Application\msedge.exe");
            if (File.Exists(edge)) { Process.Start(edge, "--app=" + url + " --window-size=1280,800"); return; }
        }
        Process.Start(url);
    }

    public void Dispose()
    {
        waiting.Unregister(null);
        icon.Visible = false; icon.Dispose();
        close.Dispose(); alive.Dispose();
    }
}
