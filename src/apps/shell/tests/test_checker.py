import unittest

from apps.shell.checker import check_structure, evaluate, format_target
from apps.shell.vfs import VFS, new_user_tree

BASE = "/home/ali/tasks/1"


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.vfs = VFS(new_user_tree("ali", 0), "ali", now=lambda: 0)
        self.vfs.mkdir(BASE, parents=True)

    def write(self, rel, content=""):
        self.vfs.write_file(f"{BASE}/{rel}", content)

    def test_files_dirs_and_content(self):
        target = {"loyiha/": {"readme.txt": "Salom", "src/": {}, "main.py": None}}
        self.assertEqual(check_structure(self.vfs, BASE, target), (0, 4, ["`loyiha/` papkasi yo'q"]))
        self.vfs.mkdir(f"{BASE}/loyiha/src", parents=True)
        self.write("loyiha/readme.txt", "boshqa")
        done, total, missing = check_structure(self.vfs, BASE, target)
        self.assertEqual((done, total), (2, 4))
        self.assertIn("`loyiha/readme.txt` faylining mazmuni kutilganidan farq qiladi", missing)
        self.assertIn("`loyiha/main.py` fayli yo'q", missing)
        self.write("loyiha/readme.txt", "  Salom\n")
        self.write("loyiha/main.py", "har qanday")
        self.assertEqual(check_structure(self.vfs, BASE, target), (4, 4, []))

    def test_wrong_types(self):
        self.vfs.mkdir(f"{BASE}/a.txt")
        self.write("dir")
        _, _, missing = check_structure(self.vfs, BASE, {"a.txt": None, "dir/": {}})
        self.assertEqual(missing, ["`a.txt` papka emas, fayl bo'lishi kerak", "`dir` fayl emas, papka bo'lishi kerak"])

    def test_dict_without_slash_is_directory(self):
        self.vfs.mkdir(f"{BASE}/d")
        self.assertEqual(check_structure(self.vfs, BASE, {"d": {}})[2], [])

    def test_modes(self):
        target = {"run.sh": {"$type": "file", "$content": None, "$mode": "755"},
                  "secret/": {"$mode": "700"}}
        self.write("run.sh")
        self.vfs.mkdir(f"{BASE}/secret")
        done, total, missing = check_structure(self.vfs, BASE, target)
        self.assertEqual((done, total), (0, 2))
        self.assertIn("ruxsatlari 755 bo'lishi kerak (hozir 644)", missing[0])
        self.vfs.chmod(f"{BASE}/run.sh", lambda m, d: 0o755)
        self.vfs.chmod(f"{BASE}/secret", lambda m, d: 0o700)
        self.assertEqual(check_structure(self.vfs, BASE, target), (2, 2, []))

    def test_checker_sees_unreadable_files(self):
        self.write("a", "x")
        self.vfs.chmod(f"{BASE}/a", lambda m, d: 0)
        self.assertEqual(check_structure(self.vfs, BASE, {"a": "x"})[2], [])

    def test_extra_files_are_allowed(self):
        self.write("a")
        self.write("ortiqcha")
        self.assertTrue(evaluate(self.vfs, BASE, {"a": None})["ok"])

    def test_expected_output(self):
        result = evaluate(self.vfs, BASE, {}, expected_output="12", last_output="\x1b[32m12\x1b[0m  \n")
        self.assertTrue(result["ok"])
        result = evaluate(self.vfs, BASE, {}, expected_output="12", last_output="13\n")
        self.assertEqual((result["ok"], result["done"], result["total"]), (False, 0, 1))
        self.assertFalse(evaluate(self.vfs, BASE, {}, expected_output="x", last_output=None)["ok"])

    def test_format_target(self):
        lines = format_target({"loyiha/": {"a.txt": "salom", "run.sh": {"$type": "file", "$mode": "755"}}})
        self.assertEqual(lines, ["📁 loyiha/", "  📄 a.txt  (mazmuni: \"salom\")", "  📄 run.sh  (ruxsat: 755)"])


if __name__ == "__main__":
    unittest.main()


class ValidateTargetTests(unittest.TestCase):
    def test_valid(self):
        from apps.shell.checker import validate_target
        validate_target({})
        validate_target({"a/": {"b.txt": "x", "c": None, "$mode": "700"},
                         "run.sh": {"$type": "file", "$content": None, "$mode": 755}})

    def test_invalid(self):
        from apps.shell.checker import validate_target
        cases = [
            [], "x", {"a": 5}, {"a": [1]}, {"a/": "x"}, {"": None}, {"..": None}, {"a/b": None},
            {"$mode": "700"}, {"a/": {"$mode": "999"}}, {"a/": {"$foo": 1}},
            {"f": {"$type": "file", "$content": 3}}, {"f": {"$type": "dir"}},
            {"f": {"$type": "file", "x": 1}},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate_target(case)
