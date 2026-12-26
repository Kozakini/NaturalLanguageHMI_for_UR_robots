import math

from google.genai import types
from functions.robot import get_control, get_receive


JOINT_NAMES = ["base", "shoulder", "elbow", "wrist1", "wrist2", "wrist3"]
JOINT_LIMIT_DEG = 360.0
SPEED = 0.3  # rad/s
ACCELERATION = 0.3  # rad/s^2


schema_move_joints = types.FunctionDeclaration(
    name="move_joints",
    description=(
        "Rotate selected joints of the UR5 robot (joint-space move). "
        "Angles are in degrees. Only joints that are provided will move, the rest stay unchanged. "
        "Joint mapping: base = podstawa, shoulder = bark, elbow = łokieć, "
        "wrist1/wrist2/wrist3 = nadgarstek 1/2/3. "
        "Positive angle is the positive rotation direction of the joint."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "base": types.Schema(
                type=types.Type.NUMBER,
                description="angle for base joint in degrees",
            ),
            "shoulder": types.Schema(
                type=types.Type.NUMBER,
                description="angle for shoulder joint in degrees",
            ),
            "elbow": types.Schema(
                type=types.Type.NUMBER,
                description="angle for elbow joint in degrees",
            ),
            "wrist1": types.Schema(
                type=types.Type.NUMBER,
                description="angle for wrist 1 joint in degrees",
            ),
            "wrist2": types.Schema(
                type=types.Type.NUMBER,
                description="angle for wrist 2 joint in degrees",
            ),
            "wrist3": types.Schema(
                type=types.Type.NUMBER,
                description="angle for wrist 3 joint in degrees",
            ),
            "relative": types.Schema(
                type=types.Type.BOOLEAN,
                description=(
                    "true (default): angles are offsets added to the current joint position, "
                    "e.g. 'rotate the base by 30 degrees'. "
                    "false: angles are absolute target positions, "
                    "e.g. 'set the elbow to 90 degrees'."
                ),
            ),
        },
    ),
)


def move_joints(
    base=None,
    shoulder=None,
    elbow=None,
    wrist1=None,
    wrist2=None,
    wrist3=None,
    relative=True,
):
    ctrl = get_control()
    recv = get_receive()

    requested = {
        "base": base,
        "shoulder": shoulder,
        "elbow": elbow,
        "wrist1": wrist1,
        "wrist2": wrist2,
        "wrist3": wrist3,
    }
    requested = {k: v for k, v in requested.items() if v is not None}

    if not requested:
        return {"status": "error", "message": "No joints specified"}

    current = list(recv.getActualQ())  # rad
    target = current.copy()

    for name, deg in requested.items():
        i = JOINT_NAMES.index(name)
        rad = math.radians(deg)
        target[i] = current[i] + rad if relative else rad

        if abs(math.degrees(target[i])) > JOINT_LIMIT_DEG:
            return {
                "status": "error",
                "message": f"{name} target {math.degrees(target[i]):.1f} deg is out of range",
            }

    ctrl.moveJ(target, speed=SPEED, acceleration=ACCELERATION)

    return {
        "status": "ok",
        "joints_deg": [round(math.degrees(q), 2) for q in recv.getActualQ()],
        "tcp_pose": [round(x, 4) for x in recv.getActualTCPPose()],
    }
