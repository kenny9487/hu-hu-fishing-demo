"""F5 遠／近拋離線測試；不輸入真實滑鼠或鍵盤事件。"""
import ast
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
import threading
import unittest

TREE = ast.parse((Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"))


def load_function(name, env):
    node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<cast-test>", "exec"), env)
    return env[name]


class CastDistanceTests(unittest.TestCase):
    def test_f5_toggles_with_debounce(self):
        entry = next(n for n in TREE.body if isinstance(n, ast.If)
                     and isinstance(n.test, ast.Compare) and isinstance(n.test.left, ast.Name)
                     and n.test.left.id == "__name__")
        node = next(n for n in entry.body if isinstance(n, ast.FunctionDef)
                    and n.name == "toggle_cast_distance")
        clock, messages = [5.0], []
        env = dict(cast_distance_near=False, cast_last_toggle=0.0,
                   cast_toggle_lock=threading.Lock(),
                   time=SimpleNamespace(monotonic=lambda: clock[0]),
                   safe_log=messages.append, log_window=None)
        exec(compile(ast.Module(body=[node], type_ignores=[]), "<f5-test>", "exec"), env)
        toggle = env["toggle_cast_distance"]
        toggle()
        self.assertTrue(env["cast_distance_near"])
        self.assertIn("近", messages[-1])
        clock[0] += 0.2
        toggle()  # 長按的鍵盤重複事件不可切回遠拋。
        self.assertTrue(env["cast_distance_near"])
        clock[0] += 0.8
        toggle()
        self.assertFalse(env["cast_distance_near"])
        self.assertEqual(len(messages), 2)

    def test_cast_hold_is_default_and_near_releases_early(self):
        class Frame:
            def __getitem__(self, key):
                return self

        for near, expected in ((False, [("sleep", 0.1), "down", ("sleep", 1.0), "up"]),
                               (True, [("sleep", 0.1), "down", ("sleep", 0.12), "up", ("sleep", 1.0)])):
            with self.subTest(near=near):
                events = []
                env = dict(
                    cast_distance_near=near,
                    BucketFullTrigger=lambda template_name=None: SimpleNamespace(full_template=True),
                    left_down=lambda: events.append("down"),
                    left_up=lambda: events.append("up"),
                    fishing_sleep=lambda seconds: events.append(("sleep", seconds)),
                    check_fishing_paused=lambda: None,
                    mss=SimpleNamespace(mss=lambda: nullcontext(SimpleNamespace(grab=lambda region: Frame()))),
                    np=SimpleNamespace(array=lambda frame: frame),
                    check_blocking_banners=lambda *args: "bucket_full",
                    handle_blocked=lambda reason: reason,
                    window_left=0, window_top=0, window_width=1920, window_height=1080,
                    print=lambda *args: None,
                )
                load_function("start_cast", env)
                auto_fish_once = load_function("auto_fish_once", env)
                self.assertEqual(auto_fish_once(), "bucket_full")
                if near:
                    self.assertEqual(events[:5], expected)
                else:
                    # 遠拋與原版一樣，等滿桶提示辨識後才放開滑鼠。
                    self.assertEqual(events[:4], expected)
                self.assertEqual(events.count("up"), 1)

    def test_near_cast_releases_on_interruption(self):
        class Paused(Exception):
            pass

        events = []
        def interrupted(seconds):
            raise Paused()
        env = dict(left_down=lambda: events.append("down"),
                   left_up=lambda: events.append("up"), fishing_sleep=interrupted)
        start_cast = load_function("start_cast", env)
        with self.assertRaises(Paused):
            start_cast(True)
        self.assertEqual(events, ["down", "up"])


if __name__ == "__main__":
    unittest.main()
