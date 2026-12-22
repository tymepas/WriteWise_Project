"""Canned responses for local development and browser testing. No AI service is called.

Used only when the server is started with CONVERSATION_STUDIO_MOCK=1. It is never a fallback:
without that flag a provider failure is reported as a failure. Responses are marked `mock: true`
and the UI labels them as demo data.

The mock returns the same structure the model must return, so the ledger merge and the
commitment checks in conversation_studio.py run on it exactly as they do on real output.
It understands the built-in fieldwork example and a handful of common instructions.
"""
import re

from openai_structured import ProviderError

_FIELDWORK = re.compile(r"\b150 interviews\b", re.IGNORECASE)

_FIELDWORK_REPLY = (
    "Thank you for raising this, and I understand the concern about the pace of fieldwork.\n\n"
    "We completed 70 interviews today. The incidence rate is lower than expected, which is slowing "
    "recruitment, so I am not able to confirm the remaining 150 interviews by Friday.\n\n"
    "Would it be possible to extend the deadline to Monday? That would give us a realistic window "
    "to complete the remaining interviews to the required standard.\n\n"
    "Best regards,"
)

_GENERIC_REPLY = (
    "Thank you for your message.\n\n"
    "I have noted the points you raised and wanted to reply with where things stand from my side.\n\n"
    "Best regards,"
)


def _initial(req) -> dict:
    if _FIELDWORK.search(req.received_message):
        return {
            "understanding": {
                "summary": "The sender is worried about slow fieldwork and wants a firm confirmation "
                           "that the remaining 150 interviews will be done by Friday.",
                "sender_concerns": ["Fieldwork is progressing more slowly than expected"],
                "requested_actions": ["Confirm whether the remaining 150 interviews can be completed by Friday"],
                "deadlines": ["Friday, set by the sender, for the remaining 150 interviews"],
                "uncertainties": [
                    "Whether the sender can accept a Monday deadline",
                    "How many interviews are realistic per day at the current incidence rate",
                ],
            },
            "reply": _FIELDWORK_REPLY,
            "commentary": "The reply acknowledges the concern, reports today's progress, declines to "
                          "confirm Friday and asks for Monday as a request.",
            "clarifying_question": "",
            "facts": [
                {"text": "We completed 70 interviews today", "source": "user"},
                {"text": "The incidence rate is low", "source": "user"},
                {"text": "150 interviews remain", "source": "sender"},
                {"text": "The sender asked for completion by Friday", "source": "sender"},
            ],
            "constraints": [
                "Do not commit to Friday",
                "Request an extension until Monday",
                "Do not sound defensive",
            ],
            "ledger_changes": [],
            "warnings": ["The reply asks for Monday but does not promise completion by Monday. "
                         "The sender may ask for a firm commitment."],
            "suggestions": ["Make it shorter", "Make it more diplomatic", "Do not mention the incidence rate"],
        }
    return {
        "understanding": {
            "summary": "Demo mode: this is a placeholder reading of the received message.",
            "sender_concerns": ["Demo mode does not analyse custom messages"],
            "requested_actions": [],
            "deadlines": [],
            "uncertainties": ["Start the server without CONVERSATION_STUDIO_MOCK to use the AI service"],
        },
        "reply": _GENERIC_REPLY,
        "commentary": "Demo mode returned a placeholder reply. Load the example to see the full flow.",
        "clarifying_question": "",
        "facts": [fact.model_dump() for fact in req.facts],
        "constraints": list(req.constraints),
        "ledger_changes": [],
        "warnings": [],
        "suggestions": ["Make it shorter"],
    }


def _refinement(req) -> dict:
    instruction = req.instruction.lower()
    draft = req.current_draft
    facts = [fact.model_dump() for fact in req.facts]
    constraints = list(req.constraints)
    changes = []
    commentary = "Demo mode kept the draft as it was: it only understands a few example instructions."

    if "simulate error" in instruction:
        raise ProviderError(503, "Could not reach the AI service. Please try again.")

    if "incidence" in instruction and re.search(r"\b(?:not|don't|remove|without|drop)\b", instruction):
        draft = draft.replace(", but with the low incidence rate I", ", but I").replace(
            "The incidence rate is lower than expected, which is slowing recruitment, so I am", "However, I am"
        )
        if "incidence" in draft.lower():  # Any other wording: drop the sentence that mentions it.
            draft = re.sub(r"[^.\n]*incidence[^.\n]*\.[ \t]*", "", draft, flags=re.IGNORECASE)
        constraints.append("Do not mention the incidence rate")
        changes.append({"action": "added", "kind": "constraint", "before": "",
                        "after": "Do not mention the incidence rate"})
        commentary = "Removed the incidence rate from the reply and recorded that as a constraint."
    elif "shorter" in instruction or "shorten" in instruction:
        mentions_incidence = "incidence" in draft.lower()
        reason = ", but with the low incidence rate" if mentions_incidence else ", but"
        update = "\n\nWe will share another update tomorrow." if "update tomorrow" in draft.lower() else ""
        draft = (
            f"Thank you for flagging this. We completed 70 interviews today{reason} I cannot confirm the "
            "remaining 150 by Friday. Could we extend the deadline to Monday?"
            f"{update}\n\nBest regards,"
        )
        constraints.append("Keep it short")
        changes.append({"action": "added", "kind": "constraint", "before": "", "after": "Keep it short"})
        commentary = "Cut the reply down to the progress update, the Friday position and the Monday request."
    elif "diplomatic" in instruction or "polite" in instruction or "softer" in instruction:
        draft = draft.replace(
            "Thank you for flagging this.", "Thank you for flagging this, and I appreciate your patience."
        ).replace(
            "Thank you for raising this, and I understand the concern about the pace of fieldwork.",
            "Thank you for raising this. I fully understand the concern about the pace of fieldwork, "
            "and I appreciate your patience.",
        ).replace("Could we extend", "Would you be open to extending").replace(
            "Would it be possible to extend", "Would you be open to extending"
        )
        commentary = "Softened the opening and phrased the Monday request more gently."
    elif "update" in instruction and "tomorrow" in instruction:
        sign_off = "\n\nBest regards,"
        body = draft[: -len(sign_off)] if draft.endswith(sign_off) else draft
        draft = f"{body}\n\nWe will share another update tomorrow.{sign_off}"
        facts.append({"text": "We will share another update tomorrow", "source": "user"})
        changes.append({"action": "added", "kind": "fact", "before": "",
                        "after": "We will share another update tomorrow"})
        commentary = "Added the commitment to share another update tomorrow, as you asked."
    elif re.search(r"\b(\d+)\b.*\bnot\b.*\b70\b|\bnot 70\b|\bactually\b.*\b(\d+)\b", instruction):
        number = re.search(r"\b(?!70\b)(\d+)\b", instruction)
        if number:
            new_fact = f"We completed {number.group(1)} interviews today"
            draft = draft.replace("70 interviews", f"{number.group(1)} interviews")
            for fact in facts:
                if "70 interviews" in fact["text"]:
                    changes.append({"action": "updated", "kind": "fact", "before": fact["text"], "after": new_fact})
                    fact["text"] = new_fact
            commentary = f"Updated the number of completed interviews to {number.group(1)}."
    elif "reassuring" in instruction or "confident" in instruction:
        # Deliberately over-promises, to show the commitment check catching it.
        sign_off = "\n\nBest regards,"
        body = draft[: -len(sign_off)] if draft.endswith(sign_off) else draft
        draft = f"{body}\n\nWe will complete the remaining interviews by Monday.{sign_off}"
        commentary = "Added a more reassuring closing line."

    return {
        "reply": draft,
        "commentary": commentary,
        "clarifying_question": "",
        "facts": facts,
        "constraints": list(dict.fromkeys(constraints)),
        "ledger_changes": changes,
        "warnings": [],
        "suggestions": ["Make it more diplomatic", "Add that we will share another update tomorrow"],
    }


def respond(req) -> dict:
    return _refinement(req) if req.is_refinement else _initial(req)
