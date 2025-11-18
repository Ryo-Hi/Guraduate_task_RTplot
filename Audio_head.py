import sys
import pyaudio
import numpy as np
import time
import wave
import Hzmusic as Mz
import os


def record_audio(WAVE_OUTPUT_DIR):
    CHUNK = 1024
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    RATE = 44100
    RECORD_SECONDS = 4
    frames = []
    p = pyaudio.PyAudio()
    stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, input=True, frames_per_buffer=CHUNK)
    print("* recording")

    for _ in range(int(RATE / CHUNK * RECORD_SECONDS)):
        frames.append(stream.read(CHUNK))
    stream.stop_stream()
    stream.close()

    os.makedirs(os.path.dirname(WAVE_OUTPUT_DIR), exist_ok=True)
    with wave.open(WAVE_OUTPUT_DIR, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(p.get_sample_size(pyaudio.paInt16))
        wf.setframerate(RATE)
        wf.writeframes(b''.join(frames))
    p.terminate()


def set_dir(state):
    to_str = [str(i) for i in state]
    return '_'.join(to_str) + '.wav'

def play_audio(note):
    DURATION_SECONDS = 2
    RATE = 44100
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=RATE, output=True, frames_per_buffer=RATE)

    t = np.linspace(0, DURATION_SECONDS, RATE * DURATION_SECONDS)
    f = Mz.NoteToHz(note)
    y = np.sin(2*np.pi*f*t)
    stream.write((y*32767).astype(np.int16).tobytes())

    stream.stop_stream()
    stream.close()
    p.terminate()