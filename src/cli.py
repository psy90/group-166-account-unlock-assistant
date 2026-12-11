import uuid
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from src.mock_iam_service import MockIAMService
from src.nlu_engine import NLUEngine
from src.dialogue_manager import DialogueManager


def main():
    console = Console()
    iam = MockIAMService()
    nlu = NLUEngine()
    dm = DialogueManager(iam_service=iam, nlu_engine=nlu)
    session_id = f"cli-{uuid.uuid4().hex[:6]}"

    console.print(
        Panel.fit(
            "[bold cyan]Enterprise IT Account Unlock & Password Reset Assistant[/bold cyan]\n"
            "[dim]Group 166 | Conversational AI Phase I | Type 'exit' to quit or 'reset' for a new session[/dim]",
            border_style="cyan",
        )
    )
    console.print(
        Markdown(
            "Hello! I can help you **unlock a locked account**, **reset your password**, or **check your account status**. "
            "Please share your **Employee ID** (e.g., `EMP1001`) or corporate email to begin."
        )
    )

    while True:
        try:
            user_input = console.input("\n[bold green]You > [/bold green]").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[yellow]Session ended.[/yellow]")
            break

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            console.print("[yellow]Goodbye![/yellow]")
            break
        if user_input.lower() == "reset":
            session_id = f"cli-{uuid.uuid4().hex[:6]}"
            iam.reload()
            console.print("[cyan]--- New conversation session started & mock DB reset ---[/cyan]")
            continue

        reply = dm.handle_turn(session_id, user_input)
        state = dm.get_or_create_session(session_id)
        console.print(f"[dim][State: {state.stage.value} | ID: {state.employee_id} | Action: {state.requested_action}][/dim]")
        console.print(Markdown(reply))


if __name__ == "__main__":
    main()
