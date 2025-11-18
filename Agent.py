import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


# 基本周波数の状態とダイナミクスを示すクラス
class FreqAgent:
    def __init__(self, omega_n, zeta):
        self.omega_n = omega_n  # 固有角周波数
        self.zeta = zeta  # 減衰比
        self.f0 = np.nan  # 現在の位置
        self.v = np.nan  # 現在の速度
        self.a = np.nan  # 現在の加速度
        self.f0_prev = np.nan  # 1ステップ前の位置 (nanで初期化)
        self.v_prev = np.nan  # 1ステップ前の速度 (nanで初期化)
        self.a_prev = np.nan  # 1ステップ前の加速度
        self.pre_isVoiced = False # 1ステップ前の声の有無状態

    def calc_dynamics(self, dt, f0_input):
        isVoiced = not np.isnan(f0_input)  # 現在の声の有無状態

        if isVoiced: # 有声時
            if self.pre_isVoiced: # 状態遷移: 有声 -> 有声
                # ダイナミクス計算 (有声区間中)
                self.a = (
                        -2 * self.zeta * self.omega_n * self.v_prev
                        - self.omega_n ** 2 * self.f0_prev
                        + self.omega_n ** 2 * f0_input
                )
                self.v = self.v_prev + self.a * dt
                self.f0 = self.f0_prev + self.v * dt
            else: # 状態遷移: 無声 -> 有声
                # 次の有声区間のための初期化
                self.f0 = f0_input
                self.v = 0
                self.a = np.nan
        else: # 無声時
            self.f0 = np.nan
            self.v = np.nan
            self.a = np.nan
        # 状態の更新
        self.f0_prev = self.f0
        self.v_prev = self.v
        self.a_prev = self.a
        self.pre_isVoiced = isVoiced


# テストコード
if __name__ == "__main__":
    # パラメータ設定
    omega_n = 2 * np.pi * 1  # 固有角周波数 [rad/s]
    zeta = 2.0  # 減衰比ダンピングファクタ
    dt = 0.01  # 時間ステップ [s]

    # # 入力データ f0(正弦波 + 無声区間)
    # time = np.arange(0, 10, dt)  # シミュレーション時間
    # f0_input = np.sin(2 * np.pi * 0.5 * time)
    # f0_input[100:200] = np.nan  # 無声区間
    # f0_input[400:500] = np.nan  # 無声区間

    # 入力データ f0(csv)
    df = pd.read_csv("testest1.csv", header=None, names=["t", "f"], skiprows=1)
    time = df["t"]
    f0_input = df["f"]

    # エージェントの作成
    agent = FreqAgent(omega_n=omega_n, zeta=zeta)

    # 結果を保存するリスト
    f0_applied_dynamics = []
    velocity = []
    acceleration = []

    prev_time = 0.0

    # シミュレーション計算
    for curr_time, f0 in zip(time, f0_input):
        dt = curr_time - prev_time
        agent.calc_dynamics(dt, f0)
        f0_applied_dynamics.append(agent.f0)
        velocity.append(agent.v)
        acceleration.append(agent.a)
        prev_time = curr_time

    # プロット
    plt.figure(figsize=(12, 8))

    # 入力信号
    plt.subplot(3, 1, 1)
    plt.plot(time, f0_input, label="Input $f_0$ (Voiced/Unvoiced)", linestyle='dashed')
    plt.plot(time, f0_applied_dynamics, label="Dynamics-applied $f_a$", linewidth=2)
    plt.ylabel("$f$")
    plt.legend()
    plt.grid()

    # 速度
    plt.subplot(3, 1, 2)
    plt.plot(time, velocity, label="Velocity $v$", color="green")
    plt.ylabel("Velocity")
    plt.legend()
    plt.grid()

    # 加速度
    plt.subplot(3, 1, 3)
    plt.plot(time, acceleration, label="Acceleration $a$", color="red")
    plt.xlabel("Time [s]")
    plt.ylabel("Acceleration")
    plt.legend()
    plt.grid()

    plt.tight_layout()
    plt.show()
