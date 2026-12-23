<p align="center"><img src="web/logo.svg" width="112" alt=""></p>
<h1 align="center">Helena</h1>
<p align="center">Assistente de voz em português do Brasil que atende pelo nome, conhece quem fala<br>e controla a casa e o computador.</p>

![Tela da Helena: a personagem 3D à esquerda e a conversa à direita](docs/tela.jpg)

> **English:** Helena is a local, Brazilian Portuguese voice assistant for Windows. She wakes by name, recognizes who is speaking, controls Home Assistant and the PC, and shows an anime-style 3D character. The brain can be a local model (Ollama) or your own Claude Code, Codex, Grok Build or Antigravity account. Documentation and voice are in Portuguese.

## O que ela faz
- **Conversa de verdade:** diga o nome uma vez e siga falando. Dá para interromper.
- **Conhece as pessoas pela voz:** você decide, falando, quem ela atende.
- **Cuida da casa** pelo [Home Assistant](https://www.home-assistant.io): luzes, ar, persianas, aspirador, Alexa e câmeras ao vivo na tela.
- **Controla o Windows:** programas, janelas, volume, mouse, teclado e o que está na tela.
- **Lembra e avisa:** timers, agenda e lembretes de cada pessoa, rotinas e "me avisa quando...".
- **Aparece em outros aparelhos:** um segundo computador ou um Raspberry Pi mostra a Helena, ouve e fala; o principal faz o trabalho.
- **Fica à vista na ilha:** ao minimizar a tela, uma pílula no topo do monitor mostra o que ela ouve e diz.
- **Pede confirmação** para portas, garagem, tomadas, compras e mensagens.

## Do que precisa
- Windows 11, 64 bits
- Placa de vídeo NVIDIA
- Microfone e caixa de som ou fone
- Cerca de 25 GB livres

Não precisa de Docker, de Python nem de senha de administrador: o `Helena.exe` cuida de tudo.

| Cérebro | Memória da placa | Privacidade | Tempo para pensar* |
|---|---|---|---|
| **Ollama** (neste PC) | 16 GB com a voz natural; 12 GB com a voz leve | a conversa não sai do PC | 0,3 a 1 s |
| **Claude Code** | 8 GB | o texto vai para a Anthropic | 1 a 5 s |
| **Grok Build** | 8 GB | o texto vai para a xAI | 4 a 15 s |
| **Codex** | 8 GB | o texto vai para a OpenAI | não medido |
| **Antigravity** | 8 GB | o texto vai para o Google | não medido |

<sub>*Medido numa RTX 5080, a única placa testada; as outras memórias são estimativas. Tempo do cérebro até a primeira frase, em poucas perguntas; entender a fala e gerar a voz somam cerca de 1,3 s. Comandos comuns, como "apaga a luz", não passam pelo cérebro e são rápidos em todos. O Codex e o Antigravity ainda não foram testados até o fim.</sub>

## Instalar
1. Baixe o **`Helena.exe`** na [página de versões](../../releases/latest) e abra.
2. Escolha o nome dela, o cérebro, a voz e a aparência. O Home Assistant é opcional.
3. Espere os downloads. A janela some quando ela fica pronta.
4. Diga o nome dela e leia as cinco frases, para ela aprender a sua voz.

![Janela de configuração, na escolha do cérebro](docs/configurar.png)

O programa ainda não tem assinatura digital, então o Windows pode mostrar um aviso azul: **Mais informações > Executar assim mesmo**. Se preferir, confira o SHA-256 publicado junto, ou compile você mesmo.

Se o cérebro escolhido não estiver no PC, a janela instala e abre o login. Para mudar algo depois: ícone perto do relógio > **Configurar de novo...**. Para remover: **Configurações do Windows > Aplicativos**.

## Assinatura e privacidade
Veja a [política de assinatura (code signing policy)](docs/assinatura.md) e a [política de privacidade](PRIVACIDADE.md). O projeto não recebe nenhum dado seu.

## Compilar
Com [Python 3.11](https://www.python.org/downloads/) e Git, na pasta do projeto:
```
python ferramentas/compilar.py
```
Isso gera o `dist/Helena.exe`. O compilador já vem no Windows. O exe tem cerca de 2 MB: leva o código do projeto e baixa o resto da origem, conferindo cada arquivo.

## Saiba mais
| | |
|---|---|
| [Usar](docs/usar.md) | o que dizer, pessoas, tela |
| [Personalizar](docs/personalizar.md) | nome, personagem, cores, voz, cérebro |
| [Home Assistant](docs/home-assistant.md) | ligar a casa, câmeras e Alexa |
| [Outros aparelhos](docs/outros-comodos.md) | computador convidado e Raspberry Pi |
| [Problemas comuns](docs/problemas.md) | quando algo não funciona |
| [Por dentro](docs/arquitetura.md) | como o código se organiza |
| [Segurança](SECURITY.md) | limites da voz e cuidados |
| [Privacidade](PRIVACIDADE.md) | o que sai do computador |

## Licença
Código sob [MIT](LICENSE). Modelos, vozes e personagem têm licenças próprias, listadas em [CREDITOS.md](CREDITOS.md). **A voz natural só pode ser usada sem fins comerciais.**
