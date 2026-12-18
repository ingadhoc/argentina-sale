from odoo import models


class StockPickingBatch(models.Model):
    _inherit = "stock.picking.batch"

    def _get_name_delivery_report(self, report_xml_id):
        """Analogous to StockPicking._get_name_delivery_report in l10n_ar_preprinted_template, with
        the batch template of the operation type: the one for a transfer expects a transfer in 'o'."""
        self.ensure_one()
        # ir.ui.view is readable only by base.group_system; we only need its key.
        custom_view = self.picking_type_id.sudo().l10n_ar_batch_delivery_report_view_id
        if custom_view and self._l10n_ar_prints_on_preprinted_paper():
            return custom_view.key
        return super()._get_name_delivery_report(report_xml_id)

    def _l10n_ar_preprinted_paperformat(self):
        # Only with a batch template: a batch printed with the generic voucher keeps the report
        # paperformat, as before this module.
        self.ensure_one()
        if (
            self.picking_type_id.sudo().l10n_ar_batch_delivery_report_view_id
            and self._l10n_ar_prints_on_preprinted_paper()
        ):
            return self.picking_type_id.l10n_ar_delivery_paperformat_id
        return self.env["report.paperformat"]

    def _l10n_ar_prints_on_preprinted_paper(self):
        """Same condition as pre_printed_report in l10n_ar_stock_picking_batch_preprinted."""
        self.ensure_one()
        return self.l10n_ar_voucher_print_mode == "preprinted" and bool(
            self.l10n_ar_delivery_guide_number or self.env.context.get("l10n_ar_counting")
        )
