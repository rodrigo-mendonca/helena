# Home Assistant

É opcional. Sem ele, a assistente conversa, pesquisa, lembra e controla o PC.

1. No Home Assistant: **Configurações > Dispositivos e serviços > Adicionar integração > Model Context Protocol Server**.
2. **Configurações > Assistentes de voz > Expor**: marque só o que ela pode controlar. Dê nomes fáceis de falar.
3. No seu perfil, em **Segurança**, crie um **token de longa duração**.
4. No ícone perto do relógio, abra **Configurar de novo...** e informe o endereço e o token. O botão **Testar a conexão** confere na hora.

O que você expuser depois passa a valer no próximo chamado, sem reiniciar. O token dá acesso à casa inteira: fica só no `.env`.

Garagem, portas, fechaduras, alarme, tomadas, compras e ligações sempre pedem "confirmo". Para incluir outros dispositivos:
```toml
[ha]
protegidos = ["PC", "Geladeira"]
```

## Scripts que ela reconhece
Todo script exposto à voz pode ser usado. Estes três têm tratamento próprio; crie com os mesmos nomes e campos, trocando os dispositivos.

### Câmeras: `camera_tirar_foto`
Diz quais câmeras existem. "Mostra a câmera da rua" abre ao vivo, e "foto da câmera da rua" põe a imagem na conversa. Ela pede a imagem direto à câmera; o script só roda se isso falhar.
```yaml
camera_tirar_foto:
  alias: "Câmera: Tirar foto"
  description: Tira uma foto de uma câmera da casa e devolve o link privado.
  mode: queued
  fields:
    camera:
      required: true
      selector:
        select:
          options: ["Rua", "Quintal"]
  sequence:
    - variables:
        mapa:
          "Rua": ["camera.rua", "foto_rua"]
          "Quintal": ["camera.quintal", "foto_quintal"]
        arquivo: "{{ mapa[camera][1] }}"
    - action: camera.snapshot
      target:
        entity_id: "{{ mapa[camera][0] }}"
      data:
        filename: "/media/fotos_voz/{{ arquivo }}.jpg"
    - variables:
        resultado: "{{ {'camera': camera, 'url': '/media/local/fotos_voz/' ~ arquivo ~ '.jpg'} }}"
    - stop: Foto tirada
      response_variable: resultado
```
**Não grave em `/config/www`:** essa pasta é aberta a qualquer pessoa que tenha o link, sem login.

### Alexa: `alexa_comando`
"Toca sertanejo na Alexa da sala". Usa a integração Alexa Devices.
```yaml
alexa_comando:
  alias: "Alexa: Comando"
  description: Envia um comando em texto para uma Alexa, como se fosse falado a ela.
  mode: queued
  fields:
    comodo:
      required: true
      selector:
        select:
          options: ["Sala", "Cozinha"]
    comando:
      required: true
      selector:
        text:
  sequence:
    - action: alexa_devices.send_text_command
      data:
        device_id: "{{ {'Sala': 'ID_DO_DISPOSITIVO', 'Cozinha': 'ID_DO_DISPOSITIVO'}[comodo] }}"
        text_command: "{{ comando }}"
```

### Alexa: `falar_mensagem_personalizada`
"Fala na Alexa da cozinha que o jantar está pronto".
```yaml
falar_mensagem_personalizada:
  alias: "Alexa: Falar"
  description: Faz uma Alexa falar um texto em voz alta.
  fields:
    mensagem:
      required: true
      selector:
        text:
    device:
      required: true
      selector:
        select:
          options:
            - { label: Sala, value: notify.echo_sala_speak }
            - { label: Cozinha, value: notify.echo_cozinha_speak }
  sequence:
    - action: notify.send_message
      target:
        entity_id: "{{ device }}"
      data:
        message: "{{ mensagem }}"
```
