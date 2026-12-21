# Contributing to Ionwhistle

Use a fresh checkout with Python 3.13 and Node 22. Keep hardware disconnected when running tests. Work in a feature branch and use synthetic examples.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
npm ci
npm test && npm run build
python -m pytest -q
ruff check . && ruff format --check .
npx prettier --check '*.tsx' '*.css'
npx playwright install chromium
npm run browser
STATION_DB=data/development.db uvicorn app:factory --factory --host 127.0.0.1 --port 8080
```

The last command serves the compiled client and API. Rebuild the client after editing. Use one worker. Browser tests create a temporary database and never save the network draft. Set CHROME=1 to use installed Chrome. See DSP.md for benchmark commands.

Keep acquisition adapters in receiver.py and detector logic in dsp.py. Add synthetic regression vectors before changing thresholds. Discuss changed false alarms and missed signals. Pair schema changes with migration, recovery and quota tests. Add both language variants via core.tsx and messages.ts. Keep API labels stable. Use a separate working directory and Docker context for deployment tests.

Include the issue, user-visible behavior, tests, remaining uncertainty and screenshots of synthetic data in the pull request. Never paste actual receiver logs, configuration files, locations or personal identifiers. Follow SECURITY.md for sensitive findings. Contributions are licensed under MIT.
