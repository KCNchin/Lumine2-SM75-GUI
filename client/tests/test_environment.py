import unittest
from unittest import mock

from lumine2_client.gui import environment
from lumine2_client.gui.environment import CheckResult, WslSpec


SPEC = WslSpec("Ubuntu-24.04", "~/Lumine2/server", "~/model/Lumine2")


class DistroTest(unittest.TestCase):
    def test_missing_distro_lists_installed(self):
        result = environment.check_distro(SPEC, ["Ubuntu", "Debian"])
        self.assertEqual(result.status, environment.FAIL)
        self.assertIn("Ubuntu-24.04", result.detail)
        self.assertIn("Ubuntu, Debian", result.detail)
        self.assertTrue(result.hint)

    def test_present_distro(self):
        result = environment.check_distro(SPEC, ["Ubuntu-24.04"])
        self.assertEqual(result.status, environment.OK)
        self.assertEqual(result.detail, "Ubuntu-24.04")


class ServerTreeTest(unittest.TestCase):
    def test_present(self):
        with mock.patch.object(environment, "run", return_value=(0, "present")):
            result = environment.check_server_tree(SPEC)
        self.assertEqual(result.status, environment.OK)

    def test_missing_reports_path(self):
        with mock.patch.object(environment, "run", return_value=(0, "missing")):
            result = environment.check_server_tree(SPEC)
        self.assertEqual(result.status, environment.FAIL)
        self.assertIn("sash/server.py", result.detail)
        self.assertIn("install", result.hint.lower() + "install")


class VenvAndModelTest(unittest.TestCase):
    def test_venv_missing(self):
        with mock.patch.object(environment, "run", return_value=(0, "missing")):
            result = environment.check_venv(SPEC)
        self.assertEqual(result.status, environment.FAIL)
        self.assertIn(".venv", result.detail)

    def test_model_present_with_size(self):
        with mock.patch.object(environment, "run", return_value=(0, "12G")):
            result = environment.check_model(SPEC)
        self.assertEqual(result.status, environment.OK)
        self.assertIn("12G", result.detail)

    def test_model_missing(self):
        with mock.patch.object(environment, "run", return_value=(0, "missing")):
            result = environment.check_model(SPEC)
        self.assertEqual(result.status, environment.FAIL)


class GpuTest(unittest.TestCase):
    def test_two_gpus(self):
        output = "GPU 0: NVIDIA GeForce RTX 2080 Ti (UUID: x)\nGPU 1: NVIDIA GeForce RTX 2080 Ti (UUID: y)"
        with mock.patch.object(environment, "run", return_value=(0, output)):
            result = environment.check_gpu(SPEC)
        self.assertEqual(result.status, environment.OK)
        self.assertIn("2 张", result.detail)

    def test_no_gpu(self):
        with mock.patch.object(environment, "run", return_value=(9, "command not found")):
            result = environment.check_gpu(SPEC)
        self.assertEqual(result.status, environment.FAIL)
        self.assertIn("wsl --shutdown", result.hint)


class ServiceTest(unittest.TestCase):
    def test_active_and_enabled(self):
        with mock.patch.object(environment, "run", return_value=(0, "enabled\nactive")):
            result = environment.check_service(SPEC)
        self.assertEqual(result.status, environment.OK)

    def test_enabled_but_stopped_is_warning(self):
        with mock.patch.object(environment, "run", return_value=(0, "enabled\ninactive")):
            result = environment.check_service(SPEC)
        self.assertEqual(result.status, environment.WARN)

    def test_not_installed(self):
        with mock.patch.object(environment, "run", return_value=(0, "disabled\ninactive")):
            result = environment.check_service(SPEC)
        self.assertEqual(result.status, environment.FAIL)
        self.assertIn("install_server", result.hint)


class HealthTest(unittest.TestCase):
    def test_online(self):
        data = {"arch_name": "sm75", "tp_size": 1, "max_len": 32768}
        with mock.patch.object(environment, "fetch_health", return_value=(data, 12.0)):
            result = environment.check_health("http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(result.status, environment.OK)
        self.assertIn("sm75", result.detail)
        self.assertIn("32768", result.detail)

    def test_offline_is_failure_with_hint(self):
        with mock.patch.object(environment, "fetch_health", side_effect=OSError("refused")):
            result = environment.check_health("http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(result.status, environment.FAIL)
        self.assertIn("OSError", result.detail)


class CheckAllTest(unittest.TestCase):
    def test_runs_every_probe_in_order(self):
        import sys as _sys

        settings = mock.Mock()
        settings.server_url = "http://127.0.0.1:8000/v1/chat/completions"
        settings.resolved_python.return_value = _sys.executable

        def fake_run(command, timeout=25.0):
            text = " ".join(command)
            if "nvidia-smi" in text:
                return 0, "GPU 0: NVIDIA GeForce RTX 2080 Ti (UUID: x)"
            if "systemctl" in text:
                return 0, "enabled\nactive"
            if "config.json" in text:
                return 0, "12G"
            return 0, "present"

        with mock.patch.object(environment, "list_distros", return_value=(["Ubuntu-24.04"], "")), \
                mock.patch.object(environment, "run", side_effect=fake_run), \
                mock.patch.object(environment, "fetch_health",
                                  return_value=({"arch_name": "sm75"}, 5.0)):
            results = environment.check_all(settings, SPEC)
        self.assertEqual([item.key for item in results],
                         ["wsl", "distro", "server", "venv", "model", "gpu",
                          "service", "health", "client"])
        ok, warn, fail = environment.summarize(results)
        self.assertEqual((warn, fail), (0, 0))
        self.assertGreaterEqual(ok, 8)

    def test_summarize_counts(self):
        results = [CheckResult("a", "A", environment.OK, ""),
                   CheckResult("b", "B", environment.WARN, ""),
                   CheckResult("c", "C", environment.FAIL, ""),
                   CheckResult("d", "D", environment.SKIP, "")]
        self.assertEqual(environment.summarize(results), (1, 1, 1))


class SpecTest(unittest.TestCase):
    def test_shell_command_shape(self):
        command = SPEC.shell("true")
        self.assertEqual(command[:4], ["wsl.exe", "-d", "Ubuntu-24.04", "--"])
        self.assertEqual(command[-2:], ["-lc", "true"])


if __name__ == "__main__":
    unittest.main()
