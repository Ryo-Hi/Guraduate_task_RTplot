from GUI_plotting import GUISinglePitch
import threading
import Audio_head
import config
from PyQt5.QtWidgets import QApplication, QMainWindow, QWidget, QVBoxLayout, QPushButton, QLabel, QMessageBox
import os
import json
import sys


class CustomPlotApp(QMainWindow):
    STATE_FILE = f"{config.name}_done_task_index.json"

    def __init__(self):
        super().__init__()
        self.output_dir = None
        self.setWindowTitle("Experiment GUI")
        self.setGeometry(500, 500, 800, 600)

        # 条件と順序の取得
        self.conditions = config.make_conditions()
        self.sequence = config.get_sequence()

        # 状態の復元または初期化
        if os.path.exists(self.STATE_FILE):
            with open(self.STATE_FILE, "r") as f:
                state = json.load(f)
                self.current_index = state.get("current_index", 0)
        else:
            self.current_index = 0

        self.is_idle = True
        self.has_played = False
        self.has_recorded = False

        # GUI初期化
        self.current_state = None
        self.ui_single_pitch = GUISinglePitch()
        main_widget = QWidget()
        layout = QVBoxLayout(main_widget)
        layout.addWidget(self.ui_single_pitch.win)

        # 進行状況表示
        self.progress_label = QLabel(self)
        layout.addWidget(self.progress_label)
        self.update_progress_label()

        # ボタン
        self.set_button = QPushButton("次へ (セット)")
        self.play_button = QPushButton("再生")
        self.record_button = QPushButton("録音")
        layout.addWidget(self.set_button)
        layout.addWidget(self.play_button)
        layout.addWidget(self.record_button)
        self.setCentralWidget(main_widget)

        # ボタン設定
        self.set_button.clicked.connect(self.set_condition)
        self.play_button.clicked.connect(self.start_play_thread)
        self.record_button.clicked.connect(self.start_record_thread)

    def update_progress_label(self):
        """進行状況ラベルを更新"""
        total = len(self.sequence)
        self.progress_label.setText(f"進行状況: {self.current_index} / {total} タスク完了")

    def show_warning(self, message):
        """警告メッセージを表示"""
        msg_box = QMessageBox()
        msg_box.setIcon(QMessageBox.Warning)
        msg_box.setText(message)
        msg_box.setStandardButtons(QMessageBox.Ok)
        msg_box.exec()

    def set_condition(self):
        if self.is_idle:  # 初期状態を解除
            self.is_idle = False
        else:
            if not self.has_played:
                self.show_warning("再生が未完了です．再生をしてください．")
                return
            if not self.has_recorded:
                self.show_warning("録音が未完了です．録音をしてください．")
                return
        if self.current_index >= len(self.sequence):
            self.show_warning("全タスクが完了しました。")
            return

        seq_id = self.sequence[self.current_index]
        condition = self.conditions[seq_id]
        cmd = config.make_command(condition[2], condition[3])
        self.ui_single_pitch.change_state(cmd)
        self.current_state = condition
        self.has_played = False
        self.has_recorded = False
        self.update_button_colors()
        self.current_index += 1
        self.update_progress_label()

    def start_play_thread(self):
        if self.is_idle:
            self.show_warning("アイドル状態です．セットを押してください．")
            return
        if not self.current_state:
            self.show_warning("現在の条件が設定されていません。")
            return

        # 再生ボタンを無効化
        self.set_button.setEnabled(False)
        self.play_button.setEnabled(False)
        self.record_button.setEnabled(False)

        note = self.current_state[2]
        thread = threading.Thread(target=Audio_head.play_audio, args=(note,), daemon=True)
        thread.start()

        # 再生ボタンを有効化
        self.set_button.setEnabled(True)
        self.play_button.setEnabled(True)
        self.record_button.setEnabled(True)
        self.has_played = True
        self.update_button_colors()

    def start_record_thread(self):
        if self.is_idle:
            self.show_warning("アイドル状態です．セットを押してください．")
            return
        if not self.current_state:
            self.show_warning("現在の条件が設定されていません。")
            return

        # 録音ボタンを無効化
        self.set_button.setEnabled(False)
        self.play_button.setEnabled(False)
        self.record_button.setEnabled(False)

        filename = Audio_head.set_dir(self.current_state)
        self.output_dir = f"./RecordedData/{self.current_state[0]}/{filename}"
        thread = threading.Thread(target=self.record_audio, args=(self.output_dir,), daemon=True)
        thread.start()

        # 録音ボタンを有効化
        self.set_button.setEnabled(True)
        self.play_button.setEnabled(True)
        self.record_button.setEnabled(True)

    def record_audio(self, output_dir):
        """録音処理を別スレッドで実行"""
        print(f"録音開始: {output_dir}")
        Audio_head.record_audio(output_dir)
        print("録音完了")
        self.has_recorded = True
        self.update_button_colors()

    def update_button_colors(self):
        """ボタンの色を状態に応じて変更"""
        if self.has_played:
            self.play_button.setStyleSheet("background-color: lightblue;")
        else:
            self.play_button.setStyleSheet("")

        if self.has_recorded:
            self.record_button.setStyleSheet("background-color: lightgreen;")
        else:
            self.record_button.setStyleSheet("")

    def closeEvent(self, event):
        """ウィンドウを閉じる際に状態を保存"""
        # カレントインデックス時にタスクが完了していなかった場合の処理
        if os.path.exists(str(self.output_dir)):
            state = {"current_index": self.current_index}
        else:
            state = {"current_index": self.current_index-1}
        if self.current_index < 1:
            state = {"current_index": 0}
        with open(self.STATE_FILE, "w") as f:
            json.dump(state, f)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CustomPlotApp()
    window.show()
    sys.exit(app.exec_())
