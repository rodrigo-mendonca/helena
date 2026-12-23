// A primeira tela: diz o que vai mudar no computador, mostra a política de privacidade e só continua se a pessoa aceitar.
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

class Instalar : Form
{
    public static bool Accepted() { using (var f = new Instalar()) return f.ShowDialog() == DialogResult.OK; }

    Instalar()
    {
        Tema.Vestir(this, "Instalar a Helena " + Helena.Current.ToString(3), 680, 680);
        var t = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(Tema.Px(22), Tema.Px(14), Tema.Px(22), Tema.Px(12)), ColumnCount = 1 };
        for (int i = 0; i < 4; i++) t.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        t.RowStyles.Add(new RowStyle(SizeType.Percent, 100)); t.RowStyles.Add(new RowStyle(SizeType.Absolute, Tema.Px(52)));
        var main = new RadioButton { Text = "Principal: a assistente roda aqui (precisa de placa NVIDIA)", AutoSize = true, Checked = !Helena.Guest };
        var guest = new RadioButton { Text = "Convidado: mostra a assistente de outro computador da casa, com microfone e som", AutoSize = true, Checked = Helena.Guest };
        var role = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, AutoSize = true, WrapContents = false, Margin = new Padding(0) };
        role.Controls.Add(Line("Como este computador vai ser usado?", true)); role.Controls.Add(main); role.Controls.Add(guest);
        t.Controls.Add(role, 0, 0);
        t.Controls.Add(Line("O que vai mudar nele", true), 0, 1);
        Label what = Line("", false);
        System.Action tell = () =>
        {
            Helena.Guest = guest.Checked;
            what.Text = "•  Cria a pasta " + Helena.Root + "\n•  Baixa cerca de " + (guest.Checked ? "150 MB: Python e bibliotecas de som. O computador principal faz todo o resto\n" : "17 GB: Python, bibliotecas e modelos. Com tudo instalado, ocupa cerca de 25 GB\n")
                + "•  Cria um atalho no menu Iniciar e aparece em Aplicativos, por onde você pode remover\n•  Usa o microfone enquanto estiver aberta" + (guest.Checked ? " e manda o som, cifrado, só para o computador principal" : "");
        };
        guest.CheckedChanged += (s, e) => tell();
        tell();
        t.Controls.Add(what, 0, 2);
        t.Controls.Add(Line("Privacidade", true), 0, 3);
        var text = new TextBox { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill, BackColor = Color.White, ForeColor = Tema.Escuro, BorderStyle = BorderStyle.FixedSingle, Text = Policy(), AccessibleName = "Política de privacidade" };
        t.Controls.Add(text, 0, 4);
        var foot = new FlowLayoutPanel { Dock = DockStyle.Fill, FlowDirection = FlowDirection.RightToLeft };
        Button yes = Tema.Botao("Aceitar e instalar", true), no = Tema.Botao("Cancelar", false);
        yes.DialogResult = DialogResult.OK; no.DialogResult = DialogResult.Cancel;
        foot.Controls.Add(yes); foot.Controls.Add(no);
        t.Controls.Add(foot, 0, 5);
        Controls.Add(t); t.BringToFront();
        AcceptButton = yes; CancelButton = no;
        Shown += (s, e) => { text.Select(0, 0); yes.Focus(); };
    }

    static Label Line(string s, bool head)
    {
        return new Label { Text = s, AutoSize = true, MaximumSize = new Size(Tema.Px(630), 0), Font = head ? Tema.Grande : Tema.Normal, ForeColor = head ? Tema.Escuro : Tema.Suave, Margin = new Padding(0, Tema.Px(4), 0, Tema.Px(6)) };
    }

    /// PRIVACIDADE.md sem as marcas de formatação.
    static string Policy()
    {
        using (var r = new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("privacidade.md"), Encoding.UTF8))
        {
            string s = Regex.Replace(r.ReadToEnd(), @"^# .*\n+", "");
            s = Regex.Replace(s, @"\[([^\]]+)\]\(([^)]+)\)", "$1 ($2)");
            s = Regex.Replace(s, @"\*\*|`|(?<=\()\*|\*(?=\))", "");
            s = Regex.Replace(s, "^## (.*)$", m => m.Groups[1].Value.ToUpper(), RegexOptions.Multiline);
            return s.Replace("\r", "").Replace("\n- ", "\n•  ").Replace("\n", "\r\n");
        }
    }
}
