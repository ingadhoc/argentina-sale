{
    "name": "Plantilla Propia del Remito de Lote Preimpreso",
    "version": "20.0.1.0.0",
    "category": "Localization/Argentina",
    "sequence": 14,
    "author": "ADHOC SA",
    "website": "www.adhoc.com.ar",
    "license": "AGPL-3",
    "summary": "Permite imprimir el remito preimpreso de un lote con una plantilla QWeb propia",
    "depends": [
        "l10n_ar_preprinted_template",
        "l10n_ar_stock_picking_batch_preprinted",
    ],
    "data": [
        "views/stock_picking_type_views.xml",
    ],
    "installable": True,
    "auto_install": True,
    "application": False,
}
