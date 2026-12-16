"""Cluster routing checks. No command reaches Docker or kind."""

import unittest
from unittest.mock import patch

import load_images


@patch.object(load_images, "subprocess")
class LoaderTests(unittest.TestCase):
    def test_default_requires_exactly_the_expected_node(self, commands):
        commands.check_output.return_value = "devops-platform-control-plane\nextra-node\n"
        with self.assertRaisesRegex(SystemExit, "Expected only devops-platform-control-plane"):
            load_images.main([])
        commands.run.assert_not_called()

    def test_explicit_cluster_on_both_image_stores(self, commands):
        for driver in (b"containerd.snapshotter", b"overlay2"):
            with self.subTest(driver=driver):
                commands.reset_mock()
                commands.check_output.side_effect = [
                    "demo-control-plane\n", driver, "", "example@sha256:1234",
                ]
                commands.Popen.return_value.__enter__.return_value.wait.return_value = 0
                with patch.object(load_images, "images", return_value=["example:v1"]):
                    load_images.main(["--cluster", "demo"])
                calls = [c.args[0] for c in commands.run.call_args_list]
                self.assertEqual(calls[0], ["docker", "pull", "--platform", "linux/amd64",
                                            "example:v1"])
                if driver == b"overlay2":
                    self.assertEqual(calls[1], ["kind", "load", "docker-image", "--name",
                                                "demo", "example:v1"])
                else:
                    self.assertEqual(calls[1][:4], ["docker", "exec", "-i", "demo-control-plane"])
                    self.assertIn("linux/amd64", calls[1])
                for cmd in calls[-2:]:
                    self.assertEqual(cmd[:5], ["docker", "exec", "demo-control-plane",
                                               "crictl", "inspecti"])
                self.assertEqual([cmd[-1] for cmd in calls[-2:]],
                                 ["example:v1", "example@sha256:1234"])
