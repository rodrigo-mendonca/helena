# Usar

Os exemplos usam o nome Helena; o seu pode ser outro.

- Abra a **Helena** pelo menu Iniciar. Se ela já estiver aberta, isso mostra a tela. Para fechar: ícone perto do relógio > **Sair**.
- Diga **"Helena"**, sozinho ou já com o pedido ("Helena, apaga a luz"). A sessão fica aberta: siga falando sem repetir o nome.
- Para encerrar: "pode terminar", "tchau", "obrigado", "por hoje é só"... Ela entende outras despedidas e volta a esperar o nome. Também encerra sozinha depois de 15 segundos sem ninguém falar com ela (`inatividade_s`, no `config.toml`).
- Comece a falar para interrompê-la. "Para" só a cala.
- "Sair do modo jogo" traz de volta a voz natural.
- Frase cortada no meio ("apaga a luz do...")? Ela espera o resto por uns 2 s.
- Nome da casa mal entendido? Ela pergunta "Você quis dizer...?".
- Ações sensíveis pedem "confirmo".
- "Modo jogo" libera a VRAM do LLM; o próximo pedido complexo o recarrega. Ele liga sozinho uns 5 segundos depois de um jogo abrir e desliga quando o jogo fecha. Ela reconhece os jogos das lojas, os que o próprio Windows já identificou, emuladores, jogos de VR e os feitos na Unreal e na Unity. Se faltar algum, ponha o nome em `programas`, em `[jogos]`; para não ligar sozinho, `automatico = false`.

## O que dá para pedir
- "Timer de 10 minutos", "Me lembra amanhã às oito de levar o lixo", "Todo dia às sete me lembra do remédio".
  Na hora, ela acorda e chama quem criou: "João, você está aí?". Só conta o assunto quando essa pessoa responde.
  Sem resposta, chama de novo após 1 e 5 minutos; depois guarda e conta quando ouvir a pessoa. "Agora não" ou "daqui a cinco minutos" adia.
- Rotina agendada: "Todo dia útil às sete e meia acende a luz do quarto e me fala a previsão do tempo". Os comandos rodam depois que você responde.
- "Me avisa quando a temperatura da sala passar de 28 graus".
- Rotina por frase: "Quando eu disser hora do cinema, apaga a luz do escritório e abre a Netflix". Depois, "Helena, hora do cinema".
  Também vale "cria uma rotina chamada cinema que apaga a luz do escritório". Se você parar no meio, ela pergunta o que falta.
- Rotina que dispara sozinha: "Quando a porta da sala abrir depois das dez da noite, acende a luz da sala", "Quando anoitecer, acende a luz do quintal". Ela repete o que entendeu e só cria com "confirmo".
- "Quais rotinas eu tenho?", "Apaga a rotina hora do cinema".
- Onde ficam: só com coisas da casa e o cômodo dito, vira um script do Home Assistant; o que dispara sozinho vira automação lá, e funciona com este PC desligado. O que usa computador, pesquisa ou fala, ou não diz o cômodo, fica neste PC, em `dados/agenda.json`.
  No Home Assistant, os nomes terminam em "(Helena)", e ela só altera ou apaga o que ela mesma criou. A chave precisa ser de um administrador.
- Fechadura, portão, garagem e alarme nunca entram em rotina que dispara sozinha; numa rotina por frase, precisam ser pedidos à parte.
- Webcam: "Olha pela webcam e me diz o que você vê", "Você consegue me ver?", "O que eu tenho na mão?", "Tira uma foto minha". Ela tira uma foto, mostra na conversa e conta o que aparece. "Mostra a webcam" abre ao vivo por até 3 minutos; "fecha a webcam" encerra.
  Vale a do aparelho em que você está; diga o cômodo para outra: "o que você vê na webcam da sala?". Nesse caso, ela avisa em voz alta lá. A câmera só abre quando alguém com permissão pede, e nada é gravado em disco. Para proibir: `ativa = false` em `[webcam]`.
- "Qual a cotação do dólar?", "Vai chover amanhã em Curitiba?": pesquisa na internet; o texto da pesquisa sai deste PC. Ela avisa que está pesquisando (se qualquer pedido demorar, toca um som baixinho e avisa; para tirar o som, `som_de_espera = false` em `[voz]`), consulta vários buscadores e lê até três páginas. O tempo máximo fica em `[pesquisa]`, no `config.toml`.

## Agenda de cada pessoa
Ela sabe de quem é a agenda pela voz. Cada um só ouve e muda a própria; nem o administrador ouve a dos outros.
- "Marca dentista quinta às três", "Tenho reunião amanhã às dez, anota pra mim", "Marca inglês toda terça às sete da noite".
- "O que eu tenho amanhã?", "Como está minha agenda da semana?", "Qual o meu próximo compromisso?", "Quando é o dentista?".
- "Passa o dentista para sexta às quatro", "Desmarca o dentista".
- **Agenda da casa**, que todos com permissão ouvem: "Marca jantar sábado às oito da noite na agenda da casa".
- Sem dizer manhã ou tarde, de uma às seis ela entende à tarde. Ela sempre repete o que anotou.
- Avisa 30 minutos antes, chamando a pessoa pelo nome; o que não tem hora, às 8 do dia. Mude em `[agenda]`, no `config.toml`. Para um só: "me avisa da reunião uma hora antes" ao marcar.
- O aviso toca na caixa de som: depois que a pessoa responde, quem estiver perto também ouve.
- Fica em `dados/agenda.json`, neste PC, sem ligação com o Google Agenda ou o Outlook. "Apaga a minha voz" apaga também a agenda da pessoa.

## Quem ela atende
- **A primeira voz que ela ouvir vira a do administrador** (`administrador` em `config.toml`). Ela pede para ler cinco frases em voz alta, que aparecem grandes na tela.
  - Só conta o que for a frase pedida, lida pela mesma voz. Conversa ao lado e TV não entram.
  - Sem a tela, ou dizendo "não consigo ler", ela dita e você repete. "Depois" deixa para outra hora.
  - Não é você? "Eu sou a Maria" faz ela tratar como pessoa nova. As frases ficam em `LINES`, em `agent/access.py`.
- Pessoa nova: ela pergunta o nome, salva a voz e avisa que não pode atender até ouvir o administrador.
- Dar permissão, **só com a voz do administrador**: "pode responder a pessoa Maria", "eu dou permissão para a Maria", "libera a Maria". Logo depois da apresentação, basta "eu autorizo".
- Também entende "pode dar permissão para ela", "a Ana tem permissão?" e "corrige o nome dela para Ana". Quem disser "eu sou a Ana" no meio da conversa de outra pessoa passa pela apresentação. `agente.log` mostra a nota de cada voz (0,45 ou mais: reconhecida).
- Remover: "remove a permissão da pessoa Maria", "bloqueia a Maria". Também pelo ícone, em **Quem ela atende**.
- "Quem tem permissão?" lista todos. "Torna a Maria administradora" dá os mesmos poderes.
- Ela não reconhece mais o administrador? Ícone > **Ensinar a voz do administrador**.
- `exigir = false` volta a atender qualquer pessoa.
- Limite: voz não é senha. Uma gravação ou uma voz muito parecida pode enganar.

## Pessoas
- Voz nova: ela pergunta o nome e registra. Depois cumprimenta pelo nome. Na dúvida, não arrisca um nome.
- "Quem sou eu?", "Quem você conhece?", "Meu nome é...", "Me chama de...", "Esquece a minha voz", "Apaga a voz da Maria".
- "Lembra que eu gosto do ar em 22 graus" guarda uma nota só sua.
- Fica em `dados/pessoas.json`, neste PC: uma assinatura numérica da voz, nunca o áudio.

## A tela
Abre junto com a assistente. Depois, use o ícone perto do relógio > **Abrir a tela da Helena**, ou http://127.0.0.1:8765 no navegador.
- A personagem mostra o estado: dormindo (espera o nome), verde (ouve), azul (pensa), laranja (fala), vermelho (microfone desligado), roxo (modo jogo).
- Em cada ação ela faz um gesto com um painel: casa, consulta, computador, tela, pesquisa, anotação ou som. Sem permissão, ela cruza os braços e tudo fica vermelho. Os gestos ficam em `web/acoes.js`; `web/corpo.js` impede que mãos, mangas e gorro atravessem o corpo.
- Ela também reage ao que acontece (`web/vida.js` e `agent/mood.py`):
  - **pessoas**: acesso liberado ou removido, e um anel que enche enquanto aprende uma voz;
  - **conversa**: não entendeu, foi interrompida, está demorando, riu, comemorou, ficou séria ou triste. O tom vem de palavras da resposta;
  - **avisos**: lembretes, timers e "me avisa quando..." a acordam;
  - **tempo lá fora**: chuva, tempestade, sol, calor, frio, neve ou nublado, quando você pergunta;
  - **casa**: a luz, a persiana e o ar mudam o cenário;
  - **música**: dança com os programas listados em `musica`, no `config.toml`;
  - **datas**: gorro de Natal (1 a 26 de dezembro), confete no Ano Novo e no aniversário ("meu aniversário é 5 de março"), espreguiça de manhã e fica com sono de madrugada.
- Só funciona neste computador. A conversa da tela fica na memória e some ao fechar a assistente.
- `[interface]` em `config.toml` desliga a tela, impede que abra sozinha ou troca a porta. Os arquivos ficam em `web/`.

## A ilha
Minimize a tela e uma pílula aparece no topo do monitor. Ela mostra se a assistente está ouvindo, pensando ou falando, o que ela diz e os avisos. Clique para abrir a tela, ou arraste para os lados se ela cobrir algo. Com o botão direito, dá para esconder. Ela some sozinha em jogos, vídeos e apresentações em tela cheia. Para desligar de vez: `ilha = false` em `[interface]`.

## Ícone perto do relógio
Cinza: esperando o nome. Verde: ouvindo. Azul: pensando. Laranja: falando. Vermelho: microfone desligado. Roxo: modo jogo.
Clique liga/desliga o microfone. No menu: modo jogo, iniciar com o Windows, registro (`dados/agente.log`) e sair.
**Configurar de novo...** abre a janela de configuração.
