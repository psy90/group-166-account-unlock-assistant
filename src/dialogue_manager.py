from typing import Dict
from src.models import DialogueState, ConversationStage, Intent
from src.nlu_engine import NLUEngine
from src.mock_iam_service import MockIAMService, IAMServiceError


class DialogueManager:
    """
    Task-Oriented Dialogue Manager for the Enterprise Account Unlock Assistant.
    Manages multi-turn slot filling, identity verification, mid-dialogue corrections,
    pre-action confirmation, error recovery, and structured summary generation.
    """

    def __init__(self, iam_service: MockIAMService, nlu_engine: NLUEngine):
        self.iam = iam_service
        self.nlu = nlu_engine
        self.sessions: Dict[str, DialogueState] = {}

    def get_or_create_session(self, session_id: str) -> DialogueState:
        if session_id not in self.sessions:
            self.sessions[session_id] = DialogueState(session_id=session_id)
        return self.sessions[session_id]

    def reset_session(self, session_id: str) -> DialogueState:
        self.sessions[session_id] = DialogueState(session_id=session_id)
        return self.sessions[session_id]

    def handle_turn(self, session_id: str, user_message: str) -> str:
        state = self.get_or_create_session(session_id)
        state.turn_count += 1
        state.history.append({"role": "user", "text": user_message})

        in_verification = state.stage == ConversationStage.VERIFY_IDENTITY
        awaiting_confirm = state.stage == ConversationStage.AWAIT_CONFIRMATION

        parsed = self.nlu.parse(
            user_message,
            in_verification=in_verification,
            awaiting_confirm=awaiting_confirm,
        )

        try:
            response = self._route_turn(state, parsed)
        except IAMServiceError as exc:
            response = (
                f"⚠️ **System Notice:** {exc} Your progress has been saved. "
                "Please reply **retry** in a moment or contact the IT Service Desk at ext. 4357."
            )

        state.history.append({"role": "assistant", "text": response})
        return response

    def _route_turn(self, state: DialogueState, parsed) -> str:
        # 1. Global Cancel
        if parsed.intent == Intent.CANCEL:
            self.reset_session(state.session_id)
            return "Request cancelled and session cleared. Let me know if you need help unlocking an account or resetting a password."

        # 2. Global Help
        if parsed.intent == Intent.HELP:
            return (
                "I am the **Enterprise IT Account Assistant**. I can help you:\n"
                "1. **Unlock a locked corporate account**\n"
                "2. **Reset a forgotten or expired password**\n"
                "3. **Check your current account status**\n\n"
                "To get started, please share your **Employee ID** (e.g., `EMP1001`) or corporate email."
            )

        # 3. Out-of-Scope Handling
        if parsed.intent == Intent.OUT_OF_SCOPE:
            return (
                "I can only assist with **corporate account unlocks, password resets, and account status checks**. "
                "For hardware, Wi-Fi, software installations, or HR queries, please raise a ticket on the IT Service Portal."
            )

        # 4. Locked-out terminal guard
        if state.stage == ConversationStage.LOCKED_OUT:
            return (
                f"🔒 Account **{state.employee_id}** is currently locked due to repeated failed verification attempts. "
                "Self-service is disabled. Please contact **IT Security (ext. 9911)** with your employee badge."
            )

        # 5. Handle Mid-Conversation Corrections (Action or Identity)
        if parsed.is_correction or (
            parsed.requested_action
            and state.requested_action
            and parsed.requested_action != state.requested_action
            and state.stage not in {ConversationStage.INIT, ConversationStage.LOCKED_OUT}
        ):
            return self._handle_correction(state, parsed)

        # 6. Capture any newly provided action or identifiers across turns
        if parsed.requested_action and not state.requested_action:
            state.requested_action = parsed.requested_action

        # 7. Stage-specific execution
        if state.stage == ConversationStage.RESOLVE_AMBIGUITY:
            return self._resolve_ambiguity(state, parsed)

        if state.stage in {ConversationStage.INIT, ConversationStage.COLLECT_IDENTIFIER}:
            return self._handle_identification(state, parsed)

        if state.stage == ConversationStage.COLLECT_ACTION:
            if not state.requested_action:
                return (
                    f"Thanks, **{state.user_full_name}** (`{state.employee_id}`). "
                    "Would you like me to **unlock your account** or **reset your password**?"
                )
            return self._transition_to_verification(state)

        if state.stage == ConversationStage.VERIFY_IDENTITY:
            return self._handle_verification(state, parsed.raw_text)

        if state.stage == ConversationStage.AWAIT_CONFIRMATION:
            return self._handle_confirmation(state, parsed)

        if state.stage == ConversationStage.COMPLETED:
            if parsed.requested_action or parsed.employee_id or parsed.email:
                new_state = self.reset_session(state.session_id)
                return self._route_turn(new_state, parsed)
            return (
                "Your previous request is complete. Would you like to perform another action "
                "(e.g., reset password or check another account)?"
            )

        return "Please provide your Employee ID (e.g., `EMP1001`) and let me know if you need an account unlock or password reset."

    def _handle_identification(self, state: DialogueState, parsed) -> str:
        user = None

        if parsed.employee_id:
            user = self.iam.lookup_by_id(parsed.employee_id)
            if not user:
                state.stage = ConversationStage.COLLECT_IDENTIFIER
                return f"❌ No employee record found for ID **{parsed.employee_id}**. Please check the ID (format: `EMP1001`) and try again."

        elif parsed.email:
            user = self.iam.lookup_by_email(parsed.email)
            if not user:
                state.stage = ConversationStage.COLLECT_IDENTIFIER
                return f"❌ No employee record found for email **{parsed.email}**. Please verify your corporate email or provide your Employee ID."

        elif parsed.full_name:
            matches = self.iam.search_by_name(parsed.full_name)
            if len(matches) == 0:
                state.stage = ConversationStage.COLLECT_IDENTIFIER
                return f"❌ I couldn't find an employee named **{parsed.full_name}**. Please provide your Employee ID (e.g., `EMP1001`)."
            elif len(matches) > 1:
                state.stage = ConversationStage.RESOLVE_AMBIGUITY
                state.ambiguous_candidates = [
                    {"employee_id": m["employee_id"], "full_name": m["full_name"], "department": m["department"]}
                    for m in matches
                ]
                options = "\n".join(
                    f"- **{m['employee_id']}** — {m['full_name']} ({m['department']})"
                    for m in state.ambiguous_candidates
                )
                return (
                    f"I found multiple employees matching **{parsed.full_name}**:\n{options}\n\n"
                    "Please specify which **Employee ID** belongs to you."
                )
            else:
                user = matches[0]

        if not user:
            state.stage = ConversationStage.COLLECT_IDENTIFIER
            return "I can help with that. Please provide your **Employee ID** (e.g., `EMP1001`) or corporate email address."

        state.employee_id = user["employee_id"]
        state.email = user["email"]
        state.user_full_name = user["full_name"]
        state.failed_attempts = user.get("failed_verification_attempts", 0)

        if user.get("security_locked"):
            state.stage = ConversationStage.LOCKED_OUT
            return (
                f"🔒 Account **{state.employee_id}** ({state.user_full_name}) is currently under a **Security Lockout** "
                "due to previous failed verification attempts. Please contact **IT Security (ext. 9911)**."
            )

        if parsed.intent == Intent.CHECK_STATUS and not state.requested_action:
            status = user["account_status"]
            reason = f" ({user['lock_reason']})" if user.get("lock_reason") else ""
            state.stage = ConversationStage.COLLECT_ACTION
            return (
                f"Account **{state.employee_id}** ({state.user_full_name}) is currently **{status}**{reason}.\n"
                "Would you like to **unlock the account** or **reset the password**?"
            )

        if not state.requested_action:
            state.stage = ConversationStage.COLLECT_ACTION
            return (
                f"I located your account, **{state.user_full_name}** (`{state.employee_id}`, status: **{user['account_status']}**).\n"
                "Would you like me to **unlock your account** or **reset your password**?"
            )

        return self._transition_to_verification(state)

    def _resolve_ambiguity(self, state: DialogueState, parsed) -> str:
        chosen_id = parsed.employee_id
        if not chosen_id:
            raw_upper = parsed.raw_text.strip().upper()
            for c in state.ambiguous_candidates:
                if c["employee_id"] in raw_upper or c["department"].upper() in raw_upper:
                    chosen_id = c["employee_id"]
                    break

        if not chosen_id:
            ids = ", ".join(c["employee_id"] for c in state.ambiguous_candidates)
            return f"Please reply with the exact Employee ID from the list above ({ids})."

        user = self.iam.lookup_by_id(chosen_id)
        if not user:
            return f"Invalid selection `{chosen_id}`. Please select one of the listed Employee IDs."

        state.employee_id = user["employee_id"]
        state.email = user["email"]
        state.user_full_name = user["full_name"]
        state.ambiguous_candidates = []

        if not state.requested_action:
            state.stage = ConversationStage.COLLECT_ACTION
            return (
                f"Got it — selected **{state.user_full_name}** (`{state.employee_id}`). "
                "Would you like to **unlock your account** or **reset your password**?"
            )

        return self._transition_to_verification(state)

    def _transition_to_verification(self, state: DialogueState) -> str:
        user = self.iam.lookup_by_id(state.employee_id)

        if state.requested_action == "UNLOCK_ACCOUNT" and user["account_status"] == "ACTIVE":
            state.stage = ConversationStage.COLLECT_ACTION
            state.requested_action = None
            return (
                f"ℹ️ Account **{state.employee_id}** ({state.user_full_name}) is already **ACTIVE** and not locked. "
                "Would you like to **reset your password** instead, or cancel?"
            )

        if state.is_verified:
            state.stage = ConversationStage.AWAIT_CONFIRMATION
            action_label = "unlock your account" if state.requested_action == "UNLOCK_ACCOUNT" else "reset your password"
            return (
                f"Your identity is already verified. Please confirm: do you want me to **{action_label}** "
                f"for **{state.user_full_name}** (`{state.employee_id}`)? (yes/no)"
            )

        state.stage = ConversationStage.VERIFY_IDENTITY
        questions = user["security_questions"]
        q = questions[state.current_question_index]
        return (
            f"Before I can proceed with **{state.requested_action.replace('_', ' ').title()}** for "
            f"**{state.user_full_name}** (`{state.employee_id}`), I need to verify your identity.\n"
            f"**Security Question {state.current_question_index + 1} of {len(questions)}:** {q['prompt']}"
        )

    def _handle_verification(self, state: DialogueState, answer_text: str) -> str:
        user = self.iam.lookup_by_id(state.employee_id)
        questions = user["security_questions"]
        q_idx = state.current_question_index

        is_correct = self.iam.verify_security_answer(state.employee_id, q_idx, answer_text)

        if is_correct:
            state.verified_questions.append(questions[q_idx]["question_id"])
            state.current_question_index += 1

            if state.current_question_index < len(questions):
                next_q = questions[state.current_question_index]
                return (
                    f"✅ Correct. **Security Question {state.current_question_index + 1} of {len(questions)}:** "
                    f"{next_q['prompt']}"
                )

            state.is_verified = True
            state.stage = ConversationStage.AWAIT_CONFIRMATION
            action_label = "UNLOCK ACCOUNT" if state.requested_action == "UNLOCK_ACCOUNT" else "RESET PASSWORD"
            return (
                f"✅ Identity verified for **{state.user_full_name}** (`{state.employee_id}`).\n\n"
                f"**Confirmation Required:** Shall I proceed to **{action_label}** now? (Reply **yes** or **no**)"
            )

        outcome = self.iam.record_failed_verification(state.employee_id, state.max_attempts)
        state.failed_attempts = outcome["failed_attempts"]
        remaining = state.max_attempts - state.failed_attempts

        if outcome["security_locked"] or remaining <= 0:
            state.stage = ConversationStage.LOCKED_OUT
            return (
                f"🚨 **Security Lockout Triggered:** Verification failed ({state.failed_attempts}/{state.max_attempts} attempts). "
                f"Account **{state.employee_id}** has been locked for security. Please contact **IT Security (ext. 9911)**."
            )

        current_q = questions[q_idx]
        return (
            f"❌ That answer does not match our records. You have **{remaining} attempt(s)** remaining before lockout.\n"
            f"Please try again — **{current_q['prompt']}**"
        )

    def _handle_correction(self, state: DialogueState, parsed) -> str:
        updates = []

        if parsed.employee_id and parsed.employee_id != state.employee_id:
            user = self.iam.lookup_by_id(parsed.employee_id)
            if not user:
                return f"❌ Updated ID **{parsed.employee_id}** was not found in our directory. Keeping previous ID `{state.employee_id}`."
            state.employee_id = user["employee_id"]
            state.email = user["email"]
            state.user_full_name = user["full_name"]
            state.is_verified = False
            state.current_question_index = 0
            state.verified_questions = []
            state.failed_attempts = user.get("failed_verification_attempts", 0)
            updates.append(f"switched account to **{state.user_full_name}** (`{state.employee_id}`)")

        if parsed.requested_action and parsed.requested_action != state.requested_action:
            state.requested_action = parsed.requested_action
            updates.append(f"updated action to **{state.requested_action.replace('_', ' ').title()}**")

        if not updates:
            return "What detail would you like to correct (your Employee ID or the requested action)?"

        summary_msg = f"🔄 Updated: {', '.join(updates)}."

        if not state.employee_id:
            state.stage = ConversationStage.COLLECT_IDENTIFIER
            return f"{summary_msg} Please provide your **Employee ID** to continue."

        if not state.requested_action:
            state.stage = ConversationStage.COLLECT_ACTION
            return f"{summary_msg} Would you like to **unlock your account** or **reset your password**?"

        next_step = self._transition_to_verification(state)
        return f"{summary_msg}\n\n{next_step}"

    def _handle_confirmation(self, state: DialogueState, parsed) -> str:
        if parsed.intent == Intent.CONFIRM_NO:
            state.stage = ConversationStage.COLLECT_ACTION
            state.requested_action = None
            return (
                "Understood — no changes were made to your account. "
                "Would you like to choose a different action (**unlock account** / **reset password**) or **cancel**?"
            )

        if parsed.intent != Intent.CONFIRM_YES:
            return "Please reply **yes** to confirm and execute the action, or **no** to cancel."

        try:
            if state.requested_action == "UNLOCK_ACCOUNT":
                result = self.iam.unlock_account(state.employee_id)
                state.stage = ConversationStage.COMPLETED
                state.last_ticket_id = result["ticket_id"]
                return (
                    f"🎉 **Account Unlocked Successfully**\n"
                    f"- **Ticket ID:** `{result['ticket_id']}`\n"
                    f"- **Employee:** {result['full_name']} (`{result['employee_id']}`)\n"
                    f"- **Account Status:** `{result['previous_status']}` → **`{result['new_status']}`**\n"
                    f"- **Next Step:** You may sign in immediately using your existing corporate password."
                )

            elif state.requested_action == "RESET_PASSWORD":
                result = self.iam.reset_password(state.employee_id)
                state.stage = ConversationStage.COMPLETED
                state.last_ticket_id = result["ticket_id"]
                return (
                    f"🎉 **Password Reset Completed**\n"
                    f"- **Ticket ID:** `{result['ticket_id']}`\n"
                    f"- **Employee:** {result['full_name']} (`{result['employee_id']}`)\n"
                    f"- **Account Status:** **`{result['new_status']}`**\n"
                    f"- **Temporary Password:** `{result['temp_password']}`\n"
                    f"- **Next Step:** Log in with this temporary password and set a permanent password on first sign-in."
                )
        except PermissionError as exc:
            state.stage = ConversationStage.LOCKED_OUT
            return f"🔒 **Action Blocked:** {exc}"

        return "Unable to execute action. Please start over."
