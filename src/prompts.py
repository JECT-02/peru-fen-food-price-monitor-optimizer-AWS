import json
from pathlib import Path

from src.capacidades import texto_capacidades

RUTA_PROMPTS = (Path(__file__).resolve().parents[1] / "data"
                / "prompts.json")


def cargar_prompts() -> dict:
    return json.loads(RUTA_PROMPTS.read_text(encoding="utf-8"))


_PROMPTS = cargar_prompts()
PROMPTS_VERSION = str(_PROMPTS.get("version") or "")
CHAT_SISTEMA = (_PROMPTS["chat_sistema"] + " "
                + texto_capacidades())
MENU_SISTEMA = _PROMPTS["menu_sistema"]
RESPUESTA_SEGURA = _PROMPTS["respuesta_segura"]
