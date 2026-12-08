# O que cada IA exige

Conferido em 2026-12-08. **Visto** = observado nos logs de um servidor real.
**Doc** = lido na documentação oficial, sem teste nosso. O que foi visto vem de poucos
dias e de um servidor (Laravel, Apache e PHP-FPM): use como pista do que testar, não
como regra do cliente.

## Endereços de retorno

| IA | Endereços | Base |
|---|---|---|
| Claude (web, desktop, celular) | `https://claude.ai/api/mcp/auth_callback` | Doc |
| Claude Code | `http://localhost:<porta>/callback` e `http://127.0.0.1:<porta>/callback`, porta variável | Doc |
| Gemini | os seis abaixo, todos no mesmo registro | Visto e doc |
| ChatGPT | `https://chatgpt.com/connector/oauth/{callback_id}`; ou `https://chatgpt.com/connector_platform_oauth_redirect`, se o servidor devolver `iss` (RFC 9207) | Primeiro visto e doc; segundo doc |

Gemini (o final do caminho varia por conexão):

```text
https://oauth-redirect.googleusercontent.com/r/*
https://oauth-redirect.googleusercontent.com/a/*
https://oauth-redirect-sandbox.googleusercontent.com/r/*
https://oauth-redirect-sandbox.googleusercontent.com/a/*
https://oauth-redirect-test.googleusercontent.com/r/*
https://oauth-redirect-test.googleusercontent.com/a/*
```

## Claude

- Aceita OAuth, chave fixa em cabeçalho ou sem autenticação. (Doc)
- Exige o status 401; ignora `WWW-Authenticate` em resposta 200. (Doc)
- Usa só o primeiro item de `authorization_servers`. (Doc)
- Espera até 10 s na descoberta, no registro e no token, e 30 s na renovação. (Doc)
- Pede rotação do refresh token em clientes públicos e `invalid_grant` quando ele
  não vale mais. (Doc)
- Com DCR, registra um app novo a cada conexão: planeje a limpeza. (Doc)
- Tamanho da resposta de uma ferramenta: cerca de 150 mil caracteres no claude.ai e no
  Desktop; 25 mil tokens no Claude Code. (Doc) No Claude Code, uma lista JSON de 55 mil
  caracteres já passou do limite e foi salva em arquivo. (Visto)
- Tempo por chamada de ferramenta: 240 s no claude.ai e no Desktop. (Doc)
- Sai da faixa `160.79.104.0/21`. (Doc; os IPs vistos estavam nela)
- Docs: https://claude.com/docs/connectors/building/authentication.md e
  https://claude.com/docs/connectors/building.md (limites)

## Gemini

- Aceita o protocolo de `2025-03-26` até `2025-11-25`. (Doc)
- Com emissor em um caminho, procura `<emissor>/.well-known/oauth-authorization-server`
  e para na primeira resposta, mesmo de erro. (Doc) Na única conexão observada com os
  dois endereços no ar, buscou só a forma da RFC 8414
  (`/.well-known/oauth-authorization-server/<caminho>`). (Visto) Ofereça os dois.
- Exige `registration_endpoint`, ou credenciais digitadas à mão. (Doc)
- Envia chamadas do MCP sem `Content-Length`, e o corpo pode chegar depois dos
  cabeçalhos. (Visto; ver o passo 2 da SKILL.md)
- Pede para **não** trocar o refresh token na renovação: devolver o mesmo e
  estender a validade. (Doc) Mesmo assim, aceitou a troca: duas renovações seguidas
  funcionaram em um servidor que troca. (Visto)
- Costuma refazer `initialize` e a notificação antes de usar uma ferramenta, além de um
  `GET`: até três `POST` por uso. Uma conversa fez 44 `POST` em um minuto. (Visto)
- Nos logs: user agent `Google` no MCP e `OpenAuth` no registro e no token. (Visto)
- Segue o cursor de forma irregular: com um pedido de 120 itens buscou as 3 páginas,
  mas em duas listagens ficou só na primeira, uma delas com 100 de 117. (Visto)
- Refaz o `tools/list` durante o uso: minutos depois de um limite baixar de 100 para
  50, já pedia 50. (Visto)
- Guarda uma cópia dos esquemas das ferramentas no registro do app no console. (Doc)
- Às vezes não busca o token depois da autorização e mostra "Account linking is
  required". Aconteceu a partir de duas redes diferentes. Causa desconhecida; ver
  `diagnostico.md`. (Visto)
- Docs: https://developers.google.com/connected-apps/mcp/oauth e
  https://developers.google.com/connected-apps/mcp/server-optimization

## ChatGPT

- Sonda o `/mcp` sem token várias vezes, antes e depois do login, com um `Accept` que
  não leva o framework a responder JSON: um servidor Laravel devolveu 302 para o
  login. A conexão funcionou mesmo assim, pelos `/.well-known`. (Visto)
- Busca também `/.well-known/openid-configuration`; o 404 não atrapalhou. (Visto)
- Nos logs: user agent `Python/… aiohttp/…` na sondagem e no registro,
  `openai-connectors-oauth/1.0` no token e `openai-mcp/1.0.0` no MCP, às vezes com
  `(Codex)`. (Visto)
- Conectou por DCR, sem CIMD. (Visto)
- Segue o cursor de forma irregular: foi até o fim em uma lista (100 + 17), mas num
  pedido de 120 itens buscou só 2 das 3 páginas. Depois que a resposta passou a trazer
  o total e o aviso de lista incompleta, buscou todas. Repete chamadas iguais: a primeira
  página foi pedida 5 vezes em 7 segundos. Conte com isso no limite de chamadas. (Visto)
- Aceita a troca do refresh token: duas renovações seguidas funcionaram, sem novo
  login. (Visto)
- Guarda o esquema: minutos depois de um limite baixar de 100 para 50, continuava
  pedindo 100. (Visto)
- Recusa o servidor se os metadados não trouxerem `S256` em
  `code_challenge_methods_supported`. (Doc)
- Envia `resource` na autorização e no token e espera que o token fique preso a esse
  recurso. (Doc)
- Aceita OAuth, sem autenticação ou as duas misturadas. (Doc)
- Aceita CIMD, DCR e cliente fixo. O app registrado não pode expirar nem ser apagado
  enquanto a conexão existir. (Doc)
- Só anuncie `authorization_response_iss_parameter_supported` se devolver `iss` em
  **toda** resposta, inclusive nas de erro. (Doc)
- Ferramenta sem `readOnlyHint` é tratada como escrita. (Doc)
- As instruções do servidor devem fazer sentido nos primeiros 512 caracteres. (Doc)
- Docs: https://developers.openai.com/apps-sdk/build/auth e
  https://developers.openai.com/api/docs/guides/custom-mcp-server

## Outra IA

Procure na documentação oficial: endereços de retorno, DCR ou CIMD, versões do
protocolo, faixa de IPs e regra do refresh token. Se não houver, tente conectar e
leia no log de registro recusado os endereços pedidos. **Confirme que o domínio é
do fornecedor** antes de liberar: o registro é público, e qualquer um pode se
apresentar com o nome de uma IA.
