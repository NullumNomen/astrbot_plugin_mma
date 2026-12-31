import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from links import INSTAGRAM, X, XIAOHONGSHU, Link, find_links


class FindLinksTests(unittest.TestCase):
    def test_x_links_are_normalized_and_deduplicated(self):
        tweet = Link(X, "https://x.com/i/status/123")
        for text in (
            "https://x.com/a_b/status/123?RO=abc&s=20",
            "看这个https://twitter.com/a/status/123，不错",
            "mobile.twitter.com/a/statuses/123",
            "https://x.com/i/web/status/123 https://x.com/i/status/123",
            r'{"url":"https:\/\/x.com\/a\/status\/123?s=20&amp;t=1"}',
        ):
            self.assertEqual(find_links(text), [tweet], text)

    def test_instagram_links(self):
        self.assertEqual(
            find_links("https://www.instagram.com/p/Ab-_1/?img_index=2 instagram.com/user.name/reels/Xy9/"),
            [Link(INSTAGRAM, "https://www.instagram.com/p/Ab-_1/"),
             Link(INSTAGRAM, "https://www.instagram.com/reel/Xy9/")],
        )

    def test_xiaohongshu_keeps_its_token(self):
        self.assertEqual(
            find_links("https://www.xiaohongshu.com/explore/68e8e3fa?xsec_token=CB%3D&amp;t=1，http://xhslink.com/o/8fIj 复制"),
            [Link(XIAOHONGSHU, "https://www.xiaohongshu.com/explore/68e8e3fa?xsec_token=CB%3D&t=1"),
             Link(XIAOHONGSHU, "https://xhslink.com/o/8fIj")],
        )

    def test_app_share_links(self):
        for url, platform in (
            ("https://www.instagram.com/share/Gy5aSRIlr", INSTAGRAM),
            ("https://www.instagram.com/share/reel/BA_x-1", INSTAGRAM),
            ("https://r.rednote.com/o/ARdS9zZLgRk", XIAOHONGSHU),
            ("https://xhslink.cn/m/8fIj", XIAOHONGSHU),
            ("https://www.rednote.com/discovery/item/6b1f?xsec_token=CB=", XIAOHONGSHU),
        ):
            self.assertEqual(find_links(f"看看 {url} 复制"), [Link(platform, url)])

    def test_lookalikes_and_other_pages_are_ignored(self):
        self.assertEqual(find_links(
            "https://netflix.com/a/status/1 https://evil.example/x.com/a/status/1 "
            "https://x.com/home https://x.com.evil.example/a/status/1 https://instagram.com/user"
        ), [])


if __name__ == "__main__":
    unittest.main()
