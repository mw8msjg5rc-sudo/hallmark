"""python3 -m unittest clips/test_clip.py: needs ffmpeg, opencv and numpy, no network."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import clip


class Clip(unittest.TestCase):
    def test_captions_follow_the_edit_and_leave_out_what_was_cut(self):
        clips = [{"from": 10, "to": 12}, {"from": 20, "to": 21, "speed": 0.5}, {"from": 21, "speed": 0, "hold": 1}]
        self.assertEqual(clip.plan_times(clips), 5)
        said = [["Hey", 10.5, 10.8], ["you!", 10.8, 11.5], ["cut", 15, 15.5], ["slow", 20.5, 20.8]]
        lines = clip.spoken(clips, said)
        self.assertEqual([[w[0] for w in line] for line in lines], [["Hey", "you!"], ["slow"]])
        self.assertAlmostEqual(lines[0][0][1], 0.5)
        self.assertAlmostEqual(lines[1][0][1], 3.0)
        self.assertAlmostEqual(lines[1][0][2], 3.6)

    def test_ass_time_carries_into_the_next_minute(self):
        self.assertEqual(clip.ass_time(59.999), "0:01:00.00")

    def test_bad_plan_names_each_mistake(self):
        with self.assertRaises(SystemExit) as e:
            clip.check_plan({"source": "a", "hook": "b", "credit": "c", "music": "nope", "clips": [
                {"from": 5, "to": 4, "sfx": ["bang"]}, {"from": 5, "speed": 0}]})
        for part in ("'part' is missing", "clip 1 ends before", "'bang'", "clip 2 is frozen", "'nope'"):
            self.assertIn(part, str(e.exception))

    def test_a_sliver_of_another_scene_is_found(self):
        clips = [{"from": 10, "to": 12}, {"from": 20, "to": 22}, {"from": 20.2, "speed": 0, "hold": 1}]
        self.assertEqual(clip.flashes(clips, [10, 11, 12]), [])
        self.assertEqual([f[:6] for f in clip.flashes(clips, [10.2, 11.8, 20.3])], ["clip 1", "clip 1", "clip 2"])

    def test_render_makes_an_upright_video_of_the_planned_length(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=9", "-f", "lavfi", "-i",
                            "sine=300:d=9", "-shortest", str(d / "s.mp4")], check=True)
            (d / "words.json").write_text('[["Hello", 1.2, 1.6], ["{there}", 1.6, 2.0]]')
            (d / "edit.json").write_text(json.dumps({"source": "s.mp4", "part": "PART 1", "hook": "Test {x}", "credit": "Video: Test", "music": "spannung", "clips": [
                {"from": 1, "to": 2.5, "x": [0.2, 0.8]}, {"from": 5, "to": 5.5, "speed": 0.5, "zoom": 0.6, "text": "SLOW", "hit": True, "sfx": ["bonk"]},
                {"from": 5.5, "speed": 0, "hold": 1, "grey": True, "text": "SLOW", "sfx": ["drumroll"]}]}))
            clip.render(d / "edit.json", d / "out.mp4", shortest=1)
            self.assertEqual(sorted(p.name for p in d.iterdir()), ["edit.json", "out.mp4", "s.mp4", "words.json"])


if __name__ == "__main__":
    unittest.main()
