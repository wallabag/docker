import json
from pathlib import Path
import subprocess
import uuid

import pytest


@pytest.mark.parametrize("password", [
    None, "", "wallapass # secret", "true", "null", "~", "0123",
    'p "quoted" \\ slash\nnext\tline é 🔑 $HOME ${PASSWORD}',
])
def test_database_password_is_a_yaml_string(pytestconfig, tmp_path, password):
    if pytestconfig.getoption("database") != "default":
        pytest.skip("Serialization is independent of the database driver")
    compose = Path(__file__).parent / "docker-compose.default.yml"
    config = subprocess.check_output(
        ["docker", "compose", "-f", str(compose), "config", "--format", "json"], text=True,
    )
    image = json.loads(config)["services"]["wallabag"]["image"]

    commands = {name: "exit 0\n" for name in ("nc", "su")}
    commands["s6-svscan"] = '''php -r '
        require "vendor/autoload.php";
        $parameters = Symfony\\Component\\Yaml\\Yaml::parseFile("app/config/parameters.yml");
        echo "PASSWORD_RESULT=", json_encode([
            "parsed" => $parameters["parameters"]["database_password"],
            "original" => getenv("SYMFONY__ENV__DATABASE_PASSWORD"),
        ], JSON_THROW_ON_ERROR), PHP_EOL;
    '
'''
    for name, body in commands.items():
        command = tmp_path / name
        command.write_text("#!/bin/sh\n" + body)
        command.chmod(0o755)

    env = {
        "PATH": "/run/test-bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "POPULATE_DATABASE": "False",
        "SYMFONY__ENV__DATABASE_DRIVER": "pdo_mysql",
        "SYMFONY__ENV__DATABASE_HOST": "127.0.0.1",
        "SYMFONY__ENV__DATABASE_PORT": "3306",
    }
    if password is not None:
        env["SYMFONY__ENV__DATABASE_PASSWORD"] = password
    container_name = "wallabag-password-test-" + uuid.uuid4().hex
    command = ["docker", "run", "--rm", "--network", "none", "--name", container_name,
               "-v", f"{tmp_path}:/run/test-bin:ro"]
    for name, value in env.items():
        command += ["-e", f"{name}={value}"]
    try:
        result = subprocess.run(command + [image], capture_output=True, text=True, timeout=30)
    finally:
        subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, timeout=30)

    assert result.returncode == 0, result.stdout + result.stderr
    values = [json.loads(line.removeprefix("PASSWORD_RESULT="))
              for line in result.stdout.splitlines() if line.startswith("PASSWORD_RESULT=")]
    assert values == [{
        "parsed": None if password in (None, "") else password,
        "original": False if password is None else password,
    }]
