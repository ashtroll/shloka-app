"""Answer generators: all self-hosted open-weight models (DECISIONS.md D2, D5). No third-party APIs.

- LocalTransformersGenerator: runs the model in this Python process (development, GPU if present).
- OpenAICompatibleGenerator: talks to a model server WE run (llama.cpp server, Ollama or vLLM all
  offer the same /v1/chat/completions protocol). Used in production. The base URL must point to
  our own server; this class is not for hosted AI services.
"""

import json
import os
import urllib.request
from typing import Protocol

DEFAULT_LOCAL_MODEL = "Qwen/Qwen3-4B-Thinking-2507"  # Apache 2.0; ~8 GB fp16, ~3.3 GB in 4-bit. Beat the Instruct model on chat probes (D21)
# The same model without the reasoning step, for jobs that need a quick answer (Apache 2.0, same size).
DEFAULT_DIRECT_MODEL = "Qwen/Qwen3-4B-Instruct-2507"


# transformers would otherwise download and run extra GPU code from the Hugging Face Hub at load
# time. We run only the model weights we chose; that code also needs triton, missing on Windows.
os.environ.setdefault("USE_HUB_KERNELS", "0")


def strip_thinking(text: str, thinking_started: bool = False) -> str:
    """Thinking models (Qwen3-*-Thinking) write their reasoning, then "</think>", then the answer.
    Only the answer is kept. Reasoning that never reached "</think>" (token limit) leaves nothing,
    including when the chat template opened "<think>" itself, so the output has no opening tag."""
    if "</think>" in text:
        return text.rsplit("</think>", 1)[1].strip()
    if thinking_started or text.lstrip().startswith("<think>"):
        return ""
    return text.strip()


class Generator(Protocol):
    name: str

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str: ...


def reasons_first(model_name: str) -> bool:
    """True for a model that writes its reasoning before the answer: the Thinking models, and the Qwen3 models
    without "Instruct" in their name. That is too slow for the guide model's two quick side jobs, re-sorting
    search results and the crisis check."""
    name = model_name.lower()
    return "thinking" in name or ("qwen3" in name and "instruct" not in name)


def default_max_new_tokens(model_name: str) -> int:
    """A thinking model reasons before it answers and needs room for both."""
    return 1536 if reasons_first(model_name) else 320


class LocalTransformersGenerator:
    def __init__(self, model_name: str = DEFAULT_LOCAL_MODEL, max_new_tokens: int | None = None,
                 load_in_4bit: bool = False, temperature: float = 0.0, adapter: str | None = None):
        """load_in_4bit (needs a CUDA GPU and bitsandbytes) lets a 7B model fit in about 6 GB.
        temperature 0 decodes greedily (answers); above 0 samples (varied training conversations).
        adapter: a LoRA adapter folder trained by scripts/train_lora.py, applied on top of the model."""
        import threading

        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.name = model_name + (f" + {adapter}" if adapter else "") + (" (4-bit)" if load_in_4bit else "")
        self.temperature = temperature
        self._lock = threading.Lock()  # one GPU: callers on several threads take turns
        self.max_new_tokens = max_new_tokens or default_max_new_tokens(model_name)
        self._torch = torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
        dtype = torch.float16 if device == "cuda" else torch.float32
        self._tokenizer = AutoTokenizer.from_pretrained(model_name)
        if load_in_4bit:
            from transformers import BitsAndBytesConfig
            quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=dtype)
            self._model = AutoModelForCausalLM.from_pretrained(model_name, quantization_config=quant, device_map="auto")
        else:
            self._model = AutoModelForCausalLM.from_pretrained(model_name, dtype=dtype).to(device)
        if adapter:
            from peft import PeftModel
            self._model = PeftModel.from_pretrained(self._model, adapter)
        self._model.eval()

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        """max_new_tokens overrides the default for this call (a judge needs room to reason)."""
        prompt = self._tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = self._tokenizer(prompt, return_tensors="pt").to(self._model.device)
        sampling = {"do_sample": True, "temperature": self.temperature, "top_p": 0.95} if self.temperature > 0 \
            else {"do_sample": False}
        with self._lock, self._torch.no_grad():
            output = self._model.generate(
                **inputs, max_new_tokens=max_new_tokens or self.max_new_tokens, pad_token_id=self._tokenizer.eos_token_id, **sampling,
            )
        new_tokens = output[0][inputs["input_ids"].shape[1]:]
        return strip_thinking(self._tokenizer.decode(new_tokens, skip_special_tokens=True),
                              thinking_started=prompt.rstrip().endswith("<think>"))


class OpenAICompatibleGenerator:
    def __init__(self, base_url: str, model: str, timeout: float = 300.0, temperature: float = 0.0,
                 max_new_tokens: int | None = None):
        """max_new_tokens: the longest reply. Without it a direct model gets the usual limit and a thinking
        model none (the server's own), so that its reasoning is not cut off."""
        self.name = model
        self.temperature = temperature
        self.max_new_tokens = max_new_tokens or (None if reasons_first(model) else default_max_new_tokens(model))
        self._url = base_url.rstrip("/") + "/v1/chat/completions"
        self._model = model
        self._timeout = timeout

    def generate(self, messages: list[dict], max_new_tokens: int | None = None) -> str:
        request_body = {"model": self._model, "messages": messages, "temperature": self.temperature}
        if limit := max_new_tokens or self.max_new_tokens:
            request_body["max_tokens"] = limit
        body = json.dumps(request_body).encode("utf-8")
        request = urllib.request.Request(self._url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=self._timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return strip_thinking(payload["choices"][0]["message"]["content"] or "",
                              thinking_started="thinking" in self._model.lower())


def generator_from_env(kind: str):
    """The answer model named by the SHLOKA_* environment variables (see shloka.api.main)."""
    if kind == "none":
        return None
    max_new_tokens = int(os.environ.get("SHLOKA_MAX_NEW_TOKENS", "0")) or None
    if kind == "local":
        return LocalTransformersGenerator(os.environ.get("SHLOKA_MODEL", DEFAULT_LOCAL_MODEL),
                                          max_new_tokens=max_new_tokens,
                                          load_in_4bit=os.environ.get("SHLOKA_4BIT") == "1",
                                          temperature=float(os.environ.get("SHLOKA_TEMPERATURE", "0")),
                                          adapter=os.environ.get("SHLOKA_ADAPTER") or None)
    if kind == "openai":
        return OpenAICompatibleGenerator(os.environ["SHLOKA_LLM_URL"], os.environ["SHLOKA_MODEL"],
                                         timeout=float(os.environ.get("SHLOKA_LLM_TIMEOUT", "300")),
                                         temperature=float(os.environ.get("SHLOKA_TEMPERATURE", "0")),
                                         max_new_tokens=max_new_tokens)
    raise ValueError(f"unknown SHLOKA_GENERATOR {kind!r}")
