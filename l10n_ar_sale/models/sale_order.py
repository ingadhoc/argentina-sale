##############################################################################
# For copyright and license notices, see __manifest__.py file in module root
# directory
##############################################################################
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    vat_discriminated = fields.Boolean(
        compute="_compute_vat_discriminated",
    )

    @api.depends(
        "partner_id.l10n_ar_afip_responsibility_type_id",
        "company_id.l10n_ar_company_requires_vat",
    )
    def _compute_vat_discriminated(self):
        for rec in self:
            rec.vat_discriminated = (
                rec.company_id.l10n_ar_company_requires_vat
                and rec.partner_id.l10n_ar_afip_responsibility_type_id.code in ["1"]
                or False
            )

    def _action_confirm(self):
        # The stored totals are the reference of the perceptions of a confirmed order (see
        # account.tax._l10n_ar_get_perceptions_below_base_threshold): compute them again with
        # the current threshold, as the quotation ones may be outdated.
        self.env.add_to_compute(self._fields["amount_tax"], self)
        return super()._action_confirm()

    @api.depends_context("from_portal_view")
    def _compute_tax_totals(self):
        super()._compute_tax_totals()
        # discriminamos o no impuestos solo en portal. En backend siempre los mostramos. El pdf se resuelve en
        # el template (vat_discriminated). portal_view lo mandamos cuando mostramos campo en portal
        if not self.env.context.get("from_portal_view"):
            return

        for order in self.filtered(lambda x: not x.vat_discriminated):
            tax_groups = order.order_line.mapped("tax_ids.tax_group_id")
            if not tax_groups:
                continue
            to_remove_ids = tax_groups.filtered(lambda x: x.l10n_ar_vat_afip_code).ids
            # each read of a Json field returns a copy: edit it and assign it back
            tax_totals = order.tax_totals
            tax_group_vals = tax_totals["subtotals"][0]["tax_groups"]
            # TODO revisar si es discriminar / no discrminar
            updated_tax_group_vals = list(filter(lambda x: x.get("id") not in to_remove_ids, tax_group_vals))
            tax_totals["subtotals"][0]["tax_groups"] = updated_tax_group_vals
            order.tax_totals = tax_totals

    def _get_name_sale_report(self, report_xml_id):
        """Method similar to the '_get_name_invoice_report' of l10n_latam_invoice_document
        Basically it allows different localizations to define it's own report
        This method should actually go in a sale_ux module that later can be extended by different localizations
        Another option would be to use report_substitute module and setup a subsitution with a domain
        """
        self.ensure_one()
        if self.company_id.country_id.code == "AR":
            return "l10n_ar_sale.report_saleorder_document"
        return report_xml_id

    def _prepare_invoice(self):
        res = super()._prepare_invoice()
        return self._l10n_ar_set_expo_journal(res)

    def _l10n_ar_set_expo_journal(self, invoice_vals):
        """Switch to an export journal when the partner requires export document types.

        Mirrors _onchange_partner_journal (l10n_ar) which only fires in the UI;
        called from _prepare_invoice so it also applies when invoicing from a sale order.
        """
        if self.company_id.account_fiscal_country_id.code != "AR":
            return invoice_vals
        partner = self.partner_invoice_id.commercial_partner_id
        res_code = partner.l10n_ar_afip_responsibility_type_id.code
        expo_systems = ["FEERCEL", "FEEWS", "FEERCELP"]
        if res_code not in ["8", "9", "10"]:
            return invoice_vals
        current_journal = (
            self.env["account.journal"].browse(invoice_vals["journal_id"]) if invoice_vals.get("journal_id") else None
        )
        if not current_journal or current_journal.l10n_ar_afip_pos_system not in expo_systems:
            expo_journal = self.env["account.journal"].search(
                [
                    *self.env["account.journal"]._check_company_domain(self.company_id),
                    ("l10n_latam_use_documents", "=", True),
                    ("type", "=", "sale"),
                    ("l10n_ar_afip_pos_system", "in", expo_systems),
                ],
                limit=1,
            )
            if expo_journal:
                invoice_vals["journal_id"] = expo_journal.id
        return invoice_vals

    def _create_invoices(self, final=False, grouped=False):
        """Por alguna razon cuando voy a crear la factura a traves de una devolucion, no me esta permitiendo crearla
        y validarla porque resulta el campo tipo de documento esta quedando vacio. Este campo se llena y computa
        automaticamente al generar al modificar el diaro de una factura.

        Si hacemos la prueba funcional desde la interfaz funciona, si intento importar la factura con el importador de
        Odoo funciona, pero si la voy a crear desde la devolucion inventario no se rellena dicho campo.

        Para solventar decimos si tenemos facturas que usan documentos y que no tienen un tipo de documento, intentamos
        computarlo y asignarlo, esto aplica para cuando generamos una factura desde una orden de venta o suscripcion"""
        # the invoice button is hidden by invoice_status, a condition only the browser evaluates:
        # a form left open keeps showing it and invoices again an order that has nothing left.
        # "no" is also the fallback status, so it only blocks when there are no invoiceable lines
        nothing_to_invoice = self.filtered(
            lambda order: order.invoice_status == "invoiced"
            or (order.invoice_status == "no" and not order._get_invoiceable_lines(final))
        )
        if nothing_to_invoice and self.env.context.get("raise_if_nothing_to_invoice", True):
            raise UserError(
                self.env._(
                    "There is nothing left to invoice on: %s. Reload the order before invoicing.",
                    ", ".join(nothing_to_invoice.mapped("name")),
                )
            )
        invoices = super()._create_invoices(final=final, grouped=grouped)

        # Intentamos Completar el dato tipo de documento si no seteado
        to_fix = invoices.filtered(lambda x: x.l10n_latam_use_documents and not x.l10n_latam_document_type_id)
        to_fix._compute_l10n_latam_available_document_types()
        if self.is_module_installed("sale_subscription_ux"):
            for invoice in invoices:
                so = invoice.invoice_line_ids[0].sale_line_ids.order_id or False
                if so and so.plan_id.bill_end_period:
                    new_period_start, new_period_stop, ratio, number_of_days = so.order_line[
                        0
                    ]._get_invoice_line_parameters()
                    invoice.l10n_ar_afip_service_start = new_period_start - so.plan_id.billing_period
                    invoice.l10n_ar_afip_service_end = new_period_stop - so.plan_id.billing_period

        return invoices

    def is_module_installed(self, module):
        module_installed = self.env["ir.module.module"].search(
            [
                ("name", "=", module),
                ("state", "=", "installed"),
            ]
        )
        return True if module_installed else False

    def _l10n_ar_delivery_fiscal_position(self):
        """Posición fiscal con la dirección de entrega en contexto: hay percepciones que dependen de la provincia de
        entrega y no de la del cliente (ej. l10n_ar_sircip)."""
        self.ensure_one()
        return self.fiscal_position_id.with_context(l10n_ar_delivery_partner_id=self.partner_shipping_id.id)

    def action_confirm(self):
        if not self.env.context.get("l10n_ar_perceptions_confirmed"):
            messages = []
            for rec in self.filtered("fiscal_position_id"):
                date = fields.Date.to_date(fields.Datetime.context_timestamp(rec, rec.date_order))
                messages += rec._l10n_ar_delivery_fiscal_position()._l10n_ar_check_perceptions(rec.partner_id, date)
            if messages and self.env["l10n_ar.perceptions.confirm"]._is_button_call():
                return self.env["l10n_ar.perceptions.confirm"]._action_open(self, "action_confirm", messages)
        return super().action_confirm()

    @api.onchange("date_order", "commercial_partner_id", "partner_shipping_id")
    def _l10n_ar_recompute_fiscal_position_taxes(self):
        """Recalculamos las percepciones si cambiamos la fecha de la orden de venta, el commercial partner o la dirección
        de entrega.
                Para ello nos basamos en los impuestos de la posicion fiscal, buscamos si hay impuestos existentes para los tax groups involucrados y los
                reemplazamos por los nuevos impuestos.
                NO lo hacemos para el cambio de fiscal_position_id porque el onchange de fiscal_position_id implementado en sale_ux ya recomputa todos los taxes
                NOTA: en facturas no tenemos approach exactamente igual ya que en facturas es opcional el auto update a través del módulo
        account_invoice_fiscal_position_update
        """
        for rec in self.filtered(
            lambda x: (
                x.fiscal_position_id.l10n_ar_tax_ids.filtered(lambda x: x.tax_type == "perception")
                and x.state not in ["cancel", "sale"]
            )
        ):
            fp_tax_groups = rec.fiscal_position_id._l10n_ar_perception_tax_groups()
            date = fields.Date.to_date(fields.Datetime.context_timestamp(rec, rec.date_order))
            new_taxes = rec._l10n_ar_delivery_fiscal_position()._l10n_ar_add_taxes(
                rec.partner_id, rec.company_id, date, "perception"
            )
            for line in rec.order_line:
                to_unlink = line.tax_ids.filtered(lambda x: x.tax_group_id in fp_tax_groups)
                # sections and notes only lose the perceptions they may still carry
                target_taxes = self.env["account.tax"] if line.display_type else new_taxes
                if to_unlink._origin != target_taxes:
                    line.tax_ids = (line.tax_ids - to_unlink) | target_taxes

    def _create_delivery_line(self, carrier, price_unit):
        """Al agregar el envío, el módulo delivery solo aplica map_tax() de la posición fiscal,
        que no incluye las percepciones argentinas (almacenadas en l10n_ar_tax_ids).
        Luego de crear la línea de envío, agregamos las percepciones correspondientes."""
        line = super()._create_delivery_line(carrier, price_unit)
        if self.fiscal_position_id.l10n_ar_tax_ids.filtered(lambda x: x.tax_type == "perception"):
            date = fields.Date.to_date(fields.Datetime.context_timestamp(self, self.date_order))
            new_taxes = self._l10n_ar_delivery_fiscal_position()._l10n_ar_add_taxes(
                self.partner_id, self.company_id, date, "perception"
            )
            if new_taxes:
                line.tax_ids = line.tax_ids | new_taxes
        return line

    def copy(self, default=None):
        """Re computamos las percepciones al duplicar una venta porque puede ser que la orden venga de otro periodo
        o por alguna razón las percepciones hayan cambiado
        """
        recs = super().copy(default=default)
        recs._l10n_ar_recompute_fiscal_position_taxes()
        return recs
