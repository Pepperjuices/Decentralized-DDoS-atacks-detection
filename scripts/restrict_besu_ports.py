"""Restrict generated Quickstart host ports to IPv4 loopback; make a backup."""
import re
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "besu-test-network" / "docker-compose.yml"
original = path.read_text(encoding="utf-8")
lines = original.splitlines(keepends=True)
output = []
inside = False
seen = 0

for line in lines:
    if re.fullmatch(r"    ports:\s*", line):
        inside = True
        seen += 1
        output.append(line)
        continue
    if inside and line.strip() and not line.startswith("      "):
        inside = False
    if inside:
        if not line.strip():
            output.append(line)
            continue
        value = line.strip()
        # The supplied Quickstart publishes two internal validator ports at
        # random host ports. Containers use the existing Compose network.
        if value in ("- 30303", "- 9545"):
            continue
        match = re.fullmatch(r"- (\d+:\d+(?:/tcp|/udp)?)", value)
        if match:
            output.append(f'      - "127.0.0.1:{match.group(1)}"\n')
            continue
        if re.fullmatch(r'- "?127\.0\.0\.1:\d+:\d+(?:/tcp|/udp)?"?', value):
            output.append(line)
            continue
        raise SystemExit("Unexpected ports format; inspect the Compose file manually. No changes were made.")
    output.append(line)

if not seen:
    raise SystemExit("No recognized ports blocks; no changes were made.")

new = "".join(output)
if new == original:
    print("Ports already restricted.")
else:
    backup = path.with_name(path.name + ".before-local-ports")
    with backup.open("x", encoding="utf-8") as file:
        file.write(original)
    path.write_text(new, encoding="utf-8")
    print("Host ports limited to 127.0.0.1. Backup:", backup.name)
