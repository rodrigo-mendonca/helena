// A janela de configuração. Quem confere e grava é agent/configurar.py; aqui ficam só as perguntas.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Linq;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Dados = System.Collections.Generic.Dictionary<string, object>;

class Configurador : Form
{
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    static readonly string[] Titles = { "Nomes", "Quem pensa por ela", "Sua casa", "Voz e aparência" };
    Dados state;
    int page;
    bool busy;
    readonly TableLayoutPanel[] pages = new TableLayoutPanel[4];
    readonly Button back = Tema.Botao("Voltar", false), next = Tema.Botao("Continuar", true);
    readonly Label step = new Label { AutoSize = true, ForeColor = Tema.Suave, Margin = new Padding(0, Tema.Px(13), 0, 0) };

    readonly ComboBox name = Combo(true), voice = Combo(false), hair = Combo(false), eyes = Combo(false);
    readonly TextBox person = Text_(260), url = Text_(420), token = Text_(420), area = Text_(260);
    readonly Label pc = Note(""), brainInfo = Note(""), houseInfo = Note("");
    readonly Button act = Tema.Botao("Instalar", false), test = Tema.Botao("Testar", false), testHouse = Tema.Botao("Testar a conexão", false), enter = Tema.Botao(Enter_, true);
    const string Enter_ = "Entrar no Home Assistant";
    bool entering;
    readonly CheckBox images = Check("Também enviar fotos das câmeras e da tela para esse serviço, quando eu pedir para ela olhar"),
        house = Check("Controlar a casa pelo Home Assistant"), rooms = Check("Vou ligar outros aparelhos: computador ou Raspberry Pi (abre uma porta só na rede local)");
    readonly RadioButton natural = Radio("Natural. Só para uso não comercial; pede mais da placa de vídeo"), light = Radio("Leve. Funciona em qualquer computador");
    readonly Dictionary<string, RadioButton> brains = new Dictionary<string, RadioButton>();
    readonly Panel houseBox = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false, Margin = new Padding(0) };

    /// Devolve true se a pessoa gravou.
    public static bool Run(Form owner)
    {
        using (var f = new Configurador()) return (owner != null ? f.ShowDialog(owner) : f.ShowDialog()) == DialogResult.OK;
    }

    Configurador()
    {
        Tema.Vestir(this, "Vamos deixar do seu jeito", 680, 650);
        if (Owner == null) ShowInTaskbar = true;
        var foot = new Panel { Dock = DockStyle.Bottom, Height = Tema.Px(60), Padding = new Padding(Tema.Px(22), Tema.Px(6), Tema.Px(22), Tema.Px(10)) };
        var right = new FlowLayoutPanel { Dock = DockStyle.Right, AutoSize = true, FlowDirection = FlowDirection.RightToLeft, WrapContents = false };
        right.Controls.Add(next); right.Controls.Add(back);
        var left = new FlowLayoutPanel { Dock = DockStyle.Left, AutoSize = true };
        left.Controls.Add(step);
        foot.Controls.Add(right); foot.Controls.Add(left);
        Controls.Add(foot);
        for (int i = 0; i < 4; i++)
        {
            pages[i] = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(Tema.Px(22), Tema.Px(14), Tema.Px(22), 0), ColumnCount = 1, Visible = false, AutoScroll = true };
            Controls.Add(pages[i]); pages[i].BringToFront();
        }
        name.Items.AddRange(new object[] { "Helena", "Sofia", "Marina", "Atena", "Luísa", "Cecília" });
        token.UseSystemPasswordChar = true;

        Add(0, Head("Como ela vai se chamar?"), Note("É a palavra que você fala para chamá-la. Escolha um da lista ou escreva outro."), name,
            Head("E você, qual é o seu primeiro nome?"), Note("Você será o administrador: decide quem mais ela atende."), person, Head("Este computador"), pc);

        Add(1, Head("Quem pensa pela assistente?"));
        foreach (var b in new[] { "ollama", "claude", "codex", "grok", "antigravity" })
        {
            string key = b;
            brains[key] = Radio(key);
            brains[key].CheckedChanged += (s, e) => { if (brains[key].Checked) ShowBrain(); };
            Add(1, brains[key]);
        }
        Add(1, brainInfo, Row(act, test), images);
        act.Click += (s, e) => Action_((bool)Agent()["instalado"] ? "entrar" : "instalar", Brain, act);
        test.Click += (s, e) => Work("Perguntando...", brainInfo, () => Call("testar " + Brain, null), r => brainInfo.Text = ((bool)r["ok"] ? "Funcionou. Resposta: " : "Não deu certo: ") + r["texto"]);

        houseBox.Controls.AddRange(new Control[] { Head("Endereço"), url, Note("O navegador abre a página da sua casa. A senha fica só lá."), Row(enter, testHouse), houseInfo, Head("Ou cole um token de longa duração"), Note(""), token, Head("Em que cômodo fica este PC?"), Note("Use o nome da área no Home Assistant. Pode deixar vazio."), area });
        enter.Margin = new Padding(0, Tema.Px(4), Tema.Px(6), 0);
        enter.Click += (s, e) => EnterHouse();
        Add(2, Head("Você usa o Home Assistant?"), Note("É opcional. Sem ele, ela conversa, pesquisa, lembra e controla o PC.\nAntes: adicione a integração Model Context Protocol Server e exponha os dispositivos à voz."), house, houseBox);
        house.CheckedChanged += (s, e) => houseBox.Visible = house.Checked;
        testHouse.Click += (s, e) => Work("Conectando...", houseInfo, House, r => ShowHouse(r));

        Add(3, Head("Voz"), natural, Row(Note("       Sotaque ou tom:"), voice), light, Head("Personagem"), Row(Note("Cabelo:"), hair, Note("   Olhos:"), eyes), Head("Outros cômodos"), rooms);
        natural.CheckedChanged += (s, e) => voice.Enabled = natural.Checked;

        back.Click += (s, e) => Go(page - 1);
        next.Click += (s, e) => Next();
        AcceptButton = next;
        Shown += (s, e) => { Go(0); Work("Olhando este computador...", pc, () => Call("estado", null), Fill); };
        FormClosing += (s, e) => { if (DialogResult != DialogResult.OK && !Helena.Ask("Sair sem gravar?")) e.Cancel = true; else if (entering) { entering = false; Helena.KillChild(); } };
    }

    // --- peças
    static Label Head(string t) { return new Label { Text = t, AutoSize = true, Font = Tema.Grande, ForeColor = Tema.Escuro, Margin = new Padding(0, Tema.Px(12), 0, Tema.Px(2)) }; }
    static Label Note(string t) { return new Label { Text = t, AutoSize = true, MaximumSize = new Size(Tema.Px(620), 0), ForeColor = Tema.Suave, Margin = new Padding(0, Tema.Px(5), 0, Tema.Px(4)) }; }
    static TextBox Text_(int w) { return new TextBox { Width = Tema.Px(w), Margin = new Padding(0, Tema.Px(3), 0, Tema.Px(3)) }; }
    static ComboBox Combo(bool free) { return new ComboBox { Width = Tema.Px(free ? 260 : 170), DropDownStyle = free ? ComboBoxStyle.DropDown : ComboBoxStyle.DropDownList, Margin = new Padding(Tema.Px(3), Tema.Px(3), 0, Tema.Px(3)) }; }
    static CheckBox Check(string t) { return new CheckBox { Text = t, AutoSize = true, MaximumSize = new Size(Tema.Px(620), 0), ForeColor = Tema.Escuro, Margin = new Padding(0, Tema.Px(8), 0, Tema.Px(4)) }; }
    static RadioButton Radio(string t) { return new RadioButton { Text = t, AutoSize = true, ForeColor = Tema.Escuro, Margin = new Padding(0, Tema.Px(4), 0, Tema.Px(4)) }; }
    static Control Row(params Control[] c) { var r = new FlowLayoutPanel { AutoSize = true, WrapContents = false, Margin = new Padding(0) }; r.Controls.AddRange(c); return r; }
    void Add(int p, params Control[] c) { pages[p].Controls.AddRange(c); }

    static Dados Map(object x) { return x as Dados ?? new Dados(); }
    static object Get(Dados d, string section, string key) { object s, v; return d.TryGetValue(section, out s) && Map(s).TryGetValue(key, out v) ? v : null; }

    // --- conversa com o Python
    static Dados Call(string args, object input)
    {
        string answer = null;
        var said = new StringBuilder();
        int code = Helena.Python("-m agent.configurar " + args, x => { if (x.StartsWith("@")) answer = x.Substring(1); else said.AppendLine(x); }, input == null ? null : Json.Serialize(input));
        if (code != 0 || answer == null) throw new Erro("O configurador falhou:\n" + said);
        return Json.Deserialize<Dados>(answer);
    }

    /// Roda fora da janela para ela não travar.
    void Work(string wait, Label where, Func<Dados> job, Action<Dados> then)
    {
        if (busy) return;
        Busy(true);
        where.Text = wait;
        new Thread(() =>
        {
            Dados r = null; Exception fail = null;
            try { r = job(); } catch (Exception e) { fail = e; }
            try { Invoke((Action)(() => { Busy(false); if (fail != null) { where.Text = fail.Message; Helena.Tell(fail.Message); } else then(r); })); }
            catch (InvalidOperationException) { }         // a janela fechou no meio
        }) { IsBackground = true }.Start();
    }

    void Busy(bool on)
    {
        busy = on; UseWaitCursor = on;
        if (!on) { entering = false; enter.Text = Enter_; }
        enter.Enabled = !on;
        foreach (var b in new[] { next, back, act, test, testHouse }) b.Enabled = !on;
    }

    void Action_(string verb, string what, Button b)
    {
        Work(verb == "entrar" ? "Entre na sua conta na janela que abriu..." : "Acompanhe na janela que abriu...", brainInfo,
            () => { Helena.PythonWindow("-m agent.configurar " + verb + " " + what); return Call("estado", null); }, r => { state = r; ShowPc(); ShowBrain(); });
    }

    // --- telas
    void Fill(Dados s)
    {
        state = s;
        var c = Map(s["config"]);
        var names = Get(c, "ativacao", "nomes") as System.Collections.ArrayList;
        name.Text = names != null && names.Count > 0 ? (string)names[0] : "Helena";
        person.Text = (string)Get(c, "permissoes", "administrador") ?? "";
        int gb = (int)s["gb"];
        string brain = (string)Get(c, "llm", "cerebro") ?? (gb >= 11 || gb == 0 ? "ollama" : "claude");
        images.Checked = true.Equals(Get(c, "llm", "imagens_na_nuvem"));
        brains[brains.ContainsKey(brain) ? brain : "ollama"].Checked = true;
        url.Text = System.Text.RegularExpressions.Regex.Replace((string)Get(c, "ha", "url") ?? "", "/api/mcp.*$", "");
        house.Checked = url.Text != ""; houseBox.Visible = house.Checked;
        if (url.Text == "") url.Text = "http://homeassistant.local:8123";
        area.Text = (string)Get(c, "ha", "area_padrao") ?? "";
        houseBox.Controls[6].Text = (bool)s["token"] ? "Já existe um gravado. Deixe vazio para manter." : "Crie no Home Assistant: seu perfil > Segurança. Fica só neste computador.";
        foreach (var v in Map(s["vozes"])) voice.Items.Add(new KeyValuePair<string, string>(v.Key, (string)v.Value));
        voice.DisplayMember = "Value";
        string want = (string)Get(c, "voz", "voz") ?? "paulista";
        voice.SelectedIndex = Math.Max(0, Map(s["vozes"]).Keys.ToList().IndexOf(want));
        string engine = (string)Get(c, "voz", "motor");
        natural.Checked = engine != null ? engine != "piper" : gb >= (brain == "ollama" ? 15 : 7);
        light.Checked = !natural.Checked;
        Options(hair, "cabelos", Get(c, "personagem", "cabelo")); Options(eyes, "olhos", Get(c, "personagem", "olhos"));
        rooms.Checked = true.Equals(Get(c, "rede", "ativa"));
        ShowPc(); ShowBrain();
        name.Focus();
    }

    void Options(ComboBox box, string key, object now)
    {
        box.Items.AddRange(((System.Collections.ArrayList)state[key]).ToArray());
        if (now != null && !(now is string)) { box.Items.Add("minhas cores"); now = "minhas cores"; }      // duas cores escritas à mão: fica como está
        box.SelectedItem = now ?? "castanho";
        if (box.SelectedIndex < 0) box.SelectedIndex = 0;
    }

    void ShowPc()
    {
        string gpu = (string)state["placa"];
        pc.Text = (gpu != "" ? gpu + ", " + state["gb"] + " GB" : "Não encontrei uma placa NVIDIA. Ela é necessária para entender a fala com rapidez.")
            + "\n" + state["livre"] + " GB livres (a instalação completa usa cerca de 25 GB)";
    }

    string Brain { get { return brains.First(b => b.Value.Checked).Key; } }
    Dados Agent() { return Map(Map(state["cerebros"])[Brain]); }

    void ShowBrain()
    {
        if (state == null) return;
        foreach (var b in brains)
            if (b.Key == "ollama") b.Value.Text = "Ollama, tudo neste PC. Privado e sem mensalidade";
            else
            {
                var x = Map(Map(state["cerebros"])[b.Key]);
                b.Value.Text = x["nome"] + (!(bool)x["instalado"] ? "" : false.Equals(x["login"]) ? "  (instalado, falta entrar na conta)" : "  (pronto para usar)");
            }
        bool local = Brain == "ollama";
        int gb = (int)state["gb"];
        act.Visible = test.Visible = images.Visible = false;
        if (local)
        {
            brainInfo.Text = "A conversa não sai deste computador. Pede uma placa NVIDIA de 12 GB ou mais." + (gb > 0 && gb < 11 ? "\nCom " + gb + " GB, o modelo não cabe inteiro na placa e as respostas ficam lentas." : "");
            return;
        }
        var a = Agent();
        bool installed = (bool)a["instalado"], ready = installed && !false.Equals(a["login"]);
        brainInfo.Text = "O texto do que você fala, a lista de dispositivos da casa e as notas das pessoas vão para esse serviço. O som da sua voz não sai do PC. Usa a sua conta, com os limites do seu plano."
            + (installed ? ready ? "" : "\n\nFalta entrar na sua conta." : "\n\nAinda não está instalado neste computador.");
        act.Text = installed ? "Entrar na conta" : "Instalar o " + a["nome"];
        act.Visible = !ready; test.Visible = ready; images.Visible = (bool)a["imagens"];
    }

    Dados House() { return Call("casa", new { url = url.Text, token = token.Text.Trim() }); }

    /// Login pelo navegador. Enquanto espera, o mesmo botão cancela.
    void EnterHouse()
    {
        if (entering) { entering = false; Helena.KillChild(); return; }
        if (busy) return;
        var ask = new { url = url.Text, nome = name.Text.Trim() };
        entering = true;
        Work("Entre na sua conta na página que abriu no navegador...", houseInfo, () =>
        {
            try { return Call("entrar-casa", ask); }
            catch (Erro) { if (entering) throw; return new Dados { { "ok", false }, { "entrou", false }, { "texto", "login cancelado" } }; }
        }, r =>
        {
            if ((bool)r["entrou"]) token.Text = (string)r["token"];
            houseInfo.Text = (bool)r["ok"] ? "Você entrou: " + r["texto"] + ". Agora é só continuar." : ((bool)r["entrou"] ? "Você entrou, mas " : "Não deu certo: ") + r["texto"] + ".";
            Activate();
        });
        enter.Text = "Cancelar";
        enter.Enabled = true;
    }

    void ShowHouse(Dados r) { houseInfo.Text = ((bool)r["ok"] ? "Deu certo: " : "Não deu certo: ") + r["texto"] + "."; }

    void Go(int p)
    {
        page = p;
        for (int i = 0; i < 4; i++) pages[i].Visible = i == p;
        step.Text = (p + 1) + " de 4: " + Titles[p];
        back.Visible = p > 0;
        next.Text = p == 3 ? "Gravar" : "Continuar";
    }

    void Next()
    {
        if (state == null || busy) return;
        if (page == 0 && (name.Text.Trim() == "" || person.Text.Trim() == "")) { Helena.Tell("Preencha os dois nomes para continuar."); return; }
        if (page == 1 && Brain != "ollama")
        {
            var a = Agent();
            if (!(bool)a["instalado"] || false.Equals(a["login"])) { Helena.Tell("Antes de continuar, use o botão \"" + act.Text + "\" ou escolha outro."); return; }
        }
        if (page == 2 && house.Checked)
        {
            Work("Conectando...", houseInfo, House, r => { ShowHouse(r); if ((bool)r["ok"] || Helena.Ask("Não consegui conectar ao Home Assistant: " + r["texto"] + ".\n\nContinuar assim mesmo?")) Go(3); });
            return;
        }
        if (page < 3) { Go(page + 1); return; }
        bool keepHair = "minhas cores".Equals(hair.SelectedItem), keepEyes = "minhas cores".Equals(eyes.SelectedItem);
        var x = new Dados {
            { "nome", name.Text.Trim() }, { "pessoa", person.Text.Trim() }, { "cerebro", Brain }, { "imagens", images.Checked && Brain != "ollama" && (bool)Agent()["imagens"] },
            { "url", house.Checked ? url.Text : "" }, { "token", house.Checked ? token.Text.Trim() : "" }, { "area", house.Checked ? area.Text : null },
            { "motor", natural.Checked ? ((string)Get(Map(state["config"]), "voz", "motor") == "qwen" ? "qwen" : "omni") : "piper" }, { "voz", ((KeyValuePair<string, string>)voice.SelectedItem).Key },
            { "cabelo", keepHair ? null : hair.SelectedItem }, { "olhos", keepEyes ? null : eyes.SelectedItem }, { "rede", rooms.Checked } };
        Work("", step, () => Call("gravar", x), r => { DialogResult = DialogResult.OK; });
    }
}
