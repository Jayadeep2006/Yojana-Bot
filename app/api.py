from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.schemas import ChatRequest, ChatResponse, SessionState
from app.services.conversation import get_session_state, process_user_message

app = FastAPI(title="YojanaBot API", version="1.0.0")
BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"

app.mount("/assets", StaticFiles(directory=str(WEB_DIR / "assets")), name="assets")


@app.get("/")
def web_home() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "yojanabot"}


@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    result = process_user_message(
        session_id=payload.session_id,
        channel=payload.channel,
        user_message=payload.user_message,
        selected_type=payload.selected_type,
    )
    return ChatResponse(**result)


@app.get("/session/{session_id}", response_model=SessionState)
def session_state(session_id: str) -> SessionState:
    state = get_session_state(session_id)
    return SessionState(**state)


@app.exception_handler(Exception)
async def generic_exception_handler(_, exc: Exception):
    return JSONResponse(status_code=500, content={"error": str(exc)})
