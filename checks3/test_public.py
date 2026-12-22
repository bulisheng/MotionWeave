"""Safety checks for the public distribution. Dummy values only."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import os

from studio import models
from toolkit import hub
from toolkit.library import Library
import mw


class DistributionTests(unittest.TestCase):
    def test_child_environment(self):
        dummy = {name: "unused" for name in (
            "GH_TOKEN", "GITHUB_TOKEN", "GITHUB_AUTH", "GitLab_token", "GIT_CONFIG_VALUE_1", "GIT_ASKPASS",
            "AWS_SECRET_ACCESS_KEY", "OPENAI_API_KEY", "LOGIN_PASSWORD", "OTHER_PRIVATE_KEY", "GEMINI_API_KEY",
            "GOOGLE_API_KEY", "OPENAI_BASE_URL", "PATH")}
        with patch.dict(os.environ, dummy, clear=True):
            for provider in ("codex", "local"):
                self.assertEqual(set(models.model_environment(provider)), {"PATH"})
            self.assertEqual(set(models.model_environment("gemini")), {"PATH", "GEMINI_API_KEY", "GOOGLE_API_KEY"})
            self.assertIn("GITHUB_TOKEN", os.environ)

    def test_public_boot_needs_no_private_files(self):
        with tempfile.TemporaryDirectory() as temp, patch("studio.models.status",return_value={}):
            lib=Library(temp)
            info=hub.routine("boot",{},lib)
            self.assertNotIn("privateExamples",info)
            self.assertFalse(hasattr(hub,"read_lab"))
            self.assertFalse(lib.list())

    def test_no_parent_discovery(self):
        with tempfile.TemporaryDirectory() as d, patch.object(models,'LOCAL'), patch.object(models,'LLAMA'):
            root=Path(d)
            parent=root/'work'
            (root/'models').mkdir()
            (root/'models/example.gguf').touch()
            (root/'vendor/llama').mkdir(parents=True)
            (root/'vendor/llama/llama-server.exe').touch()
            parent.mkdir()
            models.LOCAL=Path("example.gguf")
            with patch.object(mw,'__file__',str(parent/'mw.py')),patch.dict(os.environ,{'MW_MODEL_HOME':''}):
                mw.configure()
                self.assertEqual(models.LLAMA,parent/'vendor/llama/llama-server.exe')
                os.environ['MW_MODEL_HOME']=str(root)
                mw.configure()
                self.assertEqual(models.LOCAL,root/'models/example.gguf')

if __name__=='__main__':unittest.main()
