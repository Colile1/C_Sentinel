# Sentinel-IR

**Detects attacks in a system's security events, then explains each alert with a knowledge graph.**

![Investigate an attack](c_sentinel-ir/docs/images/investigate.png)

A small incident-reporting system produces a security event for every request and sign-in. Detection
rules read those events and raise alerts. A knowledge graph links each alert to its evidence, the
matching attack technique in MITRE ATT&CK and the controls that reduce it. Ask why an alert fired and
the answer uses only what the graph holds, or says that it does not know.

## Try it

- **[Live demo](https://sentinel-ir.onrender.com):** investigate a recorded attack. No account needed. It sleeps when
  nobody uses it, so the first page can take up to a minute.
- **[Full system in GitHub Codespaces](https://codespaces.new/Colile1/C_Sentinel):** your own private copy of
  everything, on GitHub's free allowance. The first start takes several minutes. See
  [.devcontainer](.devcontainer/README.md).

## Run it on your own computer

You need Python 3.11 and Docker.

```bash
cd c_sentinel-ir
python scripts/manage.py setup
python scripts/manage.py start
```

Then start the console with the Python that setup installed, and open <http://127.0.0.1:8010>:

```bash
.venv/bin/python -m console.main            # Windows: .venv\Scripts\python -m console.main
```

## Where to look

| To see | Go to |
|---|---|
| How it is built, and how to run the tests | [c_sentinel-ir/README.md](c_sentinel-ir/README.md) |
| The architecture | [docs/architecture.md](c_sentinel-ir/docs/architecture.md) |
| What it defends against, and what it does not | [SECURITY.md](SECURITY.md) |
| The detection rules | [docs/detection-rules.md](c_sentinel-ir/docs/detection-rules.md) |
| How a question becomes an answer | [docs/rag-demonstration.md](c_sentinel-ir/docs/rag-demonstration.md) |

It began as a university project in service-oriented computing; the original reports are in
[docs/coursework](c_sentinel-ir/docs/coursework). Built by Colile Sibanda. See [LICENSE](LICENSE).
