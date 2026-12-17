import json
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = [json.loads(x) for x in re.findall(r'```json\n(.*?)\n```',
    (ROOT / "references/output-schema.md").read_text(encoding="utf-8"),re.S)]

class OverlayTests(TestCase):
    def setUp(self):
        self.d = TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.p = Path(self.d.name)
        self.image = self.p / "in.jpg"
        self.dest = self.p / "out.png"
        img = Image.new("RGB",(480,320),"gray")
        exif = Image.Exif()
        exif[274] = 6
        img.save(self.image,exif=exif)

    def cli(self,plan):
        j = self.p / "plan.json"
        j.write_text(json.dumps(plan),encoding="utf-8")
        r = subprocess.run([sys.executable,str(ROOT/"scripts/draw_overlay.py"),
            "--image",str(self.image),"--out",str(self.dest),"--plan",str(j)],
            text=True,capture_output=True,check=False)
        return r.returncode,json.loads(r.stdout)

    def test_mark_and_exif_orientation(self):
        code,status = self.cli(EXAMPLES[0])
        self.assertEqual((code,status["status"],status["style"]),(0,"rendered","figure"))
        with Image.open(self.dest) as im:
            self.assertEqual(im.size,(320,480))
            self.assertNotEqual(im.getpixel((207,240)),im.getpixel((20,20)))

    def test_school_changed_camera_skips_render(self):
        plan = deepcopy(EXAMPLES[1])
        plan["version"] = "0.5"
        plan.pop("framing")
        self.assertEqual(self.cli(plan)[1]["status"],"skipped")
        self.assertFalse(self.dest.exists())

    def test_unknown_no_image_needed_and_no_overlay(self):
        p = deepcopy(EXAMPLES[1])
        p["decision"]["mode"]="uncertain"
        p["framing"] = None
        self.image.unlink()
        self.assertEqual(self.cli(p)[1]["status"],"skipped")
        self.assertFalse(self.dest.exists())

    def test_photo_always_renders_composition_for_nonmark_modes(self):
        for mode in ("recapture", "uncertain"):
            with self.subTest(mode=mode):
                plan = deepcopy(EXAMPLES[1])
                plan["decision"]["mode"] = mode
                self.assertEqual(self.cli(plan), (0, {"status":"rendered","style":"framing"}))
                with Image.open(self.dest) as im:
                    self.assertGreater(im.width, 320)
                    self.assertEqual(im.height, 480)
                    self.assertEqual(im.getpixel((48, 58)), (255, 212, 92))
                self.dest.unlink()

    def test_photo_needs_numeric_recipe_in_both_paths(self):
        for sample in EXAMPLES:
            plan = deepcopy(sample)
            plan["filter"]["adjustments"][0]["value"] = "适量"
            self.assertEqual(self.cli(plan)[0], 2)
            self.assertFalse(self.dest.exists())

    def test_unknown_or_out_of_range_adjustments_fail_before_drawing(self):
        for example in EXAMPLES:
            for control, value in [("仙气值", 10), ("仙气值", 999), ("高光", 101),
                                   ("阴影", -101), ("锐度", -1), ("曝光", True)]:
                with self.subTest(mode=example["decision"]["mode"], control=control, value=value):
                    plan = deepcopy(example)
                    plan["filter"]["adjustments"][0] = {"control": control, "value": value}
                    self.assertEqual(self.cli(plan)[0], 2)
                    self.assertFalse(self.dest.exists())

    def test_filter_name_strength_and_duplicate_checks(self):
        for name, strength in [("梦幻光", 30), ("原片", 1), ("鲜暖色", 101), ("鲜暖色", True)]:
            plan = deepcopy(EXAMPLES[0])
            plan["filter"].update(name=name, strength=strength)
            self.assertEqual(self.cli(plan)[0], 2)
            self.assertFalse(self.dest.exists())
        plan = deepcopy(EXAMPLES[0])
        plan["filter"]["adjustments"][0]["control"] = " 高光 "
        self.assertEqual(self.cli(plan)[0], 2)
        self.assertFalse(self.dest.exists())

    def test_supported_recipe_boundaries(self):
        plan = deepcopy(EXAMPLES[0])
        plan["filter"].update(name="鲜暖色", strength=100, adjustments=[
            {"control":"阴影", "value":100}, {"control":"高光", "value":-100},
            {"control":"锐度", "value":0}, {"control":"降噪", "value":100}])
        self.assertEqual(self.cli(plan)[0], 0)

    def test_edge_keeps_anchor_without_misleading_tiny_figure(self):
        Image.new("RGB", (600, 800), "gray").save(self.image)
        plan = deepcopy(EXAMPLES[0])
        plan["position"]["subject_anchor"] = {"x":0.05, "y":0.84}
        plan["overlay"]["figure_height_ratio"] = 0.65
        code, result = self.cli(plan)
        self.assertEqual(code, 0)
        self.assertEqual(result["style"], "anchor")
        self.assertEqual(result["reason"], "figure_outside_frame")
        self.assertIsNone(result["rendered_height_ratio"])
        with Image.open(self.dest) as im:
            self.assertEqual(im.getpixel((30, 590)), (128, 128, 128))
            marker = im.crop((10, 660, 50, 682))
            self.assertIn((255, 225, 108), {rgb for _, rgb in marker.getcolors()})

    def test_remove_conflicting_crop_before_dropping_figure(self):
        plan = deepcopy(EXAMPLES[0])
        plan["overlay"]["crop"] = {"ratio":"1:1", "center_x":0.5, "center_y":0.64}
        plan["overlay"]["figure_height_ratio"] = 0.60
        code, result = self.cli(plan)
        self.assertEqual(code, 0)
        self.assertEqual(result["style"], "figure")
        self.assertEqual(result["reason"], "crop_removed")
        self.assertAlmostEqual(result["rendered_height_ratio"], 0.60)
        with Image.open(self.dest) as im:
            self.assertEqual(im.getpixel((20, 20)), (128,128,128))
            self.assertNotEqual(im.getpixel((207, 120)), (128,128,128))

    def test_missing_framing_is_an_error_with_a_photo(self):
        plan = deepcopy(EXAMPLES[1])
        del plan["framing"]
        self.assertEqual(self.cli(plan)[0], 2)
        self.assertFalse(self.dest.exists())

    def test_missing_anchor_fails_without_output(self):
        p=deepcopy(EXAMPLES[0]); p["position"]["subject_anchor"]=None
        self.assertEqual(self.cli(p)[0],2)
        self.assertFalse(self.dest.exists())

    def test_refuses_mark_on_retake(self):
        p=deepcopy(EXAMPLES[0]); p["decision"]["mode"]="recapture"
        self.assertEqual(self.cli(p)[0],2)
        self.assertFalse(self.dest.exists())

    def test_insufficient_space_falls_back_to_anchor(self):
        p=deepcopy(EXAMPLES[0]); p["position"]["subject_anchor"]["y"]=0.04
        self.assertEqual(self.cli(p)[1]["style"],"anchor")

    def test_unknown_height_with_no_space_reports_small_marker(self):
        plan = deepcopy(EXAMPLES[0])
        plan["overlay"]["figure_height_ratio"] = None
        plan["position"]["subject_anchor"]["x"] = 0
        code, result = self.cli(plan)
        self.assertEqual(code, 0)
        self.assertEqual(result["style"], "anchor")
        self.assertEqual(result["reason"], "figure_too_small")

    def test_unknown_height_still_draws_figurative_marker(self):
        p=deepcopy(EXAMPLES[0]); p["overlay"]["figure_height_ratio"]=None
        self.assertEqual(self.cli(p)[1]["style"],"figure")

    def test_crop_excluding_anchor_refuses_output(self):
        p=deepcopy(EXAMPLES[0])
        p["position"]["subject_anchor"]["x"]=0.95
        p["overlay"]["crop"]={"ratio":"9:16","center_x":0.1}
        self.assertEqual(self.cli(p)[0],2)
        self.assertFalse(self.dest.exists())

    def test_vertical_crop_can_keep_feet_near_bottom(self):
        plan = deepcopy(EXAMPLES[0])
        plan["position"]["subject_anchor"] = {"x": 0.5, "y": 0.93}
        crop = {"ratio": "1:1", "center_x": 0.5}
        plan["overlay"]["crop"] = crop
        self.assertEqual(self.cli(plan)[0], 2)
        crop["center_y"] = 0.8
        self.assertEqual(self.cli(plan)[1]["style"], "figure")
        with Image.open(self.dest) as im:
            self.assertLess(im.getpixel((120, 30))[0], im.getpixel((120, 220))[0])

    def test_crop_rejects_invalid_vertical_center(self):
        plan = deepcopy(EXAMPLES[0])
        plan["overlay"]["crop"] = {"ratio": "1:1", "center_x": 0.5, "center_y": 1.1}
        self.assertEqual(self.cli(plan)[0], 2)
        self.assertFalse(self.dest.exists())

    def test_seated_profiles_face_the_requested_direction(self):
        plan = deepcopy(EXAMPLES[0])
        plan["position"]["subject_anchor"] = {"x": 0.5, "y": 0.8}
        for facing, torso_x in [("seated_left", 225), ("seated_right", 94)]:
            with self.subTest(facing=facing):
                plan["overlay"]["silhouette"] = facing
                self.assertEqual(self.cli(plan)[1]["style"], "figure")
                with Image.open(self.dest) as im:
                    background = im.getpixel((20, 217))
                    self.assertNotEqual(im.getpixel((torso_x, 217)), background)
                    self.assertEqual(im.getpixel((319 - torso_x, 217)), background)
                self.dest.unlink()

    def test_seated_profile_only_fits_facing_the_near_edge(self):
        plan = deepcopy(EXAMPLES[0])
        for x, fits, clipped in [(0.1, "seated_left", "seated_right"),
                                 (0.9, "seated_right", "seated_left")]:
            plan["position"]["subject_anchor"]["x"] = x
            for pose, style in [(fits, "figure"), (clipped, "anchor")]:
                with self.subTest(x=x, pose=pose):
                    plan["overlay"]["silhouette"] = pose
                    self.assertEqual(self.cli(plan)[1]["style"], style)
                    self.dest.unlink()

    def test_unknown_silhouette_rejected(self):
        plan = deepcopy(EXAMPLES[0])
        plan["overlay"]["silhouette"] = "unknown"
        self.assertEqual(self.cli(plan)[0], 2)
        self.assertFalse(self.dest.exists())

    def test_previous_plans_render_without_new_fields(self):
        for version in ["0.3", "0.4"]:
            with self.subTest(version=version):
                plan = deepcopy(EXAMPLES[0])
                plan["version"] = version
                self.assertEqual(self.cli(plan)[1]["style"], "figure")
                self.dest.unlink()

    def test_existing_output_not_overwritten(self):
        self.dest.write_bytes(b"preserve")
        self.assertEqual(self.cli(EXAMPLES[0])[0],2)
        self.assertEqual(self.dest.read_bytes(),b"preserve")

if __name__ == "__main__":
    main()
