# Por dentro

```
microfone > cancelamento de eco > Whisper > nome e voz reconhecidos > permissão
   > atalho rápido (agent/fast.py) ou cérebro (agent/cerebro.py)
   > Home Assistant, Windows ou extras > voz e tela
```

A webcam (`agent/webcam.py` escolhe qual; `satelite/webcam.py` captura) só abre durante um pedido, e as imagens ficam só na memória.

As permissões e confirmações ficam no código (`agent/access.py`, `agent/ha.py`, `agent/pc.py`). O modelo de linguagem pede ações; ele não decide quem pode nem pula uma confirmação.

| Arquivo | Função |
|---|---|
| `agent/fast.py` | comandos comuns, sem LLM |
| `agent/llm.py` | LLM, ferramentas e fala frase a frase |
| `agent/cerebro.py` | Ollama, Claude Code, Codex, Grok Build ou Antigravity |
| `programa/` | `Helena.exe`, em C#: instala, configura, abre, remove e desenha a ilha |
| `agent/configurar.py` | confere e grava o que a janela de configuração pede |
| `agent/preparar.py` | baixa os modelos, conferindo cada um |
| `agent/escuta.py` | Whisper: fala em texto |
| `agent/ollama.py` | liga o Ollama e o fecha junto com ela |
| `agent/ha.py` | MCP do Home Assistant e travas |
| `agent/pc.py` | apps, janelas, volume, teclado, cliques |
| `agent/rooms.py` | outros aparelhos pela rede, com som e tela; o programa deles fica em `satelite/` |
| `agent/people.py` | reconhecimento de quem fala |
| `agent/access.py` | apresentação e permissões |
| `agent/agenda.py` | entende "toda sexta às seis me lembra..." sem o LLM |
| `agent/calling.py` | chama a pessoa na hora do lembrete e espera a resposta |
| `agent/compromissos.py` | agenda de cada pessoa e da casa |
| `agent/pesquisa.py` | pesquisa na internet, pelo servidor MCP do `ddgs` |
| `agent/extras.py` | lembretes, avisos e memória |
| `agent/rotinas.py` | rotinas por frase ou acontecimento, salvas aqui ou no Home Assistant |
| `agent/audio.py` | microfone, eco, Whisper e voz |
| `agent/system.py` | ícone, início automático, jogos e recuperação de quedas |
| `agent/deskdive.py` | visão da tela e clique visual pelo DeskDive (pergunte "está com acesso ao DeskDive?" para ela testar) |
| `web/` | tela: `personagem.js` (3D), `corpo.js`, `acoes.js` (gestos), `vida.js` (clima e festas) |
| `agent/fila.py`, `agent/interfone.py` | conversas em paralelo (fila do modelo e da voz) e recados entre aparelhos |
| `android/` | aplicativo do Echo Show, tablets e celulares, em Java |
| `satelite/container.py`, `Dockerfile`, `compose.yaml` | o mesmo programa de sala, em container para servidores |
| `satelite/` | programa do computador convidado e do Raspberry |

## Os cérebros
O Ollama usa a API local, com ferramentas nativas. Os agentes de linha de comando recebem a conversa pela entrada padrão e respondem em texto; uma ação vem como `FERRAMENTA {"name": ..., "arguments": ...}`. Eles rodam numa pasta vazia, sem as próprias ferramentas:

| Cérebro | Como fica isolado |
|---|---|
| Claude Code | `--tools ""`, `--restricted`, `--safe-mode`, sem MCP e sem gravar a sessão |
| Codex | `--sandbox read-only`, terminal e plugins desligados, `--ephemeral`, sem a configuração da pessoa |
| Grok Build | só a ferramenta de anotações, sem internet, subagentes, memória ou MCP |
| Antigravity | regras que negam comandos, arquivos, internet e MCP, só naquela execução |

Para incluir outro, acrescente uma entrada em `AGENTS` e trate `command`, `stdin` e `text_of`.
