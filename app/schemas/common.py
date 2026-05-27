from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    detail: str = Field(..., description="Human-readable status message")
