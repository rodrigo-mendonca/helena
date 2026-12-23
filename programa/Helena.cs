// Helena.exe: instala, configura, abre e remove a assistente. O código dela é Python e fica em agent/; aqui só o que vem antes.
// Compila com o compilador que já vem no Windows (C# 5): python ferramentas/compilar.py
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

class Erro : Exception { public Erro(string m) : base(m) { } }

static class Helena
{
    // Pacote oficial da Python Software Foundation no NuGet: não precisa de administrador nem mexe no Python que a pessoa já tem.
    const string PythonUrl = "https://www.nuget.org/api/v2/package/python/3.11.9";
    const string PythonHash = "9283876d58c017e0e846f95b490da3bca0fc0a6ee1134b2870677cfb7eec3c67";
    static readonly string Test = Environment.GetEnvironmentVariable("HELENA_CONVIDADO_TESTE") ?? "";      // teste: convidado ao lado da assistente de verdade
    public static readonly string AgentMutex = "Local\\helena-agente-de-voz" + Test, CloseEvent = "Local\\helena-fechar" + Test;
    const string UninstallKey = "Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Helena";
    static readonly string[] Personal = { "config.local.toml", "config.local.toml.anterior", ".env", ".env.anterior", "convidado.json", "dados", "personalizar" };

    public static string Root;
    public static bool Guest;                                  // computador convidado: só tela, microfone e som
    public static readonly string Exe = Assembly.GetExecutingAssembly().Location;
    public static Version Current { get { return Assembly.GetExecutingAssembly().GetName().Version; } }

    [STAThread]
    static int Main(string[] args)
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | (SecurityProtocolType)12288;
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string here = Path.GetDirectoryName(Exe);
        bool portable = File.Exists(Path.Combine(here, "agent", "__main__.py"));     // instalada, ou rodando da pasta do projeto
        Root = portable ? here : Environment.GetEnvironmentVariable("HELENA_PASTA")
            ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Helena");
        Guest = Convite.Exists;
        try
        {
            if (args.Contains("--desinstalar")) return Uninstall();
            bool configure = args.Contains("--configurar"), first;
            using (var mine = new Mutex(false, "Local\\helena-programa" + Test))
            {
                try { first = mine.WaitOne(0); } catch (AbandonedMutexException) { first = true; }
                if (!first || Running())
                {
                    if (!portable && Installed() == null) { Tell("Já existe uma assistente aberta, de outra pasta. Feche-a antes de instalar: ícone perto do relógio > Sair."); return 1; }
                    if (!portable && Installed() != null && Current > Installed())
                    {
                        if (!Ask("A assistente está aberta. Fechar para atualizar da versão " + Installed().ToString(3) + " para a " + Current.ToString(3) + "?")) return 0;
                    }
                    else if (configure)
                    {
                        if (!(Guest ? Convite.Ask(null) : Configurador.Run(null))) return 0;
                        configure = false;
                        if (!Ask("Configuração gravada. Reabrir a assistente agora para valer?")) return 0;
                    }
                    else if (Running() && Guest) { Convidado.Open(); return 0; }
                    else if (Running()) { Python("-m agent" + (args.Contains("--inicio") ? " --inicio" : "")); return 0; }   // só mostra a tela
                    else { Tell("A assistente já está sendo preparada em outra janela."); return 0; }
                    if (!CloseAgent()) { Tell("A assistente não fechou. Use o ícone perto do relógio > Sair e tente de novo."); return 1; }
                    if (!first) try { first = mine.WaitOne(15000); } catch (AbandonedMutexException) { first = true; }
                    if (!first) return 1;
                }
                if (!portable && Installed() == null && !Instalar.Accepted()) return 0;
                try { Application.Run(new Janela(portable, configure, args.Contains("--inicio"))); }
                finally { mine.ReleaseMutex(); }
            }
            return 0;
        }
        catch (Exception e) { Tell(e is Erro ? e.Message : e.ToString()); return 1; }
    }

    public static bool Ask(string q) { return MessageBox.Show(q, "Helena", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes; }
    public static void Tell(string m) { MessageBox.Show(m, "Helena", MessageBoxButtons.OK, MessageBoxIcon.Information); }

    // --- a assistente já aberta
    static bool Running()
    {
        Mutex m;
        if (!Mutex.TryOpenExisting(AgentMutex, out m)) return false;
        m.Dispose();
        return true;
    }

    static bool CloseAgent()
    {
        for (int i = 0; i < 40 && Running(); i++)
        {
            EventWaitHandle e;
            if (EventWaitHandle.TryOpenExisting(CloseEvent, out e)) using (e) e.Set();
            Thread.Sleep(250);
        }
        return !Running();
    }

    // --- instalar
    static Version Installed()
    {
        Version v;
        string f = Path.Combine(Root, "VERSAO");
        return File.Exists(f) && Version.TryParse(File.ReadAllText(f).Trim() + ".0", out v) ? v : null;
    }

    /// Copia o projeto, que vem dentro deste arquivo, para a pasta do usuário. O que é da pessoa não é tocado.
    public static void Install(Action<string> say)
    {
        Version old = Installed();
        if (old != null && old > Current) return;                 // já existe uma mais nova: só abre
        say("Copiando os arquivos...");
        string list = Path.Combine(Root, "arquivos.txt");
        var before = File.Exists(list) ? File.ReadAllLines(list) : new string[0];
        var now = new List<string>();
        using (var zip = new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("projeto.zip")))
            foreach (var e in zip.Entries)
            {
                string to = Path.Combine(Root, e.FullName.Replace('/', '\\'));
                Directory.CreateDirectory(Path.GetDirectoryName(to));
                e.ExtractToFile(to, true);
                now.Add(e.FullName);
            }
        foreach (string gone in before.Except(now)) File.Delete(Path.Combine(Root, gone.Replace('/', '\\')));
        File.WriteAllLines(list, now);
        string exe = Path.Combine(Root, "Helena.exe");
        File.Copy(Exe, exe, true);
        if (Environment.GetEnvironmentVariable("HELENA_PASTA") != null) return;      // teste: não registra no Windows
        Shortcut(MenuLink, exe);
        using (var k = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            k.SetValue("DisplayName", "Helena (assistente de voz)");
            k.SetValue("DisplayVersion", Current.ToString(3));
            k.SetValue("DisplayIcon", exe);
            k.SetValue("InstallLocation", Root);
            k.SetValue("UninstallString", "\"" + exe + "\" --desinstalar");
            k.SetValue("NoModify", 1); k.SetValue("NoRepair", 1);
        }
    }

    public static string StartLink { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "Helena (assistente de voz).lnk"); } }
    static string MenuLink { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Helena.lnk"); } }

    public static void Shortcut(string link, string exe, string args = "")
    {
        dynamic s = ((dynamic)Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"))).CreateShortcut(link);
        s.TargetPath = exe; s.Arguments = args; s.WorkingDirectory = Root; s.Save();
    }

    static int Uninstall()
    {
        if (!File.Exists(Path.Combine(Root, "arquivos.txt"))) { Tell("Esta pasta não foi criada pelo instalador, então não vou apagar nada:\n" + Root); return 1; }
        var r = MessageBox.Show("Remover a assistente deste computador?\n\nSim: apaga tudo, com a configuração e as vozes aprendidas.\nNão: remove o programa e guarda o que é seu em\n" + Root,
            "Helena", MessageBoxButtons.YesNoCancel, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button3);
        if (r == DialogResult.Cancel) return 0;
        if (!CloseAgent()) { Tell("Feche a assistente antes: ícone perto do relógio > Sair."); return 1; }
        bool real = Environment.GetEnvironmentVariable("HELENA_PASTA") == null;      // teste: não mexe no Windows
        if (real) foreach (string f in new[] { MenuLink, StartLink }) if (File.Exists(f)) File.Delete(f);
        if (real) Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
        foreach (string p in Directory.GetFileSystemEntries(Root))
        {
            if (r == DialogResult.No && Personal.Contains(Path.GetFileName(p)) || string.Equals(p, Exe, StringComparison.OrdinalIgnoreCase)) continue;
            try { if (Directory.Exists(p)) Directory.Delete(p, true); else File.Delete(p); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
        Tell("Pronto, removida.\n\nA voz natural fica na pasta .cache\\huggingface do seu usuário, que outros programas também usam.");
        // o exe não consegue se apagar enquanto roda; rmdir sem /s só remove a pasta se ela ficou vazia
        Process.Start(new ProcessStartInfo("cmd.exe", "/c ping -n 3 127.0.0.1 >nul & del \"" + Exe + "\" & rmdir \"" + Root + "\"") { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
        return 0;
    }

    // --- Python
    static string PythonDir { get { string v = Path.Combine(Root, ".venv"); return File.Exists(Path.Combine(v, "Scripts", "python.exe")) ? v : Path.Combine(Root, "python"); } }
    public static string PythonExe { get { string v = Path.Combine(PythonDir, "Scripts", "python.exe"); return File.Exists(v) ? v : Path.Combine(PythonDir, "python.exe"); } }

    public static void GetPython(Action<string> say)
    {
        if (File.Exists(PythonExe)) return;
        string pack = Path.Combine(Root, "python.baixando"), temp = Path.Combine(Root, "python.novo"), dir = Path.Combine(Root, "python");
        try
        {
            using (var web = new WebClient())
            using (var done = new ManualResetEvent(false))
            {
                Exception fail = null;
                web.DownloadProgressChanged += (s, e) => say("  Baixando o Python: " + (e.BytesReceived >> 20) + " de " + (e.TotalBytesToReceive >> 20) + " MB");
                web.DownloadFileCompleted += (s, e) => { fail = e.Error; done.Set(); };
                web.DownloadFileAsync(new Uri(PythonUrl), pack);
                done.WaitOne();
                if (fail != null) throw new Erro("Não consegui baixar o Python: " + fail.Message);
            }
            using (var f = File.OpenRead(pack))
            using (var sha = SHA256.Create())
                if (BitConverter.ToString(sha.ComputeHash(f)).Replace("-", "").ToLowerInvariant() != PythonHash)
                    throw new Erro("O Python veio diferente do esperado e foi descartado.");
            say("Preparando o Python...");
            if (Directory.Exists(temp)) Directory.Delete(temp, true);
            using (var zip = ZipFile.OpenRead(pack))
                foreach (var e in zip.Entries.Where(x => x.FullName.StartsWith("tools/") && x.Name != ""))
                {
                    string to = Path.GetFullPath(Path.Combine(temp, Uri.UnescapeDataString(e.FullName.Substring(6)).Replace('/', '\\')));
                    if (!to.StartsWith(temp + "\\")) continue;
                    Directory.CreateDirectory(Path.GetDirectoryName(to));
                    e.ExtractToFile(to, true);
                }
            if (Directory.Exists(dir)) Directory.Delete(dir, true);
            Directory.Move(temp, dir);
        }
        finally { File.Delete(pack); }
    }

    /// Instala as bibliotecas quando o requirements.txt muda.
    public static void Libraries(Action<string> say, Func<string, Action<string>, int> python)
    {
        string want = Path.Combine(Root, Guest ? "requirements-convidado.txt" : "requirements.txt"), have = Path.Combine(PythonDir, "instalado.txt");
        if (File.Exists(have) && File.ReadAllText(have) == File.ReadAllText(want)) return;
        say("Instalando os componentes (a primeira vez baixa cerca de " + (Guest ? "100 MB" : "4 GB") + ")...");
        const string pip = "-m pip install --no-input --disable-pip-version-check --progress-bar off ";
        if (python("-m pip --version", x => { }) != 0) python("-m ensurepip", say);
        if (python(pip + "-r " + Path.GetFileName(want), say) != 0 || !Guest && python(pip + "--no-deps omnivoice==0.2.1", say) != 0)
            throw new Erro("Não consegui instalar os componentes. Confira a internet e tente de novo.");
        File.Copy(want, have, true);
    }

    // --- processos
    static Process Start(string exe, string args, bool hidden)
    {
        var i = new ProcessStartInfo(exe, args) { WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = hidden };
        foreach (string x in new[] { "PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP" }) i.EnvironmentVariables.Remove(x);
        i.EnvironmentVariables["PYTHONUTF8"] = i.EnvironmentVariables["PYTHONUNBUFFERED"] = i.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
        i.EnvironmentVariables["HF_HUB_DISABLE_TELEMETRY"] = i.EnvironmentVariables["DO_NOT_TRACK"] = "1";
        i.EnvironmentVariables["HELENA_PAI"] = Process.GetCurrentProcess().Id.ToString();
        if (hidden)
        {
            i.RedirectStandardOutput = i.RedirectStandardError = i.RedirectStandardInput = true;
            i.StandardOutputEncoding = i.StandardErrorEncoding = new UTF8Encoding(false);
        }
        return Process.Start(i);
    }

    static int Wait(Process p, Action<string> say, int limit)
    {
        DataReceivedEventHandler h = (s, e) => { if (say != null && !string.IsNullOrWhiteSpace(e.Data)) say(e.Data); };
        p.OutputDataReceived += h; p.ErrorDataReceived += h;
        p.BeginOutputReadLine(); p.BeginErrorReadLine();
        if (!p.WaitForExit(limit)) return -1;      // com limite, não espera programas que ela abriu e que herdaram a saída
        Thread.Sleep(200);
        return p.ExitCode;
    }

    public static Process Child;

    public static int Python(string args, Action<string> say = null, string input = null)
    {
        using (var p = Child = Start(PythonExe, "-X utf8 " + args, true))
        {
            if (input != null) { var b = new UTF8Encoding(false).GetBytes(input); p.StandardInput.BaseStream.Write(b, 0, b.Length); }
            p.StandardInput.Close();
            try { return Wait(p, say, int.MaxValue); } finally { Child = null; }
        }
    }

    /// Em uma janela de console própria: instalação e login mostram o andamento e podem fazer perguntas.
    public static bool PythonWindow(string args)
    {
        using (var p = Start(PythonExe, "-X utf8 " + args, false)) { p.WaitForExit(); return p.ExitCode == 0; }
    }

    public static void KillChild()
    {
        var p = Child;
        if (p == null) return;
        try { Process.Start(new ProcessStartInfo("taskkill", "/PID " + p.Id + " /T /F") { CreateNoWindow = true, UseShellExecute = false }).WaitForExit(5000); } catch (InvalidOperationException) { }
    }
}

/// A janela de andamento. Some quando a assistente fica pronta; volta só se algo falhar.
class Janela : Form
{
    readonly bool portable, quiet;
    bool configure, opening, done, shown;
    readonly Label status = new Label { AutoSize = false, Dock = DockStyle.Fill, Font = Tema.Grande, ForeColor = Tema.Escuro, TextAlign = ContentAlignment.MiddleLeft, AutoEllipsis = true };
    readonly ProgressBar bar = new ProgressBar { Style = ProgressBarStyle.Marquee, Dock = DockStyle.Fill, MarqueeAnimationSpeed = 25 };
    readonly TextBox log = new TextBox { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill, BackColor = Color.White, ForeColor = Tema.Suave, BorderStyle = BorderStyle.FixedSingle, TabStop = false };
    readonly Button again = Tema.Botao("Tentar de novo", true), setup = Tema.Botao("Configurar", false), copy = Tema.Botao("Copiar detalhes", false);
    readonly FlowLayoutPanel foot = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.RightToLeft, Visible = false };

    Ilha island;
    Convidado guest;

    public Janela(bool portable, bool configure, bool quiet)
    {
        this.portable = portable; this.configure = configure; this.quiet = quiet;
        Tema.Vestir(this, "Helena", 620, 400);
        var t = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(22, 14, 22, 14), ColumnCount = 1 };
        t.RowStyles.Add(new RowStyle(SizeType.Absolute, Tema.Px(44))); t.RowStyles.Add(new RowStyle(SizeType.Absolute, Tema.Px(20)));
        t.RowStyles.Add(new RowStyle(SizeType.Percent, 100)); t.RowStyles.Add(new RowStyle(SizeType.Absolute, Tema.Px(50)));
        foot.Controls.AddRange(new Control[] { again, setup, copy });
        t.Controls.Add(status, 0, 0); t.Controls.Add(bar, 0, 1); t.Controls.Add(log, 0, 2); t.Controls.Add(foot, 0, 3);
        Controls.Add(t); t.BringToFront();
        again.Click += (s, e) => Begin();
        setup.Click += (s, e) => { this.configure = true; Begin(); };
        copy.Click += (s, e) => { if (log.Text != "") Clipboard.SetText(log.Text); };
        if (quiet) { ShowInTaskbar = false; WindowState = FormWindowState.Minimized; }
        Shown += (s, e) => { if (quiet) Hide(); Begin(); };
        FormClosing += Closing_;
    }

    void Closing_(object s, FormClosingEventArgs e)
    {
        if (done || foot.Visible || e.CloseReason == CloseReason.WindowsShutDown) return;
        if (opening) { e.Cancel = true; Hide(); return; }          // ela já está carregando: segue em segundo plano
        if (!Helena.Ask("Parar a instalação? O que já foi baixado fica guardado.")) { e.Cancel = true; return; }
        done = true;
        Helena.KillChild();
    }

    void Begin()
    {
        foot.Visible = false; bar.Visible = true; log.Clear(); opening = false;
        new Thread(Work) { IsBackground = true }.Start();
    }

    void Ui(Action a) { try { if (!IsDisposed) Invoke(a); } catch (ObjectDisposedException) { } catch (InvalidOperationException) { } }

    void Say(string line)
    {
        Ui(() =>
        {
            string x = line.Trim();
            bool progress = Regex.IsMatch(x, @"\d+ (de \d+ )?MB$");
            if (progress || !line.StartsWith(" ") && x.Length < 90 && Regex.IsMatch(x, @"\.\.\.$|:$")) status.Text = x;
            if (progress) return;
            if (log.TextLength > 60000) log.Text = log.Text.Substring(30000);
            log.AppendText(line.TrimEnd() + "\r\n");
        });
    }

    void WorkGuest()
    {
        if (configure || !Convite.Exists)
        {
            bool ok = false;
            Ui(() => { ok = Convite.Ask(Visible ? this : null); });
            if (!ok) { done = true; Ui(Close); return; }
            configure = false;
        }
        Helena.GetPython(Say);
        Helena.Libraries(Say, (a, say) => Helena.Python(a, say));
        opening = true;
        Say("Procurando o computador principal...");
        bool again;
        do
        {
            again = false;
            Ui(() => guest = new Convidado(() => { done = true; Helena.KillChild(); }, () => { if (Convite.Ask(null)) { again = true; Helena.KillChild(); } }));
            int code = Helena.Python("satelite/helena_sala.py --tela --convite convidado.json", x =>
            {
                Say(x);
                Ui(() => { if (guest != null && guest.Feed(x)) { Hide(); if (!quiet && !shown) Convidado.Open(); shown = true; } });
            });
            Ui(() => { guest.Dispose(); guest = null; });
            if (code != 0 && !done && !again) throw new Erro("A assistente parou de funcionar.");
        } while (again);
        done = true;
        Ui(Close);
    }

    void Work()
    {
        try
        {
            Say("Conferindo o que já está pronto...");
            if (!portable) Helena.Install(Say);
            if (Helena.Guest) { WorkGuest(); return; }
            Helena.GetPython(Say);
            if (configure || !File.Exists(Path.Combine(Helena.Root, "config.local.toml")))
            {
                bool ok = false;
                Ui(() => { ok = Configurador.Run(Visible ? this : null); });
                if (!ok) { done = true; Ui(Close); return; }
                configure = false;
            }
            Helena.Libraries(Say, (a, say) => Helena.Python(a, say));
            string last = "";
            if (Helena.Python("-m agent.preparar", x => { last = x; Say(x); }) != 0) throw new Erro(last);
            opening = true;
            Say("Abrindo a assistente...");
            int code = Helena.Python("-m agent" + (quiet ? " --inicio" : ""), x => { if (x.StartsWith("@{")) { Ui(() => { island = island ?? new Ilha(); island.Feed(x.Substring(1)); }); return; } Say(x); if (x.StartsWith("Pronto. Diga")) Ui(Hide); });
            Ui(() => { if (island != null) island.Stop(); island = null; });
            if (code != 0 && !done) throw new Erro("A assistente parou de funcionar.");
            done = true;
            Ui(Close);
        }
        catch (Exception e)
        {
            if (done) return;
            Ui(() =>
            {
                opening = false;
                status.Text = e is Erro ? e.Message : "Algo deu errado.";
                if (!(e is Erro)) log.AppendText(e + "\r\n");
                bar.Visible = false; foot.Visible = true;
                ShowInTaskbar = true; WindowState = FormWindowState.Normal; Show(); Activate();
            });
        }
    }
}

/// Cores e peças comuns às janelas: as mesmas da tela da assistente.
static class Tema
{
    public static readonly Color Escuro = Color.FromArgb(0x1b, 0x21, 0x40), Laranja = Color.FromArgb(0xff, 0xb3, 0x47), Suave = Color.FromArgb(0x5a, 0x60, 0x80), Fundo = Color.FromArgb(0xfb, 0xfa, 0xff);
    public static readonly Font Normal = new Font("Segoe UI", 10f), Grande = new Font("Segoe UI Semibold", 12f), Titulo = new Font("Segoe UI Semibold", 17f);
    static readonly float Escala = Graphics.FromHwnd(IntPtr.Zero).DpiX / 96f;
    public static int Px(int n) { return (int)(n * Escala); }

    public static void Vestir(Form f, string title, int w, int h)
    {
        f.Text = "Helena"; f.Font = Normal; f.BackColor = Fundo; f.ClientSize = new Size(Px(w), Px(h));
        f.FormBorderStyle = FormBorderStyle.FixedSingle; f.MaximizeBox = false; f.StartPosition = FormStartPosition.CenterScreen;
        f.Icon = Icon.ExtractAssociatedIcon(Helena.Exe);
        var top = new Panel { Dock = DockStyle.Top, Height = Px(68), BackColor = Escuro };
        var icon = new Icon(Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.ico"), 256, 256).ToBitmap();
        top.Paint += (s, e) =>
        {
            var g = e.Graphics;
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
            g.DrawImage(icon, Px(20), Px(10), Px(48), Px(48));
            TextRenderer.DrawText(g, title, Titulo, new Rectangle(Px(80), 0, top.Width - Px(90), top.Height), Color.White, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
        };
        f.Controls.Add(top);
    }

    public static Button Botao(string text, bool main)
    {
        var b = new Button { Text = text, AutoSize = true, MinimumSize = new Size(Px(110), Px(36)), FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand, UseVisualStyleBackColor = false,
            BackColor = main ? Laranja : Color.White, ForeColor = Escuro, Margin = new Padding(Px(6), Px(4), 0, 0) };
        b.FlatAppearance.BorderColor = main ? Laranja : Color.FromArgb(0xc4, 0xc8, 0xdc);
        return b;
    }
}
