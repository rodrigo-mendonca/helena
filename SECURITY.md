# Segurança e privacidade

## O que sai do computador
| Situação | O que sai |
|---|---|
| Cérebro `ollama` | nada da conversa, fora as pesquisas |
| Cérebro na nuvem | o texto do que foi dito, a lista de dispositivos, o nome e as notas de quem fala |
| "Pesquisa..." | o texto da pesquisa |
| Fotos da tela e das câmeras | só com `imagens_na_nuvem = true` |

O som do microfone e as assinaturas de voz nunca saem da sua rede.

## Limites que você precisa conhecer
- **Voz não é senha.** Uma gravação ou uma voz parecida pode enganar. Não exponha fechaduras e alarmes sem pensar nisso; eles sempre pedem confirmação.
- **O microfone fica aberto.** Fora de uma conversa, as falas sem o nome são transcritas no PC e descartadas.
- `dados/` guarda as assinaturas de voz, o registro com o que foi dito e o código dos outros cômodos. `.env` guarda o token da casa. Não compartilhe.
- A tela só atende este computador. Os outros cômodos usam conexão cifrada, com código, só na rede local. Não abra essas portas no roteador.

## Avisar de uma falha
Use **Security > Report a vulnerability** no GitHub, em vez de uma Issue pública.
