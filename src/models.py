from enum import Enum
from typing import Optional, List, Dict
from pydantic import BaseModel, Field


class Intent(str, Enum):
    UNLOCK_ACCOUNT = "UNLOCK_ACCOUNT"
    RESET_PASSWORD = "RESET_PASSWORD"
    CHECK_STATUS = "CHECK_STATUS"
    PROVIDE_INFO = "PROVIDE_INFO"
    CORRECT_INFO = "CORRECT_INFO"
    CONFIRM_YES = "CONFIRM_YES"
    CONFIRM_NO = "CONFIRM_NO"
    CANCEL = "CANCEL"
    HELP = "HELP"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"


class ConversationStage(str, Enum):
    INIT = "INIT"
    COLLECT_IDENTIFIER = "COLLECT_IDENTIFIER"
    RESOLVE_AMBIGUITY = "RESOLVE_AMBIGUITY"
    COLLECT_ACTION = "COLLECT_ACTION"
    VERIFY_IDENTITY = "VERIFY_IDENTITY"
    AWAIT_CONFIRMATION = "AWAIT_CONFIRMATION"
    COMPLETED = "COMPLETED"
    LOCKED_OUT = "LOCKED_OUT"


class ExtractedEntities(BaseModel):
    intent: Intent
    employee_id: Optional[str] = None
    email: Optional[str] = None
    full_name: Optional[str] = None
    requested_action: Optional[str] = None  # "UNLOCK_ACCOUNT" or "RESET_PASSWORD"
    is_correction: bool = False
    raw_text: str = ""


class DialogueState(BaseModel):
    session_id: str
    stage: ConversationStage = ConversationStage.INIT
    employee_id: Optional[str] = None
    email: Optional[str] = None
    user_full_name: Optional[str] = None
    requested_action: Optional[str] = None  # "UNLOCK_ACCOUNT" | "RESET_PASSWORD"
    ambiguous_candidates: List[Dict[str, str]] = Field(default_factory=list)
    current_question_index: int = 0
    verified_questions: List[str] = Field(default_factory=list)
    failed_attempts: int = 0
    max_attempts: int = 3
    is_verified: bool = False
    turn_count: int = 0
    history: List[Dict[str, str]] = Field(default_factory=list)
    last_ticket_id: Optional[str] = None
