# app/routes_verify.py -- Backend adds this with:  app.include_router(router)
import base64, binascii
from typing import Literal
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from .id_verify import verify_id_image

router = APIRouter()
MAX_BYTES = 5 * 1024 * 1024                      # 5 MB (agreed with Backend and Cybersecurity)

class VerifyRequest(BaseModel):
    image_base64: str
    id_type: str                                 # "NIN", "DRIVERS_LICENSE" or "PASSPORT"
    guest_name: str = Field(min_length=2)        # first name + surname from the booking

class VerifyResponse(BaseModel):
    result: Literal["Verified", "Rejected", "Needs review"]
    failure_reason: Literal["blurry_image", "unsupported_document",
                            "name_mismatch", "expired_id"] | None
    message: str
    processing_time_ms: int

@router.post("/api/verify-id", response_model=VerifyResponse)
def verify_id(req: VerifyRequest):               # plain "def": FastAPI runs it in a thread
    raw = req.image_base64.split(",", 1)[-1]     # also accept "data:image/jpeg;base64,..."
    if len(raw) > MAX_BYTES * 4 // 3 + 100:
        raise HTTPException(status_code=413, detail="Image too large (max 5 MB)")
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="image_base64 is not valid Base64")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 5 MB)")
    is_jpg = data[:3] == b"\xff\xd8\xff"
    is_png = data[:8] == b"\x89PNG\r\n\x1a\n"
    if not (is_jpg or is_png):
        raise HTTPException(status_code=415, detail="JPG or PNG only")
    return verify_id_image(data, req.id_type, req.guest_name)    # the photo is never written to our disk
