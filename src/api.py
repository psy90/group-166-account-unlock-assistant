from typing import Optional
from fastapi import FastAPI
from pydantic import BaseModel
from src.mock_iam_service import MockIAMService
from src.nlu_engine import NLUEngine
from src.dialogue_manager import DialogueManager

app = FastAPI(title="Group 166 - Account Unlock Assistant API", version="1.0.0")

iam_service = MockIAMService()
nlu_engine = NLUEngine()
dialogue_manager = DialogueManager(iam_service=iam_service, nlu_engine=nlu_engine)


class ChatRequest(BaseModel):
    session_id: str = "default-session"
    message: str


class ChatResponse(BaseModel):
    session_id: str
    stage: str
    employee_id: Optional[str]
    requested_action: Optional[str]
    is_verified: bool
    reply: str


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "account-unlock-assistant", "group": 166}


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest):
    reply = dialogue_manager.handle_turn(req.session_id, req.message)
    state = dialogue_manager.get_or_create_session(req.session_id)
    return ChatResponse(
        session_id=req.session_id,
        stage=state.stage.value,
        employee_id=state.employee_id,
        requested_action=state.requested_action,
        is_verified=state.is_verified,
        reply=reply,
    )
