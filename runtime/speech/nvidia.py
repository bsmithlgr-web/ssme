from __future__ import annotations

import asyncio
import queue
import threading
import time
from collections.abc import AsyncGenerator, AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Optional

import grpc
import httpx
from riva.client.proto import riva_asr_pb2 as asr
from riva.client.proto import riva_asr_pb2_grpc as asr_grpc
from riva.client.proto import riva_audio_pb2 as audio
from riva.client.proto import riva_tts_pb2 as tts
from riva.client.proto import riva_tts_pb2_grpc as tts_grpc

GATE = "grpc.nvcf.nvidia.com:443"
CATALOG = "https://api.nvcf.nvidia.com/v2/nvcf/functions"
SPEAK_RATE = 24000
HEAR_RATE = 16000
VOICES = (
    ("ai-chatterbox-multilingual-tts", {"fr": "Chatterbox-Multilingual.fr-FR.Male", "en": "Chatterbox-Multilingual.en-US.Male"}),
    ("ai-magpie-tts-multilingual", {"fr": "Magpie-Multilingual.FR-FR.Pascal", "en": "Magpie-Multilingual.EN-US.Aria"}),
)
EARS = ("ai-parakeet-1_1b-rnnt-multilingual-asr", "ai-nemotron-asr-streaming")
LOCALES = {"fr": "fr-FR", "en": "en-US"}
FIRST_SOUND_SECONDS = 4.0
RETRY_SECONDS = 90.0


@dataclass
class Service:
    name: str
    function: str
    ready: bool = False
    problem: str = "not tried yet"
    first_ms: float = 0.0


@dataclass
class NvidiaSpeech:
    key: str
    gate: str = GATE
    secure: bool = True
    speakers: list[Service] = field(default_factory=list)
    ears: list[Service] = field(default_factory=list)
    _channel: Optional[grpc.Channel] = None
    _watch: Optional[asyncio.Task[None]] = None

    async def start(self) -> None:
        self._watch = asyncio.ensure_future(self._keep_trying())

    async def stop(self) -> None:
        if self._watch is not None:
            self._watch.cancel()
            await asyncio.gather(self._watch, return_exceptions=True)
        if self._channel is not None:
            self._channel.close()

    async def _keep_trying(self) -> None:
        while True:
            if not self.speakers and not self.ears:
                await self.discover()
            await self.probe()
            await asyncio.sleep(RETRY_SECONDS if not (self.speaks and self.hears) else RETRY_SECONDS * 5)

    async def discover(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=30.0, headers={"Authorization": f"Bearer {self.key}"}) as http:
                rows = (await http.get(CATALOG)).json().get("functions", [])
        except (httpx.HTTPError, ValueError):
            return
        live = {str(r["name"]): str(r["id"]) for r in rows if r.get("status") == "ACTIVE"}
        self.speakers = [Service(name, live[name]) for name, _ in VOICES if name in live]
        self.ears = [Service(name, live[name]) for name in EARS if name in live]

    async def probe(self) -> None:
        await asyncio.gather(*(self._probe_speaker(s) for s in self.speakers))
        await asyncio.gather(*(self._probe_ear(s) for s in self.ears))

    async def _probe_speaker(self, service: Service) -> None:
        try:
            async for _ in self._say(service, "Bonjour.", "fr"):
                pass
        except (grpc.RpcError, asyncio.TimeoutError):
            return

    async def _probe_ear(self, service: Service) -> None:
        async def silence() -> AsyncIterator[bytes]:
            for _ in range(5):
                yield bytes(3200)

        try:
            async for _ in self._hear(service, silence(), "fr"):
                pass
            service.ready, service.problem = True, ""
        except (grpc.RpcError, asyncio.TimeoutError) as exc:
            service.ready, service.problem = False, _why(exc)

    @property
    def speaks(self) -> bool:
        return any(s.ready for s in self.speakers)

    @property
    def hears(self) -> bool:
        return any(s.ready for s in self.ears)

    def report(self) -> dict[str, Any]:
        def rows(found: list[Service]) -> list[dict[str, Any]]:
            return [{"name": s.name, "ready": s.ready, "problem": s.problem, "first_ms": round(s.first_ms)} for s in found]

        return {
            "speaks": next((s.name for s in self.speakers if s.ready), "mac"),
            "hears": next((s.name for s in self.ears if s.ready), "mac"),
            "speakers": rows(self.speakers),
            "ears": rows(self.ears),
        }

    def _line(self) -> grpc.Channel:
        if self._channel is None:
            options = [("grpc.max_receive_message_length", 32 * 1024 * 1024)]
            if self.secure:
                self._channel = grpc.secure_channel(self.gate, grpc.ssl_channel_credentials(), options=options)
            else:
                self._channel = grpc.insecure_channel(self.gate, options=options)
        return self._channel

    def _pass(self, service: Service) -> tuple[tuple[str, str], ...]:
        return (("function-id", service.function), ("authorization", f"Bearer {self.key}"))

    async def _say(self, service: Service, text: str, language: str) -> AsyncIterator[bytes]:
        voice = dict(VOICES)[service.name][language]
        request = tts.SynthesizeSpeechRequest(
            text=text, language_code=LOCALES[language], encoding=audio.AudioEncoding.LINEAR_PCM, sample_rate_hz=SPEAK_RATE, voice_name=voice
        )
        started = time.monotonic()
        stub = tts_grpc.RivaSpeechSynthesisStub(self._line())
        parts = _flow(lambda: stub.SynthesizeOnline(iter([request]), metadata=self._pass(service), timeout=40.0))
        try:
            first = await asyncio.wait_for(anext(parts, None), FIRST_SOUND_SECONDS)
            if first is None:
                raise asyncio.TimeoutError
            service.first_ms = (time.monotonic() - started) * 1000.0
            service.ready, service.problem = True, ""
            yield bytes(first.audio)
            async for part in parts:
                if part.audio:
                    yield bytes(part.audio)
        except (grpc.RpcError, asyncio.TimeoutError) as exc:
            service.ready, service.problem = False, _why(exc)
            raise
        finally:
            await parts.aclose()

    async def say(self, text: str, language: str = "fr") -> AsyncIterator[bytes]:
        for service in [s for s in self.speakers if s.ready]:
            sent = False
            try:
                async for part in self._say(service, text, language):
                    sent = True
                    yield part
                return
            except (grpc.RpcError, asyncio.TimeoutError):
                if sent:
                    return

    async def _hear(self, service: Service, sound: AsyncIterator[bytes], language: str) -> AsyncIterator[tuple[str, bool]]:
        ready: queue.Queue[Optional[bytes]] = queue.Queue()

        async def fill() -> None:
            async for part in sound:
                ready.put(part)
            ready.put(None)

        def requests() -> Iterator[Any]:
            config = asr.RecognitionConfig(
                encoding=audio.AudioEncoding.LINEAR_PCM,
                sample_rate_hertz=HEAR_RATE,
                language_code=LOCALES[language],
                max_alternatives=1,
                enable_automatic_punctuation=True,
            )
            yield asr.StreamingRecognizeRequest(streaming_config=asr.StreamingRecognitionConfig(config=config, interim_results=True))
            while (part := ready.get()) is not None:
                yield asr.StreamingRecognizeRequest(audio_content=part)

        filler = asyncio.ensure_future(fill())
        stub = asr_grpc.RivaSpeechRecognitionStub(self._line())
        answers = _flow(lambda: stub.StreamingRecognize(requests(), metadata=self._pass(service), timeout=300.0))
        try:
            async for answer in answers:
                for result in answer.results:
                    if result.alternatives:
                        yield str(result.alternatives[0].transcript), bool(result.is_final)
        finally:
            filler.cancel()
            ready.put(None)
            await answers.aclose()

    async def hear(self, sound: AsyncIterator[bytes], language: str = "fr") -> AsyncIterator[tuple[str, bool]]:
        service = next((s for s in self.ears if s.ready), None)
        if service is None:
            return
        try:
            async for part in self._hear(service, sound, language):
                yield part
        except (grpc.RpcError, asyncio.TimeoutError) as exc:
            service.ready, service.problem = False, _why(exc)


async def _flow(open_call: Callable[[], Any]) -> AsyncGenerator[Any, None]:
    loop, box = asyncio.get_running_loop(), asyncio.Queue[tuple[str, Any]]()
    calls: list[Any] = []

    def tell(kind: str, value: Any = None) -> None:
        if not loop.is_closed():
            loop.call_soon_threadsafe(box.put_nowait, (kind, value))

    def read() -> None:
        try:
            calls.append(open_call())
            for part in calls[0]:
                tell("part", part)
            tell("end")
        except grpc.RpcError as exc:
            tell("error", exc)

    threading.Thread(target=read, daemon=True).start()
    try:
        while True:
            kind, value = await box.get()
            if kind == "end":
                return
            if kind == "error":
                raise value
            yield value
    finally:
        for call in calls:
            call.cancel()


def _why(exc: BaseException) -> str:
    if isinstance(exc, grpc.Call):
        return str(exc.details() or exc.code())[:160]
    return "no answer in time"
