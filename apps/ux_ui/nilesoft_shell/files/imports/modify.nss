// Nilesoft Shell — Categorizacion y Limpieza de Menu Contextual

// Eliminar elementos obsoletos
modify(mode=mode.multiple
	where=this.id(id.restore_previous_versions, id.cast_to_device)
	vis=vis.remove)

// Eliminar entradas duplicadas de IDEs, Terminales y Git (ya viven en Desarrollo)
modify(find="*Abrir con Code*" vis=vis.remove)
modify(find="*Open with Code*" vis=vis.remove)
modify(find="*Antigravity*" vis=vis.remove)
modify(find="*Abrir en Terminal*" vis=vis.remove)
modify(find="*Open in Terminal*" vis=vis.remove)
modify(find="*Windows Terminal*" vis=vis.remove)
modify(find="*Git GUI*" vis=vis.remove)
modify(find="*Git Bash*" vis=vis.remove)
modify(find="*Open Git*" vis=vis.remove)

// Categorizar Compresion
modify(find="*WinRAR*" menu="Compresión")
modify(find="*7-Zip*" menu="Compresión")
modify(find="*7Zip*" menu="Compresión")
modify(find="*NanaZip*" menu="Compresión")
modify(find="*Extraer*" menu="Compresión")
modify(find="*Extract*" menu="Compresión")

// Categorizar Anclar / Desanclar
modify(find="*Anclar*" menu="Anclar / Desanclar")
modify(find="*Desanclar*" menu="Anclar / Desanclar")
modify(find="*Unpin*" menu="Anclar / Desanclar")
modify(find="*Pin to*" menu="Anclar / Desanclar")

// Mover IDEs adicionales a Desarrollo
modify(find="*ChatGPT*" menu="Desarrollo")
modify(find="*Visual Studio*" menu="Desarrollo")

// Mover elementos secundarios a Mas opciones
modify(find="*Gemini*" menu=title.more_options)
modify(find="*Copiar enlace*" menu=title.more_options)
modify(find="*Copy link*" menu=title.more_options)
modify(find="*copia de seguridad*" menu=title.more_options)
modify(find="*sincronizar*" menu=title.more_options)
modify(find="*Quick Share*" menu=title.more_options)
modify(find="*Favoritos*" menu=title.more_options)
modify(find="*compatibilidad*" menu=title.more_options)
modify(find="*Bloc de notas*" menu=title.more_options)
modify(find="*Notepad*" menu=title.more_options)
modify(find="*PowerRename*" menu=title.more_options)
modify(find="*Cambiar nombre con*" menu=title.more_options)
modify(find="*File Locksmith*" menu=title.more_options)
modify(find="*Cerrajero*" menu=title.more_options)
modify(find="*Image Resizer*" menu=title.more_options)
modify(find="*Cambiar tamaño*" menu=title.more_options)
modify(find="*VLC*" menu=title.more_options)
modify(find="*OneDrive*" menu=title.more_options)
modify(find="*Google Drive*" menu=title.more_options)
modify(find="*Defender*" menu=title.more_options)
modify(find="*Examinar con*" menu=title.more_options)

modify(where=this.id==id.copy_as_path menu="file manage")
modify(type="dir.back|drive.back" where=this.id==id.customize_this_folder pos=1 sep="top" menu="file manage")

modify(mode=mode.multiple
	where=this.id(
		id.send_to,
		id.share,
		id.create_shortcut,
		id.set_as_desktop_background,
		id.rotate_left,
		id.rotate_right,
		id.map_network_drive,
		id.disconnect_network_drive,
		id.format,
		id.eject,
		id.give_access_to,
		id.include_in_library,
		id.print
	)
	pos=1 menu=title.more_options)
