import pytest
from src.mock_iam_service import MockIAMService
from src.nlu_engine import NLUEngine
from src.dialogue_manager import DialogueManager
from src.models import ConversationStage


@pytest.fixture
def assistant():
    iam = MockIAMService(data_path="data/synthetic_users.json", audit_path="data/audit_log.json")
    iam.reload()
    nlu = NLUEngine()
    dm = DialogueManager(iam_service=iam, nlu_engine=nlu)
    return dm, iam


def test_uc1_single_shot_unlock_happy_path(assistant):
    """UC-01: Multi-slot initial utterance -> 2 security questions -> confirmation -> unlock."""
    dm, iam = assistant
    sid = "test-uc1"

    r1 = dm.handle_turn(sid, "Hi, I need to unlock my account EMP1001")
    assert "city where you were born" in r1

    r2 = dm.handle_turn(sid, "Jaipur")
    assert "first pet" in r2

    r3 = dm.handle_turn(sid, "Bruno")
    assert "Confirmation Required" in r3

    r4 = dm.handle_turn(sid, "yes")
    assert "Account Unlocked Successfully" in r4
    assert "IAM-" in r4
    assert iam.lookup_by_id("EMP1001")["account_status"] == "ACTIVE"


def test_uc2_multi_turn_password_reset_by_email(assistant):
    """UC-02: Step-by-step slot filling using email + password reset."""
    dm, iam = assistant
    sid = "test-uc2"

    r1 = dm.handle_turn(sid, "I forgot my password and need a reset")
    assert "Employee ID" in r1

    r2 = dm.handle_turn(sid, "rohan.verma@acme-corp.example")
    assert "childhood book" in r2

    r3 = dm.handle_turn(sid, "Malgudi Days")
    assert "first car" in r3

    r4 = dm.handle_turn(sid, "Alto")
    assert "Confirmation Required" in r4

    r5 = dm.handle_turn(sid, "yes")
    assert "Password Reset Completed" in r5
    assert "PWD-" in r5
    assert "Temporary Password" in r5


def test_uc3_mid_conversation_correction(assistant):
    """UC-03: User starts with account unlock, then corrects mid-flow to password reset."""
    dm, _ = assistant
    sid = "test-uc3"

    dm.handle_turn(sid, "Unlock account EMP1003")
    r2 = dm.handle_turn(sid, "Actually, make it a password reset instead")
    assert "Updated" in r2
    assert "Reset Password" in r2
    assert dm.get_or_create_session(sid).requested_action == "RESET_PASSWORD"


def test_uc4_ambiguous_name_resolution(assistant):
    """UC-04: User provides 'Rohan' matching two records -> disambiguation -> proceeds."""
    dm, _ = assistant
    sid = "test-uc4"

    r1 = dm.handle_turn(sid, "Unlock account for Rohan")
    assert "EMP1003" in r1 and "EMP1004" in r1

    r2 = dm.handle_turn(sid, "EMP1004")
    assert "first job" in r2


def test_uc5_business_rule_active_account_unlock_rejected(assistant):
    """UC-05: User asks to unlock EMP1002 whose account is already ACTIVE."""
    dm, _ = assistant
    sid = "test-uc5"

    r1 = dm.handle_turn(sid, "Please unlock EMP1002")
    assert "already **ACTIVE**" in r1
    assert "reset your password" in r1


def test_uc6_negative_repeated_verification_lockout(assistant):
    """UC-06 (Negative): 3 wrong security answers lock the account and block further attempts."""
    dm, iam = assistant
    sid = "test-uc6"

    dm.handle_turn(sid, "Unlock EMP1001")
    r_fail1 = dm.handle_turn(sid, "Mumbai")
    assert "2 attempt(s)" in r_fail1

    r_fail2 = dm.handle_turn(sid, "Delhi")
    assert "1 attempt(s)" in r_fail2

    r_fail3 = dm.handle_turn(sid, "Chennai")
    assert "Security Lockout Triggered" in r_fail3
    assert dm.get_or_create_session(sid).stage == ConversationStage.LOCKED_OUT
    assert iam.lookup_by_id("EMP1001")["security_locked"] is True


def test_uc7_negative_unknown_id_and_out_of_scope(assistant):
    """UC-07 (Negative/Edge): Non-existent Employee ID and out-of-scope IT request."""
    dm, _ = assistant
    sid = "test-uc7"

    r_oos = dm.handle_turn(sid, "Can you install Zoom on my laptop?")
    assert "only assist with **corporate account unlocks" in r_oos

    r_bad_id = dm.handle_turn(sid, "Unlock EMP9999")
    assert "No employee record found" in r_bad_id


def test_uc8_edge_iam_service_outage_and_confirmation_decline(assistant):
    """UC-08 (Edge): User declines confirmation ('no') + simulated IAM backend 503 outage."""
    dm, iam = assistant
    sid = "test-uc8"

    dm.handle_turn(sid, "Unlock EMP1001")
    dm.handle_turn(sid, "Jaipur")
    dm.handle_turn(sid, "Bruno")
    r_decline = dm.handle_turn(sid, "no")
    assert "no changes were made" in r_decline

    iam.simulate_outage = True
    r_outage = dm.handle_turn(sid, "Unlock EMP1001")
    assert "HTTP 503" in r_outage
