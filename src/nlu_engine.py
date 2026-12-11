import re
from typing import Optional
from src.models import Intent, ExtractedEntities


class NLUEngine:
    """
    Deterministic Rule + Regex + Keyword NLU Engine for Enterprise IT Account Assistance.
    Extracts intents, employee IDs, corporate emails, names, requested actions,
    and mid-conversation correction signals from multi-clause user utterances.
    """

    EMP_ID_PATTERN = re.compile(r"\b(EMP\d{4})\b", re.IGNORECASE)
    EMAIL_PATTERN = re.compile(r"\b([a-zA-Z0-9._%+-]+@acme-corp\.example)\b", re.IGNORECASE)
    NAME_PATTERN = re.compile(r"\b(?:i am|i'm|name is|for|user)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b")

    CORRECTION_MARKERS = [
        "actually", "instead", "wait", "sorry", "change it to", "make it",
        "not unlock", "not reset", "meant", "correction", "wrong id", "switch to"
    ]

    OUT_OF_SCOPE_KEYWORDS = [
        "laptop", "wifi", "vpn install", "leave", "salary", "payroll",
        "flight", "weather", "printer", "software install", "slack", "zoom"
    ]

    def parse(self, text: str, in_verification: bool = False, awaiting_confirm: bool = False) -> ExtractedEntities:
        cleaned = text.strip()
        lower = cleaned.lower()

        emp_match = self.EMP_ID_PATTERN.search(cleaned)
        email_match = self.EMAIL_PATTERN.search(cleaned)
        name_match = self.NAME_PATTERN.search(cleaned)

        employee_id = emp_match.group(1).upper() if emp_match else None
        email = email_match.group(1).lower() if email_match else None
        full_name = name_match.group(1).strip() if name_match else None

        is_correction = any(marker in lower for marker in self.CORRECTION_MARKERS)

        # Detect requested action
        requested_action: Optional[str] = None
        if (
            any(k in lower for k in ["reset password", "password reset", "forgot password", "forgot my password", "new password", "reset my password", "reset it"])
            or ("password" in lower and any(w in lower for w in ["reset", "forgot", "change", "expired"]))
        ):
            requested_action = "RESET_PASSWORD"
        elif any(k in lower for k in ["unlock", "locked out", "locked account", "enable account", "unblock"]):
            requested_action = "UNLOCK_ACCOUNT"

        # Handle confirmation context first
        if awaiting_confirm and not is_correction:
            if lower in {"yes", "y", "yeah", "yep", "confirm", "sure", "please do", "go ahead", "ok", "okay", "proceed"} or lower.startswith("yes"):
                return ExtractedEntities(intent=Intent.CONFIRM_YES, raw_text=cleaned)
            if lower in {"no", "n", "nope", "cancel", "stop", "don't", "do not"} or lower.startswith("no"):
                return ExtractedEntities(intent=Intent.CONFIRM_NO, raw_text=cleaned)

        # Cancel check
        if lower in {"cancel", "exit", "quit", "abort", "nevermind", "never mind"}:
            return ExtractedEntities(intent=Intent.CANCEL, raw_text=cleaned)

        # Help check
        if lower in {"help", "what can you do", "commands", "?"}:
            return ExtractedEntities(intent=Intent.HELP, raw_text=cleaned)

        # Out-of-scope check (only if not answering a security question)
        if not in_verification and any(kw in lower for kw in self.OUT_OF_SCOPE_KEYWORDS):
            if not requested_action and not employee_id and not email:
                return ExtractedEntities(intent=Intent.OUT_OF_SCOPE, raw_text=cleaned)

        # Correction intent
        if is_correction and (requested_action or employee_id or email or full_name):
            return ExtractedEntities(
                intent=Intent.CORRECT_INFO,
                employee_id=employee_id,
                email=email,
                full_name=full_name,
                requested_action=requested_action,
                is_correction=True,
                raw_text=cleaned,
            )

        # Primary task intents
        if requested_action == "RESET_PASSWORD":
            return ExtractedEntities(
                intent=Intent.RESET_PASSWORD,
                employee_id=employee_id,
                email=email,
                full_name=full_name,
                requested_action="RESET_PASSWORD",
                is_correction=is_correction,
                raw_text=cleaned,
            )

        if requested_action == "UNLOCK_ACCOUNT":
            return ExtractedEntities(
                intent=Intent.UNLOCK_ACCOUNT,
                employee_id=employee_id,
                email=email,
                full_name=full_name,
                requested_action="UNLOCK_ACCOUNT",
                is_correction=is_correction,
                raw_text=cleaned,
            )

        if any(k in lower for k in ["status", "check my account", "is my account locked"]):
            return ExtractedEntities(
                intent=Intent.CHECK_STATUS,
                employee_id=employee_id,
                email=email,
                full_name=full_name,
                raw_text=cleaned,
            )

        # Default: providing information (ID, email, name, or security question answer)
        return ExtractedEntities(
            intent=Intent.PROVIDE_INFO,
            employee_id=employee_id,
            email=email,
            full_name=full_name,
            requested_action=requested_action,
            is_correction=is_correction,
            raw_text=cleaned,
        )
