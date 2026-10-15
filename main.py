import argparse
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from constants import system_prompt
from functions.move_tcp import move_tcp, schema_move_tcp
from functions.move_to_point import move_to_point, schema_move_to_point
from functions.robot import disconnect

MODEL = "gemini-2.5-flash"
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


def run_function(fc):
    func = FUNCTIONS.get(fc.name)
    if func is None:
        return {"status": "error", "message": f"unknown function {fc.name}"}
    try:
        result = func(**fc.args)
    except Exception as e:
        return {"status": "error", "message": str(e)}
    return result if isinstance(result, dict) else {"result": result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt", nargs="?", help="polecenie dla robota")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--reset", action="store_true", help="wyczyść historię rozmowy")
    args = parser.parse_args()

    if args.reset:
        clear_history()
        print("Historia rozmowy wyczyszczona.")
        if not args.prompt:
            return
    elif not args.prompt:
        parser.error("podaj polecenie albo użyj --reset")

    load_dotenv()
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

    config = types.GenerateContentConfig(
        tools=[types.Tool(function_declarations=[schema_move_tcp, schema_move_to_point])],
        system_instruction=system_prompt,
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    )

    messages = [] if args.reset else load_history()
    if messages:
        print(f"(wczytano historię: {len(messages)} wiadomości)")
    messages.append(types.Content(role="user", parts=[types.Part(text=args.prompt)]))

    safe_len = len(messages) - 1  # historia bez bieżącego polecenia
    prompt_tokens = 0
    response_tokens = 0

    try:
        for step in range(MAX_STEPS):
            t = time.time()
            response = call_model(client, messages, config)
            print(f"API call: {time.time() - t:.2f}s")

            if response is None:
                print("Model nie zwrócił odpowiedzi, kończę.")
                break

            usage = response.usage_metadata
            prompt_tokens += usage.prompt_token_count or 0
            response_tokens += usage.candidates_token_count or 0

            content = response.candidates[0].content
            messages.append(content)

            function_responses = []
            failed = False
            for part in content.parts:
                if part.thought and part.text:
                    print("THOUGHT:", part.text)
                elif part.function_call:
                    fc = part.function_call
                    print("CALL:", fc.name, dict(fc.args))
                    if failed:
                        result = {"status": "error",
                                  "message": "skipped: an earlier call failed"}
                    else:
                        t = time.time()
                        result = run_function(fc)
                        print(f"{fc.name}: {time.time() - t:.2f}s")
                        failed = result.get("status") == "error"
                    print("RESULT:", result)
                    function_responses.append(
                        types.Part.from_function_response(name=fc.name, response=result)
                    )
                elif part.text:
                    print("ANSWER:", part.text)

            if not function_responses:
                safe_len = len(messages)  # kompletna tura, można zapisać
                break

            messages.append(types.Content(role="user", parts=function_responses))
            safe_len = len(messages)      # wywołanie + wyniki są w parze
        else:
            print(f"Przekroczono limit {MAX_STEPS} kroków.")
    finally:
        # zapisujemy tylko spójną część historii (bez wiszącego function_call)
        try:
            save_history(messages[:safe_len])
        finally:
            disconnect()

    if args.verbose:
        print("User prompt:", args.prompt)
        print(f"Prompt tokens: {prompt_tokens}")
        print(f"Response tokens: {response_tokens}")


if __name__ == "__main__":
    main()
