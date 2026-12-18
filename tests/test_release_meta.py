"""版本号、目标应用版本列表与页面仓库链接的一致性测试。"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from memorydepot import __version__, i18n, xapps
from memorydepot.page import PAGE

ROOT = Path(__file__).resolve().parents[1]
REPO_URL = "https://github.com/qshz10586-glitch/memorydepot"


class ReleaseMetaTest(unittest.TestCase):
    def test_readme_apk_link_matches_version(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"MemoryDepot-v{__version__}.apk", readme)
        self.assertIn(f"releases/latest/download/MemoryDepot-v{__version__}.apk", readme)

    def test_android_version_matches_python_version(self):
        gradle = (ROOT / "android" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        match = re.search(r'versionName\s*=\s*"([^"]+)"', gradle)
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), __version__)
        code = re.search(r"versionCode\s*=\s*(\d+)", gradle)
        self.assertIsNotNone(code)
        self.assertGreaterEqual(int(code.group(1)), 5)

    def test_android_mirror_version_matches(self):
        mirror = (ROOT / "android" / "app" / "src" / "main" / "python"
                  / "memorydepot" / "__init__.py").read_text(encoding="utf-8")
        self.assertIn(f'__version__ = "{__version__}"', mirror)

    def test_verified_old_versions_kept(self):
        expected = {
            "chatbox": ("1.25.0", "1.24.4", "1.24.3", "1.24.2", "1.23.4", "1.23.3"),
            "cherry": ("2.2.8", "2.2.7", "2.2.6", "2.2.5", "2.2.3", "2.2.0",
                       "2.1.10", "2.1.9"),
            "kelivo": ("1.3.10", "1.3.9", "1.3.8", "1.3.7", "1.3.6", "1.3.5",
                       "1.3.4", "1.3.3"),
            "operit": ("1.12.2", "1.12.1", "1.12.0"),
        }
        for app, versions in expected.items():
            listed = xapps.APP_VERSIONS[app]["versions"]
            self.assertEqual(listed, list(versions), app)
            self.assertEqual(xapps.normalize_app_version(app, "9.9.9"), listed[0])
            self.assertEqual(xapps.normalize_app_version(app, listed[-1]), listed[-1])

    def test_page_has_visible_repo_link(self):
        self.assertIn(REPO_URL, PAGE)
        self.assertIn("★ GitHub 仓库 · 点个 Star", PAGE)
        self.assertIn('class="repo-link"', PAGE)
        en = i18n.localize_page(PAGE, "en")
        self.assertIn("★ GitHub repo · Star it", en)
        self.assertIn(REPO_URL, en)
        self.assertNotIn("GitHub 仓库", en)

    def test_agent_external_link_opens_browser(self):
        java = (ROOT / "android" / "app" / "src" / "main" / "java"
                / "com" / "memorydepot" / "converter" / "MainActivity.java"
                ).read_text(encoding="utf-8")
        self.assertIn("shouldOverrideUrlLoading", java)
        self.assertIn("Intent.ACTION_VIEW", java)
        self.assertIn('"127.0.0.1".equals(uri.getHost())', java)


if __name__ == "__main__":
    unittest.main()
