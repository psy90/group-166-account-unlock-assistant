# Group 166 — Enterprise IT Account Unlock & Password Reset Assistant (Phase I)

-  **Course:** Conversational AI (`S1-26_AIMLCZG521`)
- **Group Number:** 166
- **Project Topic:** Account Unlock Assistant (Enterprise IT & HR)
- **Release Tag:** `assignment-1`

## Overview
A task-oriented conversational assistant built in Python that verifies employee identity using multi-factor synthetic security questions, enforces lockout policies after repeated verification failures, supports mid-conversation user corrections, and performs confirmed account unlock or password reset actions against a mock IAM directory.

## Setup Instructions
```bash
git clone https://github.com/psy90/group-166-account-unlock-assistant.git
cd group-166-account-unlock-assistant
python3 -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
```

## Running the Application
- **Interactive CLI:** `python -m src.cli`
- **REST API Server:** `uvicorn src.api:app --reload` (Swagger UI at `http://127.0.0.1:8000/docs`)
- **Automated Tests:** `pytest -v`

## Team Ownership (Group 166)
| Member | Registration No. | Role & Owned Module | Primary Files |
| :--- | :--- | :--- | :--- |
| YENGANTIWAR PRASHANT SAINATH | `2025ab05178` | System Architecture, Dialogue Manager State Machine, NLU Engine, CLI/API Integration & End-to-End Testing | `src/dialogue_manager.py`, `src/nlu_engine.py`, `src/cli.py`, `src/api.py`, `tests/test_scenarios.py` |
| VITEKAR ATHARVA NILESH | `2024ad05340` | Data Schemas & State Models | `src/models.py` |
| VISHNU K | `2025aa05502` | Synthetic Dataset & Audit Log Schema | `data/synthetic_users.json`, `data/audit_log.json` |
| VRITI MALHOTRA | `2025ab05195` | Mock IAM Service Helpers & Documentation Formatting | `src/mock_iam_service.py`, `README.md` |