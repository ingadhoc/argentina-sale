.. |company| replace:: ADHOC SA

.. |company_logo| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar

.. |icon| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-icon.png

.. image:: https://img.shields.io/badge/license-AGPL--3-blue.png
   :target: https://www.gnu.org/licenses/agpl
   :alt: License: AGPL-3

================================================
Plantilla Propia del Remito de Lote Preimpreso
================================================

Permite que el remito preimpreso de un **lote con cliente** se imprima con una
plantilla QWeb propia y con el formato de papel del talonario, como ya puede
hacerlo el remito de una transferencia con ``l10n_ar_preprinted_template``.

Se instala solo cuando están instalados ``l10n_ar_preprinted_template`` y
``l10n_ar_stock_picking_batch_preprinted``.

Qué agrega
==========

* ``stock.picking.type.l10n_ar_batch_delivery_report_view_id`` (opcional): la
  vista QWeb con la que se imprime el remito del lote. Recibe el lote en ``o``,
  no una transferencia, por eso es un campo aparte de la *Plantilla del Remito*.
* Con esa plantilla cargada, el lote usa también el *Formato de Papel del
  Remito* del tipo de operación, para imprimir y para contar las hojas al
  numerar.

Vacío el campo, no cambia nada: el lote se imprime con el comprobante de lote
estándar y el formato de papel del reporte, como antes de instalar el módulo.
Solo aplica en preimpreso y con el remito generado (o mientras se cuentan las
hojas para numerarlo).

Cómo se arma la plantilla
=========================

Igual que la de la transferencia, desde *Ajustes > Técnico > Vistas*:

* **Formato:** una vista desde cero con ``<t t-call="web.html_container">``.
  El lote llega en ``o`` y sus productos en ``o.move_ids``.
* **Campos:** una vista de modo ``primary`` que herede
  ``l10n_ar_stock_picking_batch.report_batch_delivery_document``.

Credits
=======

|company| |company_logo|
