import json
from pathlib import Path
from typing import Protocol
from functions.move_tcp import move_tcp
from functions.move_to_point import move_to_point
from functions.robot import get_actual_tcp_pose
from functions.move_base import move_base
from functions.move_joints import move_joints
from functions.level_tool import level_tool

FUNCTIONS = {
    "move_tcp": move_tcp,
    "move_to_point": move_to_point,
    "move_base": move_base,
    "move_joints": move_joints,
    "level_tool": level_tool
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



    def call(self, name, args):
        result = super().call(name, args)
        if isinstance(result, dict) and result.get("status") == "error":
            return result
        self.steps.append({
            "fn": name,
            "args": args,
            "tcp_after": get_actual_tcp_pose(),
        })
        return result


    def save(self):
        self.path.write_text(
            json.dumps({"steps": self.steps}, ensure_ascii=False, indent=2)
        )
