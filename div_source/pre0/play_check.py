import sys
import pydub
from pydub import AudioSegment
from pydub.playback import play

wavFile = r"C:\pycharm\Task_1st\RecordedData\A\A_VoiceRange_up.wav"
sound = AudioSegment.from_file(wavFile, format="wav")

try:
    print("再生中")
    play(sound)
except KeyboardInterrupt:
    print("再生が中断されました。")
finally:
    # 終了コードを0に設定して終了
    import sys
    sys.exit(0)
