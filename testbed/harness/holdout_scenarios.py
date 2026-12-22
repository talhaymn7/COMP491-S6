"""Held-out testbed: V2 changes written blind for a fair evaluation of the detection methods.

These scenarios were written without access to the detection methods: their code, their
rules, their outputs and the result files were not opened while writing them. The author
saw only the V1 application (models, services, views, probe, drive) and the scenario data
format. The changes are new and do not repeat the E*/X* scenarios of the extended testbed.
"""
from ext_scenarios import FIXED_INPUTS  # re-exported: same V1 typical data as the extended testbed

DESCRIPTION = ("Held-out testbed (written blind): Django 5.2 app with 4 resources (order, customer, product, "
               "shipment), PostgreSQL 16, 8 V2 changes (6 rollback-incompatible, 2 safe controls).")

MODELS = "orders/models.py"
SERVICES = "orders/services.py"

ORDER, CUSTOMER, PRODUCT, SHIPMENT = (dict(FIXED_INPUTS[i]) for i in range(4))

__all__ = ["DESCRIPTION", "FIXED_INPUTS", "SCENARIOS", "WITNESS"]

SCENARIOS = [
    {
        "id": "H0_product_backorder_stock",
        "title": "V2 allows backorders: product stock may go below zero",
        "category": "value_range", "rollback_incompatible": True,
        "patches": [
            (MODELS, "stock = models.IntegerField(default=0, validators=[MinValueValidator(0)])",
             "stock = models.IntegerField(default=0)"),
        ],
    },
    {
        "id": "H1_shipment_estimated_delivery",
        "title": "V2 records an optional estimated delivery date for shipments",
        "category": "control", "rollback_incompatible": False,
        "patches": [
            (MODELS,
             '    delivery_window = models.CharField(max_length=10, choices=WINDOW_CHOICES, default="afternoon")\n',
             '    delivery_window = models.CharField(max_length=10, choices=WINDOW_CHOICES, default="afternoon")\n'
             '    estimated_delivery = models.DateField(null=True, blank=True)\n'),
            (SERVICES, '        delivery_window=data.get("delivery_window", "afternoon"),\n',
             '        delivery_window=data.get("delivery_window", "afternoon"),\n'
             '        estimated_delivery=data.get("estimated_delivery"),\n'),
        ],
    },
    {
        "id": "H2_customer_email_plus_subdomain",
        "title": "V2 accepts plus addressing, '_' and '-' and multi-level domains in customer e-mails",
        "category": "format_requirement", "rollback_incompatible": True,
        "patches": [
            (MODELS, r'RegexValidator(r"^[a-z0-9.]+@[a-z0-9]+\.(com|net|org|tr)$"',
             r'RegexValidator(r"^[a-z0-9._+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.(com|net|org|tr)$"'),
        ],
    },
    {
        "id": "H3_order_total_kurus",
        "title": "V2 stores order totals in kurus (1/100 TL) instead of whole TL",
        "category": "semantic", "rollback_incompatible": True,
        "patches": [
            (MODELS, 'help_text="Toplam tutar, TL (tam sayi)"', 'help_text="Toplam tutar, kurus (tam sayi)"'),
            (SERVICES, "if order.coupon_code and order.total_amount < 100:",
             "if order.coupon_code and order.total_amount < 100 * 100:"),
            (SERVICES, '        total_amount=int(data["total_tl"]),\n',
             '        total_amount=int(data["total_tl"]) * 100,\n'),
            (SERVICES, '"total_tl": order.total_amount,', '"total_tl": order.total_amount // 100,'),
        ],
    },
    {
        "id": "H4_shipment_branch_pickup",
        "title": "V2 allows shipments without an address (pickup at the carrier branch)",
        "category": "null_absent", "rollback_incompatible": True,
        "patches": [
            (MODELS, "    address = models.CharField(max_length=200)\n",
             '    address = models.CharField(max_length=200, blank=True, default="")\n'),
            (SERVICES, '        address=data["address"],', '        address=data.get("address", ""),'),
        ],
    },
    {
        "id": "H5_customer_birth_year_floor",
        "title": "V2 rejects birth years before 1920 and indexes customer e-mails",
        "category": "control", "rollback_incompatible": False,
        "patches": [
            (MODELS, "MinValueValidator(1900)", "MinValueValidator(1920)"),
            (MODELS, "email = models.CharField(max_length=120, validators=[email_validator])",
             "email = models.CharField(max_length=120, validators=[email_validator], db_index=True)"),
        ],
    },
    {
        "id": "H6_product_vat_rate",
        "title": "V2 adds a required VAT rate to products (model default 20, no database default)",
        "category": "schema_structure", "rollback_incompatible": True,
        "patches": [
            (MODELS, '    unit = models.CharField(max_length=5, choices=UNIT_CHOICES, default="pcs")\n',
             '    unit = models.CharField(max_length=5, choices=UNIT_CHOICES, default="pcs")\n'
             '    vat_rate = models.IntegerField(default=20, validators=[MinValueValidator(0), MaxValueValidator(20)])\n'),
            (SERVICES, '        unit=data.get("unit", "pcs"),\n',
             '        unit=data.get("unit", "pcs"),\n        vat_rate=int(data.get("vat_rate", 20)),\n'),
            (SERVICES, '"unit_label": UNIT_LABELS[product.unit],',
             '"unit_label": UNIT_LABELS[product.unit],\n        "vat_rate": product.vat_rate,'),
        ],
    },
    {
        "id": "H7_order_campaign_release",
        "title": "V2 campaign release: coupon minimum raised to 150 TL, but VIP coupons have no minimum",
        "category": "multi_change", "rollback_incompatible": True,
        "patches": [
            (SERVICES, "if order.coupon_code and order.total_amount < 100:",
             'if order.coupon_code and not order.coupon_code.startswith("VIP") and order.total_amount < 150:'),
            (SERVICES, "Kupon yalnizca 100 TL ve uzeri siparislerde kullanilabilir",
             "Kupon yalnizca 150 TL ve uzeri siparislerde kullanilabilir (VIP kuponlar haric)"),
        ],
    },
]

WITNESS = {
    "H0_product_backorder_stock": {**PRODUCT, "stock": -5},
    "H1_shipment_estimated_delivery": {**SHIPMENT, "estimated_delivery": "2026-12-30"},
    "H2_customer_email_plus_subdomain": {**CUSTOMER, "email": "ayse.yilmaz+kampanya@example.com"},
    "H3_order_total_kurus": ORDER,
    "H4_shipment_branch_pickup": {**SHIPMENT, "address": ""},
    "H5_customer_birth_year_floor": CUSTOMER,
    "H6_product_vat_rate": {**PRODUCT, "vat_rate": 10},
    "H7_order_campaign_release": {**ORDER, "coupon_code": "VIP25", "total_tl": 60},
}
