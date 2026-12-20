"""代码行容器转换回归；只有本地字符串，不联网、不执行样例。"""
import unittest

from kb_extract_text import _DocumentParser, _Node, _raw_text, _Renderer


class CodeLineTests(unittest.TestCase):
    def pre(self, html):
        parser = _DocumentParser([])
        parser.feed(html)
        parser.close()
        return next(child for child in parser.root.children
                    if isinstance(child, _Node) and child.tag == 'pre')

    def test_ec_lines_preserve_indentation_and_blank_line(self):
        node = self.pre('<pre data-language="js"><code>'
                        '<div class="ec-line"><div class="code">if (ready) {</div></div>'
                        '<div class="ec-line"><div class="code"><span>  </span>run();</div></div>'
                        '<div class="ec-line"><div class="code"></div></div>'
                        '<div class="ec-line"><div class="code">}</div></div>'
                        '</code></pre>')
        self.assertEqual(_raw_text(node), 'if (ready) {\n  run();\n\n}')
        self.assertEqual(_Renderer([]).block(node), '```js\nif (ready) {\n  run();\n\n}\n```')

    def test_ec_pre_direct_lines_and_interline_markup_whitespace(self):
        node = self.pre('<pre>\n<div class="ec-line extra">first  </div>\n  '
                        '<div class="ec-line"> second</div>\n</pre>')
        self.assertEqual(_raw_text(node), 'first  \n second')

    def test_plain_pre_and_inline_highlighting_unchanged(self):
        node = self.pre('<pre><code>  <span>x</span> = 1\n\n  y = 2\n</code></pre>')
        self.assertEqual(_raw_text(node), '  x = 1\n\n  y = 2\n')

    def test_mixed_children_not_guessed(self):
        node = self.pre('<pre><code>prefix<div class="ec-line">a</div>'
                        '<div class="ec-line">b</div></code></pre>')
        self.assertEqual(_raw_text(node), 'prefixab')
        node = self.pre('<pre><code><div>a</div><div>b</div></code></pre>')
        self.assertEqual(_raw_text(node), 'ab')

    def test_hidden_lines_and_br(self):
        node = self.pre('<pre><code><div class="ec-line">a<br>b</div>'
                        '<div hidden class="ec-line">not-code</div>'
                        '<div class="ec-line">c<script>bad()</script></div>'
                        '</code></pre>')
        self.assertEqual(_raw_text(node), 'a\nb\nc')

    def test_ec_empty_line_lf_placeholder_not_doubled(self):
        node = self.pre('<pre><code><div class="ec-line">first</div>'
                        '<div class="ec-line"><div class="code">\n</div></div>'
                        '<div class="ec-line">last</div></code></pre>')
        self.assertEqual(_raw_text(node), 'first\n\nlast')


if __name__ == '__main__':
    unittest.main()
