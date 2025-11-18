# プロット関係のライブラリ
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
import pyqtgraph.exporters

# 音楽，信号処理まわりのライブラリ
import pyaudio
import numpy as np
import MPM
import Hzmusic as Mz
from pyfftw.interfaces.numpy_fft import fft, ifft

# python標準ライブラリ
import sys
import time
import os
import threading

# その他
from Agent import FreqAgent
import atexit

# キーイベント
import keyboard

g_centRangeWidth = 300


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
def start_gui(task_cmd, mode=None, note_set=None):
    app = QtGui.QGuiApplication
    if task_cmd == 'GUIPitchConfirm':
        plot_window = GUIPitchConfirm(mode)
    elif task_cmd == 'GUIVisualFeedBack':
        plot_window = GUIFeedBack(note_set)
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
        # pg.setConfigOption('background', 'k')  # 背景を白に設定
        # pg.setConfigOption('foreground', 'w')  # フォアグラウンド（文字や軸）を黒に設定

        # ウィンドウオブジェクト生成
        self.win = pg.GraphicsLayoutWidget(show=True)

        # 基本周波数表示プロットオブジェクト
        pitch_axis = PitchAxis(orientation='left')
        self.pitch_plot = self.win.addPlot(axisItems={'left': pitch_axis})  # プロットオブジェクト(基本周波数)
        self.pitch_plot.setLabel("bottom", "Time [sec]")
        self.pitch_plot.setLabel("left", "Frequency [Hz]")
        self.curve = self.pitch_plot.plot(pen=pg.mkPen('m', width=5))  # プロットデータ(基本周波数)を入れる場所
        self.curve_dyna = self.pitch_plot.plot(pen=pg.mkPen('g', width=3))  # プロットデータ(基本周波数)を入れる場所

        # # プロットオブジェクト(FFT表示)
        # self.fft_plot = self.win.addPlot()
        # self.fft_plot.setLabel("bottom", "Time [sec]")
        # self.fft_plot.setLabel("left", "Frequency [Hz]")
        # self.fft_plot.setYRange(0, 100)
        # self.fft_plot.setXRange(0, 2000)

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

        # 音声データの格納場所s
        self.freq_agent = FreqAgent(omega_n=2*np.pi*4, zeta=np.sqrt(2))
        self.buf_size = self.CHUNK*5  # バッファサイズ(チャンクの個数で指定)
        self.stream_buf = np.zeros(self.buf_size)  # ストリームを格納する場所
        self.fdata = np.array([])  # 基本周波数成分を格納する場所
        self.fdyna = np.array([])  # ダイナミクスを持たせた基本周波数
        self.time = np.array([])  # 時間を格納する場所
        self.max_time_window = 5  # 過去何秒前までデータをプロットするか
        self.isExist_dynamics = True

        # # 音声データの格納場所(FFT)
        # self.axis = np.fft.fftfreq(len(self.stream_buf), d=1.0 / self.RATE)  # 周波数軸設定
        # self.fft_data = None  # fft結果格納

        # もろもろの閾値設定
        self.energy_threshold = 0.0005  # エネルギーしきい値
        self.amplitude_threshold = 0.0005  # 振幅しきい値

        # csv保存するかどうか
        #atexit.register(self.save_data_on_exit)  # プログラム終了時に呼び出す関数を登録

        # self.win.keyPressEvent = self.keyPressEvent

    def update(self):
        # MPM関数を使って基本周波数を計算
        audio_buf = self.AudioInput()
        if self.buf_size > self.CHUNK:
            self.stream_buf[:self.buf_size - self.CHUNK] = self.stream_buf[self.CHUNK]
            self.stream_buf[self.buf_size - self.CHUNK:] = audio_buf
        else:
            self.stream_buf = audio_buf
        if self.is_signal_strong(self.stream_buf, self.amplitude_threshold, self.energy_threshold):
            f0 = MPM.calc_f0(self.stream_buf, self.RATE)
            f0 = Mz.HzToCent(f0)
        else:
            f0 = np.nan

        # 経過時間を計算（トリガがかかるとリセット）
        total_elapsed_time = time.time() - self.start_time

        # numpy配列に新しいデータを追加
        self.fdata = np.append(self.fdata, f0)
        self.time = np.append(self.time, total_elapsed_time)
        if self.isExist_dynamics:
            if len(self.time) > 1:
                self.freq_agent.calc_dynamics(self.time[-1]-self.time[-2], self.fdata[-1])
            else:
                self.freq_agent.calc_dynamics(self.time[-1], self.fdata[-1])
            self.fdyna = np.append(self.fdyna, self.freq_agent.f0)
        else:
            self.fdyna = self.fdata

        # 古いデータを削除して、表示範囲を時間ウィンドウ内に保つ
        valid_idx = self.time >= total_elapsed_time - self.max_time_window
        # self.fdata = self.fdata[valid_idx]
        # self.time = self.time[valid_idx]

        # プロットを更新(基本周波数)
        # self.curve.setData(self.time[valid_idx], self.fdata[valid_idx])
        self.curve_dyna.setData(self.time[valid_idx], self.fdyna[valid_idx])

        # # プロットを更新(FFTの方)
        # self.fft_data = self.FFT_AMP(self.stream_buf)
        # self.axis = np.fft.fftfreq(len(self.stream_buf), d=1.0 / self.RATE)
        # self.fft_plot.plot(x=self.axis[:self.CHUNK // 2], y=self.fft_data[:self.CHUNK // 2], clear=True, pen='y')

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
        exporter = pg.exporters.SVGExporter(self.pitch_plot)  # プロットをSVGとしてエクスポート
        filename = os.path.join(os.getcwd(), "plot_export.svg")  # カレントディレクトリに保存
        exporter.export(filename)
        print(f"グラフを {filename} に保存しました。")

    def save_data_on_exit(self, filename="output.csv"):
        """
        プログラム終了時に self.time と self.fdata を CSV に保存
        :param filename: 出力する CSV ファイルの名前 (デフォルト: "output.csv")
        """
        if len(self.time) == 0 or len(self.fdata) == 0:
            print("保存するデータがありません。")
            return

        try:
            import csv
            with open(filename, mode='w', newline='') as file:
                writer = csv.writer(file)
                writer.writerow(["Time (s)", "Frequency Data (Hz)"])  # ヘッダー行
                for t, f in zip(self.time, self.fdata):
                    writer.writerow([t, f])
            print(f"データを {filename} に保存しました。")
        except Exception as e:
            print(f"データ保存中にエラーが発生しました: {e}")


# Pitchの確認時
class GUIPitchConfirm(PlotWindow):
    def __init__(self, mode):
        super().__init__()
        # 音程バーの設定
        TargetNote = 'F3' if mode == 'up' else 'C4' if mode == 'down' else print('mode error: GUIPitchConfirm')
        self.pitch_plot.setYRange(Mz.HzToCent(Mz.NoteToHz(TargetNote)) - g_centRangeWidth,
                                  Mz.HzToCent(Mz.NoteToHz(TargetNote)) + g_centRangeWidth)  # y軸のset
        self.target = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(TargetNote)), angle=0,
                                      pen=pg.mkPen('r', width=1))
        self.pitch_plot.addItem(self.target)

        # 音声再生用の独立したPyAudioインスタンスとパラメータ
        self.sound_pyaudio = pyaudio.PyAudio()
        self.stop_event = threading.Event()  # 音声再生制御用のイベント
        self.sound_thread = None  # 音声再生スレッド
        self.frequency = Mz.NoteToHz(TargetNote)  # 再生する音の周波数
        self.amplitude = 0.5
        self.fs = 44100

        self.win.keyPressEvent = self.custom_keyPressEvent
        self.win.keyReleaseEvent = self.custom_keyReleaseEvent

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

    def custom_keyPressEvent(self, event):
        """キーが押されたときの処理"""
        if event.isAutoRepeat():
            return
        if event.key() == QtCore.Qt.Key_Return or event.key() == QtCore.Qt.Key_Enter:
            print("push")
            if self.sound_thread is None or not self.sound_thread.is_alive():
                # エンターキーが押されていて、スレッドが再生中でない場合のみ再生開始
                self.stop_event.clear()
                self.sound_thread = threading.Thread(target=self.play_sound)
                self.sound_thread.start()

    def custom_keyReleaseEvent(self, event):
        """キーが離されたときの処理"""
        if event.key() == QtCore.Qt.Key_Return or event.key() == QtCore.Qt.Key_Enter:
            if not event.isAutoRepeat():
                self.stop_event.set()
                # 非同期でスレッド終了を確認
                threading.Thread(target=self.async_wait_for_thread).start()

    def async_wait_for_thread(self):
        """非同期でスレッド終了を確認"""
        if self.sound_thread and self.sound_thread.is_alive():
            self.sound_thread.join()

    def __del__(self):
        """オブジェクトのデストラクタ"""
        self.cleanup_resources()

    def cleanup_resources(self):
        """リソースをクリーンアップ"""
        if self.sound_thread and self.sound_thread.is_alive():
            self.stop_event.set()
            self.sound_thread.join()
        self.sound_pyaudio.terminate()


# 視覚フィードバック時
class GUIFeedBack(PlotWindow):
    def __init__(self, note_set):
        super().__init__()
        # 音程バーの設定
        self.target0 = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(note_set[0])), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.target1 = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(note_set[1])), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.pitch_plot.addItem(self.target0)
        self.pitch_plot.addItem(self.target1)


class GUISinglePitch(PlotWindow):
    def __init__(self):
        super().__init__()
        # x軸の目盛りを非表示に設定
        # self.pitch_plot.getAxis('bottom').setTicks([])  # 目盛りのラベルを非表示
        self.pitch_plot.getAxis('bottom').setStyle(showValues=False)  # 値も非表示
        self.pitch_plot.getAxis('left').setStyle(showValues=False)

        # 初期音程バーの設定
        self.initial_bar_low = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz('C3')), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.initial_bar_high = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz('C4')), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.pitch_plot.addItem(self.initial_bar_low)
        self.pitch_plot.addItem(self.initial_bar_high)

        # Y軸の範囲を固定
        ymin = Mz.HzToCent(Mz.NoteToHz('C3'))-g_centRangeWidth
        ymax = Mz.HzToCent(Mz.NoteToHz('C4'))+g_centRangeWidth
        self.pitch_plot.setYRange(ymin, ymax)
        self.pitch_plot.vb.setLimits(yMin=ymin, yMax=ymax)

        # 初期化時に InfiniteLine を None に設定
        self.target = None

    def change_state(self, state):
        self._change_target(state[0])
        self.isExist_dynamics = state[1]
        self.freq_agent = FreqAgent(2*np.pi*state[2], state[3]) if state[1] else None

    def _change_target(self, note):
        ymin = Mz.HzToCent(Mz.NoteToHz(note)) - g_centRangeWidth
        ymax = Mz.HzToCent(Mz.NoteToHz(note)) + g_centRangeWidth
        self.pitch_plot.setYRange(ymin, ymax)
        self.pitch_plot.vb.setLimits(yMin=ymin, yMax=ymax)
        # 初期バーを消去
        if self.initial_bar_low is not None:
            self.pitch_plot.removeItem(self.initial_bar_low)
            self.pitch_plot.removeItem(self.initial_bar_high)
        # すでに InfiniteLine が存在している場合、それを削除
        if self.target is not None:
            self.pitch_plot.removeItem(self.target)

        # 新しい InfiniteLine を作成して追加
        self.target = pg.InfiniteLine(
            pos=Mz.HzToCent(Mz.NoteToHz(note)),
            angle=0,
            pen=pg.mkPen('r', width=1)
        )
        self.pitch_plot.addItem(self.target)


# 周波数速度の表示
class GUIVelocity(PlotWindow):
    def __init__(self, note_set):
        super().__init__()
        # プロットオブジェクト(周波数一回微分-微分回帰係数)
        pitch_axis = PitchAxis(orientation='bottom')
        self.plot_velocity = self.win.addPlot()
        self.plot_velocity.setLabel("bottom", "time [sec]")
        self.plot_velocity.setLabel("left", "Velocity [cent/Sa]")
        self.curve_velocity = self.plot_velocity.plot(pen=pg.mkPen('g', width=5))

        # # プロットオブジェクト(周波数一回微分-ただの微分)
        # pitch_axis = PitchAxis(orientation='bottom')
        # self.plot_velocity2 = self.win.addPlot()
        # self.plot_velocity2.setLabel("bottom", "time [sec]")
        # self.plot_velocity2.setLabel("left", "Velocity [cent/Sa]")
        # self.curve_velocity2 = self.plot_velocity2.plot(pen=pg.mkPen('c', width=5))

        # プロットオブジェクト(基本周波数vs周波数一回微分)
        pitch_axis = PitchAxis(orientation='bottom')
        self.plot_PvsV = self.win.addPlot(axisItems={'bottom': pitch_axis})
        self.plot_PvsV.setLabel("bottom", "Pitch [cent]")
        self.plot_PvsV.setLabel("left", "Velocity [cent/sec]")
        self.curve_PvsV = self.plot_PvsV.plot(pen=pg.mkPen('c', width=5))
        self.dot0 = self.plot_PvsV.plot(
            [Mz.HzToCent(Mz.NoteToHz(note_set[0]))], [0],  # 単一のプロット点
            pen=None,  # 線なし
            symbol='s',  # 四角形のマーカー
            symbolSize=10,  # マーカーのサイズ
            symbolBrush='b'  # マーカーの塗り色（青）
        )
        self.dot0 = self.plot_PvsV.plot(
            [Mz.HzToCent(Mz.NoteToHz(note_set[1]))], [0],  # 単一のプロット点
            pen=None,  # 線なし
            symbol='s',  # 四角形のマーカー
            symbolSize=10,  # マーカーのサイズ
            symbolBrush='m'  # マーカーの塗り色（青）
        )

        # データの格納場所(基本周波数)追加
        self.v_window = np.array([])  # 周波数速度の解析窓
        self.vdata = np.array([])  # 周波数速度を格納する場所
        self.v2data = np.array([])  # 周波数速度を格納する場所
        self.v = 0  # 周波数速度
        self.v2 = 0
        self.count = 0

        # 音程バーの設定
        self.target0 = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(note_set[0])), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.target1 = pg.InfiniteLine(pos=Mz.HzToCent(Mz.NoteToHz(note_set[1])), angle=0,
                                       pen=pg.mkPen('r', width=1))
        self.pitch_plot.addItem(self.target0)
        self.pitch_plot.addItem(self.target1)

    # 微分回帰係数の計算をする関数 (単位はcent/Sa)
    def calc_v(self, y):
        k = np.arange(-2, 3, 1)
        if len(y) == len(k):
            return np.sum(k * y) / np.sum(k ** 2)
        else:
            return np.nan

    # ただの微分
    def calc_v2(self, y):
        return (y[4] - y[3]) / 0.005 * 0.005

    def update(self):
        # MPM関数を使って基本周波数を計算
        # self.stream_buf = self.AudioInput()
        self.stream_buf = np.append(self.stream_buf, self.AudioInput())
        if len(self.stream_buf) / 1024 > 10:
            self.stream_buf = self.stream_buf[1024:]
        if self.is_signal_strong(self.stream_buf, self.amplitude_threshold, self.energy_threshold):
            f0 = MPM.calc_f0(self.stream_buf, self.RATE)
            f0 = Mz.HzToCent(f0)
        else:
            f0 = np.nan  # エネルギーが小さかったら無視

        # # 正弦波の場合(デバッグ)
        # f0 = np.sin(self.count)
        # self.count += 0.01

        # 周波数速度を計算
        self.v_window = np.append(self.v_window, f0)
        if len(self.v_window) == 5:  # f0が5個溜まったら回帰計算
            self.v = self.calc_v(self.v_window)  # 微分回帰係数を計算
            self.v2 = self.calc_v2(self.v_window)  # 微分回帰係数を計算
            self.v_window = self.v_window[1:]  # 先頭データを削除

        # 経過時間を計算（トリガがかかるとリセット）
        total_elapsed_time = time.time() - self.start_time

        # numpy配列に新しいデータを追加
        self.fdata = np.append(self.fdata, f0)
        self.vdata = np.append(self.vdata, self.v)
        self.v2data = np.append(self.v2data, self.v2)
        self.time = np.append(self.time, total_elapsed_time)

        # 古いデータを削除して、表示範囲を時間ウィンドウ内に保つ(貯めたい場合はコメントアウトして)
        valid_idx = self.time >= total_elapsed_time - self.max_time_window
        # self.fdata = self.fdata[valid_idx]
        # self.vdata = self.vdata[valid_idx]
        # self.time = self.time[valid_idx]

        # プロットを更新(基本周波数)
        self.curve.setData(self.time[valid_idx], self.fdata[valid_idx])
        self.curve_velocity.setData(self.time[valid_idx], self.vdata[valid_idx])
        #self.curve_velocity2.setData(self.time[valid_idx], self.vdata[valid_idx])
        self.curve_PvsV.setData(self.fdata[valid_idx], self.vdata[valid_idx])


if __name__ == "__main__":
    cmd = 'Velocity'
    app = QtGui.QGuiApplication
    if cmd == 'PitchConfirm':
        plotwin = GUIPitchConfirm('up')
    elif cmd == 'FeedBack':
        plotwin = GUIFeedBack(['F3', 'F#3'])
    elif cmd == 'Velocity':
        plotwin = GUIVelocity(['F3', 'A3'])
    elif cmd == 'S':
        plotwin = GUISinglePitch()
    else:
        sys.exit(1)
    if (sys.flags.interactive != 1) or not hasattr(QtCore, 'PYQT_VERSION'):
        app.exec()
        plotwin.stream.stop_stream()
        plotwin.stream.close()
        plotwin.audio.terminate()
