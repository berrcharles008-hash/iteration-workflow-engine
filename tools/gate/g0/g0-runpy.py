import json, subprocess, sys
with open(sys.argv[1], 'r', encoding='utf-8') as handle:
    payload = json.load(handle)
result = subprocess.run([sys.executable] + payload['argv'], capture_output=True, text=True, encoding='utf-8', errors='replace')
sys.stdout.write(result.stdout)
sys.stderr.write(result.stderr)
sys.exit(result.returncode)