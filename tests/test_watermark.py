import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import apply_watermark as wm
class AdaptiveWatermarkTests(unittest.TestCase):
    def test_selects_quiet_corner(self):
        image=Image.new("RGB",(1200,800),"#d8d0c0");draw=ImageDraw.Draw(image)
        for x in range(0,450,8):draw.line((x,0,x,280),fill=(20,40,60),width=3)
        with patch.object(wm,"_detect_text_boxes",return_value=[]):
            result=wm.assess_placement(image,250,70,30)
        self.assertTrue(result["safe"]);self.assertNotEqual(result["chosen"],"top-left")
    def test_busy_image_requests_manual_review(self):
        rng=np.random.default_rng(42)
        image=Image.fromarray(rng.integers(0,256,(800,1200,3),dtype=np.uint8),"RGB")
        with patch.object(wm,"_detect_text_boxes",return_value=[]):
            result=wm.assess_placement(image,250,70,30)
        self.assertFalse(result["safe"]);self.assertIsNone(result["chosen"])
    def test_ocr_detected_text_zone_is_avoided(self):
        image=Image.new("RGB",(1200,800),"white");ImageDraw.Draw(image).text((25,30),"AUTHOR TEXT",fill="black")
        self.assertIsNotNone(wm._detect_text_boxes(image))
        result=wm.assess_placement(image,250,70,30)
        self.assertTrue(result["safe"]);self.assertNotEqual(result["chosen"],"top-left")
    def test_contrast_chooses_dark_on_light_and_light_on_dark(self):
        light,dark=Image.new("RGB",(100,100),"white"),Image.new("RGB",(100,100),"black")
        self.assertLess(wm._contrast_ink(light,(0,0,100,100))[0][0],128)
        self.assertGreater(wm._contrast_ink(dark,(0,0,100,100))[0][0],128)
    def test_watermark_is_idempotent_and_preserves_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sample.png";Image.new("RGB",(1200,800),"#e5e0d5").save(path)
            with patch.object(wm,"_detect_text_boxes",return_value=[]):
                self.assertEqual(wm.apply(path)["status"],"watermarked")
            with Image.open(path) as marked:
                self.assertEqual(marked.size,(1200,800));self.assertIn(wm.MARKER,marked.info.get("portfolio_watermark",""))
            self.assertEqual(wm.apply(path)["status"],"already-watermarked")
    def test_unsafe_image_is_not_modified(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"busy.png";rng=np.random.default_rng(4)
            Image.fromarray(rng.integers(0,256,(800,1200,3),dtype=np.uint8)).save(path)
            before=path.read_bytes()
            with patch.object(wm,"_detect_text_boxes",return_value=[]):
                self.assertEqual(wm.apply(path)["status"],"manual-review")
            self.assertEqual(path.read_bytes(),before)
if __name__=="__main__":unittest.main()
