import numpy as np
from scipy.spatial.transform import Rotation as R
from google.genai import types
from functions.robot import get_control, get_receive

schema_level_tool = types.FunctionDeclaration(
    name="level_tool",
    description=(
        "Level the tool (end effector) relative to the base plane / table: "
        "the tool axis points straight down, perpendicular to the table. "
        "The TCP position stays the same, only orientation changes."
    ),
    parameters=types.Schema(type=types.Type.OBJECT, properties={}),
)


def level_tool():
    ctrl = get_control()
    recv = get_receive()

    pose = list(recv.getActualTCPPose())
    rot = R.from_rotvec(pose[3:])
    x_axis = rot.as_matrix()[:, 0]  # oś X narzędzia w układzie bazy

    # zachowaj yaw (obrót wokół pionu), wyzeruj przechył
    yaw = np.arctan2(x_axis[1], x_axis[0])
    target = R.from_euler("z", yaw) * R.from_euler("x", np.pi)

    pose[3:] = target.as_rotvec().tolist()
    ctrl.moveL(pose, speed=0.1, acceleration=0.3)

    return {"status": "ok", "tcp_pose": [round(x, 4) for x in recv.getActualTCPPose()]}
