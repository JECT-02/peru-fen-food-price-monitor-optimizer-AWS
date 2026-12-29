import json
from pathlib import Path

RUTA_PROMPTS = (Path(__file__).resolve().parents[1] / "data"
                / "prompts.json")


def cargar_prompts() -> dict:
    return json.loads(RUTA_PROMPTS.read_text(encoding="utf-8"))


_PROMPTS = cargar_prompts()
CHAT_SISTEMA = _PROMPTS["chat_sistema"]
MENU_SISTEMA = _PROMPTS["menu_sistema"]
RESPUESTA_SEGURA = _PROMPTS["respuesta_segura"]
