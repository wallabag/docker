import os
from pathlib import Path
import subprocess

import pytest


@pytest.mark.parametrize("host, port", [
    ("db", "5432"),
    ("::1", "3306"),
    ("db host$(touch pwned)", "5432"),
    ("db", "5432$(touch pwned)"),
])
def test_database_wait_preserves_arguments_and_retries(tmp_path, host, port):
    events = tmp_path / "events"
    ready = tmp_path / "ready"
    duration = tmp_path / "duration"
    commands = {
        "timeout": 'printf "%s" "$1" > "$DURATION"\nshift\nexec "$@"\n',
        "nc": 'printf "%s\\0" "$@" >> "$EVENTS"\n[ -f "$READY" ]\n',
        "sleep": 'touch "$READY"\n',
    }
    for name, body in commands.items():
        command = tmp_path / name
        command.write_text("#!/bin/sh\n" + body)
        command.chmod(0o755)

    entrypoint = Path(__file__).resolve().parents[1] / "root/entrypoint.sh"
    script = entrypoint.read_text().split("install_wallabag() {", 1)[0]
    script = script.replace("cd /var/www/wallabag || exit", f'cd "{tmp_path}" || exit')
    result = subprocess.run(
        ["/bin/sh", "-c", script + "\nwait_for_database\n"],
        env={
            "PATH": f"{tmp_path}:{os.defpath}",
            "EVENTS": str(events), "READY": str(ready), "DURATION": str(duration),
            "SYMFONY__ENV__DATABASE_HOST": host,
            "SYMFONY__ENV__DATABASE_PORT": port,
        },
        capture_output=True,
        text=True,
        timeout=5,
    )

    assert result.returncode == 0, result.stderr
    assert duration.read_text() == "60s"
    assert events.read_bytes().split(b"\0") == [
        value.encode() for value in ["-z", host, port, "-z", host, port, ""]
    ]
    assert not (tmp_path / "pwned").exists()
