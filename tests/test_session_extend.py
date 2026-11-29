"""離線測試：不啟動遊戲、不發出真實滑鼠輸入。"""
import ast
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
import unittest

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from session_extend import extension_dialog_visible  # noqa: E402


class SessionExtendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 使用已隨程式發布的文字樣板產生畫面，不依賴私人的原始截圖。
        cls.template = ROOT / "session_extend_template.png"
        text = cv2.imdecode(np.fromfile(str(cls.template), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        cls.modal = np.zeros((1080, 1920, 3), dtype=np.uint8)
        h, w = text.shape
        cls.modal[470:470 + h, 826:826 + w] = cv2.cvtColor(text, cv2.COLOR_GRAY2BGR)
        cls.blank = np.zeros_like(cls.modal)

    def test_detect_dialog_only(self):
        self.assertTrue(extension_dialog_visible(self.modal, self.template))
        self.assertFalse(extension_dialog_visible(self.blank, self.template))
        self.assertFalse(extension_dialog_visible(self.modal[:768, :1024], self.template))

    def test_click_yes_in_f1_and_f3_modes(self):
        # main.py 在匯入時會尋找遊戲視窗，僅編譯待測函式，注入假的輸入。
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "handle_session_extension")
        moves, presses, releases, logs = [], [], [], []
        context = dict(
            fishing_generation=0, session_extension_last_click=0,
            fishing_paused=False, bite_check_active=threading.Event(),
            session_extension_rebaseline=threading.Event(),
            session_extension_active=threading.Event(), session_extension_lock=threading.Lock(),
            win32gui=SimpleNamespace(GetForegroundWindow=lambda: 42), hwnd=42,
            resource_path=lambda filename: str(ROOT / filename),
            extension_dialog_visible=extension_dialog_visible,
            left_up=lambda: releases.append(True),
            _send_mouse_event=lambda flags: presses.append(flags),
            MOUSEEVENTF_LEFTDOWN=2,
            pyautogui=SimpleNamespace(moveTo=lambda x, y: moves.append((x, y))),
            safe_log=lambda message: logs.append(message),
            time=SimpleNamespace(monotonic=time.monotonic, sleep=lambda seconds: None),
            window_left=0, window_top=0,
        )
        exec(compile(ast.Module(body=[node], type_ignores=[]), "<handler>", "exec"), context)

        for biting, paused, expected_generation in [(True, False, 0),
                                                    (False, False, 1),
                                                    (False, True, 1)]:
            context["bite_check_active"].clear()
            context["session_extension_rebaseline"].clear()
            if biting:
                context["bite_check_active"].set()
            context["fishing_paused"] = paused
            context["session_extension_last_click"] = 0
            frames = iter([self.modal, self.blank])
            context["capture_game_frame"] = lambda: next(frames)
            self.assertTrue(context["handle_session_extension"](self.modal))
            self.assertEqual(context["fishing_generation"], expected_generation)
            self.assertEqual(context["session_extension_rebaseline"].is_set(), biting)
            self.assertFalse(context["session_extension_active"].is_set())
        self.assertEqual(moves, [(1040, 589)] * 3)
        self.assertEqual(presses, [2] * 3)
        self.assertEqual(len(releases), 6)  # 放開釣線一次、按鈕放開一次。
        self.assertEqual(sum("提示已關閉" in message for message in logs), 3)

        # 游標到位但遊戲忽略第一次按鍵：不能誤報成功，仍要允許重試。
        context["session_extension_last_click"] = 0
        context["capture_game_frame"] = lambda: self.modal
        self.assertTrue(context["handle_session_extension"](self.modal))
        self.assertIn("提示仍在", logs[-1])
        context["session_extension_last_click"] = 0
        frames = iter([self.modal, self.blank])
        context["capture_game_frame"] = lambda: next(frames)
        self.assertTrue(context["handle_session_extension"](self.modal))
        self.assertIn("提示已關閉", logs[-1])
        self.assertEqual(len(presses), 5)
        self.assertFalse(context["handle_session_extension"](self.blank))


if __name__ == "__main__":
    unittest.main()
