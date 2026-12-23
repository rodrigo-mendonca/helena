# Outros aparelhos: computador convidado e Raspberry Pi

Outro aparelho da casa pode mostrar a Helena, ouvir e falar. O computador **principal** faz todo o trabalho e precisa estar ligado, com ela aberta.

| | Windows | Raspberry Pi 4 ou 5 com desktop | Raspberry Pi 3B+ ou sistema sem desktop |
|---|---|---|---|
| Ela na tela | sim | sim | não |
| Microfone e som | sim | sim | sim |

## Antes, no principal
1. Marque **Vou ligar outros aparelhos** em **Configurar de novo...** (ou `ativa = true` em `[rede]`, no `config.local.toml`).
2. Ícone da Helena > **Conectar outro aparelho...**. Abre um texto com o código e os comandos prontos.

O código é uma senha. Vale só na rede da casa; não o envie a ninguém de fora.

## Outro computador com Windows
1. Abra o `Helena.exe` nele e escolha **Convidado**. Não precisa de placa NVIDIA; ocupa cerca de 150 MB.
2. Cole o código e diga em que cômodo ele fica.

O ícone perto do relógio abre a tela, troca o código, liga junto com o Windows e fecha.

## Raspberry Pi
- Sistema de **64 bits**: Raspberry Pi OS, Debian ou Ubuntu. Para vê-la na tela, a versão com desktop.
- Copie os arquivos e rode o comando que o principal mostra. Com `--tela`, ela abre em tela cheia quando o aparelho liga; sem isso, fica só o som. F11 sai da tela cheia.
- Se o desenho ficar pesado, ela diminui a qualidade sozinha.
- Prefira um microfone com cancelamento de eco (viva-voz USB, por exemplo).

## Como funciona
- Dê ao aparelho o nome do cômodo no Home Assistant: assim "apaga a luz" vale para ele. Cada aparelho precisa de um nome diferente.
- Cada um tem a própria conversa e a própria tela. Se dois ouvirem o mesmo "Helena", só o primeiro responde. Um pedido é atendido por vez.
- Lembretes e avisos da agenda chamam em todos; ao responder em um, os outros param. Timer toca onde foi pedido.
- Pedidos de PC ("abre o Chrome") agem **no principal**, não no aparelho.
- Permissão e confirmação por voz valem igual.
- Rede: ligação cifrada, só da rede local, com código secreto (`[rede]` em `config.toml`). A página do convidado só abre nele mesmo. Reserve um IP fixo para o principal no roteador.
- Para trocar o código, apague `dados/rede.json` e `dados/rede.pem`, reabra a Helena e conecte os aparelhos de novo.

## Não funciona?
- **Não encontra o principal:** confira se os dois estão na mesma rede e se o firewall do Windows do principal permite o Python.
- **Raspberry:** `journalctl --user -u helena -f`. **Principal:** `dados/agente.log`.
