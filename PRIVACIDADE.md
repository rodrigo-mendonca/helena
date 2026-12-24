# Política de privacidade

A Helena roda no seu computador. O projeto não tem servidor, não cria conta, não mostra anúncios e não recebe nenhum dado seu.

**Este programa não transfere informações para outros sistemas da rede, a não ser quando isso é pedido por quem o instala ou usa.** (*This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.*) Os casos são estes:

## Na instalação
- **Downloads:** Python (nuget.org), bibliotecas (pypi.org e pytorch.org), modelos (huggingface.co e github.com) e Ollama (github.com e ollama.com). Esses sites veem o seu endereço de internet, como em qualquer download. O envio de estatísticas de uso da biblioteca da Hugging Face fica desligado.

## No uso, conforme o que você escolher
- **Cérebro na nuvem:** se você escolher Claude Code, Codex, Grok Build ou Antigravity, vão para a empresa do serviço o texto do que foi dito, a lista de dispositivos da casa, o nome e as notas de quem fala. Vale a política de privacidade dela: [Anthropic](https://www.anthropic.com/legal/privacy), [OpenAI](https://openai.com/policies/privacy-policy/), [xAI](https://x.ai/legal/privacy-policy) ou [Google](https://policies.google.com/privacy). Com o Ollama, que é o padrão, isso não acontece.
- **Fotos das câmeras, da webcam e da tela:** só vão para o cérebro na nuvem se você ligar essa opção, que vem desligada, e pedir para ela olhar.
- **Pesquisas:** quando você pede informação atual, o texto da pesquisa vai para Bing, Google, Yahoo e DuckDuckGo.
- **Sites e programas:** abrem quando você pede.
- **Home Assistant:** se você ligar a casa, os comandos vão para o endereço que você informou.
- **Outros aparelhos:** se você ligar, o som e a tela passam cifrados entre os aparelhos e este computador, só na rede local.

- **Webcam:** só abre quando alguém com permissão pede, e fecha em seguida. A imagem não é gravada em disco; de um convidado para este computador, vai cifrada pela rede local. Pode ser desligada em cada computador.

## O que nunca sai
O som do microfone, fora da ligação com os seus outros aparelhos, e as assinaturas de voz.

## O que fica guardado neste computador
- Assinaturas de voz, notas, aniversários, agendas, lembretes e o registro do que foi dito, na pasta `dados`.
- O token do Home Assistant, no arquivo `.env`.

Ninguém além de quem usa este computador tem acesso. Ao remover o programa, você escolhe se quer apagar tudo.

## Como desligar
Escolha o Ollama como cérebro, deixe a casa e os outros aparelhos desligados e não peça pesquisas: depois de instalada, ela funciona sem enviar nada. Tudo se muda em **Configurar de novo...**, no ícone perto do relógio.
