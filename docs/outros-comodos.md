# Outros aparelhos: computador convidado, Raspberry Pi e Android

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

## Echo Show, tablet ou celular Android
**Ainda não foi testado em um aparelho de verdade.** O aplicativo é o `Helena.apk`, para Android 8 ou mais novo.

**No Echo Show**, antes é preciso trocar o sistema da Amazon pelo LineageOS. Veja os [modelos e o passo a passo do projeto lineageos-echo-kiosk-satellite](https://github.com/jxlarrea/lineageos-echo-kiosk-satellite): Show 5 e Show 8, de 1ª e 2ª geração. Isso tira a Alexa do aparelho e pode inutilizá-lo; é por sua conta. Se a imagem já trouxer outro assistente, desligue o microfone dele: só um aplicativo pode ouvir por vez.

1. Instale o `Helena.apk` e abra. Pelo cabo, com o `adb`, `python ferramentas/instalar_android.py "Cozinha"` instala e já envia o código.
2. Cole o código, diga o cômodo e libere o microfone.
3. No **⋮** do canto, **Abrir ao ligar o aparelho** torna a Helena a tela inicial.

- Com pouca memória, ela usa uma versão mais leve do desenho.
- O 3D precisa do Android System WebView 94 ou mais novo. Com um mais antigo, só a conversa aparece.
- O microfone fica ligado enquanto o aplicativo estiver aberto, com um aviso na barra do Android. O som vai só para o principal.
- Para interromper a fala dela, o aparelho usa o cancelamento de eco do Android, se houver. Sem ele, fale mais alto que a caixa.

Para compilar: `python ferramentas/compilar_android.py`. Precisa só do Java 17 ou mais novo.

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
