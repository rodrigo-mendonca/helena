# Créditos e licenças

O código deste projeto está sob a licença [MIT](LICENSE). Os componentes abaixo têm licença própria. Os marcados com ↓ não estão neste repositório: são baixados da origem na sua máquina.

## Atenção ao uso comercial
A voz natural usa os pesos do **OmniVoice, sob CC BY-NC: só uso não comercial**. Para outro uso, escolha `motor = "qwen"` ou `"piper"` e confira as licenças.

## Modelos
| Componente | Para quê | Licença |
|---|---|---|
| [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) ↓ | cérebro local | Apache 2.0 |
| [Whisper](https://github.com/openai/whisper) large-v3-turbo, pelo [faster-whisper](https://github.com/SYSTRAN/faster-whisper) ↓ | fala em texto | MIT |
| [OmniVoice](https://huggingface.co/k2-fsa/OmniVoice) ↓ | voz natural | código Apache 2.0; pesos CC BY-NC |
| [Qwen3-TTS 0.6B](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base) ↓ | voz alternativa | Apache 2.0 |
| [Piper pt-BR Helena](https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium), de brunodbarros ↓ | voz leve | MIT |
| [WeSpeaker ResNet221](https://github.com/wenet-e2e/wespeaker), pelo sherpa-onnx ↓ | reconhecer quem fala | código Apache 2.0; modelo CC BY 4.0 (VoxCeleb) |
| [Silero VAD](https://github.com/snakers4/silero-vad) ↓ | perceber fala | MIT |

## Personagem e tela
| Componente | Licença |
|---|---|
| AvatarSample_A, amostra do VRoid Studio (pixiv) ↓ | [condições da pixiv](https://vroid.pixiv.help/hc/en-us/articles/4402394424089) |
| Vita, amostra do VRoid Studio (pixiv) ↓ | CC0 |
| Cabelo do VRM1_Constraint_Twist_Sample, © 2022 pixiv Inc. ↓ | [VRM Public License 1.0](https://vrm.dev/licenses/1.0/) |
| [three.js](https://github.com/mrdoob/three.js) 0.188 e [three-vrm](https://github.com/pixiv/three-vrm) 3.6.1, em `web/vendor.js` | MIT ([1](licencas/three.js.txt), [2](licencas/three-vrm.txt)) |
| Fonte [M PLUS Rounded 1c](https://github.com/coz-m/MPLUS_FONTS) | [SIL OFL 1.1](licencas/fonte-OFL.txt) |

## Vozes de `voices/`
São gravações sintéticas, geradas a partir de leituras públicas.
- `paulista` e `capital`: leitoras do [Mozilla Common Voice](https://commonvoice.mozilla.org) (CC0).
- `simpatica` e `calma`: feitas com o OmniVoice a partir de `paulista`.
- `conversa` e `brasileira`: leitora do [FLEURS](https://huggingface.co/datasets/google/fleurs), do Google (CC BY 4.0).

## Programas e bibliotecas
[Ollama](https://github.com/ollama/ollama) (MIT), [CTranslate2](https://github.com/OpenNMT/CTranslate2) (MIT), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0), [faster-qwen3-tts](https://github.com/andimarafioti/faster-qwen3-tts) (MIT), [LiveKit](https://github.com/livekit/python-sdks) (Apache 2.0), [Piper](https://github.com/OHF-Voice/piper1-gpl) (GPL 3.0), [pystray](https://github.com/moses-palmer/pystray) (LGPL 3.0), [ddgs](https://github.com/deedy5/ddgs) (MIT) e as demais de `requirements.txt`. Opcional: [DeskDive](https://github.com/lymvista/DeskDive) (Apache 2.0).

O Piper é GPL: se você distribuir um pacote pronto que o inclua, as condições da GPL valem para o pacote.

## Serviços opcionais
Claude Code (Anthropic), Codex (OpenAI), Grok Build (xAI) e Antigravity (Google) são programas de terceiros, usados com a sua conta e sob os termos deles. Este projeto não tem ligação com essas empresas, nem com Home Assistant, Amazon ou pixiv. As marcas são dos seus donos.
