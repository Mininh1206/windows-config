// â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
//  Menus Personalizados â€” Daniel Marchena Jimenez
// â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•

$target_dir = if(io.dir.exists(sel.path), sel.path, sel.dir)

// â”€â”€â”€ Desarrollo (IDEs, Terminal, Git, Docker, Utilidades) â”€
menu(type='*' title='Desarrollo' image=\uE193)
{
	item(title='Abrir en Antigravity IDE' image=\uE194 cmd='@user.localappdata\Programs\Antigravity IDE\Antigravity IDE.exe' args='"@sel.path"')
	item(title='Abrir en VS Code' image=\uE194 cmd='@user.localappdata\Programs\Microsoft VS Code\Code.exe' args='"@sel.path"')
	sep
	item(title='Abrir en Windows Terminal' image=\uE193 cmd='wt.exe' args='-d "@target_dir"')
	item(title='Abrir en PowerShell 7' image=\uE193 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir"')
	item(title='PowerShell 7 (Admin)' admin=true image=\uE193 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir"')
	sep
	menu(type='*' title='Git' image=\uE0A0)
	{
		item(title='Status' image=\uE0A0 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "git status"')
		item(title='Log (ultimos 20)' image=\uE0A0 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "git log --oneline --graph -20"')
		item(title='Pull' image=\uE0A0 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "git pull"')
		item(title='Diff' image=\uE0A0 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "git diff"')
		sep
		item(title='Inicializar repositorio' image=\uE0A0 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "git init"')
		item(title='Abrir en GitHub Desktop' image=\uE0A0 cmd='cmd.exe' args='/c start "" "github-windows://openRepo/@target_dir"' window=hidden)
	}
	menu(type='*' title='Docker' image=\uE193)
	{
		item(title='Contenedores activos' cmd='pwsh.exe' args='-NoExit -Command "docker ps --format \"table {{.ID}}\t{{.Image}}\t{{.Status}}\t{{.Names}}\""')
		item(title='Imagenes locales' cmd='pwsh.exe' args='-NoExit -Command "docker images --format \"table {{.Repository}}\t{{.Tag}}\t{{.Size}}\""')
		sep
		item(title='Compose Up' cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "docker compose up -d"')
		item(title='Compose Down' cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "docker compose down"')
		item(title='Compose Logs' cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "docker compose logs --tail 50 -f"')
	}
	sep
	item(title='Servidor HTTP local (8000)' image=\uE193 cmd='pwsh.exe' args='-NoExit -WorkingDirectory "@target_dir" -Command "Write-Host \"Sirviendo @target_dir en http://localhost:8000\" -ForegroundColor Cyan; python -m http.server 8000"')
	item(title='Limpiar caches de proyecto' image=\uE0CE cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\clean-caches.ps1" -TargetDir "@target_dir"')
	sep
	item(title='Abrir en Obsidian' image=\uE1C4 cmd='cmd.exe' args='/c start "" "obsidian://open?vault=Obsidian"' window=hidden)
	item(title='Abrir en Explorador' image=\uE1F4 cmd='explorer.exe' args='"@target_dir"')
}

// â”€â”€â”€ Ciberseguridad â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
menu(type='*' title='Ciberseguridad' image=\uE1B7)
{
	menu(type='file' mode='single' title='Hashes de archivo' image=\uE1B7)
	{
		item(title='SHA-256' cmd='pwsh.exe' args='-NoExit -Command "Get-FileHash -Algorithm SHA256 -LiteralPath \"@sel.path\" | Format-List"')
		item(title='MD5' cmd='pwsh.exe' args='-NoExit -Command "Get-FileHash -Algorithm MD5 -LiteralPath \"@sel.path\" | Format-List"')
		item(title='SHA-1' cmd='pwsh.exe' args='-NoExit -Command "Get-FileHash -Algorithm SHA1 -LiteralPath \"@sel.path\" | Format-List"')
	}
	item(title='Puertos en escucha' image=\uE193 cmd='pwsh.exe' args='-NoExit -Command "Get-NetTCPConnection -State Listen | Sort-Object LocalPort | Format-Table LocalPort,LocalAddress,OwningProcess -AutoSize"')
	menu(type='file' mode='single' title='Base64' image=\uE1B7)
	{
		item(title='Codificar archivo a Base64' cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\b64encode.ps1" "@sel.path"')
		item(title='Decodificar Base64 de archivo' cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\b64decode.ps1" "@sel.path"')
	}
}

// â”€â”€â”€ Acciones Forzadas y Desbloqueo â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
menu(type='file|dir' mode='multiple' title='Acciones forzadas' image=[\uE1B7, #FDA4AF])
{
	$sel_paths = sel(false, "|")
	item(title='Copiar forzado (a carpeta...)' admin=true image=icon.copy cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action Copy -Paths "@sel_paths"')
	item(title='Cortar / Mover forzado (a carpeta...)' admin=true image=icon.cut cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action Move -Paths "@sel_paths"')
	item(title='Eliminar forzado' admin=true image=[\uE0CE, #FDA4AF] cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action Delete -Paths "@sel_paths"')
	item(mode='single' title='Renombrar forzado' admin=true image=\uE0B5 cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action Rename -Paths "@sel.path"')
	sep
	item(title='Ver procesos usando esto' admin=true image=icon.task_manager cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action Inspect -Paths "@sel_paths"')
	item(title='Cerrar procesos que bloquean esto' admin=true image=[\uE194, #FCD34D] cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action Unlock -Paths "@sel_paths"')
	item(title='Eliminar al reiniciar Windows' admin=true image=[\uE0CE, #E0F9B5] cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action DeleteOnReboot -Paths "@sel_paths"')
	sep
	item(title='Tomar propiedad y permisos totales' admin=true image=icon.run_as_administrator cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\force-file-ops.ps1" -Action TakeOwnership -Paths "@sel_paths"')
}

// â”€â”€â”€ Utilidades de Carpeta â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
item(type='dir' mode='single' admin=true title='Mover con linkado (Junction)' image=\uE14A cmd='pwsh.exe' args='-NoExit -File "C:\Program Files\Nilesoft Shell\scripts\move-and-link.ps1" -SourcePath "@sel.path"')
