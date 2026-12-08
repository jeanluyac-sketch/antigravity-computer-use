---
name: computer-use
description: Fluxo de uso de computador no Windows sem incomodar o usuário, via servidor MCP computer-use (v0.2.0): monitores virtuais e desktops isolados ocultos, captura direcionada com PrintWindow, interação em segundo plano com UIA/WM_*, User-Activity Guard + Strict Focus Lock e preenchimento de formulários em lote.
---

# Skill de Computer Use para Windows (v0.2.0)

Use esta skill para apps nativos do desktop Windows (Win32, WPF, WinUI, Electron, Java, Qt). Para páginas web, como o Google Colab, prefira o subagente `browser` embutido ou o MCP `chrome-devtools` (CDP), para que o foco do sistema nunca seja tocado.

## Arquitetura sem perturbação (por que ele não digita no navegador do usuário)

1. **Segundo plano por padrão:** `type_text`, `press_keys`, `click` e `scroll` usam por padrão `mode="background"` / `mode="message"` (enviam `WM_CHAR`/`WM_KEYDOWN`/`WM_LBUTTONDOWN` direto ao controle filho da janela de destino, sem roubar o foco do sistema).
2. **UIA primeiro:** `fill_form` e `click_element` usam o Windows UI Automation (`ValuePattern`, `InvokePattern`, `TogglePattern`, `SelectionItemPattern`) totalmente em segundo plano.
3. **User-Activity Guard (`respect_user_input=True`):** antes de qualquer chamada com `mode="sendinput"` ou `mode="paste"`, o MCP consulta o `GetLastInputInfo()` do Win32. Se o usuário mexeu o mouse ou digitou nos últimos `1200ms`, ele aborta com segurança (`reason: "user_active"`) em vez de colidir.
4. **Strict Focus Lock por bloco (`require_target_focus=True`):** durante o `SendInput`, o foco da janela de destino é verificado antes de **cada bloco de 16 caracteres**. Se o usuário trocar para o Brave no meio da digitação, ele aborta na hora (`reason: "focus_lost"`) e restaura o cursor e o foco.
5. **Desktop isolado e oculto do Windows (`launch_on_isolated_desktop`):** abre apps em `WinSta0\AntigravityDesktop` via `CreateDesktopW` (sem precisar de direitos de administrador), com pilha de janelas e foco totalmente separados do desktop físico do usuário.

## Fluxo recomendado

1. Chame `display_status` e `list_windows` (ou `user_idle_status` antes de qualquer entrada em primeiro plano).
2. Isole o app com `launch_app_on_display` / `move_window_to_display` (ou `launch_on_isolated_desktop` para invisibilidade total).
3. Observe com `inspect_ui(hwnd=..., with_screenshot=true)` ou `capture_window(hwnd=..., include_grid=true)` (o `PrintWindow` funciona mesmo com a janela coberta!).
4. Interaja com `fill_form` / `click_element` / `type_text(..., mode="background")` / `click(..., mode="message")`.
5. Só se um app ignorar as mensagens em segundo plano (por exemplo, Electron ou canvas próprio), use `mode="paste"` ou `mode="sendinput"` com `wait_for_idle_seconds=5` e `restore_focus=True`.
