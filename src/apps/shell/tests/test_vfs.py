import unittest

from apps.shell.errors import FSError
from apps.shell.vfs import VFS, Limits, new_user_tree

NOW = 1765000000


def make_vfs(limits=Limits):
    return VFS(new_user_tree("ali", NOW), "ali", now=lambda: NOW, limits=limits)


class PathTests(unittest.TestCase):
    def setUp(self):
        self.vfs = make_vfs()

    def test_home_is_default_cwd(self):
        self.assertEqual(self.vfs.cwd, "/home/ali")
        self.assertEqual(self.vfs.display("/home/ali/a"), "~/a")
        self.assertEqual(self.vfs.display("/home/alibek"), "/home/alibek")

    def test_resolve_dot_and_dotdot(self):
        self.assertEqual(self.vfs.resolve("a/./b/../c"), "/home/ali/a/c")
        self.assertEqual(self.vfs.resolve("../../../.."), "/")
        self.assertEqual(self.vfs.resolve("/etc/../var"), "/var")

    def test_empty_path_is_error(self):
        with self.assertRaises(FSError):
            self.vfs.resolve("")

    def test_ensure_cwd_falls_back_to_home(self):
        self.vfs.mkdir("x")
        self.vfs.chdir("x")
        self.vfs.cwd = "/home/ali/yoq"
        self.vfs.ensure_cwd()
        self.assertEqual(self.vfs.cwd, "/home/ali")


class SystemLayerTests(unittest.TestCase):
    def setUp(self):
        self.vfs = make_vfs()

    def test_system_files_are_readable(self):
        self.assertEqual(self.vfs.read_file("/etc/hostname"), "termina\n")

    def test_system_files_are_not_writable(self):
        for action in (
            lambda: self.vfs.write_file("/etc/hostname", "x"),
            lambda: self.vfs.write_file("/etc/yangi", "x"),
            lambda: self.vfs.remove("/etc/passwd"),
            lambda: self.vfs.mkdir("/etc/x"),
            lambda: self.vfs.mkdir("/x"),
            lambda: self.vfs.move("/etc/passwd", "/home/ali/p"),
            lambda: self.vfs.touch("/etc/hostname"),
        ):
            with self.assertRaises(FSError) as ctx:
                action()
            self.assertEqual(ctx.exception.code, "EACCES")

    def test_chmod_on_system_file_is_eperm(self):
        with self.assertRaises(FSError) as ctx:
            self.vfs.chmod("/etc/passwd", lambda m, d: 0o777)
        self.assertEqual(ctx.exception.code, "EPERM")

    def test_shadow_is_not_readable(self):
        with self.assertRaises(FSError) as ctx:
            self.vfs.read_file("/etc/shadow")
        self.assertEqual(ctx.exception.code, "EACCES")

    def test_system_tree_is_shared_and_unchanged(self):
        other = make_vfs()
        self.vfs.copy("/etc/hostname", "h")
        self.vfs.write_file("h", "boshqa")
        self.assertEqual(other.read_file("/etc/hostname"), "termina\n")

    def test_home_dir_of_other_users_cannot_be_created(self):
        with self.assertRaises(FSError):
            self.vfs.mkdir("/home/boshqa")

    def test_tmp_is_writable(self):
        self.vfs.write_file("/tmp/a", "x")
        self.assertEqual(self.vfs.read_file("/tmp/a"), "x")


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.vfs = make_vfs()

    def test_write_append_and_read(self):
        self.vfs.write_file("a.txt", "salom\n")
        self.vfs.write_file("a.txt", "dunyo\n", append=True)
        self.assertEqual(self.vfs.read_file("a.txt"), "salom\ndunyo\n")
        self.assertTrue(self.vfs.dirty)

    def test_write_into_missing_dir(self):
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("yoq/a.txt", "x")
        self.assertEqual(ctx.exception.code, "ENOENT")

    def test_write_to_directory(self):
        self.vfs.mkdir("d")
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("d", "x")
        self.assertEqual(ctx.exception.code, "EISDIR")

    def test_touch_keeps_content(self):
        self.vfs.write_file("a.txt", "mazmun")
        self.vfs.touch("a.txt")
        self.assertEqual(self.vfs.read_file("a.txt"), "mazmun")

    def test_mkdir_parents_and_exists(self):
        self.vfs.mkdir("a/b/c", parents=True)
        self.vfs.mkdir("a/b/c", parents=True)
        with self.assertRaises(FSError) as ctx:
            self.vfs.mkdir("a")
        self.assertEqual(ctx.exception.code, "EEXIST")
        with self.assertRaises(FSError) as ctx:
            self.vfs.mkdir("x/y")
        self.assertEqual(ctx.exception.code, "ENOENT")

    def test_mkdir_p_over_file(self):
        self.vfs.write_file("f", "")
        with self.assertRaises(FSError):
            self.vfs.mkdir("f/x", parents=True)

    def test_rmdir(self):
        self.vfs.mkdir("a/b", parents=True)
        with self.assertRaises(FSError) as ctx:
            self.vfs.rmdir("a")
        self.assertEqual(ctx.exception.code, "ENOTEMPTY")
        self.vfs.rmdir("a/b")
        self.vfs.rmdir("a")
        self.assertFalse(self.vfs.exists("a"))

    def test_remove(self):
        self.vfs.mkdir("d/e", parents=True)
        self.vfs.write_file("d/e/f", "123")
        with self.assertRaises(FSError) as ctx:
            self.vfs.remove("d")
        self.assertEqual(ctx.exception.code, "EISDIR")
        before = self.vfs.node_count
        self.vfs.remove("d", recursive=True)
        self.assertFalse(self.vfs.exists("d"))
        self.assertEqual(self.vfs.node_count, before - 3)

    def test_remove_home_clears_contents_only(self):
        self.vfs.write_file("a", "1")
        with self.assertRaises(FSError) as ctx:
            self.vfs.remove("~".replace("~", "/home/ali"), recursive=True)
        self.assertEqual(ctx.exception.code, "EACCES")
        self.assertTrue(self.vfs.exists("/home/ali"))
        self.assertEqual(self.vfs.listdir("/home/ali"), [])

    def test_copy_file_and_dir(self):
        self.vfs.mkdir("src/sub", parents=True)
        self.vfs.write_file("src/sub/a", "A")
        self.vfs.copy("src", "dst", recursive=True)
        self.assertEqual(self.vfs.read_file("dst/sub/a"), "A")
        self.vfs.mkdir("into")
        self.vfs.copy("src/sub/a", "into")
        self.assertEqual(self.vfs.read_file("into/a"), "A")
        with self.assertRaises(FSError) as ctx:
            self.vfs.copy("src", "src/sub", recursive=True)
        self.assertEqual(ctx.exception.code, "EINVAL")
        with self.assertRaises(FSError) as ctx:
            self.vfs.copy("src", "x")
        self.assertEqual(ctx.exception.code, "EISDIR")

    def test_copy_keeps_executable_mode(self):
        self.vfs.write_file("run.sh", "")
        self.vfs.chmod("run.sh", lambda m, d: 0o755)
        self.vfs.copy("run.sh", "run2.sh")
        self.assertEqual(self.vfs.stat("run2.sh")["mode"], 0o755)

    def test_move_and_rename(self):
        self.vfs.write_file("a", "1")
        self.vfs.mkdir("d")
        self.vfs.move("a", "d")
        self.assertEqual(self.vfs.read_file("d/a"), "1")
        self.vfs.move("d/a", "d/b")
        self.assertFalse(self.vfs.exists("d/a"))
        with self.assertRaises(FSError) as ctx:
            self.vfs.move("d", "d/x")
        self.assertEqual(ctx.exception.code, "EINVAL")

    def test_move_overwrites_file_and_updates_quota(self):
        self.vfs.write_file("a", "12345")
        self.vfs.write_file("b", "1234567890")
        used, nodes = self.vfs.used_bytes, self.vfs.node_count
        self.vfs.move("a", "b")
        self.assertEqual(self.vfs.read_file("b"), "12345")
        self.assertEqual(self.vfs.used_bytes, used - 10)
        self.assertEqual(self.vfs.node_count, nodes - 1)

    def test_glob(self):
        for name in ("a.txt", "b.txt", "c.py", ".yashirin.txt"):
            self.vfs.write_file(name, "")
        self.vfs.mkdir("d")
        self.vfs.write_file("d/e.txt", "")
        self.assertEqual(self.vfs.glob("*.txt"), ["README.txt", "a.txt", "b.txt"])
        self.assertEqual(self.vfs.glob("d/*.txt"), ["d/e.txt"])
        self.assertEqual(self.vfs.glob("/etc/host*"), ["/etc/hostname"])
        self.assertEqual(self.vfs.glob("*.yoq"), [])
        self.assertEqual(self.vfs.glob(".*"), [".yashirin.txt"])


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.vfs = make_vfs()

    def test_read_only_file(self):
        self.vfs.write_file("a", "x")
        self.vfs.chmod("a", lambda m, d: 0o444)
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("a", "y")
        self.assertEqual(ctx.exception.code, "EACCES")
        # Papkaga yozish mumkin bo'lgani uchun faylni o'chirish mumkin (haqiqiy Linux'dagidek)
        self.vfs.remove("a")

    def test_unreadable_file(self):
        self.vfs.write_file("a", "x")
        self.vfs.chmod("a", lambda m, d: 0o200)
        with self.assertRaises(FSError):
            self.vfs.read_file("a")

    def test_directory_without_x(self):
        self.vfs.mkdir("d")
        self.vfs.write_file("d/a", "x")
        self.vfs.chmod("d", lambda m, d: 0o644)
        with self.assertRaises(FSError) as ctx:
            self.vfs.chdir("d")
        self.assertEqual(ctx.exception.code, "EACCES")
        with self.assertRaises(FSError):
            self.vfs.read_file("d/a")

    def test_directory_without_w(self):
        self.vfs.mkdir("d")
        self.vfs.chmod("d", lambda m, d: 0o555)
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("d/a", "x")
        self.assertEqual(ctx.exception.code, "EACCES")

    def test_writable(self):
        self.assertTrue(self.vfs.writable("yangi.txt"))
        self.assertFalse(self.vfs.writable("/etc/passwd"))
        self.assertFalse(self.vfs.writable("yoq/a.txt"))


class QuotaTests(unittest.TestCase):
    class Small(Limits):
        FILE_BYTES = 10
        TOTAL_BYTES = 30
        NODES = 8
        DEPTH = 3

    def setUp(self):
        self.vfs = make_vfs(self.Small)
        self.vfs.remove("README.txt")

    def test_file_size_limit(self):
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("a", "x" * 11)
        self.assertEqual(ctx.exception.code, "EFBIG")
        self.vfs.write_file("a", "x" * 10)
        with self.assertRaises(FSError):
            self.vfs.write_file("a", "y", append=True)

    def test_file_size_counts_bytes_not_chars(self):
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("a", "ў" * 6)  # 12 bayt
        self.assertEqual(ctx.exception.code, "EFBIG")

    def test_total_bytes_limit(self):
        for i in range(3):
            self.vfs.write_file(f"f{i}", "x" * 10)
        with self.assertRaises(FSError) as ctx:
            self.vfs.write_file("f3", "x")
        self.assertEqual(ctx.exception.code, "EDQUOT")

    def test_copy_cannot_exceed_quota(self):
        self.vfs.mkdir("d")
        self.vfs.write_file("d/a", "x" * 10)
        self.vfs.write_file("d/b", "x" * 10)
        with self.assertRaises(FSError) as ctx:
            self.vfs.copy("d", "d2", recursive=True)
        self.assertEqual(ctx.exception.code, "EDQUOT")
        self.assertFalse(self.vfs.exists("d2"))

    def test_node_limit(self):
        with self.assertRaises(FSError) as ctx:
            for i in range(10):
                self.vfs.mkdir(f"d{i}")
        self.assertEqual(ctx.exception.code, "EDQUOT")
        self.assertEqual(self.vfs.node_count, 8)

    def test_depth_limit(self):
        with self.assertRaises(FSError) as ctx:
            self.vfs.mkdir("a/b/c/d", parents=True)
        self.assertEqual(ctx.exception.code, "ENAMETOOLONG")

    def test_quota_is_freed_after_remove(self):
        self.vfs.write_file("a", "x" * 10)
        self.vfs.remove("a")
        self.assertEqual(self.vfs.used_bytes, 0)


if __name__ == "__main__":
    unittest.main()
