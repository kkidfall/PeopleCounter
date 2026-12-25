import unittest
from build_desktop import resources


class Resources(unittest.TestCase):
    def test_release_allowlist(self):
        items = [(path.name, folder) for path,folder in resources()]
        self.assertCountEqual(items, [
            ('index.html','web'), ('panel.js','web'), ('studio.js','web'), ('panel.css','web'),
            ('person-detection-retail-0013.xml','models'),
            ('person-detection-retail-0013.bin','models')])
        for path, folder in resources():
            if folder=='web':
                self.assertTrue(path.is_file())
