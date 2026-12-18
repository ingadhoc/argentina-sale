from odoo import api, fields, models


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    l10n_ar_batch_delivery_report_view_id = fields.Many2one(
        "ir.ui.view",
        string="Plantilla del Remito de Lote",
        domain=[("type", "=", "qweb"), ("mode", "=", "primary")],
        ondelete="restrict",
        help="Vista QWeb propia con la que se imprime el remito preimpreso de un lote con cliente "
        "de este tipo de operación, en lugar del comprobante de lote estándar. Vacío, el lote se "
        "imprime como siempre.\n"
        "Es distinta de la Plantilla del Remito porque recibe el lote, no una transferencia: el "
        "lote llega en la variable 'o' (y el tipo de copia en 'copy_type'), y sus productos están "
        "en o.move_ids. Se arma igual que la otra, desde cero para la grilla del papel o "
        "heredando en modo 'primary' el comprobante de lote estándar.\n"
        "Con esta plantilla cargada, el lote también usa el Formato de Papel del Remito, para "
        "imprimir y para contar las hojas al numerar.\n"
        "Solo aplica cuando el Modo de Impresión del Remito es Preimpreso.",
    )

    @api.constrains("l10n_ar_batch_delivery_report_view_id")
    def _constrains_l10n_ar_batch_delivery_report_view(self):
        self._l10n_ar_check_delivery_report_view("l10n_ar_batch_delivery_report_view_id")
