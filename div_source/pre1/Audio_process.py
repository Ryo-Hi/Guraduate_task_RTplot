import sys
from time import sleep

import pyaudio
import numpy as np
import time
from concurrent.futures import ThreadPoolExecutor
import wave
import keyboard
import Hzmusic as Mz
import os


class AudioProcessBase:
    """
    オーディオ処理の基底クラス。

    Attributes:
        sampling_rate (int): サンプリングレート。
        volume (float): 音量。
        bpm (int): BPM (1分間の拍数)。
        beats_per_measure (int): 1小節あたりの拍数。
        p1 (pyaudio.PyAudio): PyAudioインスタンス1。
        p2 (pyaudio.PyAudio): PyAudioインスタンス2。
    """

    def __init__(self, sampling_rate=44100, volume=0.5, bpm=120, beats_per_measure=4):
        """
        AudioProcessBaseのコンストラクタ。

        Args:
            sampling_rate (int): サンプリングレート。
            volume (float): 音量。
            bpm (int): BPM (1分間の拍数)。
            beats_per_measure (int): 1小節あたりの拍数。
        """
        self.sampling_rate = sampling_rate
        self.volume = volume
        self.bpm = bpm
        self.beats_per_measure = beats_per_measure
        self.p1 = pyaudio.PyAudio()
        self.p2 = pyaudio.PyAudio()

    def beep_generator(self, frequency, duration, fade_duration):
        """
        ビープ音を生成する。

        Args:
            frequency (float): ビープ音の周波数。
            duration (float): ビープ音の再生時間（秒）。
            fade_duration (float): フェードアウト時間（秒）。

        Returns:
            numpy.ndarray: 生成されたビープ音データ。
        """
        times = np.linspace(0, duration, int(self.sampling_rate * duration), endpoint=False)
        decay = np.exp(-100 * times)
        samples = (decay * np.sin(2 * np.pi * frequency * times)).astype(np.float32)
        fade_out_samples = int(self.sampling_rate * fade_duration)
        if fade_out_samples > 0:
            fade_out = np.sin(np.linspace(np.pi / 2, 0, fade_out_samples)) ** 2
            samples[-fade_out_samples:] *= fade_out
        return (self.volume * samples).astype(np.float32)

    def play_beep(self, beep_sound):
        """
        ビープ音を再生する。

        Args:
            beep_sound (numpy.ndarray): 再生するビープ音データ。
        """
        stream = self.p1.open(format=pyaudio.paFloat32, channels=1, rate=self.sampling_rate, output=True)
        try:
            stream.write(beep_sound.tobytes())
        finally:
            stream.stop_stream()
            stream.close()

    def start_metronome(self, beep_frequency, measure_num):
        """
        メトロノームを開始する。

        Args:
            beep_frequency (float): メトロノームの基準周波数。
            measure_num (int): 再生する小節数。
        """
        beat_interval = 60.0 / self.bpm
        beep_sound1 = self.beep_generator(beep_frequency, 0.1, 0.03)
        beep_sound2 = self.beep_generator(beep_frequency * 2, 0.1, 0.03)
        with ThreadPoolExecutor() as executor:
            for i in range(measure_num * self.beats_per_measure):
                start_time = time.time()
                beep_sound = beep_sound2 if i % self.beats_per_measure == 0 else beep_sound1
                executor.submit(self.play_beep, beep_sound)
                time.sleep(max(0.0, beat_interval - (time.time() - start_time)))


class PitchRecorder(AudioProcessBase):
    """
    単音変化の録音を行うクラス。

    Attributes:
        name (str): ユーザー名。
        set_list_num (int): セットリスト番号。
        record_num (int): レコード番号
        output_dir (str): 録音データの保存先ディレクトリ。
    """

    def __init__(self, name, set_list_num, sampling_rate=44100, volume=0.5, bpm=120,
                 beats_per_measure=4):
        """
        PitchRecorderのコンストラクタ。

        Args:
            name (str): ユーザー名。
            set_list_num (int): セットリスト番号。
            sampling_rate (int): サンプリングレート。
            volume (float): 音量。
            bpm (int): BPM (1分間の拍数)。
            beats_per_measure (int): 1小節あたりの拍数。
        """
        super().__init__(sampling_rate, volume, bpm, beats_per_measure)
        self.name = name
        self.set_list_num = set_list_num
        self.record_num = None
        self.experiment_num = None
        self.output_dir = None

    def set_dir(self, record_num, experiment_num):
        """
        録音データの保存先ディレクトリを生成(output_dir)

        Args:
            record_num (int): レコード番号。
            experiment_num (str): 実験番号
        """
        self.record_num = record_num
        self.experiment_num = experiment_num
        self.output_dir = f'./RecordedData/{self.name}/{self.experiment_num}/{self.name}_PitchRecord_{self.set_list_num}_{self.record_num}.wav'

    def record(self, measure_num):
        """
        設定した小節数分録音を行う。

        Args:
            measure_num (int): 録音する小節数。
        """
        record_duration = 60 / self.bpm * self.beats_per_measure * measure_num
        frames = []
        chunk = 1024
        stream = self.p1.open(format=pyaudio.paInt16, channels=1, rate=self.sampling_rate, input=True,
                              frames_per_buffer=chunk)
        for _ in range(0, int(self.sampling_rate / chunk * record_duration)):
            frames.append(stream.read(chunk))
        stream.stop_stream()
        stream.close()
        os.makedirs(os.path.dirname(self.output_dir), exist_ok=True)
        with wave.open(self.output_dir, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(self.p1.get_sample_size(pyaudio.paInt16))
            wf.setframerate(self.sampling_rate)
            wf.writeframes(b''.join(frames))


class PitchPlayer(AudioProcessBase):
    """
    単音変化の再生を行うクラス。

    Attributes:
        note_set (list of str): 再生する音階のリスト。
    """

    def __init__(self, note_set, sampling_rate=44100, volume=0.5, bpm=120, beats_per_measure=4):
        """
        PitchPlayerのコンストラクタ。

        Args:
            note_set (list of str): 再生する音階のリスト。
            sampling_rate (int): サンプリングレート。
            volume (float): 音量。
            bpm (int): BPM (1分間の拍数)。
            beats_per_measure (int): 1小節あたりの拍数。
        """
        super().__init__(sampling_rate, volume, bpm, beats_per_measure)
        self.note_set = note_set

    def play_notes(self):
        """
        音階リストを再生する。
        """
        play_length = 60 / self.bpm * self.beats_per_measure
        t = np.arange(self.sampling_rate * play_length) / self.sampling_rate
        stream = self.p2.open(format=pyaudio.paFloat32, channels=1, rate=self.sampling_rate, output=True)
        phi = 0
        for note in self.note_set:
            f = Mz.NoteToHz(note)
            theta = 2 * np.pi * f * t + phi
            y = self.volume * np.sin(theta)
            stream.write(y.astype(np.float32).tobytes())
            phi = theta[-1] % (2 * np.pi)
        stream.stop_stream()
        stream.close()


class VoiceRangeChecker(AudioProcessBase):
    """
    声域チェックを行うクラス。

    Attributes:
        name (str): ユーザー名。
        mode (str): チェックモード。
        record_num (int): 実験番号。
        output_dir (str): 録音データの保存先ディレクトリ。
    """

    def __init__(self, name, mode, sampling_rate=44100):
        """
        VoiceRangeCheckerのコンストラクタ。

        Args:
            name (str): ユーザー名。
            mode (str): チェックモード。
            record_num (int): レコード番号。
            sampling_rate (int): サンプリングレート。
        """
        super().__init__(sampling_rate)
        self.name = name
        self.mode = mode
        self.record_num = None
        self.output_dir = None

    def set_dir(self, record_num, experiment_num):
        """
        録音データの保存先ディレクトリを生成(output_dir)

        Args:
            record_num (int): レコード番号。
            experiment_num (str): 実験番号
        """
        self.record_num = record_num
        self.experiment_num = experiment_num
        self.output_dir = f'./RecordedData/{self.name}/{self.experiment_num}/{self.name}_VoiceRange_{self.mode}_{self.record_num}.wav'

    def record_voice_range(self, duration=10):
        """
        指定した秒数分の声域チェックを録音する。

        Args:
            duration (int): 録音する時間（秒）。
        """
        frames = []
        chunk = 1024
        stream = self.p1.open(format=pyaudio.paInt16, channels=1, rate=self.sampling_rate, input=True,
                              frames_per_buffer=chunk)
        for _ in range(0, int(self.sampling_rate / chunk * duration)):
            frames.append(stream.read(chunk))
        stream.stop_stream()
        stream.close()
        os.makedirs(os.path.dirname(self.output_dir), exist_ok=True)
        with wave.open(self.output_dir, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(self.p1.get_sample_size(pyaudio.paInt16))
            wf.setframerate(self.sampling_rate)
            wf.writeframes(b''.join(frames))


class Implementer:
    """
    マルチスレッドを使用してタスクを実行するクラス。

    Attributes:
        recorder (PitchRecorder): 録音を行うオブジェクト。
        player (PitchPlayer): 再生を行うオブジェクト。
        metronome_frequency (float): メトロノームの基準周波数。
    """

    def __init__(self, recorder, player, metronome_frequency):
        """
        Implementerクラスのコンストラクタ。

        Args:
            recorder (PitchRecorder): 録音を行うオブジェクト。
            player (PitchPlayer): 再生を行うオブジェクト。
            metronome_frequency (float): メトロノームの基準周波数。
        """
        self.recorder = recorder
        self.player = player
        self.metronome_frequency = metronome_frequency

    def execute(self, cmd, measure_num):
        """
        指定されたコマンドに基づいてタスクを実行する。

        Args:
            cmd (str): 実行するコマンド。'Pitch_record'または'Pitch_play'を指定。
            measure_num (int): 実行する小節数。
        """
        if cmd == 'Pitch_record':
            with ThreadPoolExecutor(max_workers=2) as executor:
                executor.submit(self.recorder.record, measure_num)
                executor.submit(self.recorder.start_metronome, self.metronome_frequency, measure_num)
        elif cmd == 'Pitch_play':
            with ThreadPoolExecutor(max_workers=2) as executor:
                executor.submit(self.player.play_notes)
                executor.submit(self.player.start_metronome, self.metronome_frequency, measure_num)


def run_task(task_cmd, username=None, note_set=None, note_name=None, mode=None, experiment_num=None):
    """
    指定されたタスクを実行する。

    Args:
        task_cmd (str): 実行するタスクのコマンド。
            - 'record_voice_range': 声域チェックを実行。
            - 'pitch_play': 単音変化の再生を実行。
            - 'pitch_record': 単音変化の録音を実行。
        username (str, optional): ユーザー名。録音時に必要。
        note_set (list of str, optional): 再生する音のリスト。再生時に必要。
        note_name (str, optional): 音階名。録音時に必要。
        mode (str, optional): 声域チェックのモード。声域チェック時に必要。
        exp (str): 実験番号

    Raises:
        SystemExit: 不正なコマンドが渡された場合にプログラムを終了。
    """
    metronome_frequency = 1000
    record_num = 0  # レコード番号の初期値を設定

    def wait_for_space_and_execute(start_message, action, instance=None):
        """
        スペースキーでタスクを開始し、エンターキーで終了する。

        Args:
            start_message (str): タスク開始時のメッセージ。
            action (function): 実行するアクション。
            instance (): 実行するアクションのインスタンス
        """
        nonlocal record_num  # グローバルではなくnonlocalを使用
        print(f"Task of {start_message}")
        print("スペースキーで開始、エンターキーで終了します。")
        while True:
            if keyboard.is_pressed("space"):
                print(f"\n{start_message}を開始します...")
                if start_message == 'VoiceRange' or start_message == "Pitch_record":
                    record_num += 1  # experiment_numをインクリメント
                    print(f'record_num: {record_num}')
                    countdown()
                    if instance:
                        instance.set_dir(record_num, experiment_num)  # インスタンスにexperiment_numを反映
                action()
                print("\nすべての処理が終了しました。")

                while keyboard.is_pressed("space"):
                    time.sleep(0.1)

            elif keyboard.is_pressed("enter"):
                print("\nプログラムを終了します。")
                break

    def countdown(seconds=3):
        """
        カウントダウンを実行する。
        """
        for i in range(seconds, 0, -1):
            print(i)
            time.sleep(1)

    if task_cmd == 'record_voice_range':
        voice_checker = VoiceRangeChecker(username, mode)
        wait_for_space_and_execute("VoiceRange", voice_checker.record_voice_range, voice_checker)

    elif task_cmd == 'pitch_play':
        player = PitchPlayer(note_set)
        implementer = Implementer(None, player, metronome_frequency)
        wait_for_space_and_execute("Pitch_play", lambda: implementer.execute('Pitch_play', len(note_set)))

    elif task_cmd == 'pitch_record':
        recorder = PitchRecorder(username, note_name)
        implementer = Implementer(recorder, None, metronome_frequency)
        wait_for_space_and_execute("Pitch_record", lambda: implementer.execute('Pitch_record', len(note_set)), recorder)

    else:
        print(f'task selection error from Audio_process')
        sys.exit(1)


if __name__ == '__main__':
    task_num = 1
    task_num = 'record_voice_range' if task_num == 1 else 'pitch_play' if task_num == 2 else 'pitch_record'
    run_task(task_num)
