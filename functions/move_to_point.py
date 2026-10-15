import math
from rtde_control import RTDEControlInterface as RTDEControl
from rtde_receive import RTDEReceiveInterface as RTDEReceive
from google.genai import types
from functions.robot import get_control, get_receive
schema_move_to_point = types.FunctionDeclaration(
    name="move_to_point",
    description="Move the TCP of the robot to the given point in the robot base frame of reference. All distances are in centimeters.",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "x_cm": types.Schema(type=types.Type.NUMBER, description="x coordinate in robot base frame, in centimeters"),
            "y_cm": types.Schema(type=types.Type.NUMBER, description="y coordinate in robot base frame, in centimeters"),
            "z_cm": types.Schema(type=types.Type.NUMBER, description="z coordinate in robot base frame, in centimeters"),
            "speed_cm_s": types.Schema(type=types.Type.NUMBER, description="speed in cm/s (optional, default 10)"),
        },
        required=["x_cm", "y_cm", "z_cm"],
    ),
)
ROBOT_IP = "127.0.0.1"  # URSim
_rtde_c = None
_rtde_r = None
rtde_c, rtde_r = get_control(), get_receive()
# Limity przestrzeni roboczej [m] – dostosuj do swojego stanowiska
LIMITS = {"x": (-0.6, 0.6), "y": (-0.6, 0.6), "z": (0.05, 0.6)}
MAX_SPEED = 0.25   # m/s
MAX_ACC = 0.5      # m/s^2

def move_to_point(x_cm: float, y_cm: float, z_cm: float, speed_cm_s: float = 10) -> dict:
    x, y, z = x_cm / 100, y_cm / 100, z_cm / 100   # cm -> m
    speed = speed_cm_s / 100
    for axis, val in zip("xyz", (x, y, z)):
        lo, hi = LIMITS[axis]
        if not lo <= val <= hi:
            return {"status": "error",
                    "message": f"{axis}={val} poza zakresem [{lo}, {hi}]"}

    speed = min(max(speed, 0.01), MAX_SPEED)

    # zachowaj aktualną orientację narzędzia
    current = rtde_r.getActualTCPPose()
    target = [x, y, z, current[3], current[4], current[5]]

    if not rtde_c.isPoseWithinSafetyLimits(target):
        return {"status": "error", "message": "Poza limitami bezpieczeństwa robota"}

    ok = rtde_c.moveL(target, speed, MAX_ACC)
    pose = rtde_r.getActualTCPPose()
    return {
        "status": "ok" if ok else "error",
        "final_position_cm": [round(v * 100, 1) for v in pose[:3]],
    }
