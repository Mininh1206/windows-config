# Windows 11 Configurator

[![Release Builder & Publisher](https://github.com/Mininh1206/windows-config/actions/workflows/release.yml/badge.svg)](https://github.com/Mininh1206/windows-config/actions/workflows/release.yml)
[![Windows 11](https://img.shields.io/badge/Windows%2011-Ready-0078D4?logo=windows11&logoColor=white)](https://microsoft.com)
[![Catalog](https://img.shields.io/badge/Cat%C3%A1logo-83%20M%C3%B3dulos%20Validados-E0F9B5?labelColor=141414)](docs/aplicaciones.md)

Framework modular híbrido (**PowerShell + Python**) para automatizar de forma desatendida la instalación, configuración de dotfiles y personalización visual de un entorno de trabajo tras una instalación limpia de **Windows 11**.

> [!NOTE]
> El configurador incluye la estética unificada **Synthex Dark Editorial** (`#111111` / `#141414` / `#2A2A2A` + texto `#FFFFFF` + acento pistacho `#E0F9B5`) sincronizada entre el Explorador de Windows 11 (Windhawk), el menú contextual (Nilesoft Shell) y un pack reversible de 16 iconos minimalistas `.ico`.

## Características principales

- **Auto-bootstrap sin dependencias:** si se ejecuta en un Windows recién instalado sin Python, el wrapper de PowerShell instala Python 3.13 vía Winget y arranca el configurador automáticamente.
- **Interfaz TUI interactiva:** selección individual o por categoría con flechas (`↑`/`↓`), barra espaciadora y árbol jerárquico para submódulos `extras/`.
- **Catálogo modular de 83 entradas (9 categorías + extras):** UX/UI, IDEs, Frameworks, Herramientas, Virtualización, Productividad, Navegadores, Utilidades y Juegos.
- **Estética Synthex Dark Editorial integrada:**
  - **Windhawk:** despliegue de 12 mods activos e inyección automática del tema Synthex en `Windows 11 File Explorer Styler` v1.7.2.
  - **Nilesoft Shell:** menú contextual minimalista (`shell.nss`, `theme.nss`, `modify.nss`, `custom.nss`) con texto blanco, iconos en pistacho `#E0F9B5` y scripts de Desarrollo, Ciberseguridad, Acciones forzadas y Junctions.
  - **Synthex Minimal Explorer Icons (`extras/synthex_icons`):** 16 iconos `.ico` multi-resolución instalados en `%LOCALAPPDATA%\SynthexIcons`, `Shell Icons`, `DriveIcons`, CLSIDs de usuario (incluyendo detección dinámica de OneDrive), `desktop.ini` y desactivación reversible de overlays de Google Drive.
- **Resolución de dependencias (DAG) y soporte multidisco:** ordenación topológica en 4 fases (Fases 0–3), configuración diferida de aplicaciones padre con `extras/` y asignación declarativa de discos (`DRIVE_APPS`, `DRIVE_GAMES`, `DRIVE_DATA`).
- **Tweaks de Windows 11:** redirección y localización de carpetas de usuario, plan de energía *Ultimate Performance*, *Game Mode*, *HAGS* y limpieza de telemetría de búsqueda.

## Inicio rápido

### Ejecución remota en 1 línea (PC limpio o VM)

Abre PowerShell como **Administrador** y ejecuta:

```powershell
irm https://raw.githubusercontent.com/Mininh1206/windows-config/main/bootstrap.ps1 | iex
```

### Ejecución local desde el repositorio

```powershell
# Iniciar configurador interactivo (TUI)
.\configurador.ps1

# Simulación segura sin modificar el sistema
.\configurador.ps1 -DryRun

# Instalar o configurar una aplicación o extra concreto
.\configurador.ps1 -App nilesoft_shell
.\configurador.ps1 -App windhawk
.\configurador.ps1 -App synthex_icons
```

### Asistente para registrar nuevas apps o extras

```powershell
.\constructor.ps1
```

### Compilar ejecutable autónomo

```powershell
.\build.ps1
# Genera dist/configurador.exe autocontenido con PyInstaller
```

## Categorías del catálogo

| Categoría | Destacados |
| :--- | :--- |
| **UX/UI** | PowerShell 7, Oh My Posh (`darkside`), Windhawk (12 mods + Synthex Explorer), Nilesoft Shell (Synthex + scripts), OpenRGB (Día/Noche), AutoHotkey, Rainmeter. |
| **IDEs & Editores** | Google Antigravity, VS Code, Visual Studio 2022 Community, Android Studio, Unity Hub, JetBrains Toolbox, DBeaver, Arduino IDE 2, Eclipse, NetBeans. |
| **Frameworks** | Python 3.13, Node.js LTS, Java JDK 21, Flutter SDK, Go, Rustup/Cargo, PHP, Ruby DevKit, MinGW-w64. |
| **Herramientas** | Git, Docker Desktop, GitHub Desktop, Claude Code, OpenCode, Hermes Agent, Ollama, LM Studio, Postman, XAMPP, Scoop, Chocolatey. |
| **Virtualización** | WSL2 (Ubuntu), Windows Sandbox, VMware Workstation Pro, Oracle VirtualBox. |
| **Productividad** | Obsidian, ClickUp. |
| **Navegadores** | Brave Browser, Google Chrome. |
| **Utilidades** | Windows 11 Tweaks (+ extra `synthex_icons`), PowerToys (+ extras `Everything` y `Process Killer`), Everything, KeePass, 7-Zip, WinRAR, OrcaSlicer, Creality Print, Cura, Blender, Fusion 360. |
| **Juegos** | Steam, Epic Games, Playnite, EA App, Ubisoft Connect, Xbox App, GOG Galaxy, CurseForge, PPSSPP. |

Consulta la matriz completa en [`docs/aplicaciones.md`](docs/aplicaciones.md).

## Validación y pruebas (Sandbox)

> [!TIP]
> Todas las pruebas unitarias operan exclusivamente en directorios temporales y mocks; nunca modifican el sistema operativo real.

```powershell
# Validar esquema, rutas y dependencias DAG del catálogo completo
python src/core/catalog_validator.py

# Ejecutar la suite completa de pruebas unitarias
python -m unittest discover -s tests

# Probar el entorno aislado en Windows Sandbox
# Doble clic sobre windows_config.wsb
```

## Documentación

- [Matriz de Aplicaciones y Extras](docs/aplicaciones.md)
- [Arquitectura y Esquema de Manifiestos](docs/arquitectura.md)
- [Manual de Uso Extendido](docs/MANUAL.md)
- [Requisitos del Sistema](docs/requisitos.md)
- [Guía de Publicación en GitHub y Winget](docs/GUIA_PUBLICACION_WINGET.md)
- [Reglas y Memoria del Repositorio (`AGENTS.md`)](AGENTS.md)
