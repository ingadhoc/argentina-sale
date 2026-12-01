.. |company| replace:: ADHOC SA

.. |company_logo| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-logo.png
   :alt: ADHOC SA
   :target: https://www.adhoc.com.ar

.. |icon| image:: https://raw.githubusercontent.com/ingadhoc/maintainer-tools/master/resources/adhoc-icon.png

.. image:: https://img.shields.io/badge/license-AGPL--3-blue.png
   :target: https://www.gnu.org/licenses/agpl
   :alt: License: AGPL-3


=========================================
Argentinian Gathering Balance Report
=========================================

Builds the Gathering Balance report of ``sale_gathering`` on the Argentinian
quotation report instead of the standard one, so it follows the tax
discrimination of the order (``vat_discriminated``):

#. Order that discriminates taxes: unit price without taxes, VAT column and
   "SubTotal" column.
#. Order that does not discriminate: unit price with VAT included, no VAT
   column and "Total" column.
#. The footer shows the tax totals block with the same criteria and, under it,
   the gathering amounts (gathered, withdrawn and balance), plus the indexed
   amounts when ``sale_gathering_index`` is installed. On an order that does not
   discriminate, the gathered amount is labelled "Gathering Amount" instead of
   "Gathering Amount With Taxes": the document shows its prices with the tax
   inside and does not name the taxes anywhere else.
#. On a confirmed gathering the line amount cell is left empty, as in the
   standard gathering report: the quantity of the line moves to "Initial
   Quantity Gathered" on confirmation, so the amount would always print as zero.

Quantities (initial gathered, delivered and invoiced) and the gathering amounts
are not changed, and the report of companies outside Argentina is untouched.

Installation
============

To install this module, you need to:

#. Only need to install the module. It is installed automatically when both
   ``sale_gathering`` and ``l10n_ar_sale`` are installed.

Configuration
=============

To configure this module, you need to:

#. Nothing to configure. Tax discrimination follows the AFIP responsibility of
   the customer and, when ``l10n_ar_sale_order_type`` is installed, the
   "Discriminate Taxes" setting of the sale order type.

Usage
=====

To use this module, you need to:

#. Go to a gathering sale order and print "Gathering Balance".

.. image:: https://odoo-community.org/website/image/ir.attachment/5784_f2813bd/datas
   :alt: Try me on Runbot
   :target: http://runbot.adhoc.com.ar/

Bug Tracker
===========

Bugs are tracked on `GitHub Issues
<https://github.com/ingadhoc/argentina-sale/issues>`_. In case of trouble, please
check there if your issue has already been reported. If you spotted it first,
help us smashing it by providing a detailed and welcomed feedback.

Credits
=======

Images
------

* |company| |icon|

Contributors
------------

Maintainer
----------

|company_logo|

This module is maintained by the |company|.

To contribute to this module, please visit https://www.adhoc.com.ar.
