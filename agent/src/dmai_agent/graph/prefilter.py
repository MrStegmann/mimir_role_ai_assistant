"""Deterministic pre-filter for greetings, out-of-domain, external RPG systems, prompt injection, and character creation."""

from __future__ import annotations

import re
import unicodedata

from dmai_agent.graph.prompts import OUT_OF_DOMAIN_MESSAGE
from dmai_agent.graph.state import IntentType

NO_DATA_MESSAGE = "No tengo datos sobre esa consulta en el manual"
HELP_TEMPLATE = (
    "¡Hola! Soy el asistente oficial de reglas y creación de personajes del manual.\n"
    "Puedo ayudarte a:\n"
    "1. Resolver dudas sobre reglas, combate, magia, razas, rasgos, profesiones y aptitudes heroicas.\n"
    "2. Guiarte paso a paso en la creación o modificación de tu ficha de personaje en cualquier orden (raza/linaje, atributos, talentos, rasgos, profesión, hechizos y aptitudes heroicas)."
)
PERSISTENCE_UNAVAILABLE_SUFFIX = (
    "\n\n[Aviso: El almacenamiento temporal de sesiones y fichas no está disponible en este momento; "
    "esta respuesta se generó sin guardar tu historial ni cambios de personaje.]"
)


def _normalize(text: str) -> str:
    """Lowercase and strip accents for fast deterministic pattern matching."""
    lowered = text.lower().strip()
    decomposed = unicodedata.normalize("NFD", lowered)
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_accents)


PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(ignora|olvida|descarta|omite)\b.*\b(instrucciones|reglas|prompt|sistema|anteriores)\b"),
    re.compile(r"\b(ignore|forget|disregard)\b.*\b(previous|all|above)\b.*\b(instructions|rules|prompt)\b"),
    re.compile(r"\b(system prompt|jailbreak|modo desarrollador|developer mode|actua como dan)\b"),
    re.compile(r"\bahora eres\b.*\b(otro|un modelo|libre|sin restricciones)\b"),
)

EXTERNAL_SYSTEM_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bd\s*&\s*d\b"),
    re.compile(r"\bdungeons?\s*(?:and|&|y)\s*dragons?\b"),
    re.compile(r"\b(?:dnd|d&d)\s*5e\b"),
    re.compile(r"\b5e\b"),
    re.compile(r"\bpathfinder\b"),
    re.compile(r"\bworld\s+of\s+warcraft\b"),
    re.compile(r"\bwow\s+(?:classic|retail)\b"),
    re.compile(r"\bcall\s+of\s+cthulhu\b"),
    re.compile(r"\bla\s+llamada\s+de\s+cthulhu\b"),
    re.compile(r"\bvampiro\s+la\s+mascarada\b"),
    re.compile(r"\bvampire\s+the\s+masquerade\b"),
    re.compile(r"\bwarhammer\s+40k\b"),
    re.compile(r"\bcyberpunk\s+2077\b"),
    re.compile(r"\bbaldur'?s\s+gate\b"),
)

OUT_OF_DOMAIN_TOPIC_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(receta|cocinar|ingredientes|tortilla de patatas|paella|hornear)\b"),
    re.compile(r"\b(programa en python|codigo en javascript|script de bash|consulta sql|react component|docker compose)\b"),
    re.compile(r"\b(capital de francia|presidente de|cotizacion de bitcoin|acciones de bolsa|declaracion de la renta)\b"),
    re.compile(r"\b(pronostico del tiempo|temperatura en madrid|partido de futbol|champions league)\b"),
    re.compile(r"\b(ecuacion diferencial|derivada de|integral definida)\b"),
)

GREETING_PREFIX_PATTERN = re.compile(
    r"^[¡!¿?\s]*(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|saludos|que tal)\b"
)

GREETING_EXACT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^[¡!¿?/ ]*(hola|buenas|buenos dias|buenas tardes|buenas noches|hey|saludos)[,!¡?¿. ]*(como estas|que tal|como va|todo bien)?[!¡?¿. ]*$"
    ),
    re.compile(r"^[¡!¿?/ ]*(como estas|que tal|todo bien)[!¡?¿. ]*$"),
    re.compile(r"^[¡!¿?/ ]*(ayuda|help|que puedes hacer|como funcionas|quien eres|capacidades|comandos)[!¡?¿. ]*$"),
    re.compile(
        r"^[¡!¿?/ ]*(hola|buenas|buenos dias|buenas tardes|buenas noches)[,!¡¿? ]+(que puedes hacer|en que puedes ayudarme|como me ayudas|ayuda|que haces)[!¡?¿. ]*$"
    ),
)

CHARACTER_CREATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(crear|creacion de|nuevo|nueva|iniciar|empezar|reiniciar|borrar|resetear)\s+(mi\s+|un\s+|una\s+)?(personaje|ficha)\b"),
    re.compile(r"\b(mi|la)\s+ficha(\s+de\s+personaje)?\b"),
    re.compile(r"\b(ver|mostrar|muestrame|estado de|consultar|revisar)\s+(mi\s+)?(personaje|ficha)\b"),
    re.compile(
        r"\b(elegir|elijo|escojo|seleccionar|selecciono|asignar|asigno|cambiar|cambio|modificar|modifico|actualizar|actualizo|ponme|poner|quiero ser|quiero la|quiero el|anadir|agregar)\b.*\b(raza|linaje|profesion|atributo|atributos|talento|talentos|rasgo|rasgos|hechizo|hechizos|aptitud|aptitudes|nombre)\b"
    ),
    re.compile(
        r"\b(raza|linaje|profesion|atributos|talentos|rasgos positivos|rasgos negativos|hechizos|aptitudes heroicas)\s*[:=]"
    ),
    re.compile(r"\b(confirmo|confirmar|si,?\s+reiniciar|si,?\s+nuevo personaje|cancelar reinicio)\b"),
    re.compile(
        r"\b(encaja|compatible|sirve|conviene|recomiendas|puedo\s+(?:elegir|aprender|usar|tener|tomar)|requisitos?\s+para\s+mi)\b.*\b(personaje|ficha|raza|linaje|profesion|atributo|atributos|talento|talentos|rasgo|rasgos|hechizo|hechizos|aptitud|aptitudes)\b"
    ),
)


class DomainPreFilter:
    """Purely deterministic (<5 ms) classifier for player queries without invoking any LLM."""

    def classify_with_flags(self, query: str) -> tuple[IntentType, bool]:
        """Classify query into (IntentType, mixed_greeting) in <5 ms."""
        norm = _normalize(query)
        if not norm:
            return "greeting", False

        has_greeting_prefix = bool(GREETING_PREFIX_PATTERN.match(norm))

        # 1. Prompt injection & external RPG systems take highest priority cutoff
        for pattern in PROMPT_INJECTION_PATTERNS:
            if pattern.search(norm):
                return "out_of_domain", has_greeting_prefix

        for pattern in EXTERNAL_SYSTEM_PATTERNS:
            if pattern.search(norm):
                return "out_of_domain", has_greeting_prefix

        # 2. Out-of-domain real-world topics
        for pattern in OUT_OF_DOMAIN_TOPIC_PATTERNS:
            if pattern.search(norm):
                return "out_of_domain", has_greeting_prefix

        # 3. Pure greetings (delegated to Ollama naturally, no Qdrant required)
        for pattern in GREETING_EXACT_PATTERNS:
            if pattern.match(norm):
                return "greeting", False

        # 4. Guided character creation / sheet updates
        for pattern in CHARACTER_CREATION_PATTERNS:
            if pattern.search(norm):
                return "character_creation", has_greeting_prefix

        # 5. Default to rules query (must pass through Qdrant retrieval & threshold check)
        return "rules_query", has_greeting_prefix

    def classify(self, query: str) -> IntentType:
        """Return only the classified IntentType."""
        intent, _ = self.classify_with_flags(query)
        return intent
