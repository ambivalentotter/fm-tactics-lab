"""The version of the original project and the number of this fork: one place to change, and saved with every new experiment."""
import ast
from pathlib import Path
import unittest

import source_path
import app_version

SOURCE = Path(__file__).resolve().parents[1]/'src'


class AppVersionTests(unittest.TestCase):
    def test_the_version_is_written_in_one_place(self):
        self.assertRegex(app_version.APP_VERSION, r'^v\d+$')
        self.assertIs(type(app_version.FORK_VERSION), int)
        named = [path.name for path in SOURCE.rglob('*') if path.suffix in {'.py', '.js', '.html'}
                 and app_version.APP_VERSION in path.read_text('utf8')]
        self.assertEqual(named, ['app_version.py'])

    def test_every_new_experiment_saves_the_fork_version(self):
        created = 0
        for name in ('fm27_tactics_server.py', 'desktop_season_suite.py'):
            for node in ast.walk(ast.parse((SOURCE/name).read_text('utf8'))):
                if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict)
                        and [getattr(target, 'id', None) for target in node.targets] == ['job']):
                    fields = {key.value: value for key, value in zip(node.value.keys, node.value.values) if key}
                    if 'batch_schema' in fields:
                        created += 1
                        self.assertEqual(ast.unparse(fields.get('fork_version', ast.Constant(None))), 'FORK_VERSION', f'{name}:{node.lineno}')
        self.assertEqual(created, 3)

    def test_the_page_is_told_both(self):
        server = ast.parse((SOURCE/'fm27_tactics_server.py').read_text('utf8'))
        status = next(node for node in ast.walk(server) if isinstance(node, ast.Dict)
                      and 'application_version' in [getattr(key, 'value', None) for key in node.keys])
        sent = {key.value: ast.unparse(value) for key, value in zip(status.keys, status.values)}
        self.assertEqual((sent['application_version'], sent.get('fork_version')), ('APP_VERSION', 'FORK_VERSION'))

    def test_the_window_names_both_as_well(self):
        shell = (SOURCE.parent/'tauri/src/main.rs').read_text('utf8')
        for part in ('release.join("source/app_version.py")', 'value("APP_VERSION")', 'value("FORK_VERSION")', 'window_title(launch.title(), &versions)'):
            self.assertTrue(part in shell, part)


if __name__ == '__main__':
    unittest.main()
