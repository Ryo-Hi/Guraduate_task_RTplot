import sys
import pyaudio
import numpy as np
import time
from concurrent.futures import ThreadPoolExecutor
import wave
import keyboard
import Hzmusic as Mz
import os

'''↓↓↓ここを設定↓↓↓'''
# 1.被験者の名前
name = 'A'
# 2.セットリストの選択
setListNum = 'u1'  # (u or d) and (1~3)
# 3.モード選択
mode = 'u'  # u:up or d:down
'''↑↑↑ここを設定↑↑↑'''

# 音階セットリスト
g_noteSetList_u1 = ['F3', 'F#3']
g_noteSetList_u2 = ['F3', 'A3']
g_noteSetList_u3 = ['F3', 'C4']
g_noteSetList_d1 = ['C4', 'B3']
g_noteSetList_d2 = ['C4', 'A3']
g_noteSetList_d3 = ['C4', 'F3']

'''↓↓↓ここを設定↓↓↓'''
g_noteSetList = g_noteSetList_u1
'''↑↑↑ここを設定↑↑↑'''

# 個別の設定
g_soundFrequency = 1000.0  # メトロノームの音の周波数 (Hz)

# サンプルレート、音の周波数、BPM, 小節の設定
g_samplingRate = 44100  # サンプルレート a
g_signalVolume = 0.5 # 音量
g_BPM = 120  # bpm
g_beatsPerMeasure = 4  # 拍子の設定
g_measure = len(g_noteSetList_u1)  # 小節の数


# メトロノームのサウンドを生成する関数
def BeepGenerator(f, signal_duration, volume, sample_rate, fade_duration):
    times = np.linspace(0, signal_duration, int(sample_rate * signal_duration), endpoint=False)
    decay = np.exp(-100 * times)  # 減衰
    samples = (decay * np.sin(2 * np.pi * f * times)).astype(np.float32)

    fade_out_samples = int(sample_rate * fade_duration)
    if fade_out_samples > 0:
        fade_out = np.sin(np.linspace(np.pi / 2, 0, fade_out_samples)) ** 2
        samples[-fade_out_samples:] *= fade_out

    return (volume * samples).astype(np.float32)


# サウンドデータを再生する関数
def BeepPlayer(beep_sound, sr, p):
    # 各ビープ音の再生に独立したストリームを使用
    stream = p.open(format=pyaudio.paFloat32,
                    channels=1,
                    rate=sr,
                    output=True)
    try:
        stream.write(beep_sound.tobytes())
    finally:
        stream.stop_stream()
        stream.close()


# メトロノームの実行関数
def Metronome(BeepFrequency, BeepVolume, BPM, BeatsInMeasure, MeasureNum, sr, p):
    beat_count = 0  # 拍数カウンタ
    signal_duration = 0.1  # ビープ音の再生時間[sec]
    fade_duration = 0.03  # ビープ音のフェードアウト区間[sec]
    beat_interval = 60.0 / BPM  # 1ビートの間隔[sed]

    beep_sound1 = BeepGenerator(BeepFrequency, BeepVolume, signal_duration, sr, fade_duration)  # 通常のビープ音
    beep_sound2 = BeepGenerator(BeepFrequency * 2, BeepVolume, signal_duration, sr, fade_duration)  # 強調ビープ音

    # プログラム終了時にPyAudioを終了
    import atexit
    atexit.register(lambda: p.terminate())

    with ThreadPoolExecutor() as executor:  # 最大2スレッド
        try:
            for _ in range(MeasureNum * BeatsInMeasure):
                start_time = time.time()
                beep_sound = beep_sound2 if beat_count % BeatsInMeasure == 0 else beep_sound1
                beat_count += 1
                executor.submit(BeepPlayer, beep_sound, sr, p)  # 非同期でビープ音を再生
                end_time = time.time()
                time.sleep(beat_interval - (end_time - start_time))  # 次のビートまで待機
        except KeyboardInterrupt:
            sys.exit()


def Recoder(BPM, BeatsInMeasure, MeasureNum, sr, p):
    record_duration = 60 / BPM * BeatsInMeasure * MeasureNum  # 録音時間の計算
    frames = []  # 録音データを保存するリスト
    CHUNK = 1024

    # ストリームの生成
    p.stream = p.open(format=pyaudio.paInt16,
                      channels=1,
                      rate=sr,
                      input=True,
                      frames_per_buffer=CHUNK)

    # 設定した時間だけ録音
    for _ in range(0, int(sr / CHUNK * record_duration)):
        data = p.stream.read(CHUNK)
        frames.append(data)

    print("Recording finished.")

    # ストリームを停止し、閉じる
    p.stream.stop_stream()
    p.stream.close()

    # 出力結果のパス
    OutputDir = f'./RecordedData/{name}/{name}_{setListNum}'

    # 録音データをWAVファイルに保存
    with wave.open(OutputDir, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(p.get_sample_size(pyaudio.paInt16))  # サンプル幅を16ビットに設定
        wf.setframerate(sr)
        wf.writeframes(b''.join(frames))

    # pyaudioとストリームを閉じる
    p.stream.stop_stream()
    p.stream.close()

# 単音変化提示の関数
def Player(SoundVolume, NoteSetList, BPM, BeatsInMeasure, sr, p):
    phi = 0  # 初期位相[rad]
    play_length = 60 / BPM * BeatsInMeasure  # 1音あたりの再生時間[sec]

    p.stream = p.open(format=pyaudio.paFloat32,
                      channels=1,
                      rate=sr,
                      output=True)

    # サンプル点(一秒間をサンプリングレートで分割した時刻配列(公差がサンプリング周期の等差数列))
    t = np.arange(sr * play_length) / sr
    # セットリストに従って再生
    for f in [Mz.NoteToHz(note) for note in NoteSetList]:
        # 正弦波の生成(位相の関数→正弦波の順番で生成)
        theta = 2 * np.pi * f * t + phi
        y = SoundVolume * np.sin(theta)
        # 再生処理
        p.stream.write(y.astype(np.float32).tobytes())
        # 初期位相の更新
        phi = theta[-1] % (2 * np.pi)
    # pyaudioとストリームを閉じる
    p.stream.stop_stream()
    p.stream.close()
    p.terminate()


# 声域チェック
def CheckVoice(record_duration, sr):
    frames = []  # 録音データを保存するリスト
    CHUNK = 1024

    # 出力結果のディレクトリ作成
    output_dir = '../../RecordedData'
    VoiceRangeDir = f'{output_dir}/{name}'
    if not os.path.exists(VoiceRangeDir):
        os.makedirs(VoiceRangeDir)

    print("Recording...")

    # ストリームの生成
    p = pyaudio.PyAudio()
    p.stream = p.open(format=pyaudio.paInt16,
                      channels=1,
                      rate=sr,
                      input=True,
                      frames_per_buffer=CHUNK)

    # 設定した時間だけ録音
    start_time = time.time()
    for _ in range(0, int(sr / CHUNK * record_duration)):
        data = p.stream.read(CHUNK)
        frames.append(data)

    print("Recording finished.")

    # ストリームを停止し、閉じる
    p.stream.stop_stream()
    p.stream.close()

    # 録音データをWAVファイルに保存
    WaveFileName = f'{VoiceRangeDir}/{name}_VoiceRange_{mode}.wav'
    with wave.open(WaveFileName, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(p.get_sample_size(pyaudio.paInt16))  # サンプル幅を16ビットに設定
        wf.setframerate(sr)
        wf.writeframes(b''.join(frames))

    # pyaudioとストリームを閉じる
    p.stream.stop_stream()
    p.stream.close()


def Implement(cmd):
    # pyaudio定義+ストリーム開始
    p1 = pyaudio.PyAudio()
    p2 = pyaudio.PyAudio()

    # 命令にしたがって提示タスクか録音タスクどちらを実行するか制御
    if cmd == 'Pitch_record':
        with ThreadPoolExecutor(max_workers=2) as E:
            E.submit(Recoder, g_BPM, g_beatsPerMeasure, g_measure, g_samplingRate, p1)
            E.submit(Metronome, g_soundFrequency, g_signalVolume, g_BPM, g_beatsPerMeasure, g_measure, g_samplingRate, p2)
    elif cmd == 'Pitch_play':
        with ThreadPoolExecutor(max_workers=2) as E:
            E.submit(Player, g_signalVolume, g_noteSetList, g_BPM, g_beatsPerMeasure, g_samplingRate, p1)
            E.submit(Metronome, g_soundFrequency, g_signalVolume, g_BPM, g_beatsPerMeasure, g_measure, g_samplingRate, p2)


def Pitch_record():
    impl_cmd = 'Pitch_record'

    print("スペースキーで録音、エンターキーで終了します。")
    while True:
        # スペースキーの入力待機
        if keyboard.is_pressed("space"):
            for i in range(3, 0, -1):
                print(i)
                time.sleep(1)
            print("\n録音中...")
            Implement(impl_cmd)
            print("\n録音が終了しました。スペースキーで再生、エンターキーで終了できます。")

            # スペースキーが離されるのを待機してからループに戻る
            while keyboard.is_pressed("space"):
                time.sleep(0.1)

        # エンターキーでプログラム終了
        elif keyboard.is_pressed("enter"):
            print("\nプログラムを終了します。")
            break

def Pitch_play():
    impl_cmd = 'Pitch_play'

    print("スペースキーで音を再生、エンターキーで終了します。")

    while True:
        # スペースキーの入力待機
        if keyboard.is_pressed("space"):
            print("\n音再生中...")
            Implement(impl_cmd)
            print("\n再生が終了しました。スペースキーで再生、エンターキーで終了できます。")

            # スペースキーが離されるのを待機してからループに戻る
            while keyboard.is_pressed("space"):
                time.sleep(0.1)

        # エンターキーでプログラム終了
        elif keyboard.is_pressed("enter"):
            print("\nプログラムを終了します。")
            break


def Voice_renge():
    record_duration = 10; sr = 44100
    CheckVoice(record_duration, sr)

if __name__=='__main__':
    Pitch_play()