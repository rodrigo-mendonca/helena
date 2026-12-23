# Assinatura do código (Code signing policy)

**Situação: o `Helena.exe` ainda não é assinado.** O projeto está se preparando para pedir a assinatura gratuita da SignPath Foundation. Esta é a política que vale a partir da aprovação:

> Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

## Quem faz o quê (team roles)
- **Autor e revisor (committers and reviewers):** [rodrigo-mendonca](https://github.com/rodrigo-mendonca)
- **Aprovador (approvers):** [rodrigo-mendonca](https://github.com/rodrigo-mendonca)

Toda contribuição de fora é revisada antes de entrar. Cada versão assinada é aprovada à mão. As contas do GitHub e da SignPath precisam usar verificação em duas etapas.

## O que é assinado
Só o `Helena.exe`, compilado pelo GitHub a partir de uma tag deste repositório ([versao.yml](../.github/workflows/versao.yml)). Ele contém apenas o código e os arquivos daqui, todos de código aberto ou com licença livre. O que ele baixa depois vem da origem, não é assinado por nós e tem licença própria, listada em [CREDITOS.md](../CREDITOS.md). Entre esses itens, os pesos da voz natural são só para uso não comercial.

## O que o instalador muda no computador
Ele avisa antes e só age se a pessoa aceitar: cria a pasta `%LOCALAPPDATA%\Helena`, um atalho no menu Iniciar e o registro em **Aplicativos**, por onde se remove. Não pede administrador, não instala serviços nem drivers e não muda a segurança do Windows. Abrir junto com o Windows é opcional.

## Privacidade (privacy policy)
[PRIVACIDADE.md](../PRIVACIDADE.md), mostrada também antes da instalação.

## Conferir um download
O SHA-256 de cada versão está ao lado do arquivo:
```
certutil -hashfile Helena.exe SHA256
```
