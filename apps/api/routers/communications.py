from fastapi import APIRouter
from pydantic import BaseModel, Field, validator
from starlette.requests import Request as StarletteRequest
from core.config import get_settings
from core.errors import ValidationError
from core.logging import get_logger
from core.tenancy import set_tenant, get_tenant, clear_tenant
router = APIRouter(prefix=" /communications\, tags=[\communications\])
class CommunicationCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    email: str = Field(..., min_length=1, max_length=255)
    company: str = Field(None, max_length=255)
