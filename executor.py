import json
from pathlib import Path
from typing import Protocol
from functions.move_tcp import move_tcp
from functions.move_to_point import move_to_point
from functions.robot import get_actual_tcp_pose
FUNCTIONS = {
    "move_tcp": move_tcp,
    "move_to_point": move_to_point,
}
# executor.py
#
class Executor(Protocol):
    def call(self, name: str, args: dict) -> dict: ...

class LiveExecutor:
    """Teleoperacja: wykonuje od razu na robocie."""
    def call(self, name, args):
        return FUNCTIONS[name](**args)

class RecordingExecutor(LiveExecutor):
    def __init__(self, path, new=False):
        self.path = Path(path)
        self.steps = []
        if self.path.exists() and not new:
            self.steps = json.loads(self.path.read_text())["steps"]
        self.group = max((s.get("group", 0) for s in self.steps), default=0)
        self.prompt = ""

    def new_group(self, prompt):
        self.group += 1
        self.prompt = prompt

    def call(self, name, args):
        result = super().call(name, args)
        if isinstance(result, dict) and result.get("status") == "error":
            return result          # nieudany ruch nie trafia do programu
        self.steps.append({
            "group": self.group,
            "prompt": self.prompt,
            "fn": name,
            "args": args,
            "tcp_after": get_actual_tcp_pose(),
        })
        return result

    def undo_last_group(self):
        if not self.steps:
            return []
        g = self.steps[-1].get("group")
        if g is None:                      # stare kroki bez grupy
            return [self.steps.pop()]
        removed = []
        while self.steps and self.steps[-1].get("group") == g:
            removed.append(self.steps.pop())
        return removed[::-1]


    def save(self):
        self.path.write_text(
            json.dumps({"steps": self.steps}, ensure_ascii=False, indent=2)
        )
