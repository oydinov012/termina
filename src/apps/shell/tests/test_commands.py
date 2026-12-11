import unittest

from apps.shell import registry
from apps.shell.executor import MAX_COMMANDS
from apps.shell.tests.helpers import ShellTestMixin


class ShellBehaviourTests(ShellTestMixin, unittest.TestCase):
    def test_pipe_and_redirect(self):
        self.run_line('echo "b\na\nb" > f.txt')
        self.assertEqual(self.out("cat f.txt"), "b\na\nb\n")
        self.assertEqual(self.out("cat f.txt | sort | uniq"), "a\nb\n")
        self.assertEqual(self.out("sort < f.txt | uniq -c"), "      1 a\n      2 b\n")
        self.run_line("echo c >> f.txt")
        self.assertEqual(self.out("wc -l f.txt"), "4 f.txt\n")

    def test_and_or_chain(self):
        result = self.run_line("cd yoq && echo bajarilmaydi || echo xato")
        self.assertEqual(result.stream("out"), "xato\n")
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(self.out("true_yoq ; echo $?"), "127\n")

    def test_command_not_found(self):
        result = self.run_line("foo bar")
        self.assertEqual(result.exit_code, 127)
        self.assertIn("bash: foo: command not found", result.stream("err"))

    def test_syntax_error(self):
        result = self.run_line("ls |")
        self.assertEqual(result.exit_code, 2)
        self.assertIn("syntax error", result.stream("err"))

    def test_redirect_error_skips_command(self):
        result = self.run_line("echo x > /etc/passwd")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("bash: /etc/passwd: Permission denied", result.stream("err"))

    def test_ambiguous_redirect(self):
        self.run_line("touch a.txt b.txt")
        self.assertIn("ambiguous redirect", self.err("echo x > *.txt"))

    def test_too_many_commands(self):
        line = " ; ".join(["pwd"] * (MAX_COMMANDS + 1))
        self.assertEqual(self.run_line(line).exit_code, 2)

    def test_line_too_long(self):
        self.assertEqual(self.run_line("echo " + "a" * 600).exit_code, 2)

    def test_hints(self):
        self.shell.hints = True
        result = self.shell.run("cat yoq.txt")
        self.assertIn("💡", result.stream("hint"))

    def test_interactive_command_cannot_be_piped(self):
        self.assertIn("interaktiv", self.err("passwd | cat"))
        self.assertIn("interaktiv", self.err("nano a.txt > b"))

    def test_output_has_no_color_in_pipe(self):
        self.shell.color = True
        self.run_line("mkdir papka")
        self.assertIn("\x1b[", self.out("ls"))
        self.assertNotIn("\x1b[", self.out("ls | cat"))


class NavigationTests(ShellTestMixin, unittest.TestCase):
    def test_pwd_cd(self):
        self.run_line("mkdir -p a/b")
        self.run_line("cd a/b")
        self.assertEqual(self.out("pwd"), "/home/ali/a/b\n")
        self.run_line("cd ..")
        self.assertEqual(self.out("pwd"), "/home/ali/a\n")
        self.assertEqual(self.out("cd -"), "/home/ali/a/b\n")
        self.run_line("cd")
        self.assertEqual(self.out("pwd"), "/home/ali\n")
        self.run_line("cd /etc")
        self.assertEqual(self.out("pwd"), "/etc\n")

    def test_cd_errors(self):
        self.assertIn("No such file or directory", self.err("cd yoq"))
        self.run_line("touch f")
        self.assertIn("Not a directory", self.err("cd f"))
        self.assertIn("too many arguments", self.err("cd a b"))

    def test_ls(self):
        self.run_line("mkdir d; touch a.txt .yashirin")
        self.assertEqual(self.out("ls"), "README.txt  a.txt  d\n")
        self.assertEqual(self.out("ls -1"), "README.txt\na.txt\nd\n")
        self.assertIn(".yashirin", self.out("ls -a"))
        listing = self.out("ls -l")
        self.assertIn("total", listing)
        self.assertIn("drwxr-xr-x 2 ali ali 4096", listing)
        self.assertIn("-rw-r--r-- 1 ali ali", listing)
        self.assertIn("ls: cannot access 'yoq'", self.err("ls yoq"))
        self.assertIn("invalid option -- 'z'", self.err("ls -z"))

    def test_ls_recursive_and_files(self):
        self.run_line("mkdir -p a/b; touch a/b/c")
        out = self.out("ls -R a")
        self.assertIn("a:\nb", out)
        self.assertIn("a/b:\nc", out)
        self.assertEqual(self.out("ls a/b/c"), "a/b/c\n")

    def test_ls_human(self):
        self.run_line("echo " + "x" * 300 + " > big")
        self.run_line("cat big big big big big > bigger")
        self.assertIn("1.5K", self.out("ls -lh bigger"))

    def test_tree(self):
        self.run_line("mkdir -p loyiha/src; touch loyiha/a.txt loyiha/src/main.py")
        out = self.out("tree loyiha")
        self.assertEqual(
            out,
            "loyiha\n├── a.txt\n└── src\n    └── main.py\n\n1 directory, 2 files\n",
        )
        self.assertNotIn("main.py", self.out("tree -L 1 loyiha"))


class FileCommandTests(ShellTestMixin, unittest.TestCase):
    def test_mkdir(self):
        self.assertEqual(self.run_line("mkdir a b").exit_code, 0)
        self.assertIn("File exists", self.err("mkdir a"))
        self.assertIn("missing operand", self.err("mkdir"))
        self.assertEqual(self.out("mkdir -pv x/y"), "mkdir: created directory 'x/y'\n")

    def test_touch_does_not_erase(self):
        self.run_line("echo mazmun > a.txt")
        self.run_line("touch a.txt")
        self.assertEqual(self.out("cat a.txt"), "mazmun\n")

    def test_rm(self):
        self.run_line("mkdir d; touch d/f a")
        self.assertIn("Is a directory", self.err("rm d"))
        self.assertEqual(self.run_line("rm -r d a").exit_code, 0)
        self.assertEqual(self.out("ls"), "README.txt\n")
        self.assertEqual(self.run_line("rm -f yoq").exit_code, 0)
        self.assertIn("No such file", self.err("rm yoq"))
        self.assertIn("dangerous", self.err("rm -rf /"))
        self.assertIn("refusing", self.err("rm -r ."))
        self.assertIn("Permission denied", self.err("rm /etc/passwd"))

    def test_rm_glob(self):
        self.run_line("touch a.log b.log c.txt")
        self.run_line("rm *.log")
        self.assertEqual(self.out("ls"), "README.txt  c.txt\n")

    def test_rmdir(self):
        self.run_line("mkdir -p a/b")
        self.assertIn("Directory not empty", self.err("rmdir a"))
        self.assertEqual(self.run_line("rmdir a/b a").exit_code, 0)

    def test_cp_mv(self):
        self.run_line("echo 1 > a; mkdir d")
        self.run_line("cp a b")
        self.assertEqual(self.out("cat b"), "1\n")
        self.assertIn("-r not specified", self.err("cp d e"))
        self.run_line("cp -r d e")
        self.run_line("cp a b d")
        self.assertEqual(self.out("ls d"), "a  b\n")
        self.assertIn("is not a directory", self.err("cp a b c"))
        self.assertIn("missing destination", self.err("cp a"))
        self.assertIn("cannot stat", self.err("cp yoq x"))
        self.run_line("mv a c")
        self.assertEqual(self.out("cat c"), "1\n")
        self.assertIn("cannot stat", self.err("mv a x"))
        self.run_line("mv c d")
        self.assertEqual(self.out("ls d"), "a  b  c\n")

    def test_cat(self):
        self.run_line('echo -e "a\\nb" > f')
        self.assertEqual(self.out("cat -n f"), "     1\ta\n     2\tb\n")
        self.assertIn("cat: yoq: No such file", self.err("cat yoq"))
        self.assertIn("Is a directory", self.err("cat /etc"))
        self.assertEqual(self.out("echo salom | cat"), "salom\n")

    def test_nano_event(self):
        self.run_line("echo mazmun > a.txt")
        result = self.run_line("nano a.txt")
        event = result.events[0]
        self.assertEqual(event["type"], "nano")
        self.assertEqual(event["path"], "/home/ali/a.txt")
        self.assertEqual(event["content"], "mazmun\n")
        self.assertTrue(event["writable"])
        new = self.run_line("nano yangi.txt").events[0]
        self.assertFalse(new["exists"])
        self.assertFalse(self.run_line("nano /etc/passwd").events[0]["writable"])
        self.assertIn("is a directory", self.err("nano /etc"))


class TextCommandTests(ShellTestMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.run_line('echo -e "olma\\nNok\\nolma\\nuzum\\nnok" > meva.txt')

    def test_echo(self):
        self.assertEqual(self.out("echo -n a b"), "a b")
        self.assertEqual(self.out('echo -e "a\\tb"'), "a\tb\n")
        self.assertEqual(self.out("echo -x"), "-x\n")
        self.assertEqual(self.out("echo $HOME"), "/home/ali\n")

    def test_head_tail(self):
        self.assertEqual(self.out("head -n 2 meva.txt"), "olma\nNok\n")
        self.assertEqual(self.out("head -2 meva.txt"), "olma\nNok\n")
        self.assertEqual(self.out("tail -n 1 meva.txt"), "nok\n")
        self.assertIn("==> meva.txt <==", self.out("head -n 1 meva.txt meva.txt"))
        self.assertIn("invalid number", self.err("head -n x meva.txt"))
        self.assertIn("cannot open 'yoq'", self.err("tail yoq"))

    def test_wc(self):
        self.assertEqual(self.out("wc -l meva.txt"), "5 meva.txt\n")
        self.assertEqual(self.out("cat meva.txt | wc -l"), "5\n")
        self.assertEqual(self.out("echo a b | wc -w"), "2\n")
        self.assertIn("total", self.out("wc -l meva.txt meva.txt"))

    def test_grep(self):
        self.assertEqual(self.out("grep olma meva.txt"), "olma\nolma\n")
        self.assertEqual(self.out("grep -i nok meva.txt"), "Nok\nnok\n")
        self.assertEqual(self.out("grep -c olma meva.txt"), "2\n")
        self.assertEqual(self.out("grep -n uzum meva.txt"), "4:uzum\n")
        self.assertEqual(self.out("grep -v o meva.txt"), "uzum\n")
        self.assertEqual(self.run_line("grep anor meva.txt").exit_code, 1)
        self.assertEqual(self.run_line("grep anor yoq.txt").exit_code, 2)
        self.assertEqual(self.out("cat meva.txt | grep uz"), "uzum\n")
        self.assertIn("Usage: grep", self.err("grep"))

    def test_grep_fixed_string_is_not_regex(self):
        self.run_line('echo "a.b" > r.txt; echo "axb" >> r.txt')
        self.assertEqual(self.out("grep a.b r.txt"), "a.b\n")
        self.assertEqual(self.out('grep "(a+)+$" r.txt'), "")

    def test_grep_recursive(self):
        self.run_line("mkdir -p d/e; echo topildi > d/e/f.txt; echo yoq > d/g.txt")
        self.assertEqual(self.out("grep -r topildi d"), "d/e/f.txt:topildi\n")
        self.assertEqual(self.out("grep -rl topildi"), "d/e/f.txt\n")

    def test_sort_uniq(self):
        self.assertEqual(self.out("sort meva.txt"), "Nok\nnok\nolma\nolma\nuzum\n")
        self.assertEqual(self.out("sort -r meva.txt | head -1"), "uzum\n")
        self.assertEqual(self.out("sort -u meva.txt | wc -l"), "4\n")
        self.run_line('echo -e "10\\n9\\n100" > n.txt')
        self.assertEqual(self.out("sort -n n.txt"), "9\n10\n100\n")
        self.assertEqual(self.out("sort meva.txt | uniq -c | head -3"), "      1 Nok\n      1 nok\n      2 olma\n")

    def test_log_analysis(self):
        self.assertEqual(self.out("grep -c ERROR /var/log/syslog"), "12\n")
        out = self.out("grep sshd /var/log/syslog | grep Failed | head -n 1")
        self.assertIn("185.220.101.4", out)


class SearchAndPermissionTests(ShellTestMixin, unittest.TestCase):
    def test_find(self):
        self.run_line("mkdir -p a/b; touch a/x.txt a/b/y.txt a/b/z.py")
        self.assertEqual(self.out('find a -name "*.txt"'), "a/b/y.txt\na/x.txt\n")
        self.assertEqual(self.out("find a -type d"), "a\na/b\n")
        self.assertEqual(self.out("find a -maxdepth 1 -type f"), "a/x.txt\n")
        self.assertIn("unknown predicate", self.err("find a -yoq"))
        self.assertIn("No such file", self.err("find yoq"))

    def test_chmod(self):
        self.run_line("touch run.sh")
        self.run_line("chmod +x run.sh")
        self.assertIn("-rwxr-xr-x", self.out("ls -l run.sh"))
        self.run_line("chmod 600 run.sh")
        self.assertIn("-rw-------", self.out("ls -l run.sh"))
        self.run_line("chmod u-w,go=r run.sh")
        self.assertIn("-r--r--r--", self.out("ls -l run.sh"))
        self.assertIn("Permission denied", self.err("echo x > run.sh"))
        self.assertIn("invalid mode", self.err("chmod 999 run.sh"))
        self.assertIn("Operation not permitted", self.err("chmod 777 /etc/passwd"))
        self.assertIn("cannot access", self.err("chmod 644 yoq"))

    def test_chmod_minus_w_is_mode_not_flag(self):
        self.run_line("touch a")
        self.assertEqual(self.run_line("chmod -w a").exit_code, 0)
        self.assertIn("-r--r--r--", self.out("ls -l a"))

    def test_chmod_recursive(self):
        self.run_line("mkdir -p d/e; touch d/e/f")
        self.run_line("chmod -R 700 d")
        self.assertIn("-rwx------", self.out("ls -l d/e"))


class InfoCommandTests(ShellTestMixin, unittest.TestCase):
    def test_simple(self):
        self.assertEqual(self.out("whoami"), "ali\n")
        self.assertEqual(self.out("hostname"), "termina\n")
        self.assertIn("uid=1000(ali)", self.out("id"))
        self.assertIn("2025", self.out("date"))
        self.assertIn("Linux termina", self.out("uname -a"))

    def test_clear(self):
        self.assertEqual(self.run_line("clear").events, [{"type": "clear"}])

    def test_history(self):
        self.run_line("pwd")
        self.run_line(" maxfiy")
        self.run_line("ls")
        out = self.out("history")
        self.assertIn("    1  pwd", out)
        self.assertNotIn("maxfiy", out)
        self.run_line("history -c")
        self.assertEqual(self.platform.lines, ["history -c"])

    def test_help_and_man(self):
        help_text = self.out("help")
        for spec in registry.all_commands():
            self.assertIn(spec.name, help_text)
        self.assertNotIn("sudo", help_text)
        self.assertIn("NOMI", self.out("man grep"))
        self.assertEqual(self.run_line("man yoq").exit_code, 16)
        self.assertIn("What manual page", self.err("man"))

    def test_every_command_has_docs(self):
        for spec in registry.all_commands(include_hidden=True):
            self.assertTrue(spec.summary, spec.name)
            self.assertTrue(spec.usage, spec.name)

    def test_sudo(self):
        result = self.run_line("sudo rm -rf /")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("sudo yo'q", result.stream("err"))


class TerminarcTests(ShellTestMixin, unittest.TestCase):
    def test_read_and_write_settings(self):
        content = self.out("cat ~/.terminarc")
        self.assertIn("theme=dark", content)
        self.assertIn(".terminarc", self.out("ls -a"))
        self.assertNotIn(".terminarc", self.out("ls"))
        self.run_line('echo "theme=light" > ~/.terminarc')
        self.assertEqual(self.platform.settings["theme"], "light")
        self.assertEqual(self.platform.settings["font_size"], 14)

    def test_invalid_value(self):
        result = self.run_line('echo "theme=qizil" > ~/.terminarc')
        self.assertEqual(result.exit_code, 1)
        self.assertIn("noma'lum qiymat 'qizil'", result.stream("err"))
        self.assertEqual(self.platform.get_settings()["theme"], "dark")

    def test_rm_resets(self):
        self.run_line("termina config set font_size 18")
        self.assertEqual(self.platform.settings["font_size"], 18)
        self.run_line("rm ~/.terminarc")
        self.assertEqual(self.platform.settings, {})

    def test_config_command(self):
        self.assertIn("hints=on", self.out("termina config list"))
        self.assertEqual(self.out("termina config set hints off"), "hints=off\n")
        self.assertEqual(self.out("termina config get hints"), "off\n")
        self.assertIn("10 dan 24 gacha", self.err("termina config set font_size 99"))
        self.assertIn("noma'lum sozlama", self.err("termina config set rang qizil"))


class AccountCommandTests(ShellTestMixin, unittest.TestCase):
    def test_passwd_emits_prompt(self):
        result = self.run_line("passwd")
        self.assertEqual(result.events[0]["type"], "password_prompt")
        self.assertIn("Changing password for ali", result.stream("out"))

    def test_chfn(self):
        self.run_line('chfn -f "Ali Valiyev"')
        self.assertEqual(self.platform.full_name, "Ali Valiyev")
        self.assertIn("Ali Valiyev", self.out("chfn"))

    def test_email(self):
        self.assertIn("yuborildi", self.out("termina email yangi@mail.uz"))
        self.assertEqual(self.platform.emails, ["yangi@mail.uz"])
        self.assertIn("noto'g'ri email", self.err("termina email yomon"))

    def test_profile(self):
        self.assertIn("Daraja:", self.out("termina profile"))

    def test_account_delete(self):
        self.assertEqual(self.run_line("termina account delete").events[0]["type"], "confirm_delete_account")


class TaskCommandTests(ShellTestMixin, unittest.TestCase):
    def test_full_flow(self):
        task = self.platform.add_task({"loyiha/": {"a.txt": "salom", "src/": {}}})
        self.assertIn("avval topshiriqni boshlang", self.err(f"task check {task.id}"))
        out = self.out(f"task start {task.id}")
        self.assertIn("Kerakli struktura", out)
        self.assertEqual(self.vfs.cwd, f"/home/ali/tasks/{task.id}")
        result = self.run_line("task check")
        self.assertEqual(result.exit_code, 1)
        self.assertIn("0/3", result.stream("out"))
        self.assertIn("loyiha/", self.out("task hint"))
        self.run_line("mkdir -p loyiha/src && echo salom > loyiha/a.txt")
        self.assertIn("3/3", self.out("task info"))
        result = self.run_line("task check")
        self.assertEqual(result.exit_code, 0)
        self.assertIn("To'g'ri", result.stream("out"))
        event = [e for e in result.events if e["type"] == "task_result"][0]
        self.assertTrue(event["ok"])
        self.assertIn("allaqachon", self.out("task check"))

    def test_check_from_subdirectory(self):
        task = self.platform.add_task({"a.txt": None})
        self.run_line(f"task start {task.id}")
        self.run_line("touch a.txt; mkdir sub; cd sub")
        self.assertEqual(self.run_line("task check").exit_code, 0)

    def test_check_outside_task_dir(self):
        self.assertIn("qaysi topshiriq", self.err("task check"))

    def test_expected_output(self):
        task = self.platform.add_task({}, expected_output="termina")
        self.run_line(f"task start {task.id}")
        self.run_line("cat /etc/passwd")
        self.assertEqual(self.run_line("task check").exit_code, 1)
        self.run_line("cat /etc/hostname")
        self.assertEqual(self.run_line("task check").exit_code, 0)

    def test_unknown(self):
        self.assertIn("topilmadi", self.err("task start 99"))
        self.assertIn("noma'lum buyruq", self.err("task uchish"))

    def test_list_and_new(self):
        self.assertIn("hali topshiriq yo'q", self.out("task list"))
        self.assertIn("task start 1", self.out("task new"))
        self.assertIn("#1", self.out("task list"))

    def test_old_aliases(self):
        task = self.platform.add_task({"a": None})
        self.run_line(f"start {task.id}")
        self.run_line("touch a")
        self.assertEqual(self.run_line("check").exit_code, 0)


if __name__ == "__main__":
    unittest.main()
