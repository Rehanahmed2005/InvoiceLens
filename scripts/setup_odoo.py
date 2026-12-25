"""Run only through ./erp in a freshly initialised local database."""
import json
import secrets
from datetime import datetime, timedelta
from pathlib import Path

assert env.cr.dbname.startswith("lens_test_") and not env["account.move"].search_count([])
env.ref("base.user_admin").password = secrets.token_urlsafe(40)
env.company.write({"name": "InvoiceLens Sandbox", "country_id": env.ref("base.in").id,
                   "currency_id": env.ref("base.INR").id})
env["account.chart.template"].try_loading("generic_coa", env.company)
env.company.currency_id = env.ref("base.INR")

currencies = {}
for name in ("INR", "USD", "GBP", "EUR"):
    currency = env.ref("base." + name)
    currency.active = True
    currencies[name] = currency.id
expense = env.company.expense_account_id
assert expense and env.company.currency_id.name == "INR", (expense, env.company.currency_id.name)
tax = env["account.tax"].search([("type_tax_use", "=", "purchase")], limit=1)
assert tax
taxes = {str(rate): tax.copy({"name": f"Test {rate}%", "amount": rate}).id for rate in [5, 12, 18]}
user = env["res.users"].with_context(no_reset_password=True).create({
    "login": "lens-test", "name": "InvoiceLens API", "password": secrets.token_urlsafe(40),
    "group_ids": [(6, 0, [env.ref("base.group_user").id, env.ref("base.group_partner_manager").id,
                          env.ref("account.group_account_user").id])],
})
token = env["res.users.apikeys"].with_user(user).sudo()._generate(
    "rpc", "InvoiceLens localhost", datetime.now() + timedelta(days=30))
config = dict(db=env.cr.dbname, token=token, company=env.company.id,
              currencies=currencies, expense=expense.id, taxes=taxes)
env.cr.commit()
path = Path(".local/erp/config.next")
path.write_text(json.dumps(config))
path.chmod(0o600)
path.replace(path.with_name("config.json"))
