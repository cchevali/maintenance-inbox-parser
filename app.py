from fastapi import FastAPI
from pydantic import BaseModel
from maintenance_demo import process_email  # change import to your filename

app = FastAPI(title="Maintenance Inbox Parser")

class EmailIn(BaseModel):
    subject: str
    body: str
    from_name: str = ""
    from_email: str = ""
    property: str = ""

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/parse")
def parse_email(payload: EmailIn):
    ticket = process_email(
        subject=payload.subject,
        body=payload.body,
        from_name=payload.from_name,
        from_email=payload.from_email,
        property_name=payload.property
    )
    return ticket
