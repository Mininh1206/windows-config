settings
{
	priority=1
	exclude.where = !process.is_explorer
	showdelay = 200
	modify.remove.duplicate=1
	tip.enabled=true
}

import 'imports/theme.nss'
import 'imports/images.nss'
import 'imports/modify.nss'

// Contenedores para mover items de terceros
menu(mode="multiple" title="Compresión" image=\uE0D1)
{
}

menu(mode="multiple" title="Anclar / Desanclar" image=icon.pin)
{
}

menu(mode="multiple" title=title.more_options image=icon.more_options)
{
}

// Menus personalizados
import 'imports/custom.nss'

// Modulos funcionales originales
import 'imports/file-manage.nss'
import 'imports/goto.nss'
import 'imports/taskbar.nss'
