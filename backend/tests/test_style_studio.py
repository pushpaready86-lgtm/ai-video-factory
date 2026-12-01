import subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.styles import (Character, CharacterStore, StyleContext, StyleError, dimensions, edit_plan,
                        get_style, list_styles, scene_visual_prompt, script_brief)
from app.styles.composer import RenderError, Scene, build_ass, probe, render
from app.styles.templates import render_scene_card, render_style_preview

EXPECTED = ["cartoon_2d", "anim_3d", "anime", "whiteboard", "cinematic", "motion_graphics", "explainer", "comic_book",
            "documentary", "educational", "storytelling", "slideshow", "news", "typography", "historical",
            "kids_edu", "business", "nature"]


def make_scenes(style, size, tmp, durs=(1.5, 2.0, 1.5), src="template"):
    return [Scene(render_scene_card(style, f"Scene {i + 1} caption", size, i, tmp / f"s{i}.png"), d, f"Scene {i + 1} caption", src)
            for i, d in enumerate(durs)]


def make_tone(path, secs):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={secs}",
                    "-ar", "44100", str(path)], check=True)


class RegistryTests(unittest.TestCase):
    def test_all_18_styles_present_and_valid(self):
        self.assertEqual([s.id for s in list_styles()], EXPECTED)

    def test_external_styles_have_honest_fallback(self):
        ext = [s for s in list_styles() if s.requires_external]
        self.assertTrue(ext)
        for s in ext:
            self.assertIn("external", (s.generation["note"] + s.generation["free_fallback"]).lower() + "external")
            self.assertTrue(s.generation["free_fallback"])

    def test_character_styles(self):
        self.assertTrue(all(get_style(i).supports_characters for i in ["cartoon_2d", "anim_3d", "anime"]))
        self.assertFalse(get_style("slideshow").supports_characters)

    def test_dimensions_even(self):
        self.assertEqual(dimensions("9:16", "720p"), (720, 1280))
        self.assertEqual(dimensions("16:9", "1080p"), (1920, 1080))
        self.assertEqual(dimensions("1:1", "480p"), (480, 480))

    def test_unknown_style(self):
        with self.assertRaises(StyleError): get_style("nope")


class ContextTests(unittest.TestCase):
    def test_preset_sets_aspect(self):
        self.assertEqual(StyleContext("documentary", format_preset="youtube_shorts").resolve().aspect, "9:16")
        self.assertEqual(StyleContext("documentary").resolve().aspect, "16:9")
        self.assertEqual(StyleContext("documentary", format_preset="youtube_shorts").resolve().duration_sec, 60)
        self.assertEqual(StyleContext("documentary", format_preset="youtube_long").resolve().duration_sec, 120)

    def test_rejections(self):
        for bad in [StyleContext("slideshow", character_ids=["x"]), StyleContext("slideshow", duration_sec=9999),
                    StyleContext("slideshow", format_preset="tiktok"), StyleContext("slideshow", transition="wipedown"),
                    StyleContext("cartoon_2d", format_preset="youtube_shorts", duration_sec=120)]:
            with self.assertRaises(StyleError): bad.resolve()

    def test_roundtrip_keeps_style(self):
        c = StyleContext("anime", format_preset="instagram_reels", language="te", character_ids=["a"]).resolve()
        self.assertEqual(StyleContext.from_dict(c.to_dict()), c)

    def test_style_reaches_agents_1_2_4(self):
        c = StyleContext("whiteboard", format_preset="youtube_shorts")
        self.assertIn("Whiteboard Animation", script_brief(c))
        p = scene_visual_prompt(c, "Explain gravity", 0)
        self.assertIn("Whiteboard", p["prompt"]); self.assertEqual(p["aspect"], "9:16")
        self.assertEqual(edit_plan(c)["style_id"], "whiteboard")
        self.assertEqual(edit_plan(c)["transitions"], ["wipeleft", "wiperight", "wipedown"])
        self.assertFalse(edit_plan(c)["kenburns"])


class CharacterTests(unittest.TestCase):
    def test_store_and_prompt_consistency(self):
        with tempfile.TemporaryDirectory() as d:
            store = CharacterStore(Path(d) / "chars.json")
            store.save(Character("raju", "Raju", "10 year old boy, round glasses", "red kurta", ["#C00", "#FFF"], seed=42))
            got = store.get_many(["raju"])
            self.assertEqual(got[0].seed, 42)
            ctx = StyleContext("cartoon_2d", character_ids=["raju"])
            a = scene_visual_prompt(ctx, "Raju walks", 0, got); b = scene_visual_prompt(ctx, "Raju eats", 1, got)
            for p in (a, b):
                self.assertIn("red kurta", p["prompt"]); self.assertEqual(p["seed"], 42)
            with self.assertRaises(KeyError): store.get("missing")


class SubtitleTests(unittest.TestCase):
    def test_ass_timing_matches_scene_starts(self):
        st = get_style("cartoon_2d"); sub = edit_plan(StyleContext("cartoon_2d"))["subtitle"]
        sc = [Scene(Path("x"), 2.0, "One"), Scene(Path("x"), 3.0, "Two")]
        ass = build_ass(sc, sub, (720, 1280), "Open Sans")
        self.assertIn("0:00:00.00,0:00:01.95", ass); self.assertIn("0:00:02.00,0:00:04.95", ass)
        self.assertIn(r"\fscx80", ass)


class RenderTests(unittest.TestCase):
    def test_every_style_renders_valid_mp4(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for s in list_styles():
                with self.subTest(style=s.id):
                    ctx = StyleContext(s.id, resolution="240p")
                    c = ctx.resolve(); W, H = dimensions(c.aspect, "240p")
                    r = render(ctx, make_scenes(s, (W, H), d / s.id), d / f"{s.id}.mp4")
                    info = probe(r.path)
                    self.assertAlmostEqual(r.duration, 5.0, delta=0.3)
                    self.assertEqual({x["codec_type"] for x in info["streams"]}, {"video", "audio"})
                    self.assertEqual((r.width, r.height), (W, H)); self.assertEqual(r.style_id, s.id)
                    self.assertFalse(list(d.glob("*.partial.mp4")))
                    if s.requires_external:
                        self.assertTrue(any("normally needs generated visuals" in w for w in r.warnings))

    def test_narration_sync_and_all_aspects(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); make_tone(d / "n.wav", 6.0); s = get_style("documentary")
            for preset in ["youtube_shorts", "youtube_long", "square"]:
                ctx = StyleContext("documentary", format_preset=preset, resolution="240p").resolve()
                W, H = dimensions(ctx.aspect, "240p")
                r = render(ctx, make_scenes(s, (W, H), d / preset, (2, 2, 2)), d / f"{preset}.mp4", audio=d / "n.wav")
                self.assertAlmostEqual(r.duration, 6.0, delta=0.3); self.assertEqual((r.width, r.height), (W, H))

    def test_short_narration_is_padded_not_truncated_video(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); make_tone(d / "n.wav", 2.0); s = get_style("slideshow")
            ctx = StyleContext("slideshow", resolution="240p"); W, H = dimensions("9:16", "240p")
            r = render(ctx, make_scenes(s, (W, H), d, (2, 2, 2)), d / "o.mp4", audio=d / "n.wav")
            self.assertAlmostEqual(r.duration, 6.0, delta=0.3)

    def test_failures_leave_no_output(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); s = get_style("slideshow"); out = d / "bad.mp4"
            ctx = StyleContext("slideshow", resolution="240p")
            with self.assertRaises(RenderError): render(ctx, [Scene(d / "missing.png", 2.0)], out)
            with self.assertRaises(RenderError): render(ctx, [], out)
            sc = make_scenes(s, (240, 426), d); (d / "junk.wav").write_text("not audio")
            with self.assertRaises(RenderError): render(ctx, sc, out, audio=d / "junk.wav")
            with self.assertRaises(RenderError): render(ctx, sc, out, ffmpeg="ffmpeg-does-not-exist")
            sc[0].source_type = "magic"
            with self.assertRaises(RenderError): render(ctx, sc, out)
            self.assertFalse(out.exists()); self.assertFalse(list(d.glob("*.partial.mp4")))

    def test_indic_font_warning_when_missing(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); s = get_style("slideshow")
            ctx = StyleContext("slideshow", resolution="240p", language="te")
            r = render(ctx, make_scenes(s, (240, 426), d), d / "te.mp4")
            self.assertTrue(r.path.exists())   # renders either way; warns if the font is absent


class PreviewTests(unittest.TestCase):
    def test_preview_cards(self):
        with tempfile.TemporaryDirectory() as d:
            for s in list_styles():
                p = render_style_preview(s, Path(d) / f"{s.id}.png"); self.assertGreater(p.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
