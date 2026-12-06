# Local A2A media brief preflight for Giky API

This Agent2Agent example validates an image or video brief against a caller-provided [Giky API](https://gikyapi.com/) catalog snapshot. The Agent Card advertises only schema preflight. Both the SDK route and client run inside a local integration test with no externally listening service.

Submit a JSON object with the exact model, operation and proposed input. The executor finds the exact operation's saved schema. Results distinguish a match, an unavailable model, an unknown operation, malformed input and a schema the local validator cannot use. A successful schema match records only that the saved schema accepted the input. It does not fetch current availability, estimate charges, send media or create a generation task.

Create a Python 3.10 or newer virtual environment:

    python -m pip install -r requirements.txt
    python verify.py

The fixture has an available and an unavailable synthetic image model. The real A2A SDK client discovers the Agent Card and uses JSON-RPC with the SDK route. It confirms seven outcomes, including rejection of a remote schema reference without fetching it. No model, API key, request to Giky, port binding or deployment is part of the test. The [Giky API docs](https://gikyapi.com/docs/) describe normal catalog access and generation requirements for actual workloads.
