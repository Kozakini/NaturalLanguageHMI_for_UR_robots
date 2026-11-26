import argparse
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from executor import LiveExecutor, RecordingExecutor, FUNCTIONS
from constants import system_prompt
from functions.move_tcp import move_tcp, schema_move_tcp
from functions.move_to_point import  move_to_point, schema_move_to_point
from functions.robot import disconnect

MODEL = "gemini-3.8-flash"
MAX_STEPS = 10
MAX_MESSAGES = 40  # limit długości zapisanej historii
HISTORY_FILE = Path(__file__).parent / ".history.json"

FUNCTIONS = {
    "move_tcp": move_tcp,
    "move_to_point": move_to_point,
}


# ---------- historia rozmowy ----------

def load_history():
    if not HISTORY_FILE.exists():
        return []
    try:
        raw = json.loads(HISTORY_FILE.read_text())
        return [types.Content.model_validate_json(json.dumps(item)) for item in raw]
    except Exception as e:
        print(f"Nie udało się wczytać historii ({e}), zaczynam od zera.")
        return []


def trim_history(messages):
    """Przycina od początku, ale zawsze zaczyna od tekstowej wiadomości użytkownika,
    żeby nie rozdzielić function_call od function_response."""
    if len(messages) <= MAX_MESSAGES:
        return messages
    for i in range(len(messages) - MAX_MESSAGES, len(messages)):
        m = messages[i]
        if m.role == "user" and any(p.text for p in (m.parts or [])):
            return messages[i:]
    return messages


def save_history(messages):
    messages = trim_history(messages)
    data = [json.loads(m.model_dump_json(exclude_none=True)) for m in messages]
    HISTORY_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1))


def clear_history():
    HISTORY_FILE.unlink(missing_ok=True)


# ---------- model i funkcje ----------

def call_model(client, messages, config, retries=3):
    for attempt in range(retries):
        try:
            response = client.models.generate_content(
                model=MODEL, contents=messages, config=config
            )
        except Exception as e:
            if "503" in str(e) and attempt < retries - 1:
                print("Serwer przeciążony, retry za 3s...")
                time.sleep(3)
                continue
            raise

        cand = response.candidates[0] if response.candidates else None
        if cand and cand.content and cand.content.parts:
            return response

        print(f"Pusta odpowiedź (próba {attempt + 1}/{retries})")
        print("finish_reason:", cand.finish_reason if cand else None)
    return None


def run_function(executor, fc):
    if fc.name not in FUNCTIONS:
        return {"status": "error", "message": f"unknown function {fc.name}"}
    try:
        result = executor.call(fc.name, dict(fc.args or {}))
    except Exception as e:
        return {"status": "error", "message": str(e)}
    return result if isinstance(result, dict) else {"result": result}

def build_client():
    load_dotenv()
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=[schema_move_tcp, schema_move_to_point])],
        system_instruction=system_prompt,
        thinking_config=types.ThinkingConfig(thinking_level="low"),
    )
    return client, config

def run_prompt(client, config, executor, messages, prompt):
    messages.append(types.Content(role="user", parts=[types.Part(text=prompt)]))
    for p in content.parts:
        if p.function_call:
            print("signature:", bool(p.thought_signature))
    safe_len = len(messages) - 1

    try:
        for step in range(MAX_STEPS):
            ...  # Twoja dotychczasowa pętla bez zmian
        else:
            print(f"Przekroczono limit {MAX_STEPS} kroków.")
    finally:
        messages = messages[:safe_len]   # odrzuca niespójny ogon
        save_history(messages)

    return messages

def run_prompt(client, config, executor, messages, prompt):
    messages.append(types.Content(role="user", parts=[types.Part(text=prompt)]))

    try:
        for step in range(MAX_STEPS):
            t = time.time()
            response = call_model(client, messages, config)
            print(f"API call: {time.time() - t:.2f}s")

            if response is None:
                print("Model nie zwrócił odpowiedzi, kończę.")
                break

            content = response.candidates[0].content
            messages.append(content)

            for i, p in enumerate(content.parts):         # 3. dopiero teraz diagnostyka
                if p.function_call:
                    print(i, p.function_call.name, "sig:", bool(p.thought_signature))

            function_responses = []
            failed = False
            for part in content.parts:
                if part.thought and part.text:
                    print("THOUGHT:", part.text)
                elif part.function_call:
                    fc = part.function_call
                    print("CALL:", fc.name, dict(fc.args or {}))
                    if failed:
                        result = {"status": "error",
                                  "message": "skipped: an earlier call failed"}
                    else:
                        t = time.time()
                        result = run_function(executor, fc)
                        print(f"{fc.name}: {time.time() - t:.2f}s")
                        failed = result.get("status") == "error"
                    print("RESULT:", result)
                    function_responses.append(
                        types.Part.from_function_response(name=fc.name, response=result)
                    )
                elif part.text:
                    print("ANSWER:", part.text)

            if not function_responses:
                safe_len = len(messages)
                break

            messages.append(types.Content(role="user", parts=function_responses))
            safe_len = len(messages)
        else:
            print(f"Przekroczono limit {MAX_STEPS} kroków.")
    finally:
        del messages[safe_len:]      # odcina niespójny ogon, także u wywołującego
        save_history(messages)

    return messages

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt", nargs="?", help="polecenie dla robota")
    parser.add_argument("--reset", action="store_true", help="wyczyść historię rozmowy")
    parser.add_argument("--record", metavar="PLIK", help="zapisuj sekwencję do pliku JSON")
    parser.add_argument("--new", action="store_true", help="z --record: zacznij program od zera")
    parser.add_argument("--run", metavar="PLIK", help="odtwórz zapisany program (bez LLM)")
    args = parser.parse_args()

    if args.reset:
        clear_history()
        print("Historia rozmowy wyczyszczona.")

    if args.run:
        steps = json.loads(Path(args.run).read_text())["steps"]
        executor = LiveExecutor()
        try:
            for i, s in enumerate(steps, 1):
                print(f"[{i}/{len(steps)}] {s['fn']} {s['args']}")
                executor.call(s["fn"], s["args"])
        finally:
            disconnect()
        return

    if not args.prompt:
        if not args.reset:
            parser.error("podaj polecenie, --run albo --reset")
        return

    client, config = build_client()
    executor = RecordingExecutor(args.record, new=args.new) if args.record else LiveExecutor()
    messages = load_history()
    try:
        run_prompt(client, config, executor, messages, args.prompt)
    finally:
        try:
            if isinstance(executor, RecordingExecutor):
                executor.save()
        finally:
            disconnect()


if __name__ == "__main__":
    try:
        menu()
    finally:
        agent.disconnect()
