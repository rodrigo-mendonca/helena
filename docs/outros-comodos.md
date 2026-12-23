# Outros cômodos (Raspberry Pi)

Antes, ligue `ativa = true` em `[rede]`, no `config.local.toml`, ou marque **Outros cômodos** na configuração.

Um Raspberry com microfone e caixa vira a Helena de outro cômodo. O PC continua fazendo tudo: precisa estar ligado.
- **Ligar um aparelho:** ícone da Helena > **Conectar outro cômodo...**. Abre um texto com os dois comandos prontos, já com o código. Dê ao cômodo o mesmo nome do Home Assistant: assim "apaga a luz" vale para ele.
- Raspberry Pi 3B+ ou mais novo, com sistema de **64 bits**. Prefira um microfone com cancelamento de eco (viva-voz USB, por exemplo). Também roda em qualquer Linux.
- Cada cômodo tem a própria conversa. Se dois ouvirem o mesmo "Helena", só o primeiro responde. Um pedido é atendido por vez.
- Lembretes chamam em todos os cômodos; ao responder em um, os outros param. Timer toca onde foi pedido.
- Pedidos de PC ("abre o Chrome") agem neste computador. Bloqueio e confirmação por voz valem igual.
- Rede: conexão cifrada, só da rede local, com código secreto (`[rede]` em `config.toml`). Reserve um IP fixo para o PC no roteador. Para trocar o código, apague `dados/rede.json` e `dados/rede.pem`.
- Não funciona? No aparelho: `journalctl --user -u helena -f`. No PC: `dados/agente.log`.
