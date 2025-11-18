import numpy as np
import re

def NoteToHz(note: str) -> float:  # 型アノテーション使ってるかも
    # 基準音とその周波数
    base_note = "A4"
    base_frequency = 440.0
    # 音階と半音の対応
    note_semitones = {
        "C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3,
        "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2
    }
    # 音階とオクターブを分離
    match = re.match(r"([A-G]#?)(-?\d+)", note)
    if not match:
        raise ValueError("Invalid note format. Example format: 'A4', 'C#5', 'D#-1'.")
    note_part, octave = match.groups()
    octave = int(octave)
    # 半音の差を計算
    semitone_diff = note_semitones[note_part] + (octave - 4) * 12
    # 周波数の計算
    frequency = base_frequency * (2 ** (semitone_diff / 12))
    return frequency


# 周波数をセントに変換する関数
def HzToCent(frequency, reference=440.0):
    return 1200 * np.log2(frequency / reference)


# セントを音階名に変換する関数
def CentToNote(cent_value, reference=440.0):
    pitch_classes = {
        -9: "C", -8: "C#", -7: "D", -6: "D#", -5: "E", -4: "F", -3: "F#",
        -2: "G", -1: "G#", 0: "A", 1: "A#", 2: "B"
    }

    if np.isnan(cent_value):
        return ""

    # 基準音A4からのセント差を半音数に変換
    semitone_diff = round(cent_value / 100)

    # 音階名とオクターブを計算
    note_remainder = (semitone_diff % 12) # 余りを出す
    note_index = note_remainder if note_remainder < 3 else note_remainder - 12 # pitch_classesに合うようにする
    octave_offset = ((semitone_diff + 9) // 12) + 4  # オクターブ計算

    return f"{pitch_classes[note_index]}{octave_offset}"