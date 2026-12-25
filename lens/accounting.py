"""A local HTTP boundary. Two independent commits allow recovery after a lost POST response."""
import httpx
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel

from .store import Store


class Bill(BaseModel):
    invoice_id: str
    business_key: str


def accounting_api(store: Store):
    api = FastAPI(title="Test accounts payable")

    @api.get("/history/{invoice_id}")
    def history(invoice_id: str, po: str = ""):
        matches = store.related_bills(invoice_id, po)
        if matches is None:
            raise HTTPException(404, "Unknown invoice")
        return {"matches": matches}

    @api.get("/bills/{key}")
    def lookup(key: str):
        item = store.receipt(key)
        if not item:
            raise HTTPException(404, "No bill for this invoice")
        return item

    @api.post("/bills")
    def post(bill: Bill, response: Response):
        approved = store.for_submission(bill.invoice_id)
        if not approved or approved["business_key"] != bill.business_key:
            raise HTTPException(409, "Only approved invoices can be recorded")
        created = store.add_bill(approved)
        response.status_code = 201 if created else 200
        return created or store.receipt(bill.business_key)

    return api


async def send(store: Store, api: FastAPI, invoice_id: str):
    item = store.for_submission(invoice_id)
    if not item:
        raise HTTPException(409, "This invoice has not been approved")
    key = item["business_key"]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api, raise_app_exceptions=False),
                                 base_url="http://accounting.test") as client:
        result = await client.get(f"/bills/{key}")
        if result.status_code == 404:
            result = await client.post("/bills", json={"invoice_id": invoice_id, "business_key": key})
        if result.status_code not in (200, 201) or result.json()["invoice_id"] != invoice_id:
            raise HTTPException(502, "Could not confirm the receipt. Retry from the invoice.")
        receipt = result.json()
        store.mark_posted(receipt)
        return receipt | {"created_new": result.status_code == 201}
