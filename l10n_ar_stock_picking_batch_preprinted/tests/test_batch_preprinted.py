from contextlib import contextmanager
from io import BytesIO
from unittest.mock import patch

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools.pdf import PdfFileWriter


@tagged("post_install", "-at_install")
class TestBatchPreprinted(TransactionCase):
    """Remito de un lote con cliente en un tipo de operación preimpreso."""

    LEGEND = "Doc. no válido como factura".encode()
    SIGNATURE = "Recibí conforme".encode()

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.country_id = cls.env.ref("base.ar")
        cls.document_type = cls.env.ref("l10n_ar.dc_r_r")
        cls.picking_type = cls.env["stock.picking.type"].create(
            {
                "name": "Remito test lote preimpreso",
                "sequence_code": "TESTBATPRE",
                "code": "outgoing",
                "company_id": cls.env.company.id,
                "warehouse_id": cls.env["stock.warehouse"]
                .search([("company_id", "=", cls.env.company.id)], limit=1)
                .id,
                "l10n_ar_document_type_id": cls.document_type.id,
                "l10n_ar_voucher_print_mode": "preprinted",
            }
        )
        cls.picking_type.l10n_ar_delivery_sequence_prefix = "00099"
        cls.partner = cls.env["res.partner"].create({"name": "Cliente lote preimpreso test"})
        product = cls.env["product.product"].create({"name": "Producto lote preimpreso test", "type": "consu"})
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
                "name": "Lote test remito preimpreso",
                "picking_type_id": cls.picking_type.id,
                "company_id": cls.env.company.id,
                "partner_id": cls.partner.id,
                "picking_ids": [(6, 0, cls.pickings.ids)],
            }
        )

    @contextmanager
    def _patch_pdf_pages(self, batch_pages, picking_pages=1):
        """Fake PDF engine: ``batch_pages`` blank pages for each body of the batch report and
        ``picking_pages`` for any other one, so the test tells which report was counted."""

        def fake_pdf_engine(self_report, engine_name, bodies, *args, **kwargs):
            writer = PdfFileWriter()
            for body in bodies:
                for __ in range(batch_pages if self.batch.name in str(body) else picking_pages):
                    writer.add_blank_page(width=595, height=842)
            stream = BytesIO()
            writer.write(stream)
            return stream.getvalue()

        # the engine state too: there is no wkhtmltopdf in CI and the core stops before the fake
        report_model = type(self.env["ir.actions.report"])
        with (
            patch.object(report_model, "get_pdf_engine_state", return_value="ok"),
            patch.object(report_model, "_run_pdf_engine_without_processing", fake_pdf_engine),
        ):
            yield

    def _create_guide(self, batch_pages):
        # the batch only generates its delivery guide once it is done
        self.pickings.action_confirm()
        self._validate(self.pickings)
        # force_report_rendering: without it Odoo returns the HTML in tests and never calls
        # the PDF engine, which is the step that builds the pages that are counted.
        with self._patch_pdf_pages(batch_pages):
            self.batch.with_context(force_report_rendering=True).l10n_ar_action_create_delivery_guide()

    def test_batch_is_numbered_by_the_sheets_of_its_report(self):
        """El remito del lote consume un número por hoja del reporte del lote, no de la
        primera entrega, y se copia igual en todas sus entregas."""
        sequence = self.picking_type.l10n_ar_sequence_id
        next_before = sequence.number_next_actual
        self.assertTrue(self.pickings[0].batch_partner_id)
        self._create_guide(batch_pages=3)
        numbers = self.pickings[0].l10n_ar_delivery_guide_number.split(",")
        self.assertEqual(len(numbers), 3)
        sequence_numbers = [int(number.split("-")[-1]) for number in numbers]
        self.assertEqual(sequence_numbers, list(range(sequence_numbers[0], sequence_numbers[0] + 3)))
        self.assertEqual(
            self.pickings.mapped("l10n_ar_delivery_guide_number"),
            [self.pickings[0].l10n_ar_delivery_guide_number] * 2,
        )
        self.assertEqual(self.batch.l10n_ar_delivery_guide_number, self.pickings[0].l10n_ar_delivery_guide_number)
        sequence.invalidate_recordset()
        self.assertEqual(sequence.number_next_actual, next_before + 3)

    def test_batch_cai_data_has_no_cai(self):
        """Como el remito preimpreso de una entrega: el CAI viene en el papel."""
        self._create_guide(batch_pages=1)
        for picking in self.pickings:
            self.assertFalse(picking.l10n_ar_cai_data["cai_authorization_code"])
        self.assertFalse(self.batch.l10n_ar_cai_expiration_date)

    def test_copies_do_not_multiply_sheets(self):
        """Un tipo en triplicado imprime el lote tres veces, pero cada hoja consume un solo número."""
        self.picking_type.l10n_ar_copies = "triplicado"
        with self._patch_pdf_pages(batch_pages=2):
            sheets = self.batch.with_context(force_report_rendering=True)._l10n_ar_count_preprinted_sheets()
        self.assertEqual(sheets, 2, "tres copias de dos hojas son seis páginas y dos hojas")

    def test_picking_without_batch_partner_keeps_its_own_count(self):
        """Una entrega fuera de un lote con cliente cuenta las hojas de su propio comprobante."""
        picking = self.pickings[0].copy({"batch_id": False})
        self.assertFalse(picking.batch_partner_id)
        with self._patch_pdf_pages(batch_pages=3):
            sheets = picking.with_context(force_report_rendering=True)._l10n_ar_count_preprinted_sheets()
        self.assertEqual(sheets, 1)

    def test_picking_of_batch_without_partner_keeps_its_own_count(self):
        """Una entrega de un lote sin cliente, que numera cada entrega por su cuenta, cuenta
        las hojas de su propio comprobante."""
        self.batch.partner_id = False
        self.assertFalse(self.pickings[0].batch_partner_id)
        with self._patch_pdf_pages(batch_pages=3):
            sheets = self.pickings[0].with_context(force_report_rendering=True)._l10n_ar_count_preprinted_sheets()
        self.assertEqual(sheets, 1)

    def _validate(self, pickings):
        for move in pickings.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        with self._patch_pdf_pages(batch_pages=2):
            pickings.with_context(force_report_rendering=True, skip_backorder=True).button_validate()

    def test_auto_assign_numbers_the_batch_once_when_all_its_pickings_are_done(self):
        """Con autoasignación, validar el lote consume las hojas del reporte del lote una sola
        vez, no una por entrega, y todas las entregas quedan con el mismo número."""
        self.picking_type.auto_assign_delivery_guide = True
        self.pickings.action_confirm()
        sequence = self.picking_type.l10n_ar_sequence_id
        next_before = sequence.number_next_actual
        self._validate(self.pickings)
        numbers = self.pickings.mapped("l10n_ar_delivery_guide_number")
        self.assertEqual(len(set(numbers)), 1)
        self.assertEqual(len(numbers[0].split(",")), 2)
        sequence.invalidate_recordset()
        self.assertEqual(sequence.number_next_actual, next_before + 2)

    def test_auto_assign_numbers_alone_a_picking_validated_before_its_batch(self):
        """Validar una sola entrega con el lote todavía pendiente la saca del lote (estándar de
        Odoo): se numera sola, con las hojas de su propio comprobante, y el lote se numera
        recién al validar la última."""
        self.picking_type.auto_assign_delivery_guide = True
        self.pickings.action_confirm()
        sequence = self.picking_type.l10n_ar_sequence_id
        next_before = sequence.number_next_actual
        self._validate(self.pickings[0])
        self.assertFalse(self.pickings[0].batch_id)
        self.assertTrue(self.pickings[0].l10n_ar_delivery_guide_number)
        self.assertFalse(self.pickings[1].l10n_ar_delivery_guide_number)
        self._validate(self.pickings[1])
        self.assertTrue(self.pickings[1].l10n_ar_delivery_guide_number)
        self.assertNotEqual(
            self.pickings[0].l10n_ar_delivery_guide_number, self.pickings[1].l10n_ar_delivery_guide_number
        )
        sequence.invalidate_recordset()
        # one sheet for the lone picking, two for the batch report
        self.assertEqual(sequence.number_next_actual, next_before + 3)

    def test_numbered_batch_prints_without_the_number(self):
        """Con el remito generado, el lote sale sin número (ya viene en el papel); en autoimpreso
        el mismo lote sí lo imprime."""
        self.picking_type.report_signature_section = True
        self._create_guide(batch_pages=1)
        number = self.batch.l10n_ar_delivery_guide_number.encode()
        report = "stock_batch_picking_ux.action_report_batch_deliveryslip"
        html = self.env["ir.actions.report"]._render_qweb_html(report, self.batch.ids)[0]
        self.assertFalse(number in html, "el número no se imprime sobre el papel de imprenta")
        self.assertFalse(self.LEGEND in html, "el encabezado viene impreso en el papel")
        self.assertFalse(self.SIGNATURE in html, "el pie sale vacío")
        self.picking_type.write(
            {
                "l10n_ar_voucher_print_mode": "autoprinted",
                "l10n_ar_cai_authorization_code": "12345678901234",
                "l10n_ar_cai_expiration_date": "2030-12-31",
                "l10n_ar_sequence_number_start": "00000001",
                "l10n_ar_sequence_number_end": "00000999",
            }
        )
        html = self.env["ir.actions.report"]._render_qweb_html(report, self.batch.ids)[0]
        self.assertTrue(number in html, "en autoimpreso el número sí se imprime")
        self.assertTrue(self.LEGEND in html, "en autoimpreso sale el encabezado")
        self.assertTrue(self.SIGNATURE in html, "en autoimpreso sale el pie")

    def test_unnumbered_preprinted_batch_prints_as_a_plain_voucher(self):
        """Un lote preimpreso sin numerar todavía no tiene papel asignado: sale como comprobante
        normal, con encabezado."""
        self.picking_type.report_signature_section = True
        report = "stock_batch_picking_ux.action_report_batch_deliveryslip"
        html = self.env["ir.actions.report"]._render_qweb_html(report, self.batch.ids)[0]
        self.assertTrue(self.LEGEND in html)
        self.assertTrue(self.SIGNATURE in html)
