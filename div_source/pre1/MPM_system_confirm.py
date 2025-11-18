import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui
import numpy as np
import MPM
from pyfftw.interfaces.numpy_fft import fft
import pyaudio
import time


class RealTimeMPMVisualizer:
    def __init__(self):
        # PyQtGraph セットアップ
        pg.setConfigOption('background', 'k')
        pg.setConfigOption('foreground', 'w')
        self.win = pg.GraphicsLayoutWidget(show=True)
        self.win.setWindowTitle("Real-Time MPM Visualization")

        # Basic Frequency Plot
        self.pitch_plot = self.win.addPlot(row=0, col=0, title="Fundamental Frequency")
        self.pitch_plot.setLabel('left', "Frequency (Hz)")
        self.pitch_plot.setLabel('bottom', "Time (s)")
        self.pitch_curve = self.pitch_plot.plot(pen=pg.mkPen('m', width=2))

        # NSD Plot
        self.nsd_plot = self.win.addPlot(row=1, col=0, title="Normalized Square Difference")
        self.nsd_plot.setLabel('left', "NSD")
        self.nsd_plot.setLabel('bottom', "Lag")
        self.zero_line = pg.InfiniteLine(pos=0, angle=0, movable=True, pen=pg.mkPen('m', width=2, style=QtCore.Qt.DashLine))
        self.nsd_plot.addItem(self.zero_line)
        self.nsd_curve = self.nsd_plot.plot(pen=pg.mkPen('c', width=2))
        self.nsd_marker = self.nsd_plot.plot([], [], pen=None, symbol='o', symbolBrush='r')

        # FFT Plot
        self.fft_plot = self.win.addPlot(row=2, col=0, title="FFT")
        self.fft_plot.setLabel('left', "Amplitude")
        self.fft_plot.setLabel('bottom', "Frequency (Hz)")
        self.fft_plot.setXRange(0, 1000)
        self.fft_curve = self.fft_plot.plot(pen=pg.mkPen('y', width=2))
        self.fft_marker = self.fft_plot.plot([], [], pen=None, symbol='o', symbolBrush='g')

        # PyAudio Setup
        self.CHUNK = 1024
        self.RATE = 44100
        self.p = pyaudio.PyAudio()
        self.stream = self.p.open(format=pyaudio.paFloat32,
                                  channels=1,
                                  rate=self.RATE,
                                  input=True,
                                  frames_per_buffer=self.CHUNK)

        # Data Buffers
        self.frequencies = []
        self.times = []
        self.start_time = time.time()
        self.buf_size = self.CHUNK * 5
        self.stream_buf = np.zeros(self.buf_size)

        # Timer for Real-Time Updates
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.update)
        self.timer.start(50)

    def update(self):
        # Read Audio Chunk
        data = np.frombuffer(self.stream.read(self.CHUNK, exception_on_overflow=False), dtype=np.float32)
        if self.buf_size > self.CHUNK:
            self.stream_buf[:self.buf_size - self.CHUNK] = self.stream_buf[self.CHUNK]
            self.stream_buf[self.buf_size - self.CHUNK:] = data
        else:
            self.stream_buf = data

        # Calculate FFT
        fft_data = np.abs(fft(self.stream_buf * np.hamming(len(self.stream_buf))))
        freqs = np.fft.fftfreq(len(fft_data), d=1.0 / self.RATE)

        # Calculate NSD and Fundamental Frequency
        if self.is_signal_strong(self.stream_buf, 0.0005, 0.0005):
            nsd = MPM.normalized_square_difference(self.stream_buf)
            lag = MPM.estimate_period(nsd)
            lag_mod = MPM.parabolic_interpolation(nsd, lag)
            f0 = self.RATE / lag_mod if lag else np.nan
        else:
            nsd = np.nan
            lag = np.nan
            f0 = np.nan

        # Update Buffers
        current_time = time.time() - self.start_time
        self.frequencies.append(f0)
        self.times.append(current_time)

        # Update Plots
        self.pitch_curve.setData(self.times, self.frequencies)
        self.nsd_curve.setData(range(len(nsd)), nsd)
        self.nsd_marker.setData([lag], [nsd[lag]] if lag else [])
        self.fft_curve.setData(freqs[:len(freqs) // 2], fft_data[:len(freqs) // 2])
        self.fft_marker.setData([f0], [fft_data[int(f0 * len(freqs) / self.RATE)]] if f0 else [])

    def close(self):
        self.stream.stop_stream()
        self.stream.close()
        self.p.terminate()

    def compute_energy(self, signal):
        return np.mean(signal ** 2)

    def is_signal_strong(self, signal, amplitude_threshold, energy_threshold):
        if np.max(np.abs(signal)) < amplitude_threshold:
            return False
        if self.compute_energy(signal) < energy_threshold:
            return False
        return True


if __name__ == '__main__':
    app = QtGui.QGuiApplication
    visualizer = RealTimeMPMVisualizer()
    app.exec()
    visualizer.close()
