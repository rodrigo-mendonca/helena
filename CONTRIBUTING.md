# Contribuir

1. Descreva a ideia ou o problema numa Issue antes de mudanças grandes.
2. Mantenha o código e as falas em português do Brasil, com frases curtas.
3. Antes de enviar:
```
python -X utf8 -m unittest discover testes
python -X utf8 ferramentas\compilar.py
```

O segundo comando procura seus nomes, endereços e segredos nos arquivos que o Git levaria e gera o `dist\Helena.exe`.

Para rodar direto do código, copie o `Helena.exe` para a pasta do projeto e abra: ele percebe que está ali e usa os arquivos dela, sem instalar em outro lugar.

Para lançar uma versão, mude o `VERSAO` e envie uma tag `v` com o mesmo número. O GitHub compila e publica o exe.

Regras do projeto:
- Permissão e confirmação ficam no código, nunca só no texto enviado ao modelo.
- Um cérebro novo entra sem ferramentas próprias e com teste em `testes/`.
- Modelos e imagens precisam de origem e licença em `CREDITOS.md`.
