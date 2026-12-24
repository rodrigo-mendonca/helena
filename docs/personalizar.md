# Personalizar

O jeito fácil é o ícone perto do relógio > **Configurar de novo...**. Para o resto, edite o `config.local.toml`: copie para ele só as linhas do `config.toml` que quiser mudar, com a seção. Ele vence o padrão e não vai para o Git. Feche e abra a assistente para valer.

## Nome
```toml
[ativacao]
nomes = ["Sofia"]
```
Funcionam bem: Helena, Sofia, Marina, Atena, Luísa, Cecília. O reconhecimento de voz usa o primeiro nome da lista para acertar a escrita.

## Personagem
```toml
[personagem]
cabelo = "castanho"            # ruivo, castanho, preto, loiro, rosa, azul, roxo, verde ou prata
olhos = "verde"                # castanho, mel, verde, azul, cinza ou violeta
pele = "#e8b796"
```
Cabelo e olhos também aceitam duas cores, sombra e luz: `["#702612", "#de6838"]`.

**Seu próprio modelo:** ponha um arquivo `.vrm` em `personalizar/` e aponte para ele. O [VRoid Studio](https://vroid.com/en/studio), gratuito, cria um. Ele aparece como foi criado, sem as cores acima.
```toml
[personagem]
arquivo = "meu-modelo.vrm"
```

![Dois exemplos: cabelo preto e olhos azuis; cabelo loiro, olhos verdes e pele morena](personalizar.jpg)

## Cores da tela
```toml
[cores]
ouvindo = "#3ddc97"
pensando = "#5aa9ff"
falando = "#ffb347"
```

## Voz
```toml
[voz]
motor = "omni"     # omni (mais natural), qwen (começa antes) ou piper (leve)
voz = "paulista"   # paulista, capital, simpatica, calma, conversa ou brasileira
ritmo = 1.0        # só no omni: 0.95 fala mais devagar
```
A voz copia o timbre e o sotaque de uma gravação. Para usar outra, ponha em `voices/` um `nome.wav` (5 a 10 s, sem ruído) e um `nome.txt` com o que é dito. **Use só vozes suas ou com permissão da pessoa.**

## Cérebro
```toml
[llm]
cerebro = "claude"          # ollama, claude, codex, grok ou antigravity
modelo_nuvem = ""           # vazio = o recomendado
imagens_na_nuvem = false    # true: também envia fotos das câmeras e da tela
```

## Docker, se preferir
Por padrão, o Whisper e o Ollama rodam direto no Windows. Para usá-los em contêineres, com o Docker Desktop:
```toml
[servicos]
docker = true
```
O nome da assistente para o Whisper do contêiner vem de `ASSISTENTE_NOME`, no `.env`.

## Outros ajustes
Cada opção está explicada no `config.toml`: frases que encerram a conversa, microfone, horário silencioso, jogos, dispositivos que pedem confirmação e música que a faz dançar.
