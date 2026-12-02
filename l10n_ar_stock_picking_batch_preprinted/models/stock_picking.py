from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _l10n_ar_count_preprinted_sheets(self):
        # The voucher of a batch with partner is the batch one, so the sheets are the ones of
        # its report, not the ones of this transfer alone.
        self.ensure_one()
        if self.batch_partner_id:
            return self.batch_id._l10n_ar_count_preprinted_sheets()
        return super()._l10n_ar_count_preprinted_sheets()

    def _l10n_ar_assign_delivery_guide_numbers(self):
        # A batch with partner has a single voucher: number it once, as a whole, when its last
        # transfer is done. Numbering each transfer would take the batch sheets once per
        # transfer, and a partial validation would count a report that still has pending transfers.
        batched = self.filtered(lambda p: p.batch_partner_id and p.l10n_ar_voucher_print_mode == "preprinted")
        super(StockPicking, self - batched)._l10n_ar_assign_delivery_guide_numbers()
        for batch in batched.batch_id:
            picking_type = batch.picking_type_id
            if (
                batch.state == "done"
                and picking_type.auto_assign_delivery_guide
                and picking_type.l10n_ar_document_type_id
            ):
                batch.l10n_ar_action_create_delivery_guide()

    def button_validate(self):
        # stock_picking_batch takes out of its batch a transfer validated while the batch still has
        # pending ones, after _action_done skipped it as batched: it is numbered on its own now.
        res = super().button_validate()
        self.filtered(lambda p: p.state == "done" and not p.batch_id)._l10n_ar_assign_delivery_guide_numbers()
        return res
