import json
import uuid
import secrets
import string
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional


class IAMServiceError(Exception):
    """Raised when the mock IAM backend encounters a simulated service error."""
    pass


class MockIAMService:
    """
    Mock Identity & Access Management (IAM) Backend Service.
    Provides lookup operations, security-question verification, lockout enforcement,
    and state-mutating write operations (unlock account, reset password) with audit logging.
    """

    def __init__(self, data_path: str = "data/synthetic_users.json", audit_path: str = "data/audit_log.json"):
        self.data_path = Path(data_path)
        self.audit_path = Path(audit_path)
        self._users: Dict[str, Dict[str, Any]] = self._load_users()
        self.simulate_outage: bool = False

    def _load_users(self) -> Dict[str, Dict[str, Any]]:
        if not self.data_path.exists():
            raise FileNotFoundError(f"Synthetic dataset missing at {self.data_path}")
        with open(self.data_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def reload(self) -> None:
        self._users = self._load_users()

    def _check_health(self) -> None:
        if self.simulate_outage:
            raise IAMServiceError("IAM Directory Service temporarily unreachable (HTTP 503).")

    def lookup_by_id(self, employee_id: str) -> Optional[Dict[str, Any]]:
        self._check_health()
        return self._users.get(employee_id.upper())

    def lookup_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        self._check_health()
        target = email.lower().strip()
        for user in self._users.values():
            if user["email"].lower() == target:
                return user
        return None

    def search_by_name(self, name: str) -> List[Dict[str, Any]]:
        self._check_health()
        query = name.lower().strip()
        return [
            user for user in self._users.values()
            if query in user["full_name"].lower()
        ]

    def verify_security_answer(self, employee_id: str, question_index: int, answer: str) -> bool:
        self._check_health()
        user = self._users.get(employee_id.upper())
        if not user:
            return False
        questions = user.get("security_questions", [])
        if question_index >= len(questions):
            return False
        expected = questions[question_index]["answer"].strip().lower()
        provided = answer.strip().lower()
        return expected == provided

    def record_failed_verification(self, employee_id: str, max_attempts: int = 3) -> Dict[str, Any]:
        self._check_health()
        user = self._users[employee_id.upper()]
        user["failed_verification_attempts"] += 1
        if user["failed_verification_attempts"] >= max_attempts:
            user["account_status"] = "LOCKED"
            user["security_locked"] = True
            user["lock_reason"] = "Security lockout due to repeated identity verification failures"
            self._append_audit(
                employee_id=employee_id,
                action="SECURITY_LOCKOUT",
                details="Exceeded maximum security question attempts (3/3). Escalated to IT Security."
            )
        return {
            "failed_attempts": user["failed_verification_attempts"],
            "security_locked": user["security_locked"],
        }

    def unlock_account(self, employee_id: str) -> Dict[str, Any]:
        self._check_health()
        user = self._users[employee_id.upper()]
        if user.get("security_locked"):
            raise PermissionError("Account is under a Security Lockout and requires Tier-2 IT Security intervention.")

        previous_status = user["account_status"]
        user["account_status"] = "ACTIVE"
        user["lock_reason"] = None
        user["failed_verification_attempts"] = 0

        ticket_id = f"IAM-{uuid.uuid4().hex[:6].upper()}"
        self._append_audit(
            employee_id=employee_id,
            action="UNLOCK_ACCOUNT",
            details=f"Ticket {ticket_id}: Account status changed from {previous_status} to ACTIVE."
        )
        return {
            "ticket_id": ticket_id,
            "employee_id": user["employee_id"],
            "full_name": user["full_name"],
            "previous_status": previous_status,
            "new_status": "ACTIVE",
        }

    def reset_password(self, employee_id: str) -> Dict[str, Any]:
        self._check_health()
        user = self._users[employee_id.upper()]
        if user.get("security_locked"):
            raise PermissionError("Account is under a Security Lockout and cannot be reset via self-service.")

        alphabet = string.ascii_letters + string.digits + "!@#$%"
        temp_password = "".join(secrets.choice(alphabet) for _ in range(12))

        user["account_status"] = "ACTIVE"
        user["lock_reason"] = None
        user["failed_verification_attempts"] = 0

        ticket_id = f"PWD-{uuid.uuid4().hex[:6].upper()}"
        self._append_audit(
            employee_id=employee_id,
            action="RESET_PASSWORD",
            details=f"Ticket {ticket_id}: Temporary password issued and account set to ACTIVE."
        )
        return {
            "ticket_id": ticket_id,
            "employee_id": user["employee_id"],
            "full_name": user["full_name"],
            "temp_password": temp_password,
            "new_status": "ACTIVE",
        }

    def _append_audit(self, employee_id: str, action: str, details: str) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "employee_id": employee_id,
            "action": action,
            "details": details,
        }
        try:
            if self.audit_path.exists():
                with open(self.audit_path, "r", encoding="utf-8") as f:
                    logs = json.load(f)
            else:
                logs = []
            logs.append(entry)
            with open(self.audit_path, "w", encoding="utf-8") as f:
                json.dump(logs, f, indent=2)
        except Exception:
            pass
