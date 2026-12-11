import unittest

from apps.shell.errors import ShellSyntaxError, UsageError
from apps.shell.expand import expand_word
from apps.shell.flags import parse as parse_flags
from apps.shell.lexer import Op, Word, tokenize
from apps.shell.parser import parse
from apps.shell.vfs import VFS, new_user_tree


def texts(tokens):
    return [t.text if isinstance(t, Word) else t.value for t in tokens]


class LexerTests(unittest.TestCase):
    def test_words_and_operators(self):
        tokens = tokenize('mkdir -p a&&echo "salom dunyo">a.txt;ls|wc -l')
        self.assertEqual(
            texts(tokens),
            ["mkdir", "-p", "a", "&&", "echo", "salom dunyo", ">", "a.txt", ";", "ls", "|", "wc", "-l"],
        )

    def test_quotes_and_escapes(self):
        tokens = tokenize(r"""echo 'a  b' "c \"d\"" e\ f ''""")
        self.assertEqual(texts(tokens), ["echo", "a  b", 'c "d"', "e f", ""])

    def test_quote_kinds_are_kept(self):
        word = tokenize('"$HOME"/*')[0]
        self.assertEqual(word.parts, [("$HOME", "double"), ("/*", "bare")])

    def test_append_operator(self):
        self.assertEqual(texts(tokenize("echo a >> b")), ["echo", "a", ">>", "b"])

    def test_comment(self):
        self.assertEqual(texts(tokenize("ls # izoh")), ["ls"])
        self.assertEqual(texts(tokenize("echo a#b")), ["echo", "a#b"])

    def test_unclosed_quotes(self):
        for line in ("echo 'abc", 'echo "abc'):
            with self.assertRaises(ShellSyntaxError):
                tokenize(line)

    def test_background_not_supported(self):
        with self.assertRaises(ShellSyntaxError):
            tokenize("sleep 1 &")


class ParserTests(unittest.TestCase):
    def test_structure(self):
        ast = parse(tokenize("a 1 | b > f && c ; d"))
        self.assertEqual([c for c, _ in ast], [None, "&&", ";"])
        first = ast[0][1]
        self.assertEqual(len(first.commands), 2)
        self.assertEqual(first.commands[1].redirects[0][0], ">")
        self.assertEqual(first.commands[1].redirects[0][1].text, "f")

    def test_trailing_semicolon(self):
        self.assertEqual(len(parse(tokenize("ls;"))), 1)

    def test_empty(self):
        self.assertEqual(parse(tokenize("   ")), [])

    def test_syntax_errors(self):
        for line in ("| ls", "ls |", "ls &&", "ls >", "ls > | x", ";", "&& ls"):
            with self.assertRaises(ShellSyntaxError, msg=line):
                parse(tokenize(line))


class ExpandTests(unittest.TestCase):
    def setUp(self):
        self.vfs = VFS(new_user_tree("ali", 0), "ali", now=lambda: 0)
        for name in ("a.txt", "b.txt"):
            self.vfs.write_file(name, "")
        self.env = {"HOME": "/home/ali", "USER": "ali", "BOSH": ""}

    def expand(self, line):
        return [arg for w in tokenize(line) for arg in expand_word(w, self.env, self.vfs)]

    def test_tilde(self):
        self.assertEqual(self.expand("~ ~/x '~' a~"), ["/home/ali", "/home/ali/x", "~", "a~"])

    def test_variables(self):
        self.assertEqual(self.expand('$USER "$HOME/x" \'$USER\' ${USER}!'), ["ali", "/home/ali/x", "$USER", "ali!"])

    def test_empty_variable_disappears_unless_quoted(self):
        self.assertEqual(self.expand('$BOSH "$BOSH"'), [""])

    def test_glob(self):
        self.assertEqual(self.expand("*.txt"), ["README.txt", "a.txt", "b.txt"])
        self.assertEqual(self.expand('"*.txt"'), ["*.txt"])
        self.assertEqual(self.expand(r"\*.txt"), ["*.txt"])
        self.assertEqual(self.expand("*.yoq"), ["*.yoq"])


class FlagTests(unittest.TestCase):
    def test_combined_and_values(self):
        opts, rest = parse_flags(["-rf", "a", "-n5", "-n", "7", "b"], "rf", value_opts="n")
        self.assertEqual(opts, {"r": True, "f": True, "n": "7"})
        self.assertEqual(rest, ["a", "b"])

    def test_double_dash_and_long(self):
        opts, rest = parse_flags(["--recursive", "--", "-x"], "r", long={"recursive": "r"})
        self.assertEqual(opts, {"r": True})
        self.assertEqual(rest, ["-x"])

    def test_errors(self):
        with self.assertRaises(UsageError):
            parse_flags(["-z"], "r")
        with self.assertRaises(UsageError):
            parse_flags(["--yoq"], "r")
        with self.assertRaises(UsageError):
            parse_flags(["-n"], "", value_opts="n")

    def test_single_dash_is_argument(self):
        self.assertEqual(parse_flags(["-"], "r"), ({}, ["-"]))


class TokenTypeTests(unittest.TestCase):
    def test_ops_are_ops(self):
        self.assertIsInstance(tokenize("a|b")[1], Op)


if __name__ == "__main__":
    unittest.main()
