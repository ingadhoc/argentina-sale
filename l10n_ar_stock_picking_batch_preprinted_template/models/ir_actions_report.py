from odoo import models


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def _l10n_ar_preprinted_records(self, res_ids):
        if res_ids and self == self.env.ref(
            "stock_batch_picking_ux.action_report_batch_deliveryslip", raise_if_not_found=False
        ):
            return self.env["stock.picking.batch"].browse(res_ids).exists()
        return super()._l10n_ar_preprinted_records(res_ids)
