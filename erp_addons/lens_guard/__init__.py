"""Only uniqueness and provenance. Odoo owns creation, posting and journal entries."""
from odoo import fields, models


class Partner(models.Model):
    _inherit = "res.partner"

    lens_vendor = fields.Char(copy=False)
    _unique_vendor = models.Constraint("UNIQUE(lens_vendor)", "Vendor already mapped.")


class Move(models.Model):
    _inherit = "account.move"

    lens_key = fields.Char(copy=False)
    lens_order = fields.Char(copy=False)
    _unique_bill = models.Constraint("UNIQUE(lens_key)", "Invoice already imported.")

