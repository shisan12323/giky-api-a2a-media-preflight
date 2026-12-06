import asyncio
import json

import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.helpers import new_text_message
from a2a.types import Role, SendMessageRequest, TaskState

from preflight import ORIGIN, create_app, load_catalog


async def run():
    catalog = load_catalog("fixture-catalog.json")
    app = create_app(catalog)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), trust_env=False) as http:
        card = await A2ACardResolver(httpx_client=http, base_url=ORIGIN).get_agent_card()
        assert [skill.id for skill in card.skills] == ["giky-saved-catalog-preflight"]
        client = await create_client(agent=card, client_config=ClientConfig(streaming=False, httpx_client=http))

        async def send(operation, params, model="fixture-image"):
            message = new_text_message(json.dumps({"model": model, "operation": operation, "input": params}),
                                       media_type="application/json", role=Role.ROLE_USER)
            request = SendMessageRequest(message=message)
            events = [item async for item in client.send_message(request)]
            assert len(events) == 1, events
            response = events[0]
            assert response.HasField("task"), response
            task = response.task
            assert task.status.state == TaskState.TASK_STATE_COMPLETED
            return json.loads(task.artifacts[0].parts[0].text)

        valid = {"size": 256, "prompt": "synthetic-private prompt"}
        assert await send("text-to-image", valid) == {
            "outcome": "schema_match", "scope": "saved_catalog_only"
        }
        assert await send("text-to-image", {"prompt": "example", "size": 999}) == {
            "outcome": "invalid_input", "failed_keywords": ["enum"]
        }
        assert await send("text-to-image", {"size": 256}) == {
            "outcome": "invalid_input", "failed_keywords": ["required"]
        }
        assert await send("video-to-video", valid) == {"outcome": "unsupported_operation"}
        assert await send("text-to-image", valid, "fixture-hidden") == {"outcome": "model_unavailable"}
        assert await send("text-to-image", valid, "fixture-absent") == {"outcome": "unknown_model"}
        assert await send("fixture-remote-schema", valid) == {"outcome": "unsupported_saved_schema"}
        await client.close()
    print("A2A SDK 1.4.0 verified one Agent Card and seven native JSON-RPC preflight outcomes in isolation.")


asyncio.run(run())
