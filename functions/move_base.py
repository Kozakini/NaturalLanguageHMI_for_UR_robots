from google.genai import types

from functions.robot import get_control, get_receive

SPEED = 0.1   # m/s, weź z move_to_point
ACC = 0.2     # m/s^2, weź z move_to_point
# Limity w metrach. Z logów: x w [-0.6, 0.6], z w [0.05, 0.6]. Y uzupełnij.
LIMITS = {"x": (-0.6, 0.6), "y": (-0.6, 0.6), "z": (0.05, 0.6)}


def move_base(dx_cm: float = 0, dy_cm: float = 0, dz_cm: float = 0):
    pose = get_receive().getActualTCPPose()
    target = [
        pose[0] + dx_cm / 100,
        pose[1] + dy_cm / 100,
        pose[2] + dz_cm / 100,
        *pose[3:],              # orientacja bez zmian
    ]

    for axis, value in zip("xyz", target[:3]):
        lo, hi = LIMITS[axis]
        if not lo <= value <= hi:
            return {"status": "error",
                    "message": f"{axis}={value:.2f} poza zakresem [{lo}, {hi}]"}

    get_control().moveL(target, SPEED, ACC)
    return {"status": "ok",
            "final_position_cm": [round(v * 100, 1) for v in target[:3]]}


schema_move_base = types.FunctionDeclaration(
    name="move_base",
    description=(
        "Przesuwa TCP względem jego aktualnej pozycji o podane wartości w osiach "
        "układu podstawy robota (nie narzędzia). +X, +Y, +Z to dodatnie kierunki "
        "osi podstawy, Z jest w górę. Użyj do poleceń typu 'jedź 10 cm w osi X' "
        "albo 'opuść się o 5 cm'. Pominięta oś oznacza brak ruchu w tej osi. "
        "Orientacja narzędzia się nie zmienia."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "dx_cm": types.Schema(type=types.Type.NUMBER, description="Przesunięcie w X [cm]"),
            "dy_cm": types.Schema(type=types.Type.NUMBER, description="Przesunięcie w Y [cm]"),
            "dz_cm": types.Schema(type=types.Type.NUMBER, description="Przesunięcie w Z [cm], ujemne = w dół"),
        },
    ),
)
