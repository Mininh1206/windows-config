# Windows 11 Configurator — Memoria del Proyecto y Reglas para Agentes

Guía canónica de arquitectura, convenciones, gobernanza y memoria viva del repositorio **`windows-config`**.

---

## 1. Reglas Operativas Obligatorias

1. **Memoria viva ("Recuerda..."):** Ante cualquier decisión de arquitectura o preferencia explícita del usuario, registrarla inmediatamente en la sección **7. Decisiones y Memoria del Proyecto**.
2. **Decisiones abiertas:** Nunca asumir unilateralmente cambios de arquitectura, alcance o UX; plantear opciones claras antes de modificar código.
3. **Política de publicación ("Súbelo"):** Prohibido crear GitHub Releases o enviar PRs a `microsoft/winget-pkgs` sin visto bueno explícito tras pruebas en VM. Se permite `commit` + `push` a `main` cuando el usuario lo autorice para pruebas.
4. **Uso sistemático de skills:** Activar siempre la skill de proyecto aplicable (`.agents/skills/add-app`, `windows-config`, `publish-release`) junto a las skills globales (`clean-tdd-developer`, `git-commits`, `gh-cli`, `winget-publish`, `create-readme`, `memory-keeper`).
5. **Privacidad en repositorio público:** Este repositorio es **público**. Prohibido subir tokens, credenciales, nombres de empleadores/clientes (ej. detectar CLSIDs de OneDrive dinámicamente en lugar de hardcodear nombres o GUIDs de máquina) o rutas con nombres de usuario de sistema hardcodeados (`C:\Users\danie` → usar `$env:LOCALAPPDATA`, `$env:USERPROFILE` o `@user.localappdata`).
6. **Seguridad absoluta en pruebas:** Ningún test unitario ni validador puede escribir sobre rutas reales del sistema operativo; usar siempre `tempfile.TemporaryDirectory()` y mocks.

---

## 2. Arquitectura del Repositorio

- **Raíz:** `configurador.ps1`, `constructor.ps1`, `bootstrap.ps1`, `build.ps1`, `windows_config.wsb`, `README.md`, `AGENTS.md`, `docs/`.
- **Motor (`src/`):**
  - `src/main.py` — Orquestador principal, diagnóstico hardware, TUI y pipeline con Keep-Awake.
  - `src/builder.py` — Constructor TUI para crear/sincronizar apps y `extras/`.
  - `src/core/` — Módulos agnósticos: `tui.py`, `ui.py`, `installer.py`, `configurer.py`, `dag.py`, `locations.py`, `catalog_validator.py`, `winget_search.py`, `multi_search.py`, `power.py`, `logger.py`, `sync_dotfiles.py`.
- **Desacoplamiento estricto:** `src/` **no** puede contener nombres específicos de aplicaciones ni condicionales por `app_id`. Toda lógica específica vive declarativamente en `apps/<categoria>/<app_id>/`.

---

## 3. Convención de Aplicaciones y Submódulos `extras/`

```text
apps/<categoria>/<app_id>/
├── manifest.json       # Esquema declarativo (id, install, requirements, config)
├── configure.ps1       # Hook opcional post-instalación (UTF-8 sin BOM)
├── files/              # Dotfiles, perfiles, scripts o iconos ligeros
└── extras/<extra_id>/  # Submódulos opcionales (máx. 1 nivel, prohibido anidar extras/)
```

- **Categorías válidas:** `ux_ui`, `ides`, `frameworks`, `herramientas`, `vms`, `agil`, `navegadores`, `utilidades`, `juegos`.
- **Regla de `configure.ps1`:** `configurer.py` lo ejecuta automáticamente si existe; nunca duplicarlo en `config.commands`.
- **Ciclo de vida Padre–Extra:** Primero se instala el binario del padre, después sus `extras/` seleccionados y por último la configuración/reinicio del padre (`restart_process`).
- **Repositorio ligero:** Prohibido subir binarios pesados (`.exe`, `.msi`, `.dll` compilados) en `files/`. Sí se permiten assets vectoriales/iconos ligeros (`.ico`, `.svg`, `.json`, `.nss`, `.ps1`, `.wh.cpp`).

---

## 4. Comandos Clave de Desarrollo y Validación

| Tarea | Comando |
| :--- | :--- |
| Validar catálogo completo | `python src/core/catalog_validator.py` |
| Ejecutar suite unitaria | `python -m unittest discover -s tests` |
| Simular ejecución completa | `.\configurador.ps1 -DryRun` |
| Simular una app/extra | `python src/main.py --dry-run --app <id>` |
| Asistente de nueva app/extra | `.\constructor.ps1` |
| Publicar Release + Winget | `python .agents/skills/publish-release/scripts/publish_release.py` |

---

## 5. Estándar de Consola, Codificación y Git

- **Codificación:** UTF-8 sin BOM en todos los `.py`, `.json`, `.ps1`, `.nss`, `.md`.
- **Salida limpia:** Subprocesos silenciosos con logs en `logs/configurador_YYYYMMDD_HHMMSS.log`.
- **Conventional Commits atómicos:** Agrupar commits por capa (`feat(apps): ...`, `feat(ux_ui): ...`, `docs: ...`, `test: ...`, `chore: ...`).

---

## 6. Estética Unificada Synthex Dark Editorial (UX/UI)

La capa visual de Windows 11 usa los tokens canónicos **Synthex Dark Editorial** (`#111111` base, `#141414` superficie, `#1E1E1E` controles, `#2A2A2A` bordes/selección, `#FFFFFF` texto principal, `#8E8E93` secundario, `#E0F9B5` acento pistacho):

- **`apps/ux_ui/nilesoft_shell/`:** Despliega `shell.nss`, `imports/theme.nss` (texto `#FFFFFF`, iconos `#E0F9B5`), `imports/modify.nss` (agrupación y limpieza de ítems de terceros), `imports/custom.nss` (rutas parametrizadas con `@user.localappdata`) y `scripts/` (`clean-caches.ps1`, `b64encode.ps1`, `b64decode.ps1`, `force-file-ops.ps1` + `force-ops/`, `move-and-link.ps1`).
- **`apps/ux_ui/windhawk/`:** Despliega los 12 mods `.wh.cpp` (incluyendo `windows-11-file-explorer-styler` v1.7.2) e inyecta automáticamente `files/synthex-file-explorer.json` en `HKLM:\SOFTWARE\Windhawk\Engine\Mods\windows-11-file-explorer-styler\Settings` (con `Disabled=0` y `SettingsChangeTime` actualizado).
- **`apps/utilidades/windows_tweaks/extras/synthex_icons/`:** Extra modular que instala 16 iconos `.ico` multi-resolución en `%LOCALAPPDATA%\SynthexIcons`, aplica `Shell Icons`, `DriveIcons` dinámicos, CLSIDs `HKCU` (Escritorio, Documentos pestaña/lateral, Inicio, Galería, Este equipo, Red y detección dinámica de OneDrive), `desktop.ini` (preservando `LocalizedResourceName`) y desactivación reversible de overlays de Google Drive con `uninstall-synthex-icons.reg` y `restore-gdrive-overlays.reg`.

---

## 7. Decisiones y Memoria del Proyecto

- **Multidisco (`config/locations.json`):** `DRIVE_APPS` (`Aplicaciones`), `DRIVE_GAMES` (`SteamLibrary`), `DRIVE_DATA` (`Daniel\<Carpetas>` y `LLM`).
- **Runner central (`src/core/configurer.py`):** Inyecta `$DRIVE_APPS`, `$DRIVE_GAMES`, `$DRIVE_DATA`, `$TARGET_DRIVE` y gestiona `restart_process` automáticamente.
- **Dependencias implícitas de gestores:** `choco`, `scoop`, `cargo` y `ptr` auto-resuelven su gestor en `dag.py`.
- **PowerToys Run:** `apps/utilidades/powertoys` gestiona `Everything` (`<`) y `ProcessKiller` (`kl`) mediante sus `extras/`.
- **Apps clave:** `visual_studio_community` (.NET, Unity, MAUI/Android, C++), `openrgb` (`Azul.orp` 09:00 / `Negro.orp` 22:00), `autohotkey` (`Win+1..9`), `rk_keyboard` (RK-S98), `ohmyposh` (`darkside` + `MesloLGM Nerd Font`).
- **Decisión de Explorador (2026-12):** Se descarta OneCommander por limitaciones de menú contextual y límite Pro en scripts; se adopta **Windows 11 Explorer + Windhawk (`windows-11-file-explorer-styler` v1.7.2) + Nilesoft Shell + `synthex_icons`** como stack oficial.
