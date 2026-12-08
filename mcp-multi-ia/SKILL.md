---
name: mcp-multi-ia
description: Passo a passo para criar, revisar ou consertar um servidor MCP remoto que precisa conectar em mais de uma IA (Claude, Gemini, ChatGPT e outras). Use sempre que o usuário for criar um servidor MCP remoto ou com OAuth, quiser que um MCP existente funcione em outra IA, ou relatar falha de conexão, como "We had trouble connecting to this server", "Account linking is required", "Couldn't reach the MCP server", registro OAuth recusado, redirect_uri inválida, 400/401 no /mcp, ou "funciona no Claude mas não no Gemini/ChatGPT", mesmo que ele não fale em compatibilidade. Não use para MCP local (stdio) nem para apenas usar as ferramentas de um MCP já conectado.
---

# Servidor MCP para várias IAs

Um MCP que conecta no Claude não está pronto para as outras IAs. O protocolo é o
mesmo, mas cada cliente registra endereços de retorno diferentes, envia o HTTP de
um jeito e trata a renovação do token com regras próprias. Quase toda falha está
no OAuth ou no servidor web, não nas ferramentas.

Duas ideias guiam o resto:

- **Construa para a união das exigências**, não para o primeiro cliente que funcionar.
- **Registre o motivo de cada recusa antes de conectar a primeira IA.** As telas
  das IAs mostram só erros genéricos. Sem log do seu lado, sobra adivinhar.

## Arquivos da skill

- `references/clientes.md`: endereços de retorno, exigências e conflitos de cada
  IA, com fonte e data. Leia ao configurar o OAuth ou incluir uma IA.
- `references/diagnostico.md`: como achar a etapa que falhou e a causa. Leia
  quando uma conexão falhar.
- `scripts/probe.py`: confere de fora a descoberta, o 401 e o corpo *chunked*.

Os caminhos são relativos à pasta desta skill, não ao projeto.

O que está aqui vale para qualquer linguagem ou framework. Os exemplos de Laravel,
Apache e PHP vêm dos casos em que a falha foi vista: em outra pilha, procure o
equivalente e confirme com o `probe.py`, sem supor que o problema existe ou não.

Os dados dos clientes mudam. Antes de fixar um endereço de retorno ou uma regra,
abra a documentação oficial indicada em `clientes.md` e confira.

## 1. Definir o alvo

Descubra no projeto, e pergunte só o que faltar:

- Quais IAs e quais versões delas (web, desktop, CLI). A web chama o MCP a partir
  da nuvem do fornecedor; um app local pode chamar do computador da pessoa.
- Quem conecta. Se houver mais de um tipo de pessoa (equipe e clientes), decida
  já se são servidores separados: um token de um não pode valer no outro.
- O que está na frente da aplicação: CDN, WAF, lista de IPs, proxy, API gateway,
  plataforma serverless.
- Se o servidor já existe, leia as instruções do projeto (`AGENTS.md`, `CLAUDE.md`,
  README) e as rotas do MCP, e rode o `probe.py`, antes de mudar qualquer coisa.

### Que autenticação usar

| Situação | Escolha |
|---|---|
| Dados públicos, só leitura | Sem autenticação, com um limite por IP folgado (a nuvem da IA divide IPs) |
| Dados de cada pessoa, ou qualquer escrita | OAuth com login individual |
| Uso interno em um só cliente | Chave fixa em cabeçalho pode bastar, se o cliente aceitar |

Para várias IAs, OAuth é o caminho comum: nem todas aceitam chave fixa (as opções do
ChatGPT são OAuth, sem autenticação ou as duas misturadas). Nunca ponha a chave na URL.

Não escreva um servidor OAuth do zero. Use o provedor de identidade que o projeto já
tem ou a biblioteca madura do framework, e confira antes se ela oferece registro
dinâmico, PKCE com `S256`, cliente público (sem segredo), refresh token e o parâmetro
`resource`. O que costuma faltar é o registro dinâmico.

## 2. Transporte

- Use Streamable HTTP em um único endereço HTTPS (por exemplo, `/mcp`).
- Aceite `2025-11-25` no `initialize` e nas chamadas seguintes. Uma biblioteca
  que só fala a versão mais nova deixa clientes de fora.
- Responda `405` ao `GET /mcp` se não houver stream. Vários clientes testam, e o
  405 é esperado.
- Teste corpo *chunked* (sem `Content-Length`) com o corpo chegando **depois** dos
  cabeçalhos. O Gemini envia assim. No Apache com PHP-FPM (`mod_proxy_fcgi`), o PHP
  recebe o corpo vazio e o MCP responde 400 de JSON inválido. A correção é
  `SetEnv proxy-sendcl 1` (Apache 2.4.47 ou mais novo). O `curl` com *chunked* manda
  tudo junto e não mostra o problema; o `probe.py` mostra.
- Atrás de proxy, confira se a aplicação gera as URLs com `https` e o host público e
  se o cabeçalho `Authorization` chega até ela.
- Se responder em stream (SSE), desligue o buffer do proxy nessa rota.
- Não dependa de memória do processo entre chamadas: elas podem cair em instâncias
  diferentes, e há cliente que refaz o `initialize` a cada ferramenta.

## 3. Descoberta e OAuth

- Sem token, responda **401** com
  `WWW-Authenticate: Bearer resource_metadata="https://…"`, **qualquer que seja o
  `Accept`**. Frameworks web costumam responder 302 para a tela de login quando a
  chamada não pede JSON, e as sondagens do ChatGPT caem nisso. Ele contorna pelos
  `/.well-known`; outro cliente pode parar ali. No Laravel, force a resposta JSON
  nas rotas do MCP, antes da autenticação.
- Em `/.well-known/oauth-protected-resource/<caminho>`: `resource` **igual** à URL
  que a pessoa digita, e o emissor principal primeiro em `authorization_servers`,
  porque o Claude só usa o primeiro.
- Com mais de um servidor MCP no mesmo domínio, cada um precisa dos próprios metadados.
  Rotas genéricas da biblioteca (`/.well-known/…/{caminho}`) podem responder pelo
  segundo com os dados do primeiro. Rode o `probe.py` em cada endereço.
- Se o emissor tiver caminho (`https://exemplo.com/clientes`), publique os metadados nas
  duas formas: `/.well-known/oauth-authorization-server/clientes` (padrão, RFC 8414) e
  `/clientes/.well-known/oauth-authorization-server`. O Gemini documenta só a segunda
  e não tenta outra depois de um erro. Libere as duas no firewall.
- Em `/.well-known/oauth-authorization-server`: `issuer`, `authorization_endpoint`,
  `token_endpoint`, `registration_endpoint`, `response_types_supported: ["code"]`,
  `grant_types_supported` com `refresh_token`, `code_challenge_methods_supported:
  ["S256"]`, `token_endpoint_auth_methods_supported` com `none` e `scopes_supported`.
- Ofereça registro dinâmico (DCR). É o denominador comum: o Gemini o exige ou pede
  credenciais digitadas à mão. CIMD é um complemento, não um substituto.
- O `/token` recebe `application/x-www-form-urlencoded`; o `/register`, JSON.
- Confira o token **para este recurso** e o escopo em toda chamada. Bibliotecas
  de OAuth nem sempre fazem isso sozinhas.

### Endereços de retorno

Use uma lista fechada, com os de **todas** as IAs do alvo (`clientes.md`). Um
registro pode trazer vários endereços, e **um só fora da lista derruba o registro
inteiro**: o Gemini manda seis, incluindo sandbox e teste.

Compare esquema, host e caminho já separados, nunca por prefixo de texto:
`https://host-permitido.com.atacante.com` passaria. Para `localhost` e `127.0.0.1`,
ignore a porta. Não abra para qualquer domínio só para "fazer funcionar": isso
permite entregar códigos de autorização a terceiros.

### Renovação do token

As documentações se contradizem: o Claude pede para **trocar** o refresh token a
cada uso em clientes públicos, e o Google pede para **manter** o mesmo. Comece com a
troca, que é a regra do OAuth 2.1, e teste cada IA depois que o token de acesso
vencer. Se uma cair, prefira uma exceção só para aquele cliente ou uma tolerância
curta para o token anterior, e leve a decisão ao usuário, porque ela reduz a
segurança. Desligar a troca para todos é o último recurso.

Confira **duas** renovações seguidas. A primeira usa o refresh token original e passa
mesmo que a IA não guarde o novo; só a segunda mostra se ela aceita a troca. Em
2026-12-08, Claude, Gemini e ChatGPT passaram nas duas em um servidor que troca.

Para conferir, agrupe os tokens emitidos por app registrado. O log de acesso não basta
quando há mais de uma conexão da mesma IA: ele não diz qual delas renovou.

Ao revogar um acesso, revogue também os refresh tokens.

## 4. Rede

Abra para a nuvem das IAs só o necessário: o MCP, o `/token`, o `/register` e os
`/.well-known/oauth-*`. A tela de autorização e o login são abertos pelo navegador
da pessoa e podem continuar restritos.

**Limite de chamadas.** Conte por pessoa, não por IP: muita gente sai pelos mesmos IPs
da nuvem da IA. Uma ferramenta usada pode virar três `POST`, e há cliente que repete
chamadas. Limite as ferramentas em separado do resto ou deixe folga (120 por minuto
atendeu casos em que 60 ficava perto), com um limite menor para escrita. Responda 429
com `Retry-After`.

**O registro é público.** Espere sondagens e apps de teste de desconhecidos. Um app
registrado não dá acesso a nada sem o login da pessoa, mas limite os registros por IP
e apague os que nunca tiveram token. Não apague os que têm conexão ativa: a IA perde
o acesso.

Na tela de autorização, mostre o host de retorno, trate o nome do app como texto
não confiável e não carregue analytics: ele recebe a URL com `state` e `client_id`.

## 5. Ferramentas

- Nomes em `snake_case` com verbo, e esquemas simples. Evite `type` em lista, `enum`
  com valor vazio e `anyOf` sem tipo: há relatos de recusa no Gemini.
- Declare `readOnlyHint` e `destructiveHint` em todas. Sem isso, o ChatGPT trata
  uma leitura como escrita e pede confirmação.
- Devolva a lista inteira na primeira página do `tools/list`, se couber: nem todo
  cliente busca a próxima.
- **Meça a maior resposta possível**, não a padrão: as IAs costumam pedir o `limit`
  máximo. O menor limite do alvo manda (`clientes.md`). Mire em até uns 20 mil
  caracteres de texto por página, e reduza nesta ordem: menos itens por página,
  omitir campos vazios (avisando na descrição que ausente = vazio), encurtar textos.
  Meça antes: num caso real, um quarto do texto era `null` e `false`, e encurtar a
  descrição quase não ajudava.
- Não conte com a IA buscar todas as páginas: Gemini e ChatGPT às vezes param antes do
  fim. Abra a resposta com o total do filtro e quantos itens vieram e, se houver mais,
  um aviso curto com o cursor e a opção de dizer ao usuário que a lista está incompleta.
- Diga na descrição o que vem **sem** filtro. Para testar a paginação, peça um número
  exato maior que uma página ("liste 120…") e confira no log quantas foram buscadas.
- Algumas bibliotecas (como o `laravel/mcp`) mandam os dados duas vezes, em `content`
  e em `structuredContent`. Isso dobra os bytes, mas não remova uma das versões sem
  testar em cada IA: elas podem ler versões diferentes.
- Ao baixar um limite ou mudar um parâmetro de uma ferramenta publicada, continue
  aceitando o valor antigo (reduza, não recuse). Os apps podem guardar o esquema.
- Confira no servidor, em cada ferramenta, as permissões da pessoa, e registre a mudança
  no nome dela. Regras que o sistema só aplica nas telas não valem para o MCP.
- Trate texto escrito por terceiros (clientes, comentários) como dado, e diga isso nas
  instruções do servidor: ele pode trazer ordens para a IA.
- Se uma ferramenta baixa uma URL recebida, bloqueie endereços internos e conecte no
  mesmo IP que foi conferido, inclusive nos redirecionamentos. Sem isso, um texto
  malicioso pode levar a IA a ler a rede interna do servidor (SSRF).
- Ações que avisam alguém ou não têm volta exigem confirmação **no servidor**. Não
  conte com a tela da IA. Na criação, trate também a repetição: se a mesma chamada
  chegar de novo em poucos minutos, devolva o registro já criado.

## 6. Log antes de conectar

Registre, com limite de linhas por minuto:

- **registro recusado**: nome do app e endereços pedidos;
- **400 no MCP**: versão do protocolo, método, código e mensagem do erro,
  `Content-Type`, `Content-Encoding`, `Content-Length`, tamanho do corpo recebido e,
  se não for JSON, os primeiros 8 bytes em hexadecimal;
- **chamada de ferramenta**: pessoa, app, ferramenta, duração e se deu erro.

Nunca registre tokens, códigos de autorização nem valores de parâmetros sensíveis.
O middleware do 400 precisa envolver também as validações da biblioteca MCP, que
podem recusar antes do seu código.

## 7. Testar

1. Testes automatizados: o conjunto exato de endereços de cada IA é aceito; um host
   parecido é recusado; token sem escopo ou de outro servidor é recusado;
   sem token, 401 também com `Accept: */*` e sem `Accept`.
2. No servidor publicado, porque o problema costuma estar no Apache, no proxy ou no
   firewall, que o teste da aplicação não atravessa:

   ```bash
   python3 <pasta-da-skill>/scripts/probe.py https://exemplo.com/mcp
   ```

   Se houver lista de IPs, rode a partir de um IP **fora** dela, como o da nuvem das IAs:
   de dentro, um endereço bloqueado parece aberto.

   Ele só lê, mas pode abrir uma sessão MCP. Para testar também o `tools/list`, peça ao
   usuário que defina `MCP_TOKEN` no ambiente; não peça o token na conversa.
3. Em cada IA, com uma conta real:

Monte a tabela só com as IAs do alvo:

| Etapa | Claude | Gemini | ChatGPT |
|---|---|---|---|
| Registro e autorização | | | |
| Lista completa de ferramentas | | | |
| Uma leitura | | | |
| A maior listagem possível | | | |
| Uma escrita, em registro de teste | | | |
| Primeira renovação do token | | | |
| Segunda renovação do token | | | |
| Desconectar e conectar de novo | | | |

Teste também com uma segunda conta, de preferência com menos permissões: a primeira
costuma ser a de quem administra o sistema.

Uma IA só está homologada com a coluna inteira conferida. Ver a lista de
ferramentas prova a conexão, não o uso nem a renovação. Entregue essa tabela ao
usuário, com "não testado" onde for o caso.

## Quando falhar

Siga `references/diagnostico.md`. Ache no log do servidor web a última etapa que deu
certo, e só então forme uma hipótese. Reproduza a falha antes de publicar uma
correção. Se não der, publique primeiro o log que falta.
