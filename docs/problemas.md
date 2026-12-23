# Problemas comuns

O que acontece fica em `dados/agente.log` (ícone perto do relógio > **Abrir registro**). Ele tem o que foi dito: não o publique inteiro numa Issue.

## Ela não me ouve
- Ela usa sempre o microfone padrão do Windows e troca junto, em segundos, se você mudar lá. `[audio] microfone` fixa outro.
- No `dados/agente.log`, "ouvi uma fala, mas não o meu nome" quer dizer que o som chegou e o nome não foi entendido.
- Para ver qual está em uso, passe o mouse no botão do microfone, na tela, ou veja `dados/agente.log`.

## Ela me confunde com outra pessoa
Cada fala aparece no registro com a nota de cada voz: 0,45 ou mais é reconhecida. Ícone > **Ensinar a voz do administrador** refaz o cadastro.

## Demora ou falta memória de vídeo
- No `config.local.toml`, use `motor = "piper"` em `[voz]`: libera cerca de 3 GB.
- Ou troque o cérebro em **Configurar de novo...**: sem o Ollama, a placa só cuida da fala.

## O serviço de nuvem não responde
- "A cota acabou": é o limite do seu plano; espere ou escolha outro em **Configurar de novo...**.
- "Precisa de login": ícone perto do relógio > **Configurar de novo...** > **Entrar na conta**.

## A instalação parou
A janela mostra o motivo e tem **Tentar de novo** e **Copiar detalhes**. O que já foi baixado por completo é aproveitado. O registro do Ollama fica em `dados/ollama.log`.

## Testar sem executar nada
Na pasta da instalação (`%LOCALAPPDATA%\Helena`):
```
python\python.exe -X utf8 -m agent --texto "apaga a luz" --simular
```

## Limites
- "Não deu certo" ou "tenta de novo" repete a última ação.
- O DeskDive aceita um controlador por vez: com o OpenBot usando, o clique visual fica indisponível.
- O agente não digita em terminais nem controla janelas abertas como administrador.
- `docker compose --profile extras up -d` sobe Piper e openWakeWord em container, para satélites do HA.
