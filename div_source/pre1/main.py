import GUI_plotting
import Audio_process
from concurrent.futures import ThreadPoolExecutor


class NoteSet:
    def __init__(self):
        # 音階セットリスト
        u1 = ['F3', 'F#3']  # 半音1つ上げ
        u2 = ['F3', 'A3']   # 半音4つ上げ
        u3 = ['F3', 'C4']   # 半音7つ上げ
        d1 = ['C4', 'B3']   # 半音1つ下げ
        d2 = ['C4', 'G#3']  # 半音4つ下げ
        d3 = ['C4', 'F3']   # 半音7つ下げ
        self.u1 = {'set': u1, 'name': 'u1'}
        self.u2 = {'set': u2, 'name': 'u2'}
        self.u3 = {'set': u3, 'name': 'u3'}
        self.d1 = {'set': d1, 'name': 'd1'}
        self.d2 = {'set': d2, 'name': 'd2'}
        self.d3 = {'set': d3, 'name': 'd3'}


# 実験1:声域チェック
def exp1():
    # config
    username = 'someone'
    mode = 'up' # 'up' or 'down'
    Audio_process.run_task(task_cmd='record_voice_range', username=username, mode=mode, experiment_num='exp1')


# 実験2:初期音程確認
def exp2():
    # config
    mode = 'up' # 'up' or 'down'
    GUI_plotting.start_gui('GUIPitchConfirm', mode=mode)


# 実験3:視覚FBなし単音変化
def exp3():
    note = NoteSet()
    username = 'someone'
    melody = note.u1

    info = "実行タスクを選択してください\npitch_play: 1\nrecord: 2\n"
    if (n := int(input(info))) == 1:
        Audio_process.run_task(task_cmd='pitch_play', note_set=melody['set'])
    elif n == 2:
        Audio_process.run_task(task_cmd='pitch_record', username=username,
                               note_set=melody['set'], note_name=melody['name'], experiment_num='exp3')
    else:
        print("error number")


# 実験4:視覚FBなし単音変化
def exp4():
    note = NoteSet()
    username = 'someone'
    melody = note.u1

    info = "実行タスクを選択してください\npitch_play: 1\nrecord: 2\n"
    if (n := int(input(info))) == 1:
        Audio_process.run_task(task_cmd='pitch_play', note_set=melody['set'])
    elif n == 2:
        with ThreadPoolExecutor(max_workers=2) as E:
            E.submit(Audio_process.run_task, task_cmd='pitch_record', username=username,
                     note_set=melody['set'], note_name=melody['name'], experiment_num='exp4')
            E.submit(GUI_plotting.start_gui, task_cmd='GUIVisualFeedBack', note_set=melody['set'])
    else:
        print("error number")


if __name__ == '__main__':
    exp1()
