# Windows Computer Use MCP (pt-BR)

Servidor MCP para um agente de IA usar apps nativos do Windows **sem roubar seu mouse, teclado ou foco** enquanto você trabalha. Funciona com Claude Desktop, Claude Code, Google Antigravity, Cursor e qualquer cliente MCP.

## Principais ideias

- **Fundo primeiro:** cliques e digitação vão direto para a janela-alvo (mensagens `WM_*` e UI Automation), sem tirar o foco.
- **Guarda de atividade:** se você mexeu no mouse ou digitou há pouco, a ação é abortada (`user_active`).
- **Trava de foco:** durante `SendInput`, o alvo é conferido a cada 16 caracteres; se o foco mudar, aborta (`focus_lost`).
- **Monitor virtual ou área de trabalho oculta** para o agente trabalhar longe da sua tela.
- **Captura mesmo com a janela coberta** (`PrintWindow`).

## Instalação rápida

Requer Windows 10/11, Python 3.11+ e [uv](https://docs.astral.sh/uv/).

```powershell
uvx windows-computer-use-mcp
```

No Claude Code:

```powershell
claude mcp add windows-computer-use -- uvx windows-computer-use-mcp
```

Antes de configurar o cliente, confira a instalação:

```powershell
uvx windows-computer-use-mcp --doctor
```

Ele mostra `[OK]` para cada verificação e um trecho de configuração pronto para colar.

## Claude Desktop

Adicione ao `%APPDATA%\Claude\claude_desktop_config.json`, feche o Claude Desktop pelo ícone da bandeja (Sair) e abra de novo:

```json
{
  "mcpServers": {
    "windows-computer-use": {
      "command": "uvx",
      "args": ["windows-computer-use-mcp"]
    }
  }
}
```

## Dica: títulos de janela traduzidos

No Windows em português, os títulos mudam ("Configurações", "Explorador de Arquivos"). Para apps do sistema, prefira `process_contains` a `title_contains`: Calculadora é `calculatorapp`, Configurações é `systemsettings` e o Explorador é `explorer`. Use `list_windows` para ver o título e o processo de cada janela.

## Mais documentação (em inglês)

- [Guia do Claude Desktop](claude-desktop.md) e [Claude Code / Cursor](cursor-claude-code.md)
- [FAQ](faq.md) e [solução de problemas](troubleshooting.md)
- [Modelo de segurança](safety-model.md): o que as travas protegem e o que não protegem
- [Compatibilidade](compatibility.md): apps testados e resultados
- [Exemplo com o Bloco de Notas](../examples/notepad.md)
- Lista completa de ferramentas e fluxo recomendado: [README em inglês](../README.md)

> O servidor só funciona no Windows 10/11. Em outros sistemas ele apenas lista as ferramentas (modo de introspecção), para verificações de diretórios MCP.

## Contribuir

Contribuições em português são bem-vindas, inclusive em docs e traduções. Veja [CONTRIBUTING.pt-BR.md](CONTRIBUTING.pt-BR.md) e as issues com a etiqueta [`good first issue`](https://github.com/jeanluyac-sketch/antigravity-computer-use/labels/good%20first%20issue).
