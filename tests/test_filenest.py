"""FileNest automated tests — temp folders only, never user data.
Run: python -m pytest tests/  OR  python tests/test_filenest.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.classifier import (EASY_TYPES, classify, destination_folder,
                             filter_entries_by_type)
from core.database import Database
from core.duplicates import find_duplicates
from core.organizer import (Organizer, build_flat_plan, build_plan, check_space,
                            undo_operation, unique_destination)
from core.reports import summarize, to_csv, to_html, to_txt
from core.safety import is_protected, path_conflicts
from core.scanner import Scanner


def make(root, rel, content=b"data"):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(content)
    return path


class ClassificationTests(unittest.TestCase):
    def test_categories(self):
        cases = {"a.cdr": "CDR", "a.psd": "PSD", "a.psb": "PSD", "a.eps": "EPS",
                 "a.ai": "AI", "a.svg": "Vector", "a.indd": "InDesign",
                 "a.jpg": "Images", "a.pdf": "PDF", "a.docx": "Documents",
                 "a.mp4": "Videos", "a.mp3": "Audio", "a.xz": "Archives",
                 "a.zip": "Archives", "a.ttf": "Fonts", "a.py": "Programming",
                 "a.exe": "Applications", "a.unknownext": "Other_Unknown",
                 "noext": "No_Extension", ".gitignore": "No_Extension",
                 "PHOTO.JPG": "Images"}
        for name, folder in cases.items():
            self.assertEqual(classify(name)["folder"], folder, name)

    def test_extension_structure_and_custom(self):
        entry = {"name": "x.jpg", "ext": ".jpg", "folder": "Images"}
        self.assertEqual(destination_folder(entry, "extension"), "JPG")
        self.assertEqual(destination_folder(entry, "category"), "Images")
        custom = {".xyz": ("Custom Design", "Custom_Design")}
        self.assertEqual(classify("a.xyz", custom)["folder"], "Custom_Design")


class ScanOrganizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "src")
        self.dest = os.path.join(self.tmp.name, "Organized_Files")
        os.makedirs(self.src)
        self.db = Database(os.path.join(self.tmp.name, "test.db"))

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def scan(self, **kw):
        return Scanner([self.src], exclude_dirs=[self.dest],
                       custom=self.db.custom_map(), **kw).run()

    def test_nested_scan_urdu_and_destination_excluded(self):
        make(self.src, "a/design.cdr")
        make(self.src, "a/b/photo.jpg")
        make(self.src, "اردو فائل.pdf", "اردو".encode())
        make(self.dest, "Images/old.jpg")  # inside destination: must be excluded
        result = self.scan()
        names = {e["name"] for e in result["entries"]}
        self.assertEqual(names, {"design.cdr", "photo.jpg", "اردو فائل.pdf"})
        self.assertEqual(result["folders"], 3)

    def test_copy_verify_conflict_and_undo_copy(self):
        make(self.src, "one/design.cdr", b"first")
        make(self.src, "two/design.cdr", b"second!")
        entries = self.scan()["entries"]
        plan = build_plan(entries, self.dest)
        dests = sorted(os.path.basename(p["dest_path"]) for p in plan)
        self.assertEqual(dests, ["design.cdr", "design_001.cdr"])
        result = Organizer(self.db).execute(plan, self.dest, mode="copy", verify=True)
        self.assertTrue(result["ok"])
        self.assertEqual(result["done"], 2)
        for p in plan:
            self.assertTrue(os.path.exists(p["path"]))       # originals untouched
            self.assertTrue(os.path.exists(p["dest_path"]))
        undo = undo_operation(self.db, result["operation_id"])
        self.assertEqual(undo["removed"], 2)
        for p in plan:
            self.assertFalse(os.path.exists(p["dest_path"]))
            self.assertTrue(os.path.exists(p["path"]))

    def test_move_and_undo_move(self):
        make(self.src, "pic.png", b"pngdata")
        entries = self.scan()["entries"]
        plan = build_plan(entries, self.dest)
        result = Organizer(self.db).execute(plan, self.dest, mode="move")
        self.assertEqual(result["done"], 1)
        self.assertFalse(os.path.exists(plan[0]["path"]))
        self.assertTrue(os.path.exists(plan[0]["dest_path"]))
        undo = undo_operation(self.db, result["operation_id"])
        self.assertEqual(undo["restored"], 1)
        self.assertTrue(os.path.exists(plan[0]["path"]))

    def test_duplicates_exact_and_same_name(self):
        make(self.src, "a/same.mp3", b"identical-content")
        make(self.src, "b/same.mp3", b"identical-content")
        make(self.src, "c/same.mp3", b"different")
        entries = self.scan()["entries"]
        result = find_duplicates(entries)
        self.assertEqual(len(result["exact"]), 1)
        self.assertEqual(len(result["exact"][0]["files"]), 2)
        self.assertEqual(len(result["same_name"]), 1)

    def test_skip_duplicates_policy(self):
        make(self.src, "design.cdr", b"same-size!")
        os.makedirs(os.path.join(self.dest, "CDR"))
        make(self.dest, "CDR/design.cdr", b"same-size!")
        entries = self.scan()["entries"]
        plan = build_plan(entries, self.dest)
        result = Organizer(self.db).execute(plan, self.dest, mode="copy",
                                            duplicate_policy="skip")
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["done"], 0)

    def test_insufficient_space_blocks_copy(self):
        make(self.src, "big.mp4", b"x" * 100)
        entries = self.scan()["entries"]
        plan = build_plan(entries, self.dest)
        ok, needed, free = check_space(plan, self.dest, "copy")
        self.assertTrue(ok)  # temp drive has space
        huge = [dict(plan[0], size=10 ** 18)]
        ok2, _, _ = check_space(huge, self.dest, "copy")
        self.assertFalse(ok2)

    def test_unique_destination_never_overwrites(self):
        folder = os.path.join(self.tmp.name, "f")
        os.makedirs(folder)
        make(folder, "design.cdr")
        make(folder, "design_001.cdr")
        self.assertTrue(unique_destination(folder, "design.cdr")
                        .endswith("design_002.cdr"))

    def test_custom_extension_persisted(self):
        self.db.set_custom(".xyz", "Custom Design", "Custom_Design")
        self.assertEqual(self.db.custom_map()[".xyz"],
                         ("Custom Design", "Custom_Design"))
        make(self.src, "thing.xyz")
        entries = self.scan()["entries"]
        self.assertEqual(entries[0]["folder"], "Custom_Design")

    def test_reports_branded(self):
        make(self.src, "a.pdf")
        entries = self.scan()["entries"]
        s = summarize(entries, source=self.src, destination=self.dest)
        for text in (to_txt(s), to_csv(s), to_html(s)):
            self.assertIn("MEEM ONLINE ACADEMY", text)
            self.assertIn("FileNest", text)


class EasyWayTests(unittest.TestCase):
    """Mufti Ji ka aasaan flow: folder -> type (CDR) -> list -> ek folder mein move."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "mix")
        self.dest = os.path.join(self.tmp.name, "CDR_Files")
        os.makedirs(self.src)
        os.makedirs(self.dest)
        self.db = Database(os.path.join(self.tmp.name, "test.db"))
        make(self.src, "design1.cdr", b"cdr-one")
        make(self.src, "sub/design2.CDR", b"cdr-two!")
        make(self.src, "sub/deep/design3.cdr", b"cdr-three")
        make(self.src, "photo.jpg", b"jpg")
        make(self.src, "notes.pdf", b"pdf")
        make(self.src, "song.mp3", b"mp3")
        make(self.src, "mystery.xyz", b"xyz")
        make(self.src, "noextfile", b"none")

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_easy_types_cover_requested_buttons(self):
        keys = [k for k, _en, _ur, _exts in EASY_TYPES]
        for needed in ("CDR", "PSD", "JPG", "PNG", "AEP", "ZIP", "AI", "EPS",
                       "PDF", "Images", "Videos", "Audio", "Documents",
                       "Archives", "Fonts", "ALL"):
            self.assertIn(needed, keys)

    def test_pick_cdr_finds_all_cdr_including_subfolders(self):
        entries = Scanner([self.src]).run()["entries"]
        cdr = filter_entries_by_type(entries, "CDR")
        self.assertEqual({e["name"] for e in cdr},
                         {"design1.cdr", "design2.CDR", "design3.cdr"})
        self.assertEqual(len(filter_entries_by_type(entries, "ALL")), 8)
        other = filter_entries_by_type(entries, "Other_Unknown")
        self.assertEqual({e["name"] for e in other}, {"mystery.xyz", "noextfile"})

    def test_jpg_png_aep_zip_alag_alag(self):
        # Mufti Ji: CDR, PSD, JPG, PNG, AEP, ZIP, AI, EPS alag alag wazeh hon
        make(self.src, "a.jpg"); make(self.src, "b.jpeg"); make(self.src, "c.png")
        make(self.src, "project.aep"); make(self.src, "backup.zip")
        make(self.src, "old.rar"); make(self.src, "logo.ai"); make(self.src, "art.eps")
        make(self.src, "banner.psd")
        entries = Scanner([self.src]).run()["entries"]
        names = lambda key: {e["name"] for e in filter_entries_by_type(entries, key)}
        self.assertEqual(names("JPG"), {"a.jpg", "b.jpeg", "photo.jpg"})
        self.assertEqual(names("PNG"), {"c.png"})
        self.assertEqual(names("AEP"), {"project.aep"})
        self.assertEqual(names("ZIP"), {"backup.zip"})
        self.assertEqual(names("Archives"), {"old.rar"})
        self.assertEqual(names("AI"), {"logo.ai"})
        self.assertEqual(names("EPS"), {"art.eps"})
        self.assertEqual(names("PSD"), {"banner.psd"})
        # Images button par sab tasaveer ikathi bhi milti hain
        self.assertTrue({"a.jpg", "c.png", "photo.jpg"} <= names("Images"))
        self.assertEqual(classify("project.aep")["folder"], "AEP")

    def test_subfolders_off_only_top_folder(self):
        entries = Scanner([self.src], recursive=False).run()["entries"]
        self.assertEqual({e["name"] for e in entries},
                         {"design1.cdr", "photo.jpg", "notes.pdf", "song.mp3",
                          "mystery.xyz", "noextfile"})

    def test_move_selected_cdr_into_one_folder_and_undo(self):
        entries = Scanner([self.src]).run()["entries"]
        cdr = filter_entries_by_type(entries, "CDR")
        plan = build_flat_plan(cdr, self.dest)
        # seedha destination folder mein, koi category sub-folder nahi
        self.assertTrue(all(p["dest_folder"] == self.dest for p in plan))
        result = Organizer(self.db).execute(plan, self.dest, mode="move",
                                            structure="flat", verify=True)
        self.assertEqual(result["done"], 3)
        self.assertEqual(sorted(os.listdir(self.dest)),
                         ["design1.cdr", "design2.CDR", "design3.cdr"])
        for p in plan:
            self.assertFalse(os.path.exists(p["path"]))   # purani jagah se hat gayi
        self.assertTrue(os.path.exists(os.path.join(self.src, "photo.jpg")))
        undo = undo_operation(self.db, result["operation_id"])
        self.assertEqual(undo["restored"], 3)
        for p in plan:
            self.assertTrue(os.path.exists(p["path"]))

    def test_copy_keeps_originals_and_never_overwrites(self):
        make(self.dest, "design1.cdr", b"pehle se maujood")
        entries = Scanner([self.src]).run()["entries"]
        cdr = filter_entries_by_type(entries, "CDR")
        plan = build_flat_plan(cdr, self.dest, subfolder="CDR")
        self.assertTrue(all(p["dest_folder"] == os.path.join(self.dest, "CDR")
                            for p in plan))
        result = Organizer(self.db).execute(plan, self.dest, mode="copy",
                                            structure="flat", verify=True)
        self.assertEqual(result["done"], 3)
        for p in plan:
            self.assertTrue(os.path.exists(p["path"]))       # original barkarar
            self.assertTrue(os.path.exists(p["dest_path"]))
        with open(os.path.join(self.dest, "design1.cdr"), "rb") as f:
            self.assertEqual(f.read(), b"pehle se maujood")  # overwrite nahi hua


class SafetyTests(unittest.TestCase):
    def test_protected_and_conflicts(self):
        self.assertTrue(is_protected(r"C:\Windows\System32"))
        self.assertTrue(is_protected(r"D:\Program Files\App"))
        self.assertFalse(is_protected(r"D:\My Designs"))
        warnings = path_conflicts([r"C:\Windows"], r"C:\Windows")
        self.assertTrue(any("Protected" in w for w in warnings))
        self.assertTrue(any("same as source" in w for w in warnings))

    def test_permission_error_handled(self):
        # A nonexistent source is recorded as an error, scan still completes.
        result = Scanner([os.path.join(tempfile.gettempdir(), "filenest-no-such-dir-xyz")]).run()
        self.assertEqual(result["entries"], [])
        self.assertEqual(len(result["errors"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
