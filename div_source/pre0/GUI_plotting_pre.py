# プロット関係のライブラリ
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
import pyqtgraph.exporters

# 音楽，信号処理まわりのライブラリ
import numpy as np
import MPM
import Hzmusic as Mz
from pyfftw.interfaces.numpy_fft import fft, ifft

# python標準ライブラリ
import sys
import time
import os
import threading

# 音声関係のライブラリ
import pyaudio

# キーイベント
import keyboard

# 音階セットリスト
g_noteSetList_u1 = ['F3', 'F#3']
g_noteSetList_u2 = ['F3', 'A3']
g_noteSetList_u3 = ['F3', 'C4']
g_noteSetList_d1 = ['F4', 'E4']
g_noteSetList_d2 = ['F4', 'D4']
g_noteSetList_d3 = ['F4', 'A#3']

'''↓↓↓ここを設定↓↓↓'''
# 命令
cmd = 'FeedBack'  # PitchConform or FeedBackGUI_plotting.py
# セットリスト
g_noteSetList = g_noteSetList_u2
# モード
mode = 'd'  # u:up or d:down
# お手本
g_1stTargetNote = 'F3' if mode == 'u' else 'C4' if mode == 'd' else sys.exit(0)
g_centRangeWidth = 300
'''↑↑↑ここを設定↑↑↑'''


# ticks用配列，セントから音階名に変換
def create_pitch_ticks():
    """音階の目盛りを生成してセント単位に対応させる"""
    pitch_labels = []
    base_frequency = 440.0  # A4 = 440Hzを基準
    reference_cent = Mz.HzToCent(base_frequency)  # A4を基準に0セント

    for note in range(-2400, 2400, 100):  # 範囲と刻みを調整（例: C3-C6範囲で表示)
        cent_value = reference_cent + note
        pitch_name = Mz.CentToNote(cent_value)
        pitch_labels.append((cent_value, pitch_name))

    return pitch_labels


# 実行関数
def start_gui(task_cmd):
    app = QtGui.QGuiApplication
    if task_cmd == 'GUIPitchConfirm':
        plot_window = GUIPitchConfirm()
    elif task_cmd == 'GUIVisualFeedBack':
        plot_window = GUIFeedBack()
    else:
        print('error: GUI_plotting start_gui')
        sys.exit(1)
    if (sys.flags.interactive != 1) or not hasattr(QtCore, 'PYQT_VERSION'):
        app.exec()
        plot_window.stream.stop_stream()
        plot_window.stream.close()
        plot_window.audio.terminate()


# pyqtgraphの縦軸のtick(目盛り)を任意の配列に変えるためのクラス
class PitchAxis(pg.AxisItem):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def tickStrings(self, values, scale, spacing):
        # セント値を音階名に変換する
        return [Mz.CentToNote(v) for v in values]


# プロット系GUIの基底クラス
class PlotWindow:
    def __init__(self):
        # 背景の設定
        pg.setConfigOption('background', 'k')  # 背景を白に設定
        pg.setConfigOption('foreground', 'w')  # フォアグラウンド（文字や軸）を黒に設定

        # ウィンドウオブジェクト生成
        self.win = pg.GraphicsLayoutWidget(show=True)

        # プロットオブジェクト(基本周波数表示)
        pitch_axis = PitchAxis(orientation='left')
        self.plt_pitch = self.win.addPlot(axisItems={'left': pitch_axis})  # プロットオブジェクト(基本周波数)
        self.plt_pitch.setLabel("bottom", "Time [sec]")
        self.plt_pitch.setLabel("left", "Frequency [Hz]")
        self.curve = self.plt_pitch.plot(pen=pg.mkPen('m', width=5))  # プロットデータ(基本周波数)を入れる場所

        # プロットオブジェクト(FFT表示)
        self.plt_fft = self.win.addPlot()
        self.plt_fft.setLabel("bottom", "Time [sec]")
        self.plt_fft.setLabel("left", "Frequency [Hz]")
        self.plt_fft.setYRange(0, 100)
        self.plt_fft.setXRange(0, 2000)

        # マイクインプット設定(Pyaudio周り)
        self.CHUNK = 1024  # 1度に読み取る音声のデータ幅
        self.RATE = 44100  # サンプリング周波数
        self.audio = pyaudio.PyAudio()
        self.stream = self.audio.open(format=pyaudio.paFloat32,
                                      channels=1,
                                      rate=self.RATE,
                                      input=True,
                                      frames_per_buffer=self.CHUNK)
        #  pyaudio.PyAudio().openした時点で音声データがストリームにバッファリングされる
        #  ストリームへのバッファリングは他プログラムとは独立したプロセスとして実行される

        # アップデート時間設定
        self.update_seconds = 5  # 更新時間[ms]
        self.current_time_in_window = None
        self.timer = QtCore.QTimer()  # QTimerのインスタンス化
        self.timer.timeout.connect(self.update)  # update関数との紐づけ
        self.timer.start(self.update_seconds)  # 10msごとにupdateを呼び出し
        self.start_time = time.time()  # アプリ開始時の時間

        # 音声データの格納場所(基本周波数)
        self.stream_data = np.zeros(self.CHUNK)  # ストリームを格納する場所
        self.fdata = np.array([])  # 周波数成分を格納する場所
        self.time = np.array([])  # 時間を格納する場所
        self.max_time_window = 5

        # 音声データの格納場所(FFT)
        self.axis = np.fft.fftfreq(len(self.stream_data), d=1.0 / self.RATE)  # 周波数軸設定
        self.fft_data = None  # fft結果格納

        # もろもろの閾値設定
        self.energy_threshold = 0.0005  # エネルギーしきい値
        self.amplitude_threshold = 0.0005  # 振幅しきい値

        # self.win.keyPressEvent = self.keyPressEvent

    def update(self):
        # MPM関数を使って基本周波数を計算
        # self.stream_data = self.AudioInput()
        self.stream_data = np.append(self.stream_data, self.AudioInput())
        if len(self.stream_data) / 1024 > 5:
            self.stream_data = self.stream_data[1024:]
        if self.is_signal_strong(self.stream_data, self.amplitude_threshold, self.energy_threshold):
            f0 = MPM.calc_f0(self.stream_data, self.RATE)
            f0 = Mz.HzToCent(f0)
        else:
            f0 = np.nan

        # 経過時間を計算（トリガがかかるとリセット）
        total_elapsed_time = time.time() - self.start_time

        # numpy配列に新しいデータを追加
        self.fdata = np.append(self.fdata, f0)
        self.time = np.append(self.time, total_elapsed_time)

        # 古いデータを削除して、表示範囲を時間ウィンドウ内に保つ
        valid_idx = self.time >= total_elapsed_time - self.max_time_window
        self.fdata = self.fdata[valid_idx]
        self.time = self.time[valid_idx]

        # プロットを更新(基本周波数)
        self.curve.setData(self.time, self.fdata)

        # プロットを更新(FFTの方)
        self.fft_data = self.FFT_AMP(self.stream_data)
        self.axis = np.fft.fftfreq(len(self.stream_data), d=1.0 / self.RATE)
        self.plt_fft.plot(x=self.axis[:self.CHUNK // 2], y=self.fft_data[:self.CHUNK // 2], clear=True, pen='y')

    def AudioInput(self):
        ret = self.stream.read(self.CHUNK)  # 音声の読み取り(バイナリ) CHUNKが大きいとここで時間かかる
        ret = np.frombuffer(ret, dtype="float32")  # バイナリ → 数値(int16)に変換 32768.0=2^16で割ってるのは正規化
        return ret

    def FFT_AMP(self, data):
        data = np.hamming(len(data)) * data
        # data = np.fft.fft(data) # numpyのfft
        data = fft(data)  # pyfftのfft
        data = np.abs(data)
        return data

    def compute_energy(self, signal):
        return np.mean(signal ** 2)

    def is_signal_strong(self, signal, amplitude_threshold, energy_threshold):
        if np.max(np.abs(signal)) < amplitude_threshold:
            return False
        if self.compute_energy(signal) < energy_threshold:
            return False
        return True

    def keyPressEvent(self, event):
        """スペースキーが押されたらグラフをSVG形式で保存"""
        if event.key() == QtCore.Qt.Key_Space:
            self.save_svg()

    def save_svg(self):
        """グラフをSVG形式で保存する"""
        exporter = pg.exporters.SVGExporter(self.plt_pitch)  # プロットをSVGとしてエクスポート
        filename = os.path.join(os.getcwd(), "plot_export.svg")  # カレントディレクトリに保存
        exporter.export(filename)
        print(f"グラフを {filename} に保存しました。")


# Pitchの確認時
class GUIPitchConfirm(PlotWindow):
    def __init__(self):
        super().__init__()
        # 音程バーの設定
        self.plt_pitch.setYRange(Mz.HzToCent(Mz.NoteToHz(g_1stTargetNote)) - g_centRangeWidth,
                                 Mz.HzToCent(Mz.NoteToHz(g_1stTargetNote)) + g_centRangeWidth)  # y軸のset
        self.target = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(g_1stTargetNote)), angle=0,
                                      pen=pg.mkPen('r', width=1))
        self.plt_pitch.addItem(self.target)

        # 音声再生用の独立したPyAudioインスタンスとパラメータ
        self.sound_pyaudio = pyaudio.PyAudio()
        self.stop_event = threading.Event()  # 音声再生制御用のイベント
        self.sound_thread = None  # 音声再生スレッド
        self.frequency = Mz.NoteToHz(g_1stTargetNote)  # 再生する音の周波数
        self.amplitude = 0.5
        self.fs = 44100
        # QTimerでエンターキーの状態を監視
        self.key_timer = QtCore.QTimer()
        self.key_timer.timeout.connect(self.check_key_press)
        self.key_timer.start(50)  # 50msごとにチェック

        # スレッドの非同期終了を確認するタイマー
        self.stop_check_timer = QtCore.QTimer()
        self.stop_check_timer.timeout.connect(self.check_thread_finished)

    def play_sound(self):
        """エンターキーが押されている間、途切れずに音を再生"""
        stream = self.sound_pyaudio.open(format=pyaudio.paFloat32, channels=1, rate=self.fs, output=True)
        t = 0
        try:
            while not self.stop_event.is_set():
                # 再生するサンプル数を少しずつ生成して再生
                t_values = np.arange(t, t + self.fs // 10) / self.fs
                t += self.fs // 10
                y = self.amplitude * np.sin(2 * np.pi * self.frequency * t_values)
                stream.write(y.astype(np.float32).tobytes())
        finally:
            stream.stop_stream()
            stream.close()

    def check_key_press(self):
        """エンターキーが押されているか確認し、押されている間は音を再生"""
        if keyboard.is_pressed("enter"):
            if self.sound_thread is None or not self.sound_thread.is_alive():
                # エンターキーが押されていて、スレッドが再生中でない場合のみ再生開始
                self.stop_event.clear()
                self.sound_thread = threading.Thread(target=self.play_sound)
                self.sound_thread.start()
        else:
            # エンターキーが離されたら再生停止
            if self.sound_thread and self.sound_thread.is_alive():
                self.stop_event.set()
                self.stop_check_timer.start(50)  # 50msごとにスレッドの終了を確認

    def check_thread_finished(self):
        """音声再生スレッドの終了を確認し、終了したらタイマーを停止"""
        if self.sound_thread and not self.sound_thread.is_alive():
            self.stop_check_timer.stop()  # スレッドが終了したらタイマーを停止

    def closeEvent(self, event):
        """ウィンドウを閉じるときにストリームとPyAudioを終了"""
        if self.sound_thread and self.sound_thread.is_alive():
            self.stop_event.set()
            self.sound_thread.join()
        self.sound_pyaudio.terminate()
        event.accept()


# 視覚フィードバック時
class GUIFeedBack(PlotWindow):
    def __init__(self):
        super().__init__()
        # 音程バーの設定
        self.target0 = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(g_noteSetList[0])), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.target1 = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(g_noteSetList[1])), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.plt_pitch.addItem(self.target0)
        self.plt_pitch.addItem(self.target1)


if __name__ == "__main__":
    app = QtGui.QGuiApplication
    plotwin = GUIPitchConfirm() if cmd == 'PitchConfirm' else GUIFeedBack() if cmd == 'FeedBack' else sys.exit(1)
    if (sys.flags.interactive != 1) or not hasattr(QtCore, 'PYQT_VERSION'):
        app.exec()
        plotwin.stream.stop_stream()
        plotwin.stream.close()
        plotwin.audio.terminate()
