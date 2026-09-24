##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import logging
from functools import partial

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    report_price_unit = fields.Float(
        compute="_compute_report_prices_and_taxes",
        digits="Product Price",
    )
    price_unit_with_tax = fields.Float(
        compute="_compute_report_prices_and_taxes",
        digits="Product Price",
    )
    report_price_subtotal = fields.Monetary(compute="_compute_report_prices_and_taxes")
    report_price_net = fields.Float(
        compute="_compute_report_prices_and_taxes",
        digits="Report Product Price",
    )
    report_tax_id = fields.One2many(
        compute="_compute_report_prices_and_taxes",
        comodel_name="account.tax",
    )

    vat_tax_id = fields.Many2one(
        "account.tax",
        compute="_compute_vat_tax_id",
    )
    report_price_reduce = fields.Monetary(compute="_compute_report_price_reduce")

    @api.depends("price_unit", "price_subtotal", "order_id.vat_discriminated")
    def _compute_report_price_reduce(self):
        for line in self:
            price_type = line.price_subtotal if line.order_id.vat_discriminated else line.price_total
            line.report_price_reduce = price_type / line.product_uom_qty if line.product_uom_qty else 0.0

    @api.depends(
        "tax_ids.tax_group_id.l10n_ar_vat_afip_code",
    )
    def _compute_vat_tax_id(self):
        for rec in self:
            vat_tax_id = rec.tax_ids.filtered(lambda x: x.tax_group_id.l10n_ar_vat_afip_code)
            if len(vat_tax_id) > 1:
                raise UserError(_("Only one vat tax allowed per line"))
            rec.vat_tax_id = vat_tax_id

    @api.depends(
        "price_unit",
        "price_subtotal",
        "discount",
        "product_id",
        "product_uom_qty",
        "tax_ids.tax_group_id.l10n_ar_vat_afip_code",
        "order_id.vat_discriminated",
        "order_id.currency_id",
        "order_id.partner_shipping_id",
        "document_tax_mode",
    )
    def _compute_report_prices_and_taxes(self):
        for line in self:
            order = line.order_id
            taxes_included = not order.vat_discriminated
            # Use round_base=False to preserve Product Price decimal precision without
            # currency rounding (avoids rounding to 2 decimals when more digits are configured)
            price_unit = line.tax_ids.with_context(round_base=False).compute_all(
                line.price_unit,
                order.currency_id,
                1.0,
                line.product_id,
                order.partner_shipping_id,
                document_tax_mode=line.document_tax_mode,
            )
            if not taxes_included:
                report_price_unit = price_unit["total_excluded"]
                report_price_subtotal = line.price_subtotal
                not_included_taxes = line.tax_ids
                report_price_net = report_price_unit * (1 - (line.discount or 0.0) / 100.0)
            else:
                included_taxes = line.tax_ids.filtered(lambda x: x.tax_group_id.l10n_ar_vat_afip_code)
                not_included_taxes = line.tax_ids - included_taxes
                compute_all_included = partial(
                    included_taxes.with_context(round_base=False).compute_all,
                    document_tax_mode=line.document_tax_mode,
                )
                report_price_unit = compute_all_included(
                    line.price_unit,
                    order.currency_id,
                    1.0,
                    line.product_id,
                    order.partner_shipping_id,
                )["total_included"]
                report_price_net = report_price_unit * (1 - (line.discount or 0.0) / 100.0)
                price = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
                report_price_subtotal = compute_all_included(
                    price, order.currency_id, line.product_uom_qty, line.product_id, order.partner_shipping_id
                )["total_included"]

            line.price_unit_with_tax = price_unit["total_included"]
            line.report_price_subtotal = report_price_subtotal
            line.report_price_unit = report_price_unit
            line.report_price_net = report_price_net
            line.report_tax_id = not_included_taxes

    def _get_report_price_unit(self, price=None):
        """Report unit price (with or without VAT), computed on the whole line so it is not
        rounded per unit: sale_ux converts it to the product unit."""
        self.ensure_one()
        price = self.price_unit if price is None else price
        order = self.order_id
        if order.vat_discriminated:
            taxes, key = self.tax_ids, "total_excluded"
        else:
            taxes, key = self.tax_ids.filtered(lambda x: x.tax_group_id.l10n_ar_vat_afip_code), "total_included"
        # The real quantity, so a fixed tax is applied once per unit and not once per line
        qty = self.product_uom_qty or 1.0
        res = taxes.with_context(round_base=False).compute_all(
            price,
            order.currency_id,
            qty,
            self.product_id,
            order.partner_shipping_id,
            document_tax_mode=self.document_tax_mode,
        )
        return res[key] / qty

    @api.depends(
        "product_uom_qty",
        "tax_ids",
        "tax_ids.amount",
        "tax_ids.price_include_override",
        "tax_ids.tax_group_id.l10n_ar_vat_afip_code",
        "order_id.vat_discriminated",
        "order_id.currency_id",
        "order_id.partner_shipping_id",
        "document_tax_mode",
    )
    def _compute_price_unit_product_uom(self):
        return super()._compute_price_unit_product_uom()

    @api.model_create_multi
    def create(self, vals_list):
        rec = super(SaleOrderLine, self).create(vals_list)
        rec.check_vat_tax()
        return rec

    def check_vat_tax(self):
        """For recs of argentinian companies with l10n_ar_company_requires_vat (that
        comes from the responsability), we ensure one and only one vat tax is
        configured
        """
        # por ahora, para no romper el install de sale_timesheet lo
        # desactivamos en la instalacion
        if self.env.context.get("install_mode"):
            return True
        for rec in self.filtered(
            lambda x: not x.display_type
            and x.company_id.country_id == self.env.ref("base.ar")
            and x.company_id.l10n_ar_company_requires_vat
            and x.product_type in ["consu", "service"]
        ):
            vat_taxes = rec.tax_ids.filtered(lambda x: x.tax_group_id.l10n_ar_vat_afip_code)
            if len(vat_taxes) != 1:
                raise UserError(
                    _(
                        'There must be exactly one tax from the "VAT" tax group per line, add it to "%s". '
                        "If you already have one, check the tax configuration under advanced options "
                        'in the "Tax Group" field.',
                        rec.product_id.name,
                    )
                )

    def write(self, vals):
        res = super(SaleOrderLine, self).write(vals)
        # for performance we only check if tax or company is on vals
        if "tax_ids" in vals or "company_id" in vals:
            self.check_vat_tax()
        return res

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        # Respetar overrides explícitos del caller (p. ej. copy({'tax_ids': ...}))
        if default and "tax_ids" in default:
            return vals_list
        for line, vals in zip(self, vals_list):
            if vals and vals.get("tax_ids"):
                active_taxes = line.tax_ids.filtered("active")
                if line.company_id.country_code == "AR":
                    for tax in line.tax_ids - active_taxes:
                        replacement = self.env["account.tax"].search(
                            [
                                ("company_id", "=", tax.company_id.id),
                                ("tax_group_id", "=", tax.tax_group_id.id),
                                ("amount", "=", tax.amount),
                                ("type_tax_use", "=", tax.type_tax_use),
                                ("active", "=", True),
                            ],
                            limit=1,
                        )
                        active_taxes |= replacement
                vals["tax_ids"] = [Command.set(active_taxes.ids)]
        return vals_list

    def _compute_tax_ids(self):
        """Agregado de taxes de modulo l10n_ar_tax segun fiscal position"""
        super()._compute_tax_ids()

        for rec in self.with_context(tz="America/Argentina/Buenos_Aires").filtered(
            lambda x: not x.display_type and x.order_id.fiscal_position_id.l10n_ar_tax_ids
        ):
            date = fields.Date.to_date(fields.Datetime.context_timestamp(rec, rec.order_id.date_order))
            rec.tax_ids += rec.order_id._l10n_ar_delivery_fiscal_position()._l10n_ar_add_taxes(
                rec.order_partner_id, rec.company_id, date, "perception"
            )

    def _get_grouped_section_summary(self, display_taxes=True):
        # use the report amounts, which include VAT when it is not discriminated
        if self.company_id.country_code != "AR":
            return super()._get_grouped_section_summary(display_taxes=display_taxes)
        billable_lines = self.order_id.order_line.filtered(
            lambda line: not line.display_type and line.product_type != "combo" and self._is_line_in_section(line)
        )
        groups = billable_lines.grouped("tax_ids") if display_taxes else {self.env["account.tax"]: billable_lines}
        return [
            {
                "tax_names": taxes.mapped("name"),
                "tax_labels": taxes.mapped("tax_label"),
                "price_subtotal": sum(lines.mapped("report_price_subtotal")),
                "price_total": sum(lines.mapped("price_total")),
            }
            for taxes, lines in groups.items()
        ]

    def _get_section_totals(self, totals_field):
        if totals_field == "price_subtotal" and self.company_id.country_code == "AR":
            totals_field = "report_price_subtotal"
        return super()._get_section_totals(totals_field)
