from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=2)
    user_message: str = Field(min_length=1, max_length=2000)
    channel: str = Field(default="streamlit")
    selected_type: str | None = Field(default=None, max_length=120)


class ChatResponse(BaseModel):
    session_id: str
    stage: str
    language: str
    bot_message: str
    profile: dict
    matches: list[dict]


class SessionState(BaseModel):
    session: dict
    profile: dict
    conversation: list[dict]
    matches: list[dict]
