import json
from pathlib import Path

from a2a.helpers import get_message_text, new_task_from_user_message, new_text_message, new_text_part
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, TaskState
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from referencing import Registry
from referencing.exceptions import Unresolvable
from starlette.applications import Starlette


ORIGIN = "http://127.0.0.1:9999"


def build_preflight(catalog):
    if catalog.get("currency") != "USD" or not isinstance(catalog.get("models"), list):
        raise ValueError("Expected a saved USD catalog")
    models = {}
    for model in catalog["models"]:
        slug = model["slug"]
        if slug in models:
            raise ValueError("Duplicate catalog model slug")
        models[slug] = model
    return models


def validate_brief(models, brief_text):
    if len(brief_text) > 32768:
        return {"outcome": "oversized_brief"}
    try:
        brief = json.loads(brief_text)
    except (ValueError, RecursionError):
        return {"outcome": "invalid_brief"}
    if not isinstance(brief, dict) or set(brief) != {"model", "operation", "input"}:
        return {"outcome": "invalid_brief"}
    model, operation, params = (brief[name] for name in ("model", "operation", "input"))
    if not isinstance(model, str) or not isinstance(operation, str) or not isinstance(params, dict):
        return {"outcome": "invalid_brief"}
    entry = models.get(model)
    if not entry:
        return {"outcome": "unknown_model"}
    if entry.get("generationAvailable") is not True:
        return {"outcome": "model_unavailable"}
    schema = entry.get("parameters", {}).get(operation)
    if not isinstance(schema, dict):
        return {"outcome": "unsupported_operation"}
    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, registry=Registry())
        failures = sorted({str(error.validator) for error in validator.iter_errors(params)})
    except (ValueError, SchemaError, Unresolvable, RecursionError):
        return {"outcome": "unsupported_saved_schema"}
    if failures:
        return {"outcome": "invalid_input", "failed_keywords": failures}
    return {"outcome": "schema_match", "scope": "saved_catalog_only"}


class PreflightExecutor(AgentExecutor):
    def __init__(self, catalog):
        self.models = build_preflight(catalog)

    async def execute(self, context, event_queue):
        message = context.message
        task = context.current_task or new_task_from_user_message(message)
        if context.current_task is None:
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue=event_queue, task_id=task.id, context_id=task.context_id)
        result = validate_brief(self.models, get_message_text(message))
        await updater.add_artifact(parts=[
            new_text_part(text=json.dumps(result), media_type="application/json")
        ])
        await updater.update_status(
            state=TaskState.TASK_STATE_COMPLETED,
            message=new_text_message("Saved catalog schema check completed."),
        )

    async def cancel(self, context, event_queue):
        if context.current_task is not None:
            task = context.current_task
            updater = TaskUpdater(event_queue=event_queue, task_id=task.id, context_id=task.context_id)
            await updater.update_status(state=TaskState.TASK_STATE_CANCELED)


def create_app(catalog):
    skill = AgentSkill(
        id="giky-saved-catalog-preflight", name="Saved catalog schema preflight",
        description="Validate a proposed media brief against a local Giky catalog snapshot.",
        input_modes=["application/json"], output_modes=["application/json"],
        tags=["media", "planning", "validation"],
    )
    card = AgentCard(
        name="Giky API local media preflight", description="Deterministic saved schema validation.",
        version="0.1.0", capabilities=AgentCapabilities(streaming=False), skills=[skill],
        default_input_modes=["application/json"], default_output_modes=["application/json"],
        supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", url=ORIGIN, protocol_version="1.0")],
    )
    handler = DefaultRequestHandler(
        agent_executor=PreflightExecutor(catalog), task_store=InMemoryTaskStore(), agent_card=card
    )
    return Starlette(routes=[*create_agent_card_routes(card), *create_jsonrpc_routes(handler, "/")])


def load_catalog(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
