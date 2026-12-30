import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/printstash-extension.yaml"


class PrintStashExtensionVersionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = subprocess.check_output(
            ["yq", "-r", '.jobs.resolve.steps[] | select(.id == "version") | .run', str(WORKFLOW)],
            text=True,
        )

    def resolve(self, api="0.16.0-homeops.1@sha256:example", frontend="v0.17.1",
                *, pin=None, version="", release_exists=False, event="schedule"):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            manifest = path / "manifest.yaml"
            manifest.write_text(json.dumps({
                "spec": {"values": {"controllers": {"printstash": {"containers": {
                    "api": {"image": {"tag": api}},
                    "frontend": {"image": {"tag": frontend}},
                }}}}},
            }))
            kustomization = path / "ks.yaml"
            kustomization.write_text(json.dumps({
                "metadata": {"name": "printstash"},
                "spec": {"postBuild": {"substitute": {"PRINTSTASH_API_RELEASE": pin}}},
            }))
            if version:
                manifest.unlink()
                kustomization.unlink()
            output = path / "output"
            output.touch()
            (path / "curl").write_text(
                '#!/bin/sh\n'
                'case "$2" in\n'
                '  */ks.yaml) cat "$TEST_KUSTOMIZATION";;\n'
                '  *) cat "$TEST_MANIFEST";;\n'
                'esac\n'
            )
            (path / "gh").write_text(
                '#!/bin/sh\n'
                'if [ "$TEST_RELEASE_EXISTS" = 1 ]; then\n'
                '  printf "{}\\n"\n'
                'else\n'
                '  printf "gh: Not Found (HTTP 404)\\n" >&2\n'
                '  exit 1\n'
                'fi\n'
            )
            for name in ("curl", "gh"):
                (path / name).chmod(0o755)
            result = subprocess.run(
                ["bash", "-euo", "pipefail", "-c", self.script],
                env=os.environ | {
                    "PATH": str(path) + os.pathsep + os.environ["PATH"],
                    "TEST_MANIFEST": str(manifest),
                    "TEST_KUSTOMIZATION": str(kustomization),
                    "TEST_RELEASE_EXISTS": "1" if release_exists else "0",
                    "INPUT_VERSION": version,
                    "HELMRELEASE_URL": "https://example.invalid/manifest.yaml",
                    "KUSTOMIZATION_URL": "https://example.invalid/ks.yaml",
                    "GITHUB_OUTPUT": str(output),
                    "GITHUB_EVENT_NAME": event,
                    "REPO": "example/images",
                    "GH_TOKEN": "test-only",
                },
                text=True,
                capture_output=True,
                check=False,
            )
            return result, dict(line.split("=", 1) for line in output.read_text().splitlines())

    def test_frontend_drift_builds_the_api_matched_extension(self):
        result, output = self.resolve()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output["version"], "v0.16.0")
        self.assertEqual(output["release"], "printstash-extension-v0.16.0")
        self.assertEqual(output["build"], "true")
        self.assertIn("::warning::", result.stdout)

    def test_published_version_still_skips_on_schedule(self):
        result, output = self.resolve(release_exists=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output["build"], "false")
        self.assertIn("already published", result.stdout)

    def test_shared_pin_overrides_old_helmrelease_tags(self):
        result, output = self.resolve(pin="0.18.0-homeops.1@sha256:" + "a" * 64)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output["version"], "v0.18.0")
        self.assertNotIn("::warning::", result.stdout)

    def test_bad_shared_pin_does_not_fall_back_to_old_helmrelease(self):
        result, output = self.resolve(pin="0.18.0-homeops.1@sha256:bad")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid PRINTSTASH_API_RELEASE", result.stdout)
        self.assertNotEqual(output.get("build"), "true")

    def test_invalid_deployed_tags_still_fail(self):
        for tags in ({"api": "latest"}, {"frontend": "latest"}):
            with self.subTest(tags=tags):
                result, output = self.resolve(**tags)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("::error::", result.stdout)
                self.assertNotEqual(output.get("build"), "true")

    def test_manual_version_rebuilds_without_reading_deployment(self):
        result, output = self.resolve(
            version="v0.17.1", release_exists=True, event="workflow_dispatch",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output["version"], "v0.17.1")
        self.assertEqual(output["build"], "true")

    def test_legacy_api_revision_keeps_the_capture_patch(self):
        result, output = self.resolve(api="0.15.1-homeops.2", frontend="v0.15.1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output["release"], "printstash-extension-v0.15.1-homeops.1")
        self.assertEqual(output["patched"], "true")
