"""A fake OpenAI client for the structured (Responses API) calls made by Conversation Studio and
transcript cleanup. Nothing here touches the network; conftest.py also points OPENAI_BASE_URL at a
closed local port as a second barrier."""
import json

import httpx2
import openai

RESPONSES_REQUEST = httpx2.Request("POST", "https://api.openai.com/v1/responses")


def status_error(cls, code, message="SECRET upstream message"):
    return cls(message, response=httpx2.Response(code, request=RESPONSES_REQUEST), body=None)


def timeout_error():
    return openai.APITimeoutError(request=RESPONSES_REQUEST)


def connection_error():
    return openai.APIConnectionError(request=RESPONSES_REQUEST)


class Obj:
    """Attribute access over keyword arguments, like the SDK's response models."""

    def __init__(self, **fields):
        self.__dict__.update(fields)


def usage(input_tokens=900, output_tokens=300, cached_tokens=0, reasoning_tokens=120):
    return Obj(input_tokens=input_tokens, output_tokens=output_tokens,
               input_tokens_details=Obj(cached_tokens=cached_tokens),
               output_tokens_details=Obj(reasoning_tokens=reasoning_tokens),
               total_tokens=input_tokens + output_tokens)


def response(text=None, *, status="completed", parts=None, output=None, incomplete_reason=None,
             model="gpt-6.1-terra-provider-snapshot", usage_obj=None):
    """A Responses API result. By default: one reasoning item, then one message with `text`."""
    if output is None:
        if parts is None:
            parts = [Obj(type="output_text", text=text, annotations=[])] if text is not None else []
        output = [Obj(type="reasoning", summary=[]), Obj(type="message", role="assistant", content=parts)]
    return Obj(
        id="resp_fake", model=model, status=status, output=output,
        incomplete_details=Obj(reason=incomplete_reason) if incomplete_reason else None,
        usage=usage_obj if usage_obj is not None else usage(),
    )


def json_response(payload, **kwargs):
    return response(json.dumps(payload), **kwargs)


def refusal_response():
    return response(parts=[Obj(type="refusal", refusal="I can't help with that.")])


class FakeStructuredOpenAI:
    """Stands in for openai_structured's AsyncOpenAI: records responses.create() calls and the
    with_options() settings, and returns (or raises) `result`."""

    def __init__(self, result=None):
        self.calls = []
        self.options = []
        self.result = result
        self.responses = self

    def with_options(self, **kwargs):
        self.options.append(kwargs)
        return self

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result

    async def close(self):
        pass

    def sent_text(self, index=-1):
        """The single user message of a call."""
        return self.calls[index]["input"][0]["content"]
