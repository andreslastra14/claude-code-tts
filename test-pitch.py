"""Reproduce 5 muestras con distintos pitch para que el usuario elija."""
import asyncio
import io
import time

import edge_tts
import miniaudio
import numpy as np
import sounddevice as sd

VOICE = "es-CO-SalomeNeural"
RATE = "+25%"
PHRASE = "Hola Andrés, esta es la opción número {n}. Si te gusta este tono así lo dejamos."

PITCHES = [
    (1, "-12Hz", "más grave"),
    (2, "-6Hz", "ligeramente grave"),
    (3, "+0Hz", "neutra (la actual)"),
    (4, "+6Hz", "ligeramente aguda"),
    (5, "+12Hz", "más aguda"),
]


async def synth(text: str, pitch: str) -> bytes:
    comm = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=pitch)
    buf = io.BytesIO()
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    return buf.getvalue()


def play_mp3(data: bytes) -> None:
    decoded = miniaudio.decode(data)
    samples = np.frombuffer(decoded.samples, dtype=np.int16).astype(np.float32) / 32768.0
    if decoded.nchannels > 1:
        samples = samples.reshape(-1, decoded.nchannels)
    sd.play(samples, decoded.sample_rate)
    sd.wait()


async def main() -> None:
    for n, pitch, label in PITCHES:
        text = PHRASE.format(n=n)
        print(f"[{n}] pitch={pitch} ({label})")
        audio = await synth(text, pitch)
        play_mp3(audio)
        time.sleep(0.6)


if __name__ == "__main__":
    asyncio.run(main())
