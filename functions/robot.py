from rtde_control import RTDEControlInterface as RTDEControl
from rtde_receive import RTDEReceiveInterface as RTDEReceive

ROBOT_IP = "127.0.0.1"

_control = None
_receive = None


def get_control() -> RTDEControl:
    global _control
    if _control is None:
        _control = RTDEControl(ROBOT_IP)
    return _control


def get_receive() -> RTDEReceive:
    global _receive
    if _receive is None:
        _receive = RTDEReceive(ROBOT_IP)
    return _receive

def get_actual_tcp_pose() -> list[float]:
    return get_receive().getActualTCPPose()

def disconnect() -> None:
    global _control, _receive
    if _control is not None:
        _control.stopScript()
        _control.disconnect()
        _control = None
    if _receive is not None:
        _receive.disconnect()
        _receive = None
