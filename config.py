from itertools import product
import csv
import numpy as np

# 被験者名
name = "someone"

# 音階リスト、ダイナミクスパターン、繰り返し回数
# scaleは音階的名をリストで指定（例：["C3", "C#3", "D3", "D#3", "E3", "F3", "F#3", "G3", "G#3", "A3", "A#3", "B3", "C4"]）
scales = ["C3", "D3", "E3", "F#3", "G#3", "A#3", "C4"]

# ダイナミクスのパターン数, 必ずdynamics_mapとlenを一致させること
dynamics = range(5)

# 同一条件下の反復回数
repeats = range(3)  # 1回目, 2回目, 3回目
conditions = []


def make_conditions():
    # 条件リストの生成
    for idx, (scale, dynamic, repeat) in enumerate(product(scales, dynamics, repeats)):
        conditions.append([name, idx, scale, dynamic, repeat])

    return conditions


def make_command(note, condition):
    """
    実験条件に基づきcmdを生成する関数
    Args:
        note (str): 音階
        condition (int): 実験条件
    Returns:
        list: [note, dynamics_exist, damping_factor, natural_frequency]
    """
    # 必ずdynamicsとlenは一致させること
    dynamics_map = { # 例として5パターン, 0は物理演算なしのリアルタイム描画
        0: [False, None, None],
        1: [True, 1, 1],
        2: [True, 2, 1],
        3: [True, 3, 2],
        4: [True, 4, 2]
    }
    dynamics_exist, damping_factor, natural_frequency = dynamics_map[condition]
    return [note, dynamics_exist, damping_factor, natural_frequency]


def _make_sequence(length):
    """
    条件の順番をランダムに生成しCSVに保存
    Args:
        length (int): 配列の長さ
    """
    sequence = np.arange(length)
    np.random.shuffle(sequence)
    with open(f'{name}_cnd_sequence.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        for seq in sequence:
            writer.writerow([seq])


def get_sequence():
    """
    CSVから順番を読み込んでリストとして返す
    Returns:
        list: 順番のリスト
    """
    with open(f'{name}_cnd_sequence.csv', 'r') as f:
        reader = csv.reader(f)
        return [int(row[0]) for row in reader]


if __name__ == '__main__':
    conditions = make_conditions()  # conditions生成
    _make_sequence(len(conditions))  # csvでsequenceを生成＆保存
    sequence = get_sequence()  # sequenceのcsvをリストそして取得
    for i in sequence:
        print(i)
