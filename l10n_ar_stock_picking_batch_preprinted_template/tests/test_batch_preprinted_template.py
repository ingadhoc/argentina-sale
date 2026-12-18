from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user


@tagged("post_install", "-at_install")
class TestBatchPreprintedTemplate(TransactionCase):
    """Plantilla propia del remito de lote preimpreso: opcional, y vacía no cambia nada."""

    STANDARD_BATCH_REPORT = "l10n_ar_stock_picking_batch.report_batch_delivery_document"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.country_id = cls.env.ref("base.ar")
        cls.report = cls.env.ref("stock_batch_picking_ux.action_report_batch_deliveryslip")
        cls.picking_view = cls._create_view("remito_transferencia_test", "REMITO-TRANSFERENCIA")
        cls.batch_view = cls._create_view("remito_lote_test", "REMITO-LOTE")
        cls.paperformat = cls.env["report.paperformat"].create(
            {"name": "Talonario lote test", "format": "A4", "margin_top": 0, "disable_shrinking": True}
        )
        cls.picking_type = cls.env["stock.picking.type"].create(
            {
                "name": "Remito test lote plantilla",
                "sequence_code": "TESTBATTPL",
                "code": "outgoing",
                "company_id": cls.env.company.id,
                "warehouse_id": cls.env["stock.warehouse"]
                .search([("company_id", "=", cls.env.company.id)], limit=1)
                .id,
                "l10n_ar_document_type_id": cls.env.ref("l10n_ar.dc_r_r").id,
                "l10n_ar_voucher_print_mode": "preprinted",
                # what Biomagna has today: template and paperformat for the transfer only
                "l10n_ar_delivery_report_view_id": cls.picking_view.id,
                "l10n_ar_delivery_paperformat_id": cls.paperformat.id,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Cliente lote plantilla test"})
        product = cls.env["product.product"].create({"name": "Producto lote plantilla test", "type": "consu"})
        cls.pickings = cls.env["stock.picking"].create(
            [
                {
                    "picking_type_id": cls.picking_type.id,
                    "partner_id": cls.partner.id,
                    "location_id": cls.env.ref("stock.stock_location_stock").id,
                    "location_dest_id": cls.env.ref("stock.stock_location_customers").id,
                    "move_ids": [(0, 0, {"product_id": product.id, "product_uom_qty": 1.0})],
                }
                for __ in range(2)
            ]
        )
        cls.batch = cls.env["stock.picking.batch"].create(
            {
                "name": "Lote test plantilla",
                "picking_type_id": cls.picking_type.id,
                "company_id": cls.env.company.id,
                "partner_id": cls.partner.id,
                "picking_ids": [(6, 0, cls.pickings.ids)],
            }
        )
        cls.pickings.write({"l10n_ar_delivery_guide_number": "00099-00000001"})

    @classmethod
    def _create_view(cls, name, marker):
        return cls.env["ir.ui.view"].create(
            {
                "name": name,
                "type": "qweb",
                "arch": f"""
                    <t t-name="l10n_ar_stock_picking_batch_preprinted_template.{name}">
                        <t t-call="web.html_container">
                            <div class="page">{marker} <span t-field="o.name"/></div>
                        </t>
                    </t>
                """,
            }
        )

    def _render(self, user=None):
        report = self.env["ir.actions.report"].with_user(user) if user else self.env["ir.actions.report"]
        html, __ = report._render_qweb_html(self.report.report_name, self.batch.ids)
        return html.decode()

    def _resolved_paperformat(self):
        """The paperformat the engine would print the batch with, going through the real chain."""
        resolved = []

        def capture(self_report, engine_name, bodies, report_ref=False, **kwargs):
            resolved.append(self_report._get_report(report_ref).get_paperformat())
            return b"%PDF-1.4 fake"

        # the engine state too: there is no wkhtmltopdf in CI and the core stops before the fake
        report_model = type(self.env["ir.actions.report"])
        with (
            patch.object(report_model, "get_pdf_engine_state", return_value="ok"),
            patch.object(report_model, "_run_pdf_engine_without_processing", capture),
        ):
            self.report.with_context(force_report_rendering=True)._render_qweb_pdf(
                self.report.report_name, self.batch.ids
            )
        return resolved[0]

    def test_without_batch_template_nothing_changes(self):
        """Con plantilla y formato solo para la transferencia, el lote sale como antes de este
        módulo: comprobante de lote estándar y formato de papel del reporte."""
        self.assertEqual(self.batch._get_name_delivery_report("x"), self.STANDARD_BATCH_REPORT)
        self.assertNotIn("REMITO-TRANSFERENCIA", self._render())
        self.assertEqual(self._resolved_paperformat(), self.report.get_paperformat())

    def test_batch_template_prints_the_batch(self):
        """Con plantilla de lote, el lote se imprime con ella y con el formato del talonario."""
        self.picking_type.l10n_ar_batch_delivery_report_view_id = self.batch_view
        html = self._render()
        self.assertIn("REMITO-LOTE", html)
        self.assertIn(self.batch.name, html)
        self.assertEqual(self._resolved_paperformat(), self.paperformat)

    def test_stock_user_prints_with_batch_template(self):
        """Un usuario de inventario sin permisos de administrador también la imprime."""
        self.picking_type.l10n_ar_batch_delivery_report_view_id = self.batch_view
        stock_user = new_test_user(self.env, login="stock_user_batch_template", groups="stock.group_stock_user")
        self.assertIn("REMITO-LOTE", self._render(stock_user))

    def test_without_number_prints_the_standard_voucher(self):
        """Sin número el lote sale como comprobante estándar, igual que una transferencia."""
        self.picking_type.l10n_ar_batch_delivery_report_view_id = self.batch_view
        self.pickings.write({"l10n_ar_delivery_guide_number": False})
        self.assertEqual(self.batch._get_name_delivery_report("x"), self.STANDARD_BATCH_REPORT)
        self.assertFalse(self.batch._l10n_ar_preprinted_paperformat())

    def test_counting_sheets_uses_batch_template_and_paperformat(self):
        """Al numerar, las hojas se cuentan con la misma plantilla y formato con que se imprime."""
        self.picking_type.l10n_ar_batch_delivery_report_view_id = self.batch_view
        self.pickings.write({"l10n_ar_delivery_guide_number": False})
        counting_batch = self.batch.with_context(l10n_ar_counting=True)
        self.assertEqual(counting_batch._get_name_delivery_report("x"), self.batch_view.key)
        self.assertEqual(counting_batch._l10n_ar_preprinted_paperformat(), self.paperformat)

    def test_autoprinted_ignores_batch_template(self):
        """En autoimpreso el lote se imprime siempre con el comprobante estándar."""
        self.picking_type.l10n_ar_batch_delivery_report_view_id = self.batch_view
        self.picking_type.write(
            {
                "l10n_ar_voucher_print_mode": "autoprinted",
                "l10n_ar_cai_authorization_code": "12345678901234",
                "l10n_ar_cai_expiration_date": "2030-12-31",
                "l10n_ar_sequence_number_start": "00000001",
                "l10n_ar_sequence_number_end": "00001000",
            }
        )
        self.assertEqual(self.batch._get_name_delivery_report("x"), self.STANDARD_BATCH_REPORT)
        self.assertFalse(self.batch._l10n_ar_preprinted_paperformat())

    def test_extension_view_is_rejected(self):
        """Como la plantilla de la transferencia, tiene que ser QWeb de modo 'primary'."""
        extension_view = self.env["ir.ui.view"].create(
            {
                "name": "Remito lote extension test",
                "type": "qweb",
                "mode": "extension",
                "inherit_id": self.batch_view.id,
                "arch": '<xpath expr="//div" position="inside"><span>extra</span></xpath>',
            }
        )
        with self.assertRaises(ValidationError):
            self.picking_type.l10n_ar_batch_delivery_report_view_id = extension_view
