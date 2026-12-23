from pathlib import Path
import subprocess

ENTRYPOINT = Path(__file__).resolve().parents[1] / "root/entrypoint.sh"


def run_entrypoint(tmp_path, env, var="SYMFONY__ENV__DATABASE_PASSWORD"):
    script = tmp_path / "entrypoint.sh"
    script.write_text(
        ENTRYPOINT.read_text().replace(
            "cd /var/www/wallabag || exit", f'cd "{tmp_path}" || exit'
        )
    )
    return subprocess.run(
        ["/bin/sh", str(script), "printenv", var],
        env={"PATH": "/usr/bin:/bin", **env},
        capture_output=True,
        text=True,
        timeout=5,
    )


def test_file_content_overrides_variable_without_evaluation(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text('p $(touch pwned) "x" #y\n')

    result = run_entrypoint(tmp_path, {
        "SYMFONY__ENV__DATABASE_PASSWORD": "old",
        "SYMFONY__ENV__DATABASE_PASSWORD_FILE": str(secret),
    })

    assert result.stdout == 'p $(touch pwned) "x" #y\n'
    assert not (tmp_path / "pwned").exists()


def test_missing_file_aborts_startup(tmp_path):
    result = run_entrypoint(tmp_path, {
        "SYMFONY__ENV__DATABASE_PASSWORD_FILE": str(tmp_path / "missing"),
    })

    assert result.returncode == 1
    assert "SYMFONY__ENV__DATABASE_PASSWORD_FILE" in result.stderr


def test_multiline_value_cannot_spoof_file_variable(tmp_path):
    result = run_entrypoint(tmp_path, {
        "SYMFONY__ENV__DATABASE_PASSWORD": "line1\nSYMFONY__ENV__SPOOFED_FILE=/missing",
    })

    assert result.returncode == 0
    assert result.stdout == "line1\nSYMFONY__ENV__SPOOFED_FILE=/missing\n"


def test_unsupported_file_variables_are_ignored(tmp_path):
    result = run_entrypoint(tmp_path, {
        "SSL_CERT_FILE": str(tmp_path / "missing"),
        "SYMFONY__ENV__DATABASE_PASSWORD": "kept",
    })

    assert result.returncode == 0
    assert result.stdout == "kept\n"


def test_symfony_file_variable_with_invalid_identifier_is_ignored(tmp_path):
    result = run_entrypoint(tmp_path, {
        "SYMFONY__ENV__BAD.NAME_FILE": str(tmp_path / "missing"),
        "SYMFONY__ENV__DATABASE_PASSWORD": "kept",
    })

    assert result.returncode == 0
    assert result.stdout == "kept\n"
