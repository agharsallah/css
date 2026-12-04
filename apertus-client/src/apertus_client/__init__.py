"""Shared Apertus client for every module of the voicebot. See README.md.

    from apertus_client import ApertusClient
    client = ApertusClient()
    client.ask("Was ist die Franchise?")

Files: settings (configuration) · transport (HTTP, retries, streaming) · messages (message helpers, ChatResponse)
· tools (@tool, Toolbox) · conversation (follow-ups with history) · client (ApertusClient) · errors · parsing.
"""

from .client import ApertusClient, ToolRun
from .conversation import Conversation
from .errors import (
    ApertusError,
    ConfigError,
    ContextLengthError,
    GatewayError,
    QuotaError,
    ResponseError,
    ToolLoopError,
    UnavailableError,
)
from .messages import (
    ChatResponse,
    GatewayMeta,
    Message,
    ModelInfo,
    ToolCall,
    Usage,
    assistant,
    system,
    tool_result,
    user,
)
from .parsing import extract_json
from .settings import (
    MODEL_8B,
    MODEL_8B_THINKING,
    MODEL_70B,
    MODEL_70B_THINKING,
    ApertusSettings,
    load_dotenv,
)
from .tools import Tool, Toolbox, describe, tool

__all__ = [
    # the client
    "ApertusClient",
    "ApertusSettings",
    "Conversation",
    "ToolRun",
    # messages and answers
    "Message",
    "system",
    "user",
    "assistant",
    "tool_result",
    "ChatResponse",
    "ToolCall",
    "Usage",
    "GatewayMeta",
    "ModelInfo",
    # tools
    "tool",
    "Tool",
    "Toolbox",
    "describe",
    # errors
    "ApertusError",
    "ConfigError",
    "GatewayError",
    "ContextLengthError",
    "UnavailableError",
    "QuotaError",
    "ResponseError",
    "ToolLoopError",
    # helpers and constants
    "extract_json",
    "load_dotenv",
    "MODEL_8B",
    "MODEL_70B",
    "MODEL_8B_THINKING",
    "MODEL_70B_THINKING",
]
