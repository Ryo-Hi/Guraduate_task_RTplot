import numpy as np
from pyfftw.interfaces.numpy_fft import fft, ifft

MPM_K = 0.9  # 自己相関のピーク検出時の閾値の設定


def autocorrelation(sig):
    siglen = len(sig)
    sig = sig * np.hanning(siglen)
    sig = np.pad(sig, (0, siglen), "constant")
    spectrum = fft(sig)
    return ifft(spectrum * spectrum.conj()).real[:siglen]


def maxamp(sig):
    siglen = len(sig)
    sig = np.pad(sig, (0, siglen), "constant")
    spectrum = fft(sig)
    return np.sqrt((spectrum * spectrum.conj()).real[:siglen])


def normalized_square_difference(sig):
    atcorr = autocorrelation(sig)
    cumsum = (sig ** 2)[::-1].cumsum()[::-1]
    cumsum[cumsum < 1] = 1
    return atcorr / (atcorr[0] + cumsum)


def estimate_period(diff):
    start = 0
    while diff[start] > 0:
        start += 1
        if start >= len(diff):
            return None

    threshold = MPM_K * np.max(diff[start:])
    isNegative = True
    max_idx = None
    for i in range(start, len(diff)):
        if isNegative:
            if diff[i] < 0:
                continue
            max_idx = i
            isNegative = False
        if diff[i] < 0:
            isNegative = True
            if diff[max_idx] >= threshold:
                return max_idx
        if diff[i] >= diff[max_idx]:
            max_idx = i
    return None


def parabolic_interpolation(array, x):
    if x < 1:
        x_result = x if array[x] <= array[x + 1] else x + 1
    elif x >= len(array) - 1:
        x_result = x if array[x] <= array[x - 1] else x - 1
    else:
        denom = array[x + 1] + array[x - 1] - 2 * array[x]
        delta = array[x - 1] - array[x + 1]
        if denom == 0:
            return x
        return x + delta / (2 * denom)
    return x_result


def calc_f0(data, sample_rate):
    nsd = normalized_square_difference(data)
    idx = estimate_period(nsd)
    if idx is None:
        return np.nan
    return sample_rate / parabolic_interpolation(nsd, idx)
