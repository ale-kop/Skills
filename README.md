# Skills

Minhas skills para o [Claude Code](https://claude.com/claude-code). Cada pasta é uma
skill independente.

| Skill | Para que serve |
|---|---|
| [`mcp-multi-ia`](mcp-multi-ia/) | Criar, revisar ou consertar um servidor MCP remoto que precisa conectar no Claude, no Gemini, no ChatGPT e em outras IAs |

## Instalar

Clone o repositório onde preferir e crie um link para cada skill que quiser usar:

```bash
git clone https://github.com/ale-kop/skills.git ~/ale-kop-skills
mkdir -p ~/.claude/skills
ln -s ~/ale-kop-skills/mcp-multi-ia ~/.claude/skills/mcp-multi-ia
```

Para atualizar: `git -C ~/ale-kop-skills pull`.

Sem link, copie a pasta da skill para `~/.claude/skills/` (todos os projetos) ou para
`.claude/skills/` dentro de um projeto.

## Adicionar uma skill

Crie uma pasta com o nome da skill e um `SKILL.md` dentro, com `name` e `description`
no cabeçalho, e inclua uma linha na tabela acima.

## Licença

[MIT](LICENSE).
