# mcp-multi-ia

Skill para o Claude Code: um passo a passo para criar, revisar ou consertar um
servidor MCP remoto que precisa conectar em mais de uma IA (Claude, Gemini, ChatGPT
e outras).

Um MCP que conecta no Claude não está pronto para as outras. Cada IA registra
endereços de retorno diferentes, envia o HTTP de um jeito e trata a renovação do
token com regras próprias. Esta skill reúne o que foi lido na documentação oficial e
o que foi visto nos logs de um servidor real, com a origem de cada informação.

## Instalar

```bash
git clone https://github.com/ale-kop/mcp-multi-ia.git ~/.claude/skills/mcp-multi-ia
```

Depois, no Claude Code, peça algo como "revise meu servidor MCP para funcionar no
Gemini e no ChatGPT", ou chame `/mcp-multi-ia`.

Para atualizar: `git -C ~/.claude/skills/mcp-multi-ia pull`.

## O que tem aqui

- [`SKILL.md`](SKILL.md): o passo a passo (transporte, OAuth, rede, ferramentas, log
  e testes).
- [`references/clientes.md`](references/clientes.md): o que cada IA exige, com fonte e
  data.
- [`references/diagnostico.md`](references/diagnostico.md): como achar a etapa que
  falhou e a causa.
- [`scripts/probe.py`](scripts/probe.py): confere um servidor de fora. Também funciona
  sem o Claude, só com Python 3:

```bash
python3 scripts/probe.py https://exemplo.com/mcp
```

Ele não altera dados, mas faz chamadas sem login ao MCP e ao endpoint de token. Use em
servidores seus ou que você tenha autorização para testar.

## Limites

As observações vêm de um servidor (Laravel, Apache e PHP-FPM) e de poucos dias, em
dezembro de 2026. As regras das IAs mudam: confira a documentação oficial, indicada em
`references/clientes.md`, antes de fixar um endereço ou uma regra.
