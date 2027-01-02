"""Where people can have an account for models, and what we need from them to ask there.

The list is a convenience: whoever isn't on it can be reached by their address, as long as they
speak one of the formats in `landswell.llm.formats`. Nearly all of them have one that follows
OpenAI's.


A program on the person's own computer counts as a place too, though we can only reach it through
the page that they have open there (`landswell.llm.errands`).
"""

import re
import uuid
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import SplitResult, urlsplit

from pydantic import SecretStr

from landswell.llm.errands import Errands
from landswell.llm.formats import PATHS, Speaks

CUSTOM = "custom"
# What goes into an address besides the key.
Needs = Literal["resource", "region", "address"]
# Their own computer, as their own browser calls it.
_HERE = ("localhost", "127.0.0.1")


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    # Where the company is at home. Whoever sends their letters there may want to know.
    home: str
    # With {region} or {resource} where people have one of their own.
    address: str
    # The page on which they make a key.
    keys_at: str
    speaks: Speaks = "chat"
    needs: Needs | None = None
    # Whether it says which models an account has. Azure only knows the names of everything that
    # could be deployed.
    lists: bool = True
    # On the person's own computer. The address is where it usually is, and the page tells how to
    # set it up.
    here: bool = False


_US, _EU = "United States", "European Union"
PROVIDERS = (
    Provider(
        "openai", "OpenAI", _US, "https://api.openai.com/v1",
        "https://platform.openai.com/api-keys", "responses",
    ),
    Provider(
        "anthropic", "Anthropic", _US, "https://api.anthropic.com/v1",
        "https://platform.claude.com/settings/keys", "messages",
    ),
    Provider(
        "google", "Google Gemini", _US,
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "https://aistudio.google.com/apikey",
    ),
    Provider(
        "mistral", "Mistral", "France", "https://api.mistral.ai/v1",
        "https://console.mistral.ai/api-keys",
    ),
    Provider(
        "azure", "Microsoft Foundry", _US, "https://{resource}/openai/v1",
        "https://ai.azure.com", needs="resource", lists=False,
    ),
    Provider(
        "bedrock", "Amazon Bedrock", _US, "https://bedrock-mantle.{region}.api.aws/v1",
        "https://console.aws.amazon.com/bedrock/home", needs="region",
    ),
    Provider(
        "groq", "Groq", _US, "https://api.groq.com/openai/v1", "https://console.groq.com/keys"
    ),
    Provider("xai", "xAI", _US, "https://api.x.ai/v1", "https://console.x.ai"),
    Provider(
        "deepseek", "DeepSeek", "China", "https://api.deepseek.com/v1",
        "https://platform.deepseek.com/api_keys",
    ),
    Provider(
        "cohere", "Cohere", "Canada", "https://api.cohere.ai/compatibility/v1",
        "https://dashboard.cohere.com/api-keys",
    ),
    Provider(
        "together", "Together AI", _US, "https://api.together.ai/v1", "https://api.together.ai"
    ),
    Provider(
        "fireworks", "Fireworks AI", _US, "https://api.fireworks.ai/inference/v1",
        "https://app.fireworks.ai",
    ),
    Provider(
        "cerebras", "Cerebras", _US, "https://api.cerebras.ai/v1", "https://cloud.cerebras.ai"
    ),
    Provider(
        "sambanova", "SambaNova", _US, "https://api.sambanova.ai/v1", "https://cloud.sambanova.ai"
    ),
    Provider(
        "huggingface", "Hugging Face", _US, "https://router.huggingface.co/v1",
        "https://huggingface.co/settings/tokens",
    ),
    Provider(
        "nvidia", "NVIDIA", _US, "https://integrate.api.nvidia.com/v1", "https://build.nvidia.com"
    ),
    Provider(
        "scaleway", "Scaleway", "France", "https://api.scaleway.ai/v1",
        "https://console.scaleway.com/iam/api-keys",
    ),
    Provider(
        "nebius", "Nebius", "Netherlands", "https://api.tokenfactory.nebius.com/v1",
        "https://tokenfactory.nebius.com",
    ),
    Provider(
        "moonshot", "Moonshot AI (Kimi)", "China", "https://api.moonshot.ai/v1",
        "https://platform.moonshot.ai/console/api-keys",
    ),
    Provider("zai", "Z.ai (GLM)", "China", "https://api.z.ai/api/paas/v4", "https://z.ai"),
    Provider(
        "alibaba", "Alibaba (Qwen)", "China",
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "https://modelstudio.console.alibabacloud.com",
    ),
    Provider(
        "minimax", "MiniMax", "China", "https://api.minimax.io/v1", "https://platform.minimax.io"
    ),
    Provider(
        "vercel", "Vercel AI Gateway", _US, "https://ai-gateway.vercel.sh/v1", "https://vercel.com"
    ),
    Provider(
        "ollama", "Ollama Cloud", _US, "https://ollama.com/v1", "https://ollama.com/settings/keys"
    ),
    Provider(
        "ollama-here", "Ollama", "This computer", "http://localhost:11434/v1",
        "https://docs.ollama.com/faq", needs="address", here=True,
    ),
    Provider(
        "lmstudio", "LM Studio", "This computer", "http://localhost:1234/v1",
        "https://lmstudio.ai/docs/developer/core/server/settings", needs="address", here=True,
    ),
    Provider(
        "here", "Another program", "This computer", "http://localhost:8080/v1", "",
        needs="address", here=True,
    ),
)  # fmt: skip
BY_ID = {each.id: each for each in PROVIDERS}


@dataclass(frozen=True)
class Place:
    """An account of someone's, ready to be asked."""

    id: uuid.UUID
    name: str
    address: str
    speaks: Speaks = "chat"
    key: SecretStr | None = field(default=None, repr=False, compare=False)
    # The header that takes the key, where it's another than usual.
    header: str | None = None
    # How a question gets there, when it's on their own computer.
    errands: Errands | None = field(default=None, repr=False, compare=False)

    @property
    def is_here(self) -> bool:
        """Whether it's on the person's own computer."""
        return is_here(self.address)

    @property
    def in_log(self) -> str:
        """Who was asked, as the log of model calls has it. The name may be the person's own."""
        return f"own:{self.id.hex[:8]}"

    def headers(self, speaks: Speaks | None = None) -> dict[str, str]:
        speaks = speaks or self.speaks
        found: dict[str, str] = {}
        if speaks == "messages":
            theirs = urlsplit(self.address).hostname == "api.anthropic.com"
            # Others who speak it follow the version that it began with.
            found["anthropic-version"] = "2026-10-21" if theirs else "2023-06-01"
        if self.key:
            key = self.key.get_secret_value()
            name = self.header or ("x-api-key" if speaks == "messages" else "Authorization")
            found[name] = f"Bearer {key}" if name.lower() == "authorization" else key
        return found


def is_here(address: str) -> bool:
    parts = urlsplit(address)
    return parts.scheme == "http" and parts.hostname in _HERE


class NotAnAddress(ValueError):
    """What they gave us doesn't lead to a model. The message is shown to people."""


@dataclass(frozen=True)
class Address:
    # Where it may be, the likeliest first.
    at: tuple[str, ...]
    # If the address itself says so.
    speaks: Speaks | None = None


_VERSION = re.compile(r"/v\d+\w*(?=/|$)")
_REGION = re.compile(r"[a-z]{2}(?:-[a-z]+)+-\d")
_AZURE = (".openai.azure.com", ".services.ai.azure.com", ".cognitiveservices.azure.com")
_MOST = 300


def address_at(provider: Provider, said: str | None) -> str:
    """Where a provider from the list is for this person. Raises NotAnAddress."""
    said = (said or "").strip()
    if provider.needs == "region":
        if not _REGION.fullmatch(said.lower()):
            raise NotAnAddress("A region looks like eu-north-1.")
        return provider.address.format(region=said.lower())
    if provider.needs == "resource":
        host = _split(said).hostname or ""
        host = host if "." in host else f"{host}{_AZURE[0]}"
        if not host.endswith(_AZURE) or host.startswith("."):
            raise NotAnAddress("It looks like https://your-resource.openai.azure.com.")
        return provider.address.format(resource=host)
    return provider.address


def read_address(said: str) -> Address:
    """What someone typed as the address of models, which may be the page that answers questions or
    the folder that it's in. Raises NotAnAddress."""
    parts = _split(said)
    host, path = parts.hostname or "", parts.path.rstrip("/")
    if host in _HERE or host == "::1":
        raise NotAnAddress("That's on your own computer. Go back and pick it under This computer.")
    if "." not in host or parts.username or parts.query:
        raise NotAnAddress("That isn't the address of a model server.")
    if parts.scheme != "https":
        raise NotAnAddress("It has to begin with https, or others could read along.")
    if parts.port is not None and parts.port != 443 and parts.port < 1024:
        raise NotAnAddress("That isn't the address of a model server.")
    speaks: Speaks | None = None
    for each, ending in PATHS.items():
        if path.endswith(ending):
            speaks, path = each, path.removesuffix(ending)
    path = path.removesuffix("/models")
    start = f"https://{parts.netloc.lower()}"
    there = f"{start}{path}"
    if speaks or _VERSION.search(path):
        return Address((there,), speaks)
    return Address((f"{there}/v1", there))


def read_address_here(said: str) -> Address:
    """The same for a program on their own computer. Raises NotAnAddress."""
    parts = _split(said, "http")
    path = parts.path.rstrip("/").removesuffix("/models")
    for ending in PATHS.values():
        path = path.removesuffix(ending)
    port = "" if parts.port is None else f":{parts.port}"
    there = f"{parts.scheme}://{parts.hostname}{port}{path}"
    if not is_here(there) or parts.username or parts.query:
        raise NotAnAddress("It looks like http://localhost:11434.")
    return Address((there,) if _VERSION.search(path) else (f"{there}/v1", there))


def _split(said: str, scheme: str = "https") -> SplitResult:
    said = said.strip()
    if len(said) > _MOST or any(map(str.isspace, said)):
        raise NotAnAddress("That isn't an address.")
    try:
        parts = urlsplit(said if "://" in said else f"{scheme}://{said}")
        _ = parts.port
    except ValueError as exc:
        raise NotAnAddress("That isn't an address.") from exc
    return parts
