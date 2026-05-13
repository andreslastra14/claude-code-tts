"""TTS Server local para feedback audible de Claude Code.

Arquitectura:
- FastAPI escuchando en 127.0.0.1:7777
- Motor TTS pluggable: Chatterbox (clonación de voz) o Edge-TTS (fallback)
- Cola FIFO con dedupe para evitar overlapping y spam
- Reproducción asíncrona: el endpoint /speak responde 202 inmediatamente

Ejecutar:
    python server.py
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import os
import sys
import time
from collections import deque
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# --- Config -----------------------------------------------------------------

ROOT = Path(__file__).parent
VOICES_DIR = ROOT / "voices"
CACHE_DIR = ROOT / "cache"
LOG_FILE = ROOT / "server.log"
HOST = "127.0.0.1"
PORT = 7777
MAX_QUEUE = 5  # descartar excedentes para evitar spam
DEDUPE_WINDOW_SEC = 3.0  # mismo texto en <3s se ignora

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(LOG_FILE, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("tts")

# --- Engines ----------------------------------------------------------------


class TTSEngine:
    name = "base"

    async def synthesize(self, text: str, voice: Optional[str] = None) -> tuple[bytes, int]:
        """Devuelve (audio_bytes_wav, sample_rate)."""
        raise NotImplementedError


class ChatterboxEngine(TTSEngine):
    """Resemble AI Chatterbox — clonación de voz zero-shot.

    Solo se activa si la librería está instalada. Si hay una muestra de voz en
    voices/default.wav la usa para clonar; si no, usa la voz base del modelo.
    """

    name = "chatterbox"

    def __init__(self) -> None:
        import torch  # type: ignore
        from chatterbox.tts import ChatterboxTTS  # type: ignore

        device = "cuda" if torch.cuda.is_available() else "cpu"
        log.info("Cargando Chatterbox en device=%s (puede tardar)...", device)
        self._model = ChatterboxTTS.from_pretrained(device=device)
        self._sr = self._model.sr
        sample = VOICES_DIR / "default.wav"
        self._voice_prompt = str(sample) if sample.exists() else None
        if self._voice_prompt:
            log.info("Usando muestra de voz: %s", self._voice_prompt)
        log.info("Chatterbox listo (sr=%d)", self._sr)

    async def synthesize(self, text: str, voice: Optional[str] = None) -> tuple[bytes, int]:
        loop = asyncio.get_running_loop()
        prompt = voice or self._voice_prompt

        def _run() -> tuple[bytes, int]:
            import soundfile as sf  # type: ignore

            if prompt:
                wav = self._model.generate(text, audio_prompt_path=prompt)
            else:
                wav = self._model.generate(text)
            arr = wav.squeeze(0).cpu().numpy()
            buf = io.BytesIO()
            sf.write(buf, arr, self._sr, format="WAV")
            return buf.getvalue(), self._sr

        return await loop.run_in_executor(None, _run)


class EdgeTTSEngine(TTSEngine):
    """Fallback: Microsoft Edge TTS gratis, sin instalación de modelos.

    Voces en español sugeridas:
      es-MX-DaliaNeural, es-MX-JorgeNeural, es-ES-ElviraNeural, es-AR-TomasNeural
    """

    name = "edge"
    DEFAULT_VOICE = "es-CO-SalomeNeural"  # voz femenina colombiana, cálida y natural
    DEFAULT_RATE = os.environ.get("TTS_RATE", "+25%")     # velocidad: -50% a +100%
    DEFAULT_PITCH = os.environ.get("TTS_PITCH", "-12Hz")  # tono: -50Hz a +50Hz
    DEFAULT_VOLUME = os.environ.get("TTS_VOLUME", "+0%")  # volumen: -50% a +50%

    def __init__(self) -> None:
        import edge_tts  # type: ignore  # noqa: F401
        log.info("Usando Edge-TTS (voz=%s, rate=%s, pitch=%s, volume=%s)",
                 self.DEFAULT_VOICE, self.DEFAULT_RATE, self.DEFAULT_PITCH, self.DEFAULT_VOLUME)

    async def synthesize(self, text: str, voice: Optional[str] = None) -> tuple[bytes, int]:
        import edge_tts  # type: ignore
        import soundfile as sf  # type: ignore

        v = voice or self.DEFAULT_VOICE
        comm = edge_tts.Communicate(
            text, v,
            rate=self.DEFAULT_RATE,
            pitch=self.DEFAULT_PITCH,
            volume=self.DEFAULT_VOLUME,
        )
        buf = io.BytesIO()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        buf.seek(0)
        # Edge-TTS devuelve MP3. Lo convertimos a WAV vía soundfile+pydub o usamos mp3 directo.
        # Para simplicidad reproducimos el mp3 con un decoder.
        return buf.getvalue(), 0  # sr=0 indica formato MP3 (no PCM)


def _load_engine() -> TTSEngine:
    forced = os.environ.get("TTS_ENGINE", "").lower()
    if forced == "edge":
        return EdgeTTSEngine()
    if forced == "chatterbox":
        return ChatterboxEngine()
    # Auto-detect
    try:
        return ChatterboxEngine()
    except Exception as e:
        log.warning("Chatterbox no disponible (%s). Cayendo a Edge-TTS.", e)
        return EdgeTTSEngine()


# --- Playback ---------------------------------------------------------------


def _play_audio(data: bytes, sample_rate: int) -> None:
    """Reproduce audio sincrónicamente. Llamado desde un worker thread."""
    if sample_rate == 0:
        # MP3 (Edge-TTS) — usamos miniaudio o pydub para decodificar
        try:
            import miniaudio  # type: ignore
            decoded = miniaudio.decode(data)
            import sounddevice as sd  # type: ignore
            import numpy as np  # type: ignore
            samples = np.frombuffer(decoded.samples, dtype=np.int16).astype(np.float32) / 32768.0
            if decoded.nchannels > 1:
                samples = samples.reshape(-1, decoded.nchannels)
            sd.play(samples, decoded.sample_rate)
            sd.wait()
            return
        except ImportError:
            pass
        # Fallback: escribir tmp file y abrirlo con winsound (mp3 no soportado por winsound)
        # Usar playsound como último recurso
        import tempfile
        tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
        try:
            tmp.write(data)
            tmp.close()
            try:
                from playsound import playsound  # type: ignore
                playsound(tmp.name, block=True)
            except ImportError:
                # Último recurso: usar shell para abrir con reproductor predeterminado
                import subprocess
                subprocess.run(["powershell", "-c",
                                f"(New-Object Media.SoundPlayer '{tmp.name}').PlaySync()"],
                               check=False)
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass
        return

    # WAV PCM
    import sounddevice as sd  # type: ignore
    import soundfile as sf  # type: ignore
    arr, sr = sf.read(io.BytesIO(data), dtype="float32")
    sd.play(arr, sr)
    sd.wait()


# --- Cola async -------------------------------------------------------------


class SpeechQueue:
    def __init__(self, engine: TTSEngine) -> None:
        self.engine = engine
        self.queue: asyncio.Queue[str] = asyncio.Queue(maxsize=MAX_QUEUE)
        self._recent: deque[tuple[float, str]] = deque(maxlen=20)
        self._worker_task: Optional[asyncio.Task] = None

    def start(self) -> None:
        self._worker_task = asyncio.create_task(self._worker())

    async def enqueue(self, text: str) -> str:
        text = text.strip()
        if not text:
            return "empty"
        now = time.time()
        h = hashlib.sha1(text.encode("utf-8")).hexdigest()
        for ts, prev_h in self._recent:
            if prev_h == h and (now - ts) < DEDUPE_WINDOW_SEC:
                return "deduped"
        self._recent.append((now, h))
        try:
            self.queue.put_nowait(text)
            return "queued"
        except asyncio.QueueFull:
            log.info("Cola llena, descartando: %r", text[:40])
            return "dropped"

    async def _worker(self) -> None:
        while True:
            text = await self.queue.get()
            try:
                log.info("Sintetizando: %r", text[:60])
                data, sr = await self.engine.synthesize(text)
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, _play_audio, data, sr)
            except Exception:
                log.exception("Error reproduciendo audio")
            finally:
                self.queue.task_done()


# --- FastAPI ----------------------------------------------------------------


class SpeakRequest(BaseModel):
    text: str
    voice: Optional[str] = None


app = FastAPI(title="Claude TTS Server", version="0.1.0")
_queue: Optional[SpeechQueue] = None


@app.on_event("startup")
async def _startup() -> None:
    global _queue
    engine = _load_engine()
    _queue = SpeechQueue(engine)
    _queue.start()
    log.info("Servidor listo en http://%s:%d (engine=%s)", HOST, PORT, engine.name)


@app.get("/health")
async def health() -> dict:
    assert _queue is not None
    return {"status": "ok", "engine": _queue.engine.name, "queue_size": _queue.queue.qsize()}


@app.post("/speak", status_code=202)
async def speak(req: SpeakRequest) -> dict:
    if _queue is None:
        raise HTTPException(503, "Server not ready")
    result = await _queue.enqueue(req.text)
    return {"result": result, "text": req.text}


@app.post("/stop")
async def stop() -> dict:
    """Vacía la cola y silencia reproducción actual."""
    if _queue is None:
        return {"result": "not_ready"}
    while not _queue.queue.empty():
        try:
            _queue.queue.get_nowait()
            _queue.queue.task_done()
        except asyncio.QueueEmpty:
            break
    try:
        import sounddevice as sd  # type: ignore
        sd.stop()
    except Exception:
        pass
    return {"result": "stopped"}


if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
