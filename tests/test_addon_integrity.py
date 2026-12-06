"""Manifest, Kodi 22 settings schema, and leaf-isolation integrity tests for service.kanso.megacloud."""
import ast
import json
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


class TestAddonIntegrity(unittest.TestCase):
    def test_addon_xml_matches_kodi_standards(self):
        root = ET.parse(os.path.join(REPO_ROOT, 'addon.xml')).getroot()
        self.assertEqual(root.attrib.get('id'), 'service.kanso.megacloud')
        self.assertTrue(root.attrib.get('version', '').startswith('1.1.0'))
        self.assertEqual(root.attrib.get('provider-name'), 'Kanso Project')
        self.assertIsNotNone(root.find("./extension[@point='xbmc.service']"))
        mod = root.find("./extension[@point='xbmc.python.module']")
        self.assertIsNotNone(mod)
        self.assertEqual(mod.attrib.get('library'), 'resources/lib/')
        meta = root.find("./extension[@point='xbmc.addon.metadata']")
        self.assertIsNotNone(meta)
        self.assertEqual(meta.findtext('reuselanguageinvoker'), 'false')
        self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, 'icon.png')))
        with open(os.path.join(REPO_ROOT, 'keys', 'keys.json'), 'r', encoding='utf-8') as f:
            keys = json.load(f)
        self.assertTrue(keys.get('vidstr'))

    def test_settings_xml_kodi22_strict_schema_and_strings_po(self):
        settings_path = os.path.join(REPO_ROOT, 'resources', 'settings.xml')
        po_path = os.path.join(REPO_ROOT, 'resources', 'language', 'resource.language.en_gb', 'strings.po')
        root = ET.parse(settings_path).getroot()
        self.assertEqual(root.attrib.get('version'), '1')

        with open(po_path, 'r', encoding='utf-8') as f:
            po_text = f.read()
        po_ids = set(re.findall(r'msgctxt\s+"#(\d+)"', po_text))

        # No legacy expression= dependency attributes (invalid on Kodi 22)
        for dep in root.iter('dependency'):
            self.assertNotIn('expression', dep.attrib, "Legacy dependency expression= is invalid on Kodi 22")
            self.assertIn(dep.attrib.get('type'), ('visible', 'enable'))

        # Verify autostart defaults to false
        autostart = root.find(".//setting[@id='autostart']")
        self.assertIsNotNone(autostart)
        self.assertEqual(autostart.findtext('default'), 'false')

        # Verify all numeric label/help/heading IDs exist in strings.po
        for el in root.iter():
            for attr in ('label', 'help'):
                val = el.attrib.get(attr, '')
                if val.isdigit():
                    self.assertIn(val, po_ids, f"Missing string ID #{val} in strings.po")
            if el.tag == 'heading' and el.text and el.text.strip().isdigit():
                self.assertIn(el.text.strip(), po_ids, f"Missing heading ID #{el.text.strip()} in strings.po")

    def test_kanso_megacloud_package_zero_plugin_and_third_party_imports(self):
        pkg_dir = os.path.join(REPO_ROOT, 'resources', 'lib', 'kanso_megacloud')
        allowed_roots = set(getattr(sys, 'stdlib_module_names', ())) | {
            'kanso_megacloud', 'xbmcaddon', 'xbmcvfs',
        }
        py_files = [f for f in os.listdir(pkg_dir) if f.endswith('.py')]
        self.assertGreaterEqual(len(py_files), 6)
        for fn in py_files:
            path = os.path.join(pkg_dir, fn)
            with open(path, 'r', encoding='utf-8') as f:
                tree = ast.parse(f.read(), filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root_mod = alias.name.split('.')[0]
                        self.assertIn(root_mod, allowed_roots, f"Disallowed import {alias.name} in {fn}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    root_mod = node.module.split('.')[0]
                    self.assertIn(root_mod, allowed_roots, f"Disallowed import {node.module} in {fn}")
