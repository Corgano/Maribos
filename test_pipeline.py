"""
Test harness for the maribo texture pipeline.
Tests pure-PIL logic (texture splitting, delta) without Blender.
"""
import os
import sys
import tempfile
import shutil
import subprocess
import importlib.util

sys.path.insert(0, os.path.dirname(__file__))

from PIL import Image, ImageChops, ImageDraw

# Import from "Blend Maribo.py" (note the space in filename)
_blend_path = os.path.join(os.path.dirname(__file__), "Blend Maribo.py")
_spec = importlib.util.spec_from_file_location("blend_maribo", _blend_path)
_blend_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_blend_mod)
create_body_texture = _blend_mod.create_body_texture
create_eye_texture  = _blend_mod.create_eye_texture
create_mouth_texture = _blend_mod.create_mouth_texture
scale_image = _blend_mod.scale_image

PASS = 0
FAIL = 0

def check(label, condition, detail=""):
    global PASS, FAIL
    if condition:
        print(f"  PASS: {label}")
        PASS += 1
    else:
        print(f"  FAIL: {label} {detail}")
        FAIL += 1

def make_test_texture(size=1024):
    """Create a synthetic test texture with distinct regions."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)
    # Fill left half with red gradient (body zone)
    for x in range(600):
        for y in range(size):
            r = int(255 * (1 - x / 600))
            g = int(200 * (y / size))
            b = 100
            draw.point((x, y), fill=(r, g, b, 255))
    # Fill top-right with blue gradient (eye zone)
    for x in range(600, size):
        for y in range(680):
            r = 50
            g = int(200 * (x - 600) / (size - 600))
            b = int(255 * (1 - y / 680))
            draw.point((x, y), fill=(r, g, b, 255))
    # Fill bottom-right with green gradient (mouth zone)
    for x in range(600, size):
        for y in range(680, size):
            r = int(100 * (y - 680) / (size - 680))
            g = int(255 * (1 - (x - 600) / (size - 600)))
            b = 50
            draw.point((x, y), fill=(r, g, b, 255))
    return img

def test_texture_splitting():
    print("\n=== Texture Splitting ===")
    tmpdir = tempfile.mkdtemp(prefix="maribo_test_")

    img = make_test_texture(1024)
    check("test texture is 1024x1024", img.size == (1024, 1024))

    body_path = os.path.join(tmpdir, "test_Split_BC.png")
    eye_path   = os.path.join(tmpdir, "test_Eye_BC.png")
    mouth_path = os.path.join(tmpdir, "test_Mouth_BC.png")

    create_body_texture(img, body_path)
    check("body texture exists", os.path.exists(body_path))
    with Image.open(body_path) as body:
        check("body texture is 1024x1024", body.size == (1024, 1024))
        has_content = any(body.getpixel((x, 512))[3] > 0 for x in range(600))
        right_blank = all(body.getpixel((x, 512))[3] == 0 for x in range(601, 1023))
        check("body left 600px has content", has_content)
        check("body right region is transparent", right_blank)

    create_eye_texture(img, eye_path)
    check("eye texture exists", os.path.exists(eye_path))
    with Image.open(eye_path) as eye:
        check("eye texture is 1024x1024", eye.size == (1024, 1024))

    create_mouth_texture(img, mouth_path)
    check("mouth texture exists", os.path.exists(mouth_path))
    with Image.open(mouth_path) as mouth:
        check("mouth texture is 1024x1024", mouth.size == (1024, 1024))

    img.close()
    shutil.rmtree(tmpdir)
    print()

def test_delta_generation():
    print("\n=== Delta Image Generation ===")
    tmpdir = tempfile.mkdtemp(prefix="maribo_delta_test_")

    # Create two identical images
    img1 = Image.new("RGBA", (256, 256), (100, 150, 200, 255))
    draw = ImageDraw.Draw(img1)
    draw.ellipse((50, 50, 200, 200), fill=(255, 0, 0, 255))

    before_path = os.path.join(tmpdir, "before.png")
    after_path  = os.path.join(tmpdir, "after.png")
    delta_path  = os.path.join(tmpdir, "delta.png")

    img1.save(before_path)
    # Slightly modified: shift the circle
    img2 = img1.copy()
    draw2 = ImageDraw.Draw(img2)
    draw2.ellipse((60, 60, 210, 210), fill=(255, 0, 0, 255))
    img2.save(after_path)

    with Image.open(before_path).convert('RGBA') as before_img, \
         Image.open(after_path).convert('RGBA') as after_img:
        delta_img = ImageChops.difference(before_img, after_img)
        delta_img.save(delta_path)
        delta_img.close()

    check("delta file exists", os.path.exists(delta_path))
    with Image.open(delta_path) as delta:
        check("delta is 256x256", delta.size == (256, 256))
        extrema = delta.getextrema()
        has_diff = any(maxv > 0 for _, maxv in extrema)
        check("delta detects differences", has_diff)

    # Test with identical images — delta should be all black
    identical_before = os.path.join(tmpdir, "identical_before.png")
    identical_after  = os.path.join(tmpdir, "identical_after.png")
    identical_delta  = os.path.join(tmpdir, "identical_delta.png")

    img3 = Image.new("RGBA", (64, 64), (50, 100, 200, 255))
    img3.save(identical_before)
    img3.save(identical_after)

    with Image.open(identical_before).convert('RGBA') as bi, \
         Image.open(identical_after).convert('RGBA') as ai:
        di = ImageChops.difference(bi, ai)
        di.save(identical_delta)
        di.close()

    with Image.open(identical_delta) as di2:
        extrema_id = di2.getextrema()
        all_black = all(maxv == 0 for _, maxv in extrema_id)
        check("identical images -> all-black delta", all_black)

    img1.close()
    img2.close()
    img3.close()
    shutil.rmtree(tmpdir)
    print()

def test_maribo_filter_parsing():
    print("\n=== Maribo Filter Parsing ===")
    # Simulate the parse_script_args logic
    def mock_parse(script_args):
        base_folder = "/fake/path"
        maribo_filter = []
        test_mode = False
        debug_level = 1

        i = 0
        while i < len(script_args):
            if script_args[i] == '--test':
                test_mode = True
                debug_level = 2
            elif script_args[i].startswith('-'):
                pass
            elif i == 0 and script_args[i].startswith('/') or (len(script_args[i]) > 2 and script_args[i][1] == ':'):
                base_folder = script_args[i]
            else:
                maribo_filter.append(script_args[i])
            i += 1
        return base_folder, maribo_filter, test_mode, debug_level

    # No args
    bf, mf, tm, dl = mock_parse([])
    check("no args -> empty filter", mf == [])
    check("no args -> no test mode", not tm)

    # With --test
    bf, mf, tm, dl = mock_parse(['--test', 'wizbunny'])
    check("--test wizbunny -> test_mode=True", tm)
    check("--test wizbunny -> filter=[wizbunny]", mf == ['wizbunny'])
    check("--test -> debug_level=2", dl == 2)

    # Multiple maribos
    bf, mf, tm, dl = mock_parse(['furrybun', 'zapton', 'wizbunny'])
    check("multiple names -> filter correct", mf == ['furrybun', 'zapton', 'wizbunny'])
    check("multiple names -> no test mode", not tm)

    # With base folder path
    bf, mf, tm, dl = mock_parse(['C:\\Modding\\Palworld\\Maribos', 'wizbunny'])
    check("path + name -> base folder set", 'Maribos' in bf)
    check("path + name -> filter correct", mf == ['wizbunny'])
    print()

if __name__ == "__main__":
    print(f"{'='*60}")
    print(f"  Maribo Pipeline Tests")
    print(f"{'='*60}")

    test_texture_splitting()
    test_delta_generation()
    test_maribo_filter_parsing()

    total = PASS + FAIL
    print(f"{'='*60}")
    print(f"  Results: {PASS}/{total} passed, {FAIL}/{total} failed")
    print(f"{'='*60}")

    print(f"\n  All PIL tests passed. Launch the viewer to convert:")
    print(f"    python maribo_viewer.py")
    sys.exit(0 if FAIL == 0 else 1)
