from pathlib import Path

import questionary

import main as agent
from executor import LiveExecutor, RecordingExecutor

PROGRAMS_DIR = Path(__file__).parent / "programs"
PROGRAMS_DIR.mkdir(exist_ok=True)

def list_programs():
    return sorted(p.name for p in PROGRAMS_DIR.glob("*.json"))


def chat_session(executor, fresh=False):
    client, config = agent.build_client()
    marks = []
    if fresh:
        agent.clear_history()
    messages = agent.load_history()

    recording = isinstance(executor, RecordingExecutor)
    print("Komendy: /exit" + ("  /undo  /show" if recording else ""))
    if recording:
        executor.save()
    pending_note=""
    try:
        while True:
            text = questionary.text("Polecenie:").ask()
            if text is None or text.strip() in ("/exit", "/q"):
                break
            text = text.strip()
            if not text:
                continue
            if recording and text == "/undo":
                if not executor.steps:
                    print("Nic do cofnięcia.")
                    continue
                s = executor.steps.pop()
                executor.save()
                print(f"Usunięto krok: {s['fn']} {s['args']} (robot się nie cofnął)")
                pending_note += (
                    f"[Uwaga: użytkownik usunął z programu krok {s['fn']} {s['args']}. "
                    f"Robot fizycznie został tam, gdzie go ten krok zostawił.] "
                )
                continue
            if recording and text == "/show":
                for i, s in enumerate(executor.steps, 1):
                    print(f"{i}. {s['fn']} {s['args']}")
                continue
            prompt = pending_note + text
            pending_note = ""
            messages = agent.run_prompt(client, config, executor, messages, prompt)
            if recording:
                executor.save()
    finally:
            if recording:
                executor.save()

def replay(path):
    import json
    steps = json.loads(path.read_text())["steps"]

    # 1. tylko podgląd, bez ruchu
    for i, s in enumerate(steps, 1):
        print(f"{i}. {s['fn']} {s['args']}")

    if not questionary.confirm("Robot ruszy. Uruchomić program?", default=False).ask():
        return

    # 2. wykonanie
    executor = LiveExecutor()
    for i, s in enumerate(steps, 1):
        print(f"[{i}/{len(steps)}] {s['fn']}")
        result = executor.call(s["fn"], s["args"])
        if isinstance(result, dict) and result.get("status") == "error":
            print("Błąd, przerywam program:", result)
            break


def pick_program(message):
    names = list_programs()
    if not names:
        print("Brak zapisanych programów.")
        return None
    name = questionary.select(message, choices=names).ask()
    return PROGRAMS_DIR / name if name else None


def menu():
    while True:
        choice = questionary.select("Tryb pracy", choices=[
            "Teleoperacja (bez zapisu)",
            "Nagraj nowy program",
            "Dopisz do programu",
            "Odtwórz program",
            "Wyczyść historię rozmowy",
            "Wyjście",
        ]).ask()

        if choice is None or choice == "Wyjście":
            return
        elif choice.startswith("Teleoperacja"):
            chat_session(LiveExecutor())
        elif choice == "Nagraj nowy program":
            name = questionary.text("Nazwa programu:").ask()
            if name:
                path = PROGRAMS_DIR / f"{name.removesuffix('.json')}.json"
                chat_session(RecordingExecutor(path, new=True), fresh=True)
        elif choice == "Dopisz do programu":
            path = pick_program("Który program?")
            if path:
                chat_session(RecordingExecutor(path))
        elif choice == "Odtwórz program":
            path = pick_program("Który program?")
            if path:
                replay(path)
        elif choice == "Wyczyść historię rozmowy":
            agent.clear_history()
            print("Historia wyczyszczona.")


if __name__ == "__main__":
    menu()
