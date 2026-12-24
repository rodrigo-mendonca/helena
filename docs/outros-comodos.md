# Outros aparelhos: computador convidado, Raspberry Pi, servidor e Android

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

## Servidor com ZimaOS, CasaOS ou Docker
O microfone e a caixa USB ficam ligados no servidor, e ela roda nele em um container leve, sem placa de vídeo. Testado em um ZimaOS com uma barra de som USB.

1. Ligue o microfone e a caixa no servidor.
2. No principal, abra **Conectar outro aparelho...**. Ele cria o `dados/servidor.yaml`, já com o código e a senha da página. É secreto como o código.
3. No ZimaOS: **+** > **Install a customized app** > **Import** > **Docker Compose**. Cole o conteúdo, troque `HELENA_SALA` pelo cômodo e instale.
4. Abra o aplicativo para vê-la no navegador e digite a senha.

| Variável | Para quê |
|---|---|
| `HELENA_CODIGO` | código do principal |
| `HELENA_SALA` | cômodo, igual ao do Home Assistant |
| `HELENA_SENHA` | senha da página, 6 letras ou mais; vazia, a página fica desligada |
| `HELENA_MICROFONE`, `HELENA_CAIXA` | parte do nome do aparelho; vazio usa o USB |
| `HELENA_VOLUME`, `HELENA_GANHO` | volume da caixa e do microfone, de 0 a 100 |

- **Não ouve ou não fala:** veja o registro do container. Ele mostra as placas que encontrou. Se não aparecer nenhuma, rode `ls /dev/snd` no terminal do servidor: sem resultado, o sistema não reconheceu o aparelho.
- **Caixa por Bluetooth ou P2:** só funciona se o servidor a mostrar como placa de som do Linux (ALSA).
- Outro programa usando a mesma placa (Plex, Roon) impede a Helena de usá-la.
- A página abre em `http://`, sem cifra: use só na rede de casa e não abra a porta 8765 para a internet. O som e a conversa até o principal vão cifrados.
- Sem publicação da imagem, dá para montá-la no servidor: `docker build -t ghcr.io/rodrigo-mendonca/helena-sala:latest satelite`.

## Echo Show, tablet ou celular Android
O aplicativo é o `Helena.apk`, para Android 8 ou mais novo. Testado em um celular com Android 16; **ainda não em um Echo Show**.

**No Echo Show**, antes é preciso trocar o sistema da Amazon pelo LineageOS. Veja os [modelos e o passo a passo do projeto lineageos-echo-kiosk-satellite](https://github.com/jxlarrea/lineageos-echo-kiosk-satellite): Show 5 e Show 8, de 1ª e 2ª geração. Isso tira a Alexa do aparelho e pode inutilizá-lo; é por sua conta. Se a imagem já trouxer outro assistente, desligue o microfone dele: só um aplicativo pode ouvir por vez.

1. Instale o `Helena.apk` e abra. Pelo cabo, com o `adb`, `python ferramentas/instalar_android.py "Cozinha"` instala e já envia o código.
2. Cole o código, diga o cômodo e libere o microfone.
3. No **⋮** do canto, **Abrir ao ligar o aparelho** torna a Helena a tela inicial.
4. **Tornar assistente padrão**, no mesmo menu, põe a Helena no lugar do Google Assistente.

- Com pouca memória, ela usa uma versão mais leve do desenho.
- O 3D precisa do Android System WebView 94 ou mais novo. Com um mais antigo, só a conversa aparece.
- O microfone fica ligado enquanto o aplicativo estiver aberto, com um aviso na barra do Android. O som vai só para o principal.
- Para você poder interromper a fala dela, o eco é retirado no principal.

Para compilar: `python ferramentas/compilar_android.py`. Precisa só do Java 17 ou mais novo.

## Como funciona
- Dê ao aparelho o nome do cômodo no Home Assistant: assim "apaga a luz" vale para ele. Cada aparelho precisa de um nome diferente.
- Cada um tem a própria conversa e a própria tela. Se dois ouvirem o mesmo "Helena", só o primeiro responde.
- Dá para conversar em vários aparelhos ao mesmo tempo. O modelo e a voz têm uma fila: cada um atende uma frase por vez e alterna entre as conversas, sem gastar mais memória da placa. Mouse, teclado e janelas do principal ficam com um pedido até ele acabar.
- **Chamar em outro cômodo:** "chama a Ana na sala", "avisa na cozinha que o jantar está pronto", "fala para a Ana que eu já vou" (sem cômodo, em todos). O aparelho de lá fala, espera a resposta por 25 segundos e a traz de volta.
- Lembretes e avisos da agenda perguntam "você está aí?" em todos, não só onde foram pedidos. Ao responder em um, os outros param e ela segue só ali. Um aparelho ocupado ou que acabou de conectar entra no chamado assim que puder. Timer toca onde foi pedido.
- Pedidos de PC ("abre o Chrome") agem **no principal**, não no aparelho.
- **Webcam:** a de um computador convidado (Windows, Raspberry ou outro Linux) também serve: "mostra a webcam do quarto". Quando o pedido vem de outro cômodo, ela avisa em voz alta no aparelho da câmera. Para proibir em um deles: desmarque em **Trocar o código, o cômodo ou a webcam...** (Windows), instale com `--sem-webcam` (Linux) ou use `HELENA_WEBCAM: "nao"` (servidor). No servidor, ligue a câmera nas linhas `devices` do `compose.yaml`. No Android, ainda não.
- Permissão e confirmação por voz valem igual.
- Rede: ligação cifrada, só da rede local, com código secreto (`[rede]` em `config.toml`). A página do convidado só abre nele mesmo. Reserve um IP fixo para o principal no roteador.
- Para trocar o código, apague `dados/rede.json` e `dados/rede.pem`, reabra a Helena e conecte os aparelhos de novo.

## Não funciona?
- **Não encontra o principal:** confira se os dois estão na mesma rede e se o firewall do Windows do principal permite o Python.
- **Raspberry:** `journalctl --user -u helena -f`. **Principal:** `dados/agente.log`.
