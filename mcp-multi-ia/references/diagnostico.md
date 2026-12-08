# Diagnóstico de conexão

## 1. Ache a etapa

Leia o log de acesso do servidor web na hora da tentativa. Uma conexão que funciona
segue mais ou menos esta ordem:

| # | Chamada | Esperado |
|---|---|---|
| 1 | `HEAD`/`GET /mcp` | 405 (normal) |
| 2 | `GET /.well-known/oauth-protected-resource/…` | 200 |
| 3 | `GET /.well-known/oauth-authorization-server` | 200 |
| 4 | `POST /mcp` sem token | 401 |
| 5 | `POST /register` | 201 |
| 6 | `GET` e `POST /authorize` (navegador da pessoa) | 200 e 302 |
| 7 | `POST /token` (nuvem da IA) | 200 |
| 8 | `POST /mcp` `initialize` | 200 |
| 9 | `POST /mcp` `notifications/initialized` | 202 |
| 10 | `POST /mcp` `tools/list` | 200, resposta grande |

A falha está na primeira etapa errada **ou ausente**. Confira também o fuso: o log do
servidor web e o da aplicação podem usar horários diferentes. Ao copiar linhas do
log, oculte `code`, `state` e tokens.

## 2. Causa por etapa

| Sintoma | Verifique |
|---|---|
| Nenhuma chamada chega | DNS, TLS, firewall, WAF, lista de IPs |
| 403 no `/mcp` ou nos `/.well-known` | Lista de IPs ou WAF bloqueando a nuvem da IA |
| 302 no `/mcp` sem token | O framework redireciona para o login quando o `Accept` não pede JSON; deve ser 401 |
| Para depois do 401 | `WWW-Authenticate`, `resource` diferente da URL digitada |
| 403 ou 404 em `<emissor>/.well-known/…` e nada depois | Emissor com caminho: falta a forma que o guia do Gemini descreve |
| 400 no registro | Endereço de retorno fora da lista; basta um |
| 415 ou 400 no token | O endpoint não lê `application/x-www-form-urlencoded` |
| Autorizou e o token nunca foi pedido | Seção 3 |
| 401 no `/mcp` com token | Escopo, recurso, guard, ou o proxy removeu `Authorization` |
| `initialize` 200 e depois 400 | Corpo vazio (*chunked*), corpo comprimido, versão do protocolo, parâmetros |
| `tools/list` 200 e a IA recusa | Esquema de alguma ferramenta, quantidade de ferramentas |
| 429 | Limite por IP em vez de por pessoa, ou sem folga para as chamadas extras de cada IA |
| Funciona para quem administra e falha para outra pessoa | Permissões da conta, política da organização na IA |
| Falha só às vezes | Ritmo de envio (*chunked*), instâncias diferentes, lentidão no token |
| Lista incompleta, cortada ou ignorada pela IA | Tamanho da resposta no log; `nextCursor` ou cursor próprio não seguido |
| Cai depois de um tempo | Renovação: troca do refresh token, `invalid_grant`, validade |

## 3. Autorizou, mas a IA não pediu o token

Visto no Gemini, de forma intermitente, com "Account linking is required".

1. Confirme que o 302 saiu para o endereço de retorno registrado, com `code` e o
   `state` sem alteração.
2. Peça à pessoa que abra o DevTools (Network, Preserve log) antes de autorizar e
   informe só o **status** da chamada ao endereço de retorno. A URL leva o código de
   autorização: não peça para colar.
3. Tente de novo: mais de uma vez, a tentativa seguinte passou sem mudança no servidor.
   Se insistir, remova o app na IA e o vínculo na conta (no Google,
   https://myaccount.google.com/connections). Não ficou provado que isso resolve.

Se o 302 está certo e o log não tem erro, diga que a causa não foi encontrada. Não
mude o código às cegas.

## 4. Hipótese não é causa

Num caso real, o tamanho da resposta no log (443 bytes) coincidiu com o de um erro de
versão do protocolo. Uma correção foi publicada e não adiantou: o corpo chegava
vazio. O que resolveu foi registrar o tamanho e o formato do corpo recebido.

- Se o log não diz o motivo, melhore o log antes de corrigir.
- Reproduza a falha com as mesmas condições, inclusive o **ritmo** de envio. Um `curl`
  que funciona não prova que o cliente real funciona.
- Comprove a correção onde a falha foi reproduzida e repita o teste em produção
  depois do deploy, antes de pedir outra tentativa à pessoa.
- Poucas tentativas não mostram padrão. Evite concluir "alterna" ou "é o cache".
